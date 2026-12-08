"""Identify native/Proton Steam games from same-user Linux process metadata."""
from dataclasses import dataclass
import os
from pathlib import Path


@dataclass(frozen=True)
class Games:
    ids: tuple[str, ...] = ()
    cs2: bool = False


def _basename(arg):
    return arg.replace(b"\\", b"/").rsplit(b"/", 1)[-1].lower()


def scan_games(root=Path("/proc"), uid=None):
    uid = os.getuid() if uid is None else uid
    games = set()
    cs2 = False
    for pid in root.iterdir():
        if not pid.name.isdecimal():
            continue
        try:
            if pid.stat().st_uid != uid:
                continue
            name = (pid / "comm").read_bytes().strip().lower()
            # Native CS2 and Wine normally expose the executable as the task name.
            if name in {b"cs2", b"cs2.exe"}:
                cs2 = True
            args = (pid / "cmdline").read_bytes().split(b"\0")
            if args and _basename(args[0]) in {b"cs2", b"cs2.exe"}:
                cs2 = True
            if name.startswith((b"wine", b"proton", b"pressure-vessel", b"reaper")):
                cs2 |= any(_basename(arg) in {b"cs2", b"cs2.exe"} for arg in args[1:])
            for item in (pid / "environ").read_bytes().split(b"\0"):
                key, _, value = item.partition(b"=")
                if key in {b"SteamAppId", b"SteamGameId"} and value.isdigit() and value != b"0":
                    games.add(value.decode("ascii"))
        except (FileNotFoundError, ProcessLookupError, PermissionError):
            continue  # A process may exit or restrict access to its environment.
    return Games(tuple(sorted(games)), cs2 or "730" in games)


def cs2_active():
    return scan_games().cs2
