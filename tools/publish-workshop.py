#!/usr/bin/env python3
"""Publish a staged Bernie folder with the version tags read by DST."""
import argparse
import ctypes as c
import os
from pathlib import Path
import re
import time

APP_ID = 322330
ITEM_ID = 3583692042
STEAM_LIBRARY = Path.home() / ".local/share/Steam/steamapps/common/Don't Starve Together/bin64/lib64/libsteam_api.so"


class QueryResult(c.Structure):
    _layout_ = "ms"
    _pack_ = 4
    _fields_ = [
        ("handle", c.c_uint64),
        ("result", c.c_int),
        ("returned", c.c_uint32),
        ("total", c.c_uint32),
        ("cached", c.c_bool),
        ("cursor", c.c_char * 256),
    ]


class UpdateResult(c.Structure):
    _fields_ = [("result", c.c_int), ("needs_agreement", c.c_bool), ("item", c.c_uint64)]


class TagArray(c.Structure):
    _fields_ = [("strings", c.POINTER(c.c_char_p)), ("count", c.c_int32)]


class Steam:
    def __init__(self, library):
        self.library = c.CDLL(str(library))
        if not self.api("Init", c.c_bool)():
            raise RuntimeError("O Steam local precisa estar rodando com a conta do Workshop conectada.")
        self.ugc = self.api("SteamUGC_v016", c.c_void_p)()
        self.utils = self.api("SteamUtils_v010", c.c_void_p)()

    def api(self, name, returns, *args):
        fn = getattr(self.library, "SteamAPI_" + name)
        fn.restype = returns
        fn.argtypes = list(args)
        return fn

    def wait(self, call, callback, result, seconds):
        complete = self.api("ISteamUtils_IsAPICallCompleted", c.c_bool, c.c_void_p, c.c_uint64, c.POINTER(c.c_bool))
        get_result = self.api("ISteamUtils_GetAPICallResult", c.c_bool, c.c_void_p, c.c_uint64, c.c_void_p,
                              c.c_int, c.c_int, c.POINTER(c.c_bool))
        pump = self.api("RunCallbacks", None)
        failed = c.c_bool()
        deadline = time.monotonic() + seconds
        while not complete(self.utils, call, c.byref(failed)):
            if time.monotonic() >= deadline:
                raise RuntimeError(f"A Steam não respondeu em {seconds} segundos.")
            pump()
            time.sleep(0.25)
        if not get_result(self.utils, call, c.byref(result), c.sizeof(result), callback, c.byref(failed)) or failed.value:
            raise RuntimeError("A Steam encerrou a solicitação sem retornar o resultado.")
        if result.result != 1:
            raise RuntimeError(f"A Steam retornou EResult {result.result}.")

    def workshop_tags(self):
        create = self.api("ISteamUGC_CreateQueryUGCDetailsRequest", c.c_uint64, c.c_void_p,
                          c.POINTER(c.c_uint64), c.c_uint32)
        query = create(self.ugc, c.byref(c.c_uint64(ITEM_ID)), 1)
        try:
            send = self.api("ISteamUGC_SendQueryUGCRequest", c.c_uint64, c.c_void_p, c.c_uint64)
            result = QueryResult()
            self.wait(send(self.ugc, query), 3401, result, 30)
            if result.returned != 1:
                raise RuntimeError(f"A Steam não retornou a publicação {ITEM_ID}.")
            count = self.api("ISteamUGC_GetQueryUGCNumTags", c.c_uint32, c.c_void_p, c.c_uint64, c.c_uint32)
            get_tag = self.api("ISteamUGC_GetQueryUGCTag", c.c_bool, c.c_void_p, c.c_uint64, c.c_uint32,
                               c.c_uint32, c.c_void_p, c.c_uint32)
            tags = []
            for i in range(count(self.ugc, query, 0)):
                tag = c.create_string_buffer(1024)
                if not get_tag(self.ugc, query, 0, i, tag, len(tag)):
                    raise RuntimeError("Falha ao ler as etiquetas atuais do Workshop.")
                tags.append(tag.value)
            if not tags:
                raise RuntimeError("O Workshop retornou uma lista de etiquetas vazia.")
            return tags
        finally:
            self.api("ISteamUGC_ReleaseQueryUGCRequest", c.c_bool, c.c_void_p, c.c_uint64)(self.ugc, query)

    def publish(self, folder, version, notes):
        tags = [tag for tag in self.workshop_tags() if not tag.lower().startswith(b"version:")]
        tags.append(f"version:{version}".encode())
        buffer = (c.c_char_p * len(tags))(*tags)
        array = TagArray(buffer, len(tags))
        start = self.api("ISteamUGC_StartItemUpdate", c.c_uint64, c.c_void_p, c.c_uint32, c.c_uint64)
        set_content = self.api("ISteamUGC_SetItemContent", c.c_bool, c.c_void_p, c.c_uint64, c.c_char_p)
        set_tags = self.api("ISteamUGC_SetItemTags", c.c_bool, c.c_void_p, c.c_uint64, c.POINTER(TagArray))
        submit = self.api("ISteamUGC_SubmitItemUpdate", c.c_uint64, c.c_void_p, c.c_uint64, c.c_char_p)
        update = start(self.ugc, APP_ID, ITEM_ID)
        if not set_content(self.ugc, update, os.fsencode(folder)) or not set_tags(self.ugc, update, c.byref(array)):
            raise RuntimeError("A Steam rejeitou o pacote ou as etiquetas.")
        result = UpdateResult()
        self.wait(submit(self.ugc, update, notes.encode()), 3404, result, 120)
        if result.item != ITEM_ID or result.needs_agreement:
            raise RuntimeError("A Steam não confirmou a publicação. Confira o item e o acordo do Workshop.")
        print(f"Bernie {version} publicado no Workshop {ITEM_ID}.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mod", type=Path, help="Pasta limpa com o conteúdo do mod a publicar.")
    parser.add_argument("--notes", required=True)
    parser.add_argument("--steam-library", type=Path, default=STEAM_LIBRARY)
    args = parser.parse_args()
    folder = args.mod.resolve()
    version = re.search(r'^version\s*=\s*"([\d.]+)"', (folder / "modinfo.lua").read_text(), re.M)
    if not version or not (folder / "modmain.lua").is_file():
        parser.error("A pasta precisa ter modmain.lua e uma versão em modinfo.lua.")
    os.environ.update(SteamAppId=str(APP_ID), SteamGameId=str(APP_ID))
    steam = Steam(args.steam_library.resolve())
    try:
        steam.publish(folder, version[1], args.notes)
    finally:
        steam.api("Shutdown", None)()


if __name__ == "__main__":
    main()
