import json
import subprocess
import sys

import pytest
from typer.testing import CliRunner

from chrome80he.cli import app
from chrome80he.effects import MODES, load_mode
from chrome80he.renderer import Layout, MockBackend, ROOT


def test_list_all_effects():
    result = CliRunner().invoke(app, ["list"])
    assert result.exit_code == 0
    assert [line.split()[0] for line in result.stdout.splitlines()] == list(MODES)


@pytest.mark.parametrize("effect", MODES)
def test_mock_preview_entrypoint(effect):
    colors = ["#00DDEE", "#AABBCC", "#334455"][:MODES[effect][1]]
    args = ["preview", effect, "--seconds", "0.05", "--brightness", "70", "--speed", "2",
            "--palette", ",".join(colors), "--fps", "24"]
    result = CliRunner().invoke(app, args)
    assert result.exit_code == 0, result.output
    assert "mock preview · 88 LEDs" in result.stdout


@pytest.mark.parametrize("name", ["blackwall-breach", "netrunner-data-stream"])
def test_overrides_reach_frames_and_preserve_profile(tmp_path, monkeypatch, name):
    data = json.loads((ROOT / "profiles" / f"{name}.json").read_text())
    data.update(fps=17, brightness=0.37, speed=0.5)
    path = tmp_path / "custom.json"
    original = json.dumps(data)
    path.write_text(original)
    layout = Layout.verified()
    # With a solid red palette every active cell has zero green and blue.
    def inspect(effect, backend, *, fps, brightness, duration, on_frame):
        assert isinstance(backend, MockBackend)
        assert fps == 17 and brightness == 0
        frame = effect(1)
        assert any(r for r, _, _ in frame.values())
        assert all(g == b == 0 for _, g, b in frame.values())
        profile, expected = load_mode(name, layout, 80, path, overrides={
            "palette": ["#FF0000"] * MODES[name][1], "speed": 1})
        assert profile.speed == 1 and frame == expected(2)
        return 1

    monkeypatch.setattr("chrome80he.preview.render", inspect)
    result = CliRunner().invoke(app, ["preview", name, "--profile", str(path), "--brightness", "0",
                                    "--speed", "2", "--palette", ",".join(["#FF0000"] * MODES[name][1])])
    assert result.exit_code == 0, result.exception
    assert path.read_text() == original


@pytest.mark.parametrize("args", [
    ["preview", "unknown"], ["preview", "maxtac-alert", "--brightness", "101"],
    ["preview", "maxtac-alert", "--speed", "0"], ["preview", "maxtac-alert", "--fps", "0"],
    ["preview", "maxtac-alert", "--palette", "#FFFFFF"],
    ["preview", "blackwall-breach", "--palette", "#FFFFFF,green"],
    ["preview", "maxtac-alert", "--seconds", "nan"],
])
def test_invalid_arguments(args):
    assert CliRunner().invoke(app, args).exit_code == 2


def test_module_entrypoint_stays_offline():
    # Block native/device modules even if a shared library is available locally.
    code = """import runpy, sys
sys.modules['chrome80he.sdk'] = None
sys.modules['chrome80he.detection'] = None
sys.argv = ['chrome80he', 'preview', 'relic-malfunction', '--seconds', '0.05']
runpy.run_module('chrome80he', run_name='__main__')
"""
    result = subprocess.run([sys.executable, "-B", "-c", code], capture_output=True, text=True, check=True)
    assert "mock preview" in result.stdout
