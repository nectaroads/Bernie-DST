#!/usr/bin/env python3
import fcntl
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time
from urllib.request import Request, urlopen
from urllib.parse import urlencode

INSTALL = Path("/opt/dst")
STEAMCMD = "/opt/steamcmd/steamcmd.sh"
CLUSTER = "MyDediServer"
SHARDS = ("Master", "Caves")
SERVICES = tuple(f"bernie-dst@{shard}.service" for shard in SHARDS)
WORKSHOP_ID = "3583692042"
WORKSHOP_NOTICE = "workshop-outdated"
STATE = Path("/var/lib/bernie-dst")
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


def latest_game():
    text = command(STEAMCMD, "+login", "anonymous", "+app_info_update", "1",
                   "+app_info_print", "343050", "+quit")
    branches = text.split('"branches"', 1)[1]
    public = re.search(r'"public"\s*\{([^}]+)\}', branches)
    if not public:
        raise ValueError("Steam did not return the public branch")
    return build_number(public[1])


def installed_mod(shard):
    path = INSTALL / "ugc_mods" / CLUSTER / shard / "appworkshop_322330.acf"
    installed = path.read_text().split('"WorkshopItemDetails"', 1)[0]
    match = re.search(rf'"{WORKSHOP_ID}"\s*\{{[^}}]*"timeupdated"\s+"(\d+)"', installed)
    if not match:
        raise ValueError(f"Workshop manifest for {shard} does not contain Bernie")
    return int(match[1])


def latest_mod():
    data = urlencode({"itemcount": 1, "publishedfileids[0]": WORKSHOP_ID}).encode()
    url = "https://api.steampowered.com/ISteamRemoteStorage/GetPublishedFileDetails/v1/"
    detail, = json.loads(post(url, data, "application/x-www-form-urlencoded"))["response"]["publishedfiledetails"]
    if detail["result"] != 1:
        raise ValueError(f"Steam Workshop could not return item {WORKSHOP_ID} (result {detail['result']})")
    return int(detail["time_updated"])


def available_updates(state):
    updates = {}
    for source, check in (
        ("game", lambda: (latest_game(), installed_game())),
        ("mod", lambda: (latest_mod(), min(map(installed_mod, SHARDS)))),
    ):
        try:
            remote, local = check()
            if int(remote) > int(local):
                updates[source] = remote
        except Exception as error:
            print(f"{source}: {error}", file=sys.stderr)
    if "mod" not in updates and (STATE / WORKSHOP_NOTICE).exists():
        try:
            baseline = min(map(installed_mod, SHARDS))
            if state.get("nativeAttemptedAtRevision") != baseline:
                updates["mod"] = baseline + 1
                updates["nativeBaseline"] = baseline
        except (OSError, ValueError) as error:
            print(f"mod: {error}", file=sys.stderr)
    return updates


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
            for shard in SHARDS:
                command("systemctl", "start", f"bernie-workshop@{shard}.service", timeout=400)
            if min(map(installed_mod, SHARDS)) < updates["mod"]:
                raise RuntimeError("Bernie did not update in both shards")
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
    # The native notice has no revision. Try it once against this installed
    # baseline until Steam can confirm a newer release.
    if "nativeBaseline" in updates:
        state["nativeAttemptedAtRevision"] = updates["nativeBaseline"]
    save_state(state)
    apply_updates(updates, running)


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
    if now - state.get("checked", 0) < 300:
        return
    updates = available_updates(state)
    if not updates:
        state["checked"] = int(time.time())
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
            print(json.dumps(available_updates(load_state())))
        elif action == "monitor":
            monitor()
        elif action == "update":
            state = load_state()
            pending = state.get("pending")
            updates = pending["updates"] if pending else available_updates(state)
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
