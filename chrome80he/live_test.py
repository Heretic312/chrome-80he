"""Explicit one-shot BLACKWALL test. Running this module opens a physical device."""
from contextlib import contextmanager
import os
from pathlib import Path
import signal
import time

from .gamewatch import cs2_active

from .blackwall import Blackwall, Profile
from .detection import DetectionError, _ownership, _single_target
from .renderer import Layout, render
from .sdk import load_sdk


class SingleRunOutput:
    """Own one initialized session. A failed transfer ends this run."""
    def __init__(self, sdk, layout, *, monitor_games=True):
        self.monitor_games = monitor_games
        self.sdk = sdk
        self.allowed = frozenset(layout.labels)
        self.next_game_check = 0.0

    def connect(self):
        self.sdk.wooting_rgb_array_auto_update(False)

    def write(self, changes):
        if self.monitor_games and time.monotonic() >= self.next_game_check:
            if cs2_active():
                raise RuntimeError("CS2 detected. Ending lighting test.")
            self.next_game_check = time.monotonic() + 0.5
        if changes.keys() - self.allowed:
            raise ValueError("Frame includes an unverified address")
        for (row, col), rgb in changes.items():
            if not self.sdk.wooting_rgb_array_set_single(row, col, *rgb):
                raise RuntimeError("SDK failed to stage a verified LED")
        if not self.sdk.wooting_rgb_array_update_keyboard():
            raise RuntimeError("RGB transfer failed")

    def close(self):
        # The enclosing session owns reset, including failures during detection.
        pass


@contextmanager
def session(layout, *, external_monitor=False):
    if os.geteuid() == 0:
        raise DetectionError("Run as the desktop user")
    with _ownership():
        if not external_monitor and cs2_active():
            raise DetectionError("CS2 is running")
        if not _single_target(Path("/sys/bus/usb/devices")):
            raise DetectionError("No standard 80HE found")
        sdk = load_sdk()
        opened = False
        try:
            opened = sdk.wooting_rgb_kbd_connected()
            if not opened or sdk.wooting_usb_device_count() != 1:
                raise DetectionError("Expected a single accessible keyboard")
            ptr = sdk.wooting_usb_get_device_meta(0)
            if not ptr:
                raise DetectionError("No keyboard metadata")
            m = ptr.contents
            if not (m.connected and m.model == b"Wooting 80HE" and m.device_type == 5 and
                    m.v2_interface and (m.layout, m.max_rows, m.max_columns) == (0, 6, 17)):
                raise DetectionError("Unexpected keyboard or layout")
            yield SingleRunOutput(sdk, layout, monitor_games=not external_monitor)
        finally:
            if sdk.wooting_usb_device_count():
                restored = sdk.wooting_rgb_close()
                if not external_monitor:
                    print(f"SDK close/reset: {restored}", flush=True)
                if not restored:
                    raise RuntimeError("Onboard restoration unconfirmed")
            elif opened:
                raise ConnectionError("Keyboard disconnected. Onboard restoration unconfirmed.")


def main():
    def stop(signum, frame):
        raise SystemExit(128 + signum)
    for sig in (signal.SIGTERM, signal.SIGHUP):
        signal.signal(sig, stop)
    layout = Layout.verified()
    effect = Blackwall(layout, Profile.load(), seed=80)
    with session(layout) as output:
        start = time.monotonic()
        count = render(effect, output, fps=30, brightness=0.8, duration=10)
        print(f"BLACKWALL BREACH: {count} flushes in {time.monotonic()-start:.3f}s; "
              f"{len(layout.labels)} verified addresses, 80% scale", flush=True)


if __name__ == "__main__":
    main()
