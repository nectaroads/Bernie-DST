#!/usr/bin/env python3
import fcntl
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
from contextlib import ExitStack
import sys
import time
from urllib.request import Request, urlopen

INSTALL = Path("/opt/dst")
STEAMCMD = "/opt/steamcmd/steamcmd.sh"
CLUSTER = "MyDediServer"
SHARDS = ("Master", "Caves")
SERVICES = tuple(f"bernie-dst@{shard}.service" for shard in SHARDS)
WORKSHOP_ID = "3583692042"
WORKSHOP_APP = "322330"
WORKSHOP_NOTICE = "workshop-outdated"
STATE = Path("/var/lib/bernie-dst")
WORKSHOP_STAGE = STATE / "steam-stage"
CLUSTER_SAVES = Path("/root/.klei/DoNotStarveTogether") / CLUSTER


def command(*args, timeout=120):
    return subprocess.run(args, check=True, text=True, stdout=subprocess.PIPE,
                          stderr=subprocess.STDOUT, timeout=timeout).stdout


def post(url, data, content_type):
    with urlopen(Request(url, data=data, headers={"Content-Type": content_type}), timeout=12) as response:
        return response.read()


def notify(event, **fields):
    post("http://127.0.0.1:24574/bernie", json.dumps({
        "key": "server_lifecycle", "event": event, **fields
    }).encode(), "application/json")


def build_number(text):
    match = re.search(r'"buildid"\s+"(\d+)"', text)
    if not match:
        raise ValueError("Steam did not return a build ID")
    return match[1]


def installed_game():
    return build_number((INSTALL / "steamapps/appmanifest_343050.acf").read_text())


def public_build(text):
    branches = text.split('"branches"', 1)[1]
    public = re.search(r'"public"\s*\{([^}]+)\}', branches)
    if not public:
        raise ValueError("Steam did not return the public branch")
    return build_number(public[1])


def workshop_manifest(root):
    return root / f"appworkshop_{WORKSHOP_APP}.acf"


def workshop_package(root):
    return root / "content" / WORKSHOP_APP / WORKSHOP_ID


def shard_workshop(shard):
    return INSTALL / "ugc_mods" / CLUSTER / shard


def workshop_record(text, details=False):
    installed, _, info = text.partition('"WorkshopItemDetails"')
    record = re.search(rf'^\s*"{WORKSHOP_ID}"\s*\{{[^}}]*\}}', info if details else installed, re.M)
    if record is None:
        raise ValueError(f"Workshop manifest does not contain Bernie ({WORKSHOP_ID})")
    return record


def workshop_revision(record):
    match = re.search(r'"timeupdated"\s+"(\d+)"', record)
    if not match:
        raise ValueError("Workshop did not specify a Bernie revision")
    return int(match[1])


def staged_workshop():
    root = WORKSHOP_STAGE / "steamapps" / "workshop"
    package = workshop_package(root)
    if not (package / "modinfo.lua").is_file() or not (package / "modmain.lua").is_file():
        raise ValueError("SteamCMD did not stage a complete Bernie package")
    manifest = workshop_manifest(root).read_text()
    return package, manifest, workshop_revision(workshop_record(manifest)[0])


def installed_mod(shard):
    text = workshop_manifest(shard_workshop(shard)).read_text()
    return workshop_revision(workshop_record(text)[0])


def available_updates():
    WORKSHOP_STAGE.mkdir(parents=True, exist_ok=True)
    output = command(STEAMCMD, "+force_install_dir", str(WORKSHOP_STAGE), "+login", "anonymous",
                     "+app_info_update", "1", "+app_info_print", "343050",
                     "+workshop_download_item", WORKSHOP_APP, WORKSHOP_ID, "+quit")
    updates = {}
    try:
        remote = public_build(output)
        if int(remote) > int(installed_game()):
            updates["game"] = remote
    except (OSError, ValueError, IndexError) as error:
        print(f"game: {error}", file=sys.stderr)
    try:
        if f"Success. Downloaded item {WORKSHOP_ID} " not in output:
            raise ValueError("SteamCMD could not verify the latest Bernie package")
        _, _, remote = staged_workshop()
        if remote > min(map(installed_mod, SHARDS)):
            updates["mod"] = remote
    except (OSError, ValueError) as error:
        print(f"mod: {error}", file=sys.stderr)
    return updates


def install_staged_mod(minimum_revision):
    package, published_manifest, version = staged_workshop()
    if version < minimum_revision:
        raise ValueError(f"Staged Bernie revision {version} is older than {minimum_revision}")

    with ExitStack() as cleanup:
        prepared = []
        for shard in SHARDS:
            root = shard_workshop(shard)
            manifest = workshop_manifest(root)
            installed = workshop_package(root)
            original = manifest.read_text()
            if workshop_revision(workshop_record(original)[0]) >= version:
                continue
            for details in (True, False):
                record = workshop_record(original, details)
                offset = original.index('"WorkshopItemDetails"') + len('"WorkshopItemDetails"') if details else 0
                current = workshop_record(published_manifest, details)[0]
                original = original[:offset + record.start()] + current + original[offset + record.end():]

            folder = Path(cleanup.enter_context(tempfile.TemporaryDirectory(prefix=".bernie-update-", dir=root)))
            shutil.copytree(package, folder / "next")
            (folder / "manifest.next").write_text(original)
            backup = folder / "manifest.previous"
            shutil.copy2(manifest, backup)
            prepared.append((installed, manifest, folder))

        with ExitStack() as rollback:
            for installed, manifest, folder in prepared:
                installed.rename(folder / "previous")
                rollback.callback((folder / "previous").rename, installed)
                (folder / "next").rename(installed)
                rollback.callback(installed.rename, folder / "next")
                (folder / "manifest.next").replace(manifest)
                rollback.callback((folder / "manifest.previous").replace, manifest)
            if min(map(installed_mod, SHARDS)) < minimum_revision:
                raise RuntimeError("Bernie release was not installed on both shards")
            rollback.pop_all()

def active_services():
    return [unit for unit in SERVICES if subprocess.run(
        ["systemctl", "is-active", "--quiet", unit], check=False
    ).returncode == 0]


def apply_updates(updates, running):
    if running:
        command("systemctl", "stop", *SERVICES)
    try:
        if "game" in updates:
            output = command(STEAMCMD, "+force_install_dir", str(INSTALL), "+login", "anonymous",
                             "+app_update", "343050", "+quit", timeout=1800)
            if "Success! App '343050'" not in output or int(installed_game()) < int(updates["game"]):
                raise RuntimeError(output)
        if "mod" in updates:
            install_staged_mod(updates["mod"])
            (STATE / WORKSHOP_NOTICE).unlink(missing_ok=True)
    finally:
        if running:
            command("systemctl", "start", *running)


def load_state():
    file = STATE / "updates.json"
    return json.loads(file.read_text()) if file.exists() else {}


def save_state(state):
    temporary = STATE / "updates.tmp"
    temporary.write_text(json.dumps(state))
    temporary.replace(STATE / "updates.json")


def shard_paused_empty(path):
    paused = False
    players = set()
    with path.open(errors="replace") as log:
        for line in log:
            if "Starting Up" in line:
                paused = False
                players.clear()
            elif ": Sim paused" in line:
                paused = True
            elif ": Sim unpaused" in line or ": New incoming connection " in line:
                paused = False
            elif ": Client authenticated: (" in line:
                players.add(line.split(": Client authenticated: (", 1)[1].partition(")")[0])
            elif ": [Shard] (" in line and ") disconnected from " in line:
                players.discard(line.split(": [Shard] (", 1)[1].partition(")")[0])
    return paused and not players


def cluster_is_empty():
    try:
        status = json.loads(post("http://127.0.0.1:24574/bernie",
                                 b'{"key":"server_population"}', "application/json"))
        if status.get("online") is not None:
            return status["online"] == 0
    except (OSError, ValueError, AttributeError) as error:
        print(f"population: {error}", file=sys.stderr)
    # Klei stops the Lua heartbeat when the shards pause with nobody online.
    try:
        return all(shard_paused_empty(CLUSTER_SAVES / shard / "server_log.txt") for shard in SHARDS)
    except OSError as error:
        print(f"population logs: {error}", file=sys.stderr)
        return False


def start_update(state, updates, running):
    state.pop("pending", None)
    state["checked"] = int(time.time())
    state.pop("nativeAttemptedAtRevision", None)
    save_state(state)
    try:
        apply_updates(updates, running)
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError):
        state["failed"] = {"updates": updates, "retryAt": int(time.time()) + 1800}
        save_state(state)
        raise
    if state.pop("failed", None):
        save_state(state)


def schedule_update(state, updates):
    restart_at = int(time.time()) + 600
    notify("maintenance", sources=[key for key in ("game", "mod") if key in updates],
           restartAt=restart_at)
    state["pending"] = {"at": restart_at, "updates": updates}
    state["checked"] = int(time.time())
    save_state(state)


def monitor():
    state = load_state()
    pending = state.get("pending")
    running = active_services()
    now = int(time.time())
    if not running:
        # An administrator stopped the cluster during the countdown.
        if pending:
            state.pop("pending")
            save_state(state)
        return
    if pending:
        if now >= pending["at"] or cluster_is_empty():
            start_update(state, pending["updates"], running)
        return
    last_check = state.get("checked", 0)
    notice = STATE / WORKSHOP_NOTICE
    try:
        fresh_notice = notice.stat().st_mtime > last_check
    except FileNotFoundError:
        fresh_notice = False
    if now - last_check < (60 if fresh_notice else 300):
        return
    state["checked"] = now
    save_state(state)
    updates = available_updates()
    state["checked"] = int(time.time())
    failed = state.get("failed", {})
    retry_delayed = failed.get("updates") == updates and now < failed.get("retryAt", 0)
    if not updates or retry_delayed:
        save_state(state)
    elif cluster_is_empty():
        start_update(state, updates, running)
    else:
        schedule_update(state, updates)


def main(action):
    if action == "crash":
        if os.environ.get("SERVICE_RESULT") not in (None, "success"):
            notify("crash", shard=sys.argv[2])
        return
    STATE.mkdir(parents=True, exist_ok=True)
    with (STATE / "control.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if action == "check":
            print(json.dumps(available_updates()))
        elif action == "monitor":
            monitor()
        elif action == "update":
            state = load_state()
            pending = state.get("pending")
            updates = pending["updates"] if pending else available_updates()
            if updates:
                running = active_services()
                if not running or cluster_is_empty():
                    start_update(state, updates, running)
                elif pending:
                    print("Já existe uma atualização agendada.")
                else:
                    schedule_update(state, updates)
                    print("Reinício agendado para daqui a 10 minutos.")
            else:
                print("Nenhuma atualização disponível nas fontes consultadas.")
        elif action == "restart":
            command("systemctl", "restart", *SERVICES)
        else:
            raise SystemExit("Use check, monitor, update, restart ou crash.")


if __name__ == "__main__":
    try:
        main(sys.argv[1])
    except (OSError, ValueError, RuntimeError, IndexError, KeyError, subprocess.SubprocessError) as error:
        print(error, file=sys.stderr)
        if isinstance(error, subprocess.CalledProcessError):
            print(error.stdout, file=sys.stderr)
        sys.exit(1)
