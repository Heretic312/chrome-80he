"""Exercise the menu and user-service commands without a real systemd bus or keyboard."""
import asyncio
import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

from textual.widgets import Input, Markdown
from typer.testing import CliRunner

from chrome80he import user_service
from chrome80he.cli import app
from chrome80he.gamewatch import Games
from chrome80he.renderer import ROOT
from chrome80he.telemetry import Metrics
from chrome80he.tui import LightingApp
from chrome80he.tui_menu import CustomTheme, HelpMenu, ServiceMenu


def custom_profile(tmp_path: Path) -> Path:
    path = tmp_path / 'my 60% theme "cyan".json'
    data = json.loads((ROOT / "profiles/netrunner-data-stream.json").read_text())
    data.update(brightness=0.6, fps=20)
    path.write_text(json.dumps(data))
    return path


def test_theme_cli_and_unit_override(tmp_path, monkeypatch):
    prefix = tmp_path / "install prefix"
    launcher = prefix / "bin/chrome-80he"
    launcher.parent.mkdir(parents=True)
    launcher.touch(mode=0o755)
    unit = prefix / "share/systemd/user" / user_service.UNIT
    systemctl = Mock(return_value=f"FragmentPath={unit}\nActiveState=inactive\nUnitFileState=enabled")
    monkeypatch.setattr(user_service, "_systemctl", systemctl)
    launcher_help = SimpleNamespace(stdout="--effect --live")
    monkeypatch.setattr(user_service.subprocess, "run", Mock(return_value=launcher_help))
    config = tmp_path / "config"
    monkeypatch.setenv("XDG_CONFIG_HOME", str(config))
    path = custom_profile(tmp_path)
    runner = CliRunner()

    old_install = runner.invoke(app, ["theme", "--profile", str(path)])
    assert old_install.exit_code != 0 and "Update the installed" in old_install.output
    assert not config.exists()
    launcher_help.stdout += " --profile"

    result = runner.invoke(app, ["theme", "--profile", str(path)])
    assert result.exit_code == 0, result.output
    assert "inactive · login: enabled" in result.output
    override = config / "systemd/user/chrome-80he.service.d/zz-chrome-80he-theme.conf"
    saved = override.read_text()
    assert f'ExecStart=:"{launcher}" service --live --effect netrunner-data-stream' in saved
    assert '60%%' in saved and r'\"cyan\"' in saved
    operations = [call.args for call in systemctl.call_args_list]
    assert ("daemon-reload",) in operations
    assert ("try-restart", user_service.UNIT) in operations
    assert all(command[0] in {"show", "try-restart", "daemon-reload"} for command in operations)

    systemctl.reset_mock()
    invalid = runner.invoke(app, ["theme", "blackwall-breach", "--profile", str(path)])
    assert invalid.exit_code != 0 and "profile" in invalid.output
    systemctl.assert_not_called()
    assert override.read_text() == saved

    result = runner.invoke(app, ["theme", "kiroshi-optics"])
    assert result.exit_code == 0, result.output
    assert override.read_text().rstrip().endswith("--effect kiroshi-optics")
    assert override.name > "override.conf"


def test_service_actions_and_local_help(monkeypatch):
    systemctl = Mock(return_value="LoadState=loaded\nActiveState=active\nUnitFileState=enabled")
    monkeypatch.setattr(user_service, "_systemctl", systemctl)
    runner = CliRunner()
    for action in ("start", "stop", "status"):
        result = runner.invoke(app, ["service", action])
        assert result.exit_code == 0 and "login: enabled" in result.output
    assert [call.args[0] for call in systemctl.call_args_list] == ["start", "show", "stop", "show", "show"]
    assert runner.invoke(app, ["service", "start", "--live"]).exit_code == 2
    assert "chrome-80he menu" in runner.invoke(app, ["help"]).output
    assert "## Troubleshooting" in runner.invoke(app, ["manual"]).output


def test_custom_profile_reaches_foreground_session(tmp_path, monkeypatch):
    path = custom_profile(tmp_path)
    session = Mock()
    monkeypatch.setattr("chrome80he.service.main", session)
    result = CliRunner().invoke(app, ["service", "--profile", str(path)])
    assert result.exit_code == 0, result.output
    session.assert_called_once_with("netrunner-data-stream", False, path)


def test_textual_custom_help_and_service_menu(tmp_path, monkeypatch):
    saved = Mock(return_value="Theme saved")
    service = Mock(return_value="Service updated")
    monkeypatch.setattr(user_service, "save_theme", saved)
    monkeypatch.setattr(user_service, "service_action", service)
    path = custom_profile(tmp_path)
    app = LightingApp(games_reader=Games, telemetry=Mock(sample=lambda: Metrics(0, 0, 0, None, None)))

    async def scenario():
        async with app.run_test(size=(70, 24)) as pilot:
            await pilot.press("f2")
            assert isinstance(app.screen, CustomTheme)
            app.screen.query_one(Input).value = str(path)
            await pilot.press("enter")
            assert app.controller.profile.fps == 20
            assert app.controller.name == "netrunner-data-stream"

            await pilot.press("f3")
            assert isinstance(app.screen, ServiceMenu)
            await pilot.click("#apply-theme")
            await app.workers.wait_for_complete()
            saved.assert_called_once_with("netrunner-data-stream", path)

            for action in ("start", "stop"):
                await pilot.press("f3")
                await pilot.click(f"#{action}")
                await app.workers.wait_for_complete()
                service.assert_called_with(action)

            await pilot.press("f1")
            assert isinstance(app.screen, HelpMenu)
            await pilot.click("#full-manual")
            async with asyncio.timeout(3):
                while not app.screen.query_one(Markdown).query("MarkdownH1"):
                    await asyncio.sleep(0.02)
            await pilot.press("escape")
            assert app.screen is app.default_screen

    asyncio.run(scenario())
