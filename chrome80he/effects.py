"""Cyberpunk lighting modes sampled in verified SDK matrix coordinates."""
import json
import math
import random
from dataclasses import dataclass
from pathlib import Path

from .blackwall import Blackwall, Profile, read_profile, parse_color
from .renderer import ROOT

TAU = math.tau


def mix(a, b, weight):
    return tuple(round(x + (y - x) * weight) for x, y in zip(a, b))


def dim(color, level):
    return tuple(round(channel * level) for channel in color)


def scanner(r, c, t, palette, noise):
    phase = t / 6
    head = 8 - 9 * math.cos(TAU * phase)
    color = mix(*palette, (1 - math.tanh(4 * math.sin(TAU * phase))) / 2)
    return dim(color, 0.04 + 0.96 * math.exp(-0.43 * (c - head) ** 2))


def stream(r, c, t, palette, noise):
    phase = (c / 9 - t / 3 + r * 0.38) % 1
    index = int(phase * 3)
    color = mix(palette[index], palette[(index + 1) % 3], (phase * 3) % 1)
    return dim(color, 0.12 + 0.88 * (0.5 + 0.5 * math.cos(TAU * phase * 2)) ** 2)


def lockdown(r, c, t, palette, noise):
    pulse = (1 - math.cos(TAU * t / 5)) / 2
    crimson, dark, white = palette
    color = mix(dark, crimson, pulse)
    return mix(color, white, 0.09 * pulse ** 6)


def relic(r, c, t, palette, noise):
    # Each short horizontal block corrupts at its own seeded phase.
    phase = t * 0.8 + noise
    band = math.floor(phase)
    intensity = math.sin(math.pi * (phase % 1)) ** 4
    return dim(palette[(band + int(noise * 7)) % 3], 0.035 + 0.965 * intensity)


def optics(r, c, t, palette, noise):
    x = 8 + 7.8 * math.sin(0.65 * t)
    y = 2.5 + 2.4 * math.sin(0.91 * t + 0.4)
    distance = ((c - x) / 1.7) ** 2 + ((r - y) / 0.95) ** 2
    core = math.exp(-distance)
    return dim(mix(*palette, core ** 2), 0.035 + 0.965 * core)


def sandevistan(r, c, t, palette, noise):
    distance = (t * 3.1 - c) % 24
    # Smooth approach on the leading edge, then two fading temporal echoes.
    lead = math.exp(-min(distance, 24 - distance) ** 2 / 1.8)
    echoes = sum(gain * math.exp(-((distance - offset) / 1.4) ** 2)
                 for gain, offset in ((0.46, 3), (0.2, 6)))
    return dim(mix(*palette, lead), min(1, 0.035 + 0.965 * lead + echoes))


def maxtac(r, c, t, palette, noise):
    pulse = (1 + math.cos(TAU * t / 3.5)) / 2
    side = int(c >= 9)
    return dim(palette[side], 0.18 + 0.82 * (1 - pulse if side else pulse))


MODES = {
    "night-city-scanner": (scanner, 2),
    "netrunner-data-stream": (stream, 3),
    "arasaka-lockdown": (lockdown, 3),
    "blackwall-breach": (None, 2),
    "relic-malfunction": (relic, 3),
    "kiroshi-optics": (optics, 2),
    "sandevistan": (sandevistan, 2),
    "maxtac-alert": (maxtac, 2),
}


def profile_effect(path: Path) -> str:
    """Find the built-in animation that a custom JSON profile configures."""
    data = json.loads(path.read_text())
    title = data.get("effect") if isinstance(data, dict) else None
    for name in MODES:
        if title == name.replace("-", " ").upper():
            return name
    raise ValueError("The profile must name a bundled effect in its effect field.")


@dataclass(frozen=True)
class ModeProfile:
    brightness: float
    fps: int
    speed: float
    palette: tuple


def load_mode(name, layout, seed, path=None, *, overrides=None):
    path = path or ROOT / "profiles" / f"{name}.json"
    sample, count = MODES[name]
    data = read_profile(path, name.replace("-", " ").upper(), overrides)
    if name == "blackwall-breach" and not (overrides and "palette" in overrides):
        colors = [data["rain"], data["anomaly"]]
    else:
        colors = data["palette"]
    if not isinstance(colors, list) or len(colors) != count:
        raise ValueError(f"{name} requires {count} palette colors")
    palette = tuple(parse_color(value) for value in colors)
    if name == "blackwall-breach":
        profile = Profile(data["brightness"], data["speed"], data["fps"], *palette)
        return profile, Blackwall(layout, profile, seed)
    profile = ModeProfile(data["brightness"], data["fps"], data["speed"], palette)
    rng = random.Random(seed)
    blocks = [[rng.uniform(0, 8) for _ in range((layout.columns + 2) // 3)]
              for _ in range(layout.rows)]

    def frame(elapsed):
        t = elapsed * profile.speed
        return {(r, c): sample(r, c, t, profile.palette, blocks[r][c // 3])
                for r, c in layout.labels}

    return profile, frame
