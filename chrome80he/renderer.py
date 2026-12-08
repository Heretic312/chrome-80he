"""Clock-driven renderer. Frames contain only observed SDK coordinates."""
from collections.abc import Callable
from dataclasses import dataclass
import json
import math
from pathlib import Path
import time
from typing import Protocol

ROOT = Path(__file__).resolve().parents[1]
Address = tuple[int, int]
Color = tuple[int, int, int]
Frame = dict[Address, Color]


@dataclass(frozen=True)
class Layout:
    rows: int
    columns: int
    labels: dict[Address, str]

    @classmethod
    def verified(cls):
        data = json.loads((ROOT / "layouts/80he-ansi.json").read_text())
        matrix = data["matrix"]
        if len(matrix) != data["rows"] or any(len(row) != data["columns"] for row in matrix):
            raise ValueError("Layout dimensions disagree with the matrix")
        labels = {(r, c): label for r, row in enumerate(matrix)
                  for c, label in enumerate(row) if label is not None}
        return cls(data["rows"], data["columns"], labels)


class Backend(Protocol):
    def connect(self) -> None: ...
    def write(self, changes: Frame) -> None: ...
    def close(self) -> None: ...


class MockBackend:
    """Store the current display and a flush counter, without accumulating history."""
    def __init__(self, layout: Layout):
        self.layout = layout
        self.connected = False
        self.frame: Frame = {}
        self.flushes = 0

    def connect(self):
        self.connected = True

    def write(self, changes: Frame):
        if not self.connected:
            raise ConnectionError("Mock display disconnected")
        if changes.keys() - self.layout.labels.keys():
            raise ValueError("Unmapped LED address")
        self.frame.update(changes)
        self.flushes += 1

    def close(self):
        self.connected = False
        self.frame.clear()


def scale_frame(colors: Frame, scale) -> Frame:
    return {addr: (scale[r], scale[g], scale[b]) for addr, (r, g, b) in colors.items()}


def changed_cells(frame: Frame, previous: Frame) -> Frame:
    return {addr: rgb for addr, rgb in frame.items() if previous.get(addr) != rgb}


def render(effect: Callable[[float], Frame], backend: Backend, *, fps: int,
           brightness: float, duration: float, on_frame=None,
           clock=time.monotonic, sleep=time.sleep) -> int:
    """Present changed frames, skipping missed deadlines. Return successful flush count."""
    if type(fps) is not int or not 1 <= fps <= 120:
        raise ValueError("FPS must be an integer from 1 to 120")
    if not 0 <= brightness <= 1 or not math.isfinite(duration) or duration <= 0:
        raise ValueError("Expected brightness in [0, 1] and a finite positive duration")
    scale = [round(i * brightness) for i in range(256)]
    start = clock()
    end = start + duration
    deadline = start
    slot = 0
    previous = {}
    connected = False
    backoff = 0.25
    flushes = 0
    try:
        while (now := clock()) < end:
            if now < deadline:
                sleep(min(deadline, end) - now)
                continue
            try:
                if not connected:
                    backend.connect()
                    connected = True
                frame = scale_frame(effect(now - start), scale)
                changes = changed_cells(frame, previous)
                if changes:
                    backend.write(changes)
                    flushes += 1
                previous = frame
            except ConnectionError:
                backend.close()
                connected = False
                previous = {}
                deadline = clock() + backoff
                backoff = min(4.0, 2 * backoff)
                continue
            backoff = 0.25
            if changes and on_frame:
                on_frame(frame)
            slot = max(slot + 1, math.floor((clock() - start) * fps) + 1)
            deadline = start + slot / fps
    finally:
        backend.close()
    return flushes
