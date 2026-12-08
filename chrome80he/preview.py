"""Run with python -m chrome80he.preview. This entry point always uses memory output."""
import argparse
import sys
from pathlib import Path

from .effects import MODES, load_mode
from .renderer import Layout, MockBackend, render


def main():
    parser = argparse.ArgumentParser(description="Preview a lighting mode on the verified ANSI matrix")
    parser.add_argument("--effect", choices=MODES, default="blackwall-breach")
    parser.add_argument("--seconds", type=float, default=10)
    parser.add_argument("--seed", type=int, default=80)
    parser.add_argument("--profile", type=Path)
    args = parser.parse_args()
    try:
        run_preview(args.effect, args.seconds, args.seed, args.profile)
    except (OSError, KeyError, ValueError) as exc:
        parser.error(str(exc))


def run_preview(name, seconds, seed, path=None, *, overrides=None):
    title = name.replace("-", " ").upper()
    layout = Layout.verified()
    mock = MockBackend(layout)
    profile, effect = load_mode(name, layout, seed, path, overrides=overrides)
    tty = sys.stdout.isatty()

    def display(frame):
        lines = []
        for r in range(layout.rows):
            cells = []
            for c in range(layout.columns):
                rgb = frame.get((r, c))
                if rgb is None:
                    cells.append("  ")
                else:
                    red, green, blue = rgb
                    cells.append(f"\033[48;2;{red};{green};{blue}m  \033[0m")
            lines.append("".join(cells))
        print(f"\033[H{title}   /   ANSI 80HE   /   MOCK\n" + "\n".join(lines),
              end="", flush=True)

    try:
        if tty:
            print("\033[?1049h\033[2J\033[?25l", end="", flush=True)
        count = render(effect, mock, fps=profile.fps,
                       brightness=profile.brightness, duration=seconds,
                       on_frame=display if tty else None)
    finally:
        if tty:
            print("\033[0m\033[?25h\033[?1049l", end="", flush=True)
    print(f"{title} · mock preview · {len(layout.labels)} LEDs · {count} frames flushed")


if __name__ == "__main__":
    main()
