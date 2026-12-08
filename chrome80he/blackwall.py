"""Seeded digital rain with short trails and sparse, localized red anomalies."""
import json
import math
import random
import re
from dataclasses import dataclass
from pathlib import Path

from .renderer import Color, Frame, Layout, ROOT

PROFILE = ROOT / "profiles/blackwall-breach.json"


@dataclass(frozen=True)
class Profile:
    brightness: float
    speed: float
    fps: int
    rain: Color
    anomaly: Color

    @classmethod
    def load(cls, path: Path = PROFILE):
        data = read_profile(path, "BLACKWALL BREACH")
        return cls(data["brightness"], data["speed"], data["fps"],
                   parse_color(data["rain"]), parse_color(data["anomaly"]))


def parse_color(value):
    if not isinstance(value, str) or not re.fullmatch(r"#[0-9a-fA-F]{6}", value):
        raise ValueError("Expected a #RRGGBB color")
    return tuple(bytes.fromhex(value[1:]))


def read_profile(path, name, overrides=None):
    data = json.loads(path.read_text())
    if not isinstance(data, dict):
        raise ValueError("Expected a JSON profile object")
    if overrides:
        data.update(overrides)
    if type(data["version"]) is not int or data["version"] != 1 or data["effect"] != name:
        raise ValueError(f"Expected a version 1 {name} profile")
    for key, lo, hi in (("brightness", 0, 1), ("speed", 0.05, 8)):
        if type(data[key]) not in (float, int) or not lo <= data[key] <= hi:
            raise ValueError(f"{key} must be between {lo} and {hi}")
    if type(data["fps"]) is not int or not 1 <= data["fps"] <= 120:
        raise ValueError("FPS must be an integer from 1 to 120")

    return data


class Blackwall:
    def __init__(self, layout: Layout, profile: Profile, seed: int):
        rng = random.Random(seed)
        self.layout = layout
        self.profile = profile
        self.streams = []
        for _ in range(layout.columns):
            period = layout.rows + rng.uniform(4, 9)
            self.streams.append((period, rng.uniform(0, period), rng.uniform(1.3, 3.2)))
        self.anomaly_offset = rng.randrange(len(layout.labels))
        self.addresses = tuple(layout.labels)

    def __call__(self, elapsed: float) -> Frame:
        t = elapsed * self.profile.speed
        heads = [(offset + t * rate) % period for period, offset, rate in self.streams]
        # At most one address glitches at a time, with a smooth rise and fall.
        cycle, phase = divmod(t + 0.35, 3.7)
        anomaly = self.addresses[(self.anomaly_offset + int(cycle) * 31) % len(self.addresses)]
        pulse = math.sin(math.pi * phase / 0.85) ** 2 if phase < 0.85 else 0
        frame = {}
        for addr in self.addresses:
            row, col = addr
            distance = heads[col] - row
            level = max(0.0, 1 + distance) if distance < 0 else max(0.0, 1 - distance / 3.0) ** 2
            blend = pulse if addr == anomaly else 0
            frame[addr] = tuple(round(base * level * (1 - blend) + red * blend)
                                for base, red in zip(self.profile.rain, self.profile.anomaly))
        return frame
