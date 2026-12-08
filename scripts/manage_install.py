"""Install user-owned files under a single prefix, with checksum-aware removal."""
import argparse
from contextlib import ExitStack
import fcntl
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
LIB = Path("lib/chrome-80he")
REGISTRY = LIB / ".installed-files.json"
UNIT = Path("share/systemd/user/chrome-80he.service")
BIN = Path("bin/chrome-80he")


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def checked(prefix, rel):
    if rel.is_absolute() or ".." in rel.parts or not (LIB in rel.parents or rel in (BIN, UNIT)):
        raise ValueError(f"Invalid managed path: {rel}")
    target = prefix / rel
    if target.resolve() != target or target.is_symlink():
        raise ValueError(f"Refusing to follow installed symlink: {target}")
    return target


def payload(stage, prefix, with_unit):
    app = stage / LIB
    app.mkdir(parents=True)
    shutil.copyfile(ROOT / "MANUAL.md", app / "MANUAL.md")
    for directory, pattern in [("chrome80he", "*.py"), ("profiles", "*.json"), ("layouts", "*.json")]:
        dest = app / directory
        dest.mkdir()
        for path in (ROOT / directory).glob(pattern):
            shutil.copyfile(path, dest / path.name)
    native = app / "native"
    native.mkdir()
    shutil.copyfile(ROOT / "native/LICENSE", native / "LICENSE")
    with TemporaryDirectory() as build:
        sdk = Path(build) / "sdk"
        shutil.copytree(ROOT / "vendor/wooting-rgb-sdk", sdk,
                        ignore=shutil.ignore_patterns("*.o", "*.so", "*.pc"))
        subprocess.run(["make", "-C", sdk / "linux", "CFLAGS=-Wall -O2 -fPIC"], check=True, stdout=sys.stderr)
        shutil.copyfile(sdk / "linux/libwooting-rgb-sdk.so", native / "libwooting-rgb-sdk.so")
    exe = stage / BIN
    exe.parent.mkdir()
    exe.write_text("#!/usr/bin/env python3\nimport sys\nfrom pathlib import Path\n"
                   "sys.dont_write_bytecode = True\n"
                   "sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'lib/chrome-80he'))\n"
                   "from chrome80he.cli import app\napp()\n")
    exe.chmod(0o755)
    if with_unit:
        unit = stage / UNIT
        unit.parent.mkdir(parents=True)
        cmd = str(prefix / BIN).replace("\\", "\\\\").replace('"', '\\"').replace("%", "%%")
        if any(ord(c) < 32 for c in cmd):
            raise ValueError("Control characters in the service executable path")
        unit.write_text((ROOT / "systemd/chrome-80he.service.in").read_text()
                        .replace("@EXECUTABLE@", f'"{cmd}"'))


def manage(prefix, install, with_unit):
    manifest = checked(prefix, REGISTRY)
    old = {Path(k): v for k, v in json.loads(manifest.read_text()).items()} if manifest.exists() else {}
    if not install and not old:
        print("No managed installation at this prefix.")
        return
    with TemporaryDirectory(prefix=".chrome-80he-", dir=prefix) as temp:
        work = Path(temp)
        stage = work / "new"
        if install:
            payload(stage, prefix, with_unit or UNIT in old)
        new = {p.relative_to(stage): digest(p) for p in stage.rglob("*") if p.is_file()}
        changes = []
        for rel in sorted(old.keys() | new.keys()):
            dest = checked(prefix, rel)
            if dest.exists():
                current = digest(dest)
                if rel not in old:
                    raise ValueError(f"File already exists outside this installation: {dest}")
                if not install and current != old[rel]:
                    print(f"Keeping modified file: {dest}")
                    continue
                if rel in new and current == new[rel] and dest.stat().st_mode == (stage/rel).stat().st_mode:
                    continue
                if current != old[rel]:
                    raise ValueError(f"Locally modified file: {dest}. Move it aside before updating.")
            elif rel not in new:
                continue
            changes.append(rel)
        if install:
            (stage / REGISTRY).write_text(json.dumps({str(k): v for k, v in new.items()}, sort_keys=True))
        changes.append(REGISTRY)
        # Preflight all conflicts before changing installed files. Roll back renames
        # in reverse order if a later replacement fails.
        with ExitStack() as undo:
            for rel in changes:
                dest = prefix / rel
                if dest.exists():
                    backup = work / "old" / rel
                    backup.parent.mkdir(parents=True, exist_ok=True)
                    dest.replace(backup)
                    undo.callback(backup.replace, dest)
                source = stage / rel
                if source.is_file():
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    source.replace(dest)
                    undo.callback(dest.unlink, missing_ok=True)
            undo.pop_all()
        if not install:
            parents = {p for rel in old for p in rel.parents if LIB == p or LIB in p.parents}
            for p in sorted(parents, key=lambda x: len(x.parts), reverse=True):
                try:
                    (prefix / p).rmdir()
                except OSError:
                    pass
    print(f"{'Installed' if install else 'Uninstalled'} CHROME-80HE under {prefix}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=("install", "uninstall"))
    parser.add_argument("--prefix", type=Path, default=Path.home() / ".local")
    parser.add_argument("--with-service", action="store_true", help="Include the optional user unit")
    args = parser.parse_args()
    if os.geteuid() == 0:
        parser.error("Run as the desktop user")
    prefix = args.prefix.expanduser().resolve()
    install = args.action == "install"
    if install:
        prefix.mkdir(parents=True, exist_ok=True)
    elif not prefix.exists():
        return
    fd = os.open(prefix, os.O_DIRECTORY)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        manage(prefix, install, args.with_service)
    finally:
        os.close(fd)


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, subprocess.CalledProcessError) as exc:
        sys.exit(str(exc))
