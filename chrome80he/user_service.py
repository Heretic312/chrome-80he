"""Manage the installed systemd user unit through explicit user actions."""
import os
from pathlib import Path
import subprocess
from tempfile import NamedTemporaryFile

from .effects import MODES, load_mode
from .renderer import Layout

UNIT = "chrome-80he.service"
# Load after systemctl edit’s conventional override.conf.
DROP_IN = "zz-chrome-80he-theme.conf"


def _systemctl(*args: str) -> str:
    try:
        result = subprocess.run(
            ["systemctl", "--user", *args], check=True, capture_output=True, text=True, timeout=20,
        )
    except subprocess.CalledProcessError as exc:
        raise RuntimeError(exc.stderr.strip() or f"systemctl {args[0]} failed") from exc
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError(f"systemctl {args[0]} timed out. Check the service status.") from exc
    return result.stdout.strip()


def _unit_properties() -> dict[str, str]:
    output = _systemctl("show", "--property=LoadState,ActiveState,UnitFileState,FragmentPath", UNIT)
    return dict(line.split("=", 1) for line in output.splitlines() if "=" in line)


def service_status() -> str:
    """Report process state and login enablement independently."""
    props = _unit_properties()
    if props.get("LoadState") == "not-found":
        return f"{UNIT} is missing. Install it with --with-service."
    return f"{UNIT}: {props.get('ActiveState', 'unknown')} · login: {props.get('UnitFileState') or 'unknown'}"


def service_action(action: str) -> str:
    """Start or stop the user unit without changing login enablement."""
    if action not in {"start", "stop"}:
        raise ValueError(f"Unsupported service action: {action}")
    _systemctl(action, UNIT)
    return service_status()


def _unit_arg(value: Path) -> str:
    raw = str(value)
    if any(ord(char) < 32 or 127 <= ord(char) <= 159 for char in raw):
        raise ValueError("Service paths cannot contain control characters")
    escaped = raw.replace("\\", "\\\\").replace('"', '\\"').replace("%", "%%")
    return f'"{escaped}"'


def _installed_launcher() -> Path:
    fragment = Path(_unit_properties().get("FragmentPath", ""))
    if not fragment.is_absolute() or tuple(fragment.parts[-4:]) != ("share", "systemd", "user", UNIT):
        raise ValueError("Install the CHROME-80HE user unit with --with-service before saving a theme")
    executable = fragment.parents[3] / "bin" / "chrome-80he"
    if not executable.is_file() or not os.access(executable, os.X_OK):
        raise ValueError(f"Installed CHROME-80HE launcher is unavailable: {executable}")
    return executable


def _check_profile_support(executable: Path) -> None:
    try:
        help_output = subprocess.run(
            [executable, "service", "--help"], check=True, capture_output=True, text=True, timeout=5,
        )
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as exc:
        raise RuntimeError(f"Could not check custom profile support in {executable}") from exc
    if "--profile" not in help_output.stdout:
        raise RuntimeError("Update the installed CHROME-80HE before applying a custom service theme.")


def _write_override(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as output:
        temp = Path(output.name)
        try:
            output.write(content)
            output.close()
            temp.replace(path)
        finally:
            temp.unlink(missing_ok=True)


def save_theme(effect: str, profile: Path | None = None) -> str:
    """Save the chosen theme and restart the unit if it is running."""
    if effect not in MODES:
        raise ValueError(f"Unknown effect: {effect}")
    profile = profile.expanduser().resolve(strict=True) if profile is not None else None
    load_mode(effect, Layout.verified(), 80, profile)
    executable = _installed_launcher()
    if profile is not None:
        _check_profile_support(executable)
    launcher_arg = _unit_arg(executable)
    config = Path(os.environ.get("XDG_CONFIG_HOME", ""))
    if not config.is_absolute():
        config = Path.home() / ".config"
    override = config / "systemd" / "user" / f"{UNIT}.d" / DROP_IN
    custom = f" --profile {_unit_arg(profile)}" if profile else ""
    command = f"ExecStart=:{launcher_arg} service --live --effect {effect}{custom}"
    _write_override(override, f"[Service]\nExecStart=\n{command}\n")
    try:
        _systemctl("daemon-reload")
        _systemctl("try-restart", UNIT)
    except (RuntimeError, OSError) as exc:
        raise RuntimeError(f"Saved {override}, but applying it failed: {exc}") from exc
    return f"Service theme saved · {effect}\n{service_status()}"
