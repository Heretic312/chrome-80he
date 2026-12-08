"""Serve the same local manual in the CLI and Textual menu."""
from .renderer import ROOT


def manual_text() -> str:
    return (ROOT / "MANUAL.md").read_text(encoding="utf-8")


def examples_text() -> str:
    section = manual_text().split("\n## Examples\n", 1)[1].split("\n## ", 1)[0]
    return "## Examples\n" + section.rstrip()
