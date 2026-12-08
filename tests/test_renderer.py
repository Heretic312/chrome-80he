from pathlib import Path
import json
import os
import shutil
import subprocess
import sys

import pytest

from chrome80he.blackwall import Blackwall, Profile, PROFILE
from chrome80he.renderer import Layout, MockBackend, ROOT, render


class Clock:
    def __init__(self):
        self.now = 0.0

    def read(self):
        return self.now

    def advance(self, seconds):
        self.now += seconds


def test_mask_seed_palette_and_motion():
    layout = Layout.verified()
    profile = Profile.load()
    assert (profile.fps, profile.brightness, profile.rain, profile.anomaly) == (
        30, 0.55, (0, 255, 65), (255, 0, 60))
    effect = Blackwall(layout, profile, seed=80)
    other = Blackwall(layout, profile, seed=80)
    frames = [effect(t) for t in (0, 0.1, 0.5, 2, 3.9, 90)]
    assert frames == [other(t) for t in (0, 0.1, 0.5, 2, 3.9, 90)]
    assert frames[0] != frames[1] and frames[0] != Blackwall(layout, profile, 81)(0)
    assert len(layout.labels) == 88 and layout.labels[3, 14].startswith("Return")
    assert (3, 16) not in layout.labels
    for frame in frames:
        assert frame.keys() == layout.labels.keys()
        assert all(0 <= channel <= 255 for color in frame.values() for channel in color)
        assert sum(red > 0 for red, _, _ in frame.values()) <= 1
    assert any(red > 100 for red, _, _ in frames[0].values())


def test_diff_brightness_and_skipped_deadlines():
    layout = Layout.verified()
    clock = Clock()
    writes = []

    class SlowMock(MockBackend):
        def write(self, changes):
            super().write(changes)
            writes.append((clock.now, changes.copy()))
            clock.advance(0.21)

    backend = SlowMock(layout)
    def effect(t):
        return {(0, 0): (0, 255, 65), (0, 1): (255 if t >= 0.5 else 0, 0, 60)}

    count = render(effect, backend, fps=10, brightness=0.55, duration=1,
                   clock=clock.read, sleep=clock.advance)
    assert [time for time, _ in writes] == pytest.approx([0, 0.5])
    assert writes[0][1][0, 0] == (0, 140, 36)
    assert writes[1][1] == {(0, 1): (140, 0, 33)}
    assert count == backend.flushes == 2 and not backend.connected


def test_reconnection_replays_current_full_frame():
    clock = Clock()
    attempts = []
    writes = []
    class FlakyMock(MockBackend):
        def connect(self):
            attempts.append(clock.now)
            if len(attempts) in (2, 3):
                raise ConnectionError
            super().connect()

        def write(self, changes):
            if len(writes) == 1 and len(attempts) == 1:
                raise ConnectionError
            super().write(changes)
            writes.append(changes.copy())

    backend = FlakyMock(Layout.verified())
    def effect(t):
        return {(0, 0): (1, 2, 3), (0, 1): (int(t * 10), 0, 0)}

    render(effect, backend, fps=10, brightness=1, duration=2,
           clock=clock.read, sleep=clock.advance)
    assert attempts == pytest.approx([0, 0.35, 0.85, 1.85])
    assert writes[1] == effect(1.85)
    assert not backend.connected


def test_zero_brightness_and_cleanup():
    clock = Clock()
    layout = Layout.verified()
    backend = MockBackend(layout)
    observed = []
    assert render(Blackwall(layout, Profile.load(), 80), backend, fps=30, brightness=0,
                  duration=0.5, on_frame=observed.append, clock=clock.read, sleep=clock.advance) == 1
    assert set(observed[0].values()) == {(0, 0, 0)}
    with pytest.raises(ValueError, match="Unmapped"):
        render(lambda t: {(0, 9): (0, 0, 0)}, backend, fps=30, brightness=1, duration=1)
    assert not backend.connected


@pytest.mark.parametrize(("key", "value"), [("brightness", 1.1), ("fps", False), ("speed", 0),
                                           ("rain", "#green!"), ("anomaly", "FF003C")])
def test_bad_profile(tmp_path, key, value):
    data = json.loads(PROFILE.read_text())
    data[key] = value
    path = tmp_path / "profile.json"
    path.write_text(json.dumps(data))
    with pytest.raises(ValueError):
        Profile.load(path)


def test_preview_without_native_library(tmp_path):
    for directory in ["chrome80he", "profiles", "layouts"]:
        shutil.copytree(ROOT / directory, tmp_path / directory)
    run = subprocess.run([sys.executable, "-m", "chrome80he.preview", "--seconds", "0.2"],
                         cwd=tmp_path, env={**os.environ, "PYTHONPATH": str(tmp_path)},
                         capture_output=True, text=True, check=True, timeout=5)
    assert "mock preview · 88 LEDs" in run.stdout
