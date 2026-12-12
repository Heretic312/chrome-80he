"""Validate bundled profiles using production parsing and pure frame generation."""
import json
import logging
from pathlib import Path

from chrome80he.effects import MODES, load_mode, profile_effect
from chrome80he.renderer import Layout

LOG = logging.getLogger(__name__)


def unique_object(pairs: list[tuple]) -> dict:
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"Duplicate JSON key: {key}")
        result[key] = value
    return result


def reject_constant(value: str) -> None:
    raise ValueError(f"Nonstandard JSON constant: {value}")


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
    try:
        layout = Layout.verified()
        if len(layout.labels) != 88:
            raise ValueError("Expected 88 verified LED addresses")
        directory = Path(__file__).resolve().parents[1] / "profiles"
        paths = sorted(directory.glob("*.json"))
        missing = set(MODES) - {p.stem for p in paths}
        if missing:
            raise ValueError(f"Missing built-in profiles: {sorted(missing)}")
        failures = 0
        for path in paths:
            try:
                json.loads(path.read_text(encoding="utf-8"),
                           object_pairs_hook=unique_object,
                           parse_constant=reject_constant)
                name = profile_effect(path)
                if path.stem in MODES and path.stem != name:
                    raise ValueError("Built-in filename and effect disagree")
                _, effect = load_mode(name, layout, 80, path)
                for elapsed in (0.0, 0.125, 1.0, 5.0):
                    frame = effect(elapsed)
                    if frame.keys() != layout.labels.keys():
                        raise ValueError("Unexpected LED addresses")
                    for rgb in frame.values():
                        if len(rgb) != 3 or any(type(c) is not int or not 0 <= c <= 255 for c in rgb):
                            raise ValueError(f"Invalid RGB value: {rgb}")
                LOG.info("PASS %s", path.name)
            except (OSError, ValueError, KeyError, TypeError) as exc:
                LOG.error("FAIL %s: %s", path.name, exc)
                failures += 1
        return int(bool(failures))
    except (OSError, ValueError, KeyError, TypeError) as exc:
        LOG.error("Validation failed: %s", exc)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
