"""Serialize frame writes, ownership and release on the TUI event loop."""
from contextlib import ExitStack
from pathlib import Path
import time

from .effects import load_mode
from .renderer import Layout, changed_cells, scale_frame


class Controller:
    def __init__(self, open_output, clock=time.monotonic):
        self.layout = Layout.verified()
        self.open_output = open_output
        self.clock = clock
        self.stack = None
        self.output = None
        self.games = None
        self.checked = float("-inf")
        self.retry = 0
        self.delay = 0.5
        self.fault = None
        self.paused = False
        self.status = "Checking Steam"
        self.select("blackwall-breach")

    def select(self, name: str, profile_path: Path | None = None) -> None:
        self.profile, self.effect = load_mode(name, self.layout, 80, profile_path)
        self.name = name
        self.scale = tuple(round(i * self.profile.brightness) for i in range(256))
        self.started = self.clock()
        self.frame = {}

    def release(self):
        stack, self.stack = self.stack, None
        self.output = None
        self.frame = {}
        if stack:
            try:
                stack.close()
            except ConnectionError as exc:
                self.status = str(exc)
            except (RuntimeError, OSError) as exc:
                self.fault = f"Release failed: {exc}"
                self.status = self.fault

    def observe(self, games, timestamp):
        self.games, self.checked = games, timestamp
        self.check_gate()

    def check_gate(self):
        if self.fault:
            reason = self.fault
        elif self.games is None or self.clock() - self.checked >= 3:
            reason = "Waiting for Steam process check"
        elif self.games.cs2:
            reason = "RGB suspended · CS2"
        elif self.paused:
            reason = "RGB paused"
        else:
            return True
        self.release()
        self.status = self.fault or reason
        return False

    def tick(self):
        if not self.check_gate() or self.clock() < self.retry:
            return
        try:
            if self.stack is None:
                self.stack = ExitStack()
                self.output = self.stack.enter_context(self.open_output(self.layout))
                self.output.connect()
                self.stack.callback(self.output.close)
            colors = self.effect(self.clock() - self.started)
            frame = scale_frame(colors, self.scale)
            changes = changed_cells(frame, self.frame)
            if changes:
                self.output.write(changes)
            self.frame = frame
            self.status = "RGB active"
            self.delay = 0.5
        except (RuntimeError, OSError) as exc:
            self.release()
            self.status = self.fault or f"Output unavailable · {exc}"
            self.retry = self.clock() + self.delay
            self.delay = min(4, self.delay * 2)
