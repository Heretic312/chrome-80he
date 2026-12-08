"""Headless RGB session for systemd. Signal handlers only request shutdown."""
from contextlib import nullcontext
from functools import partial
from pathlib import Path
from queue import Empty, SimpleQueue
import signal
import threading
import time

from .control import Controller
from .effects import MODES
from .gamewatch import scan_games
from .renderer import MockBackend


def _mock_output(layout):
    return nullcontext(MockBackend(layout))


def run_service(effect, live, stop, *, profile: Path | None = None, reader=scan_games, open_output=None):
    if open_output is None and live:
        from .live_test import session

        open_output = partial(session, external_monitor=True)
    control = Controller(open_output if open_output is not None else _mock_output)
    control.select(effect, profile)
    samples = SimpleQueue()

    def monitor():
        while not stop.is_set():
            started = time.monotonic()
            try:
                games = reader()
            except OSError:
                games = None
            samples.put((games, started))
            stop.wait(0.5)

    watcher = threading.Thread(target=monitor, name="steam-monitor", daemon=True)
    watcher.start()
    previous = None
    print(f"{'Hardware' if live else 'Mock'} output · {effect}", flush=True)
    try:
        while not stop.is_set():
            start = time.monotonic()
            try:
                while True:
                    control.observe(*samples.get_nowait())
            except Empty:
                pass
            control.tick()
            if control.status != previous:
                print(control.status, flush=True)
                previous = control.status
            if control.fault:
                raise RuntimeError(control.fault)
            interval = 1 / control.profile.fps if control.output else 0.1
            stop.wait(max(0, interval - (time.monotonic() - start)))
    finally:
        stop.set()
        control.release()
        watcher.join(timeout=1)
        if control.fault:
            raise RuntimeError(control.fault)
        print("Output released", flush=True)


def main(effect: str, live: bool, profile: Path | None = None) -> None:
    if effect not in MODES:
        raise ValueError(f"Unknown effect: {effect}")
    stop = threading.Event()
    def request_stop(*_):
        stop.set()
    saved = {sig: signal.signal(sig, request_stop) for sig in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP)}
    try:
        run_service(effect, live, stop, profile=profile)
    finally:
        for sig, handler in saved.items():
            signal.signal(sig, handler)
