"""Exercise the installed CLI outside the checkout without contacting systemd or HID."""
import json
import os
from contextlib import contextmanager
from pathlib import Path
import selectors
import signal
import subprocess
import threading

from chrome80he.gamewatch import Games
from chrome80he.renderer import MockBackend
from chrome80he.service import run_service

ROOT = Path(__file__).resolve().parents[1]
UNIT = Path("share/systemd/user/chrome-80he.service")


def script(action, prefix, *args, check=True):
    return subprocess.run([ROOT / "scripts" / f"{action}.sh", "--prefix", prefix, *args],
                          capture_output=True, text=True, check=check, timeout=30)


def test_prefix_lifecycle(tmp_path):
    prefix = tmp_path / "install prefix"
    script("install", prefix)
    assert not (prefix / UNIT).exists()
    script("install", prefix, "--with-service")
    script("install", prefix)
    unit = (prefix / UNIT).read_text()
    assert str(prefix / "bin/chrome-80he") in unit
    assert not list(prefix.rglob("*.wants"))
    exe = prefix / "bin/chrome-80he"
    env = {k: v for k, v in os.environ.items() if k != "PYTHONPATH"}
    args = dict(cwd=tmp_path, env=env, text=True, capture_output=True, check=True, timeout=10)
    assert "## Troubleshooting" in subprocess.run([exe, "manual"], **args).stdout
    assert len(subprocess.run([exe, "list"], **args).stdout.splitlines()) == 8
    assert "88 LEDs" in subprocess.run([exe, "preview", "relic-malfunction", "--seconds", "0.05"], **args).stdout
    # Load a custom profile from outside the installation and handle systemd's stop signal.
    profile = tmp_path / "custom theme.json"
    profile.write_text((ROOT / "profiles/netrunner-data-stream.json").read_text())
    with subprocess.Popen([exe, "service", "--profile", profile], cwd=tmp_path, env=env, stdout=subprocess.PIPE,
                          stderr=subprocess.STDOUT) as proc:
        try:
            output = b""
            with selectors.DefaultSelector() as poll:
                poll.register(proc.stdout, selectors.EVENT_READ)
                while b"Mock output" not in output:
                    assert poll.select(5), output
                    chunk = os.read(proc.stdout.fileno(), 4096)
                    assert chunk, output
                    output += chunk
            assert b"netrunner-data-stream" in output
            proc.send_signal(signal.SIGTERM)
            tail, _ = proc.communicate(timeout=5)
            assert proc.returncode == 0 and b"Output released" in output + tail
        finally:
            if proc.poll() is None:
                proc.kill()
    custom = prefix / "lib/chrome-80he/profiles/personal.json"
    custom.write_text("{}")
    modified = prefix / "lib/chrome-80he/profiles/blackwall-breach.json"
    modified.write_text(json.dumps({"mine": True}))
    result = script("install", prefix, check=False)
    assert result.returncode and "Locally modified" in result.stderr
    script("uninstall", prefix)
    assert custom.is_file() and json.loads(modified.read_text()) == {"mine": True}
    assert not exe.exists() and not (prefix / UNIT).exists()
    script("uninstall", prefix)


def test_conflicting_launcher_preserved(tmp_path):
    launcher = tmp_path / "bin/chrome-80he"
    launcher.parent.mkdir()
    launcher.write_text("existing launcher")
    result = script("install", tmp_path, "--with-service", check=False)
    assert result.returncode and launcher.read_text() == "existing launcher"
    assert not (tmp_path / UNIT).exists() and not (tmp_path / "lib/chrome-80he").exists()


def test_headless_cs2_release():
    stop = threading.Event()
    releases = []
    reads = 0
    writes = []

    def reader():
        nonlocal reads
        reads += 1
        return Games(cs2=reads == 2)

    @contextmanager
    def output(layout):
        class Recorder(MockBackend):
            def write(self, changes):
                writes.append((len(releases), len(changes)))
                if len(releases) == 1:
                    stop.set()
                super().write(changes)
        mock = Recorder(layout)
        try:
            yield mock
        finally:
            releases.append(reads)
            assert not mock.connected

    watchdog = threading.Timer(5, stop.set)
    watchdog.start()
    try:
        run_service("blackwall-breach", False, stop, reader=reader, open_output=output)
    finally:
        watchdog.cancel()
    assert releases == [2, 3] and writes[0] == (0, 88) and writes[-1] == (1, 88)
