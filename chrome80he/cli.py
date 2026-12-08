"""Typer entry point for preview, theme and user-service controls."""
from enum import Enum
from pathlib import Path
from typing import Annotated

import typer

from . import user_service
from .effects import MODES, profile_effect
from .guide import examples_text, manual_text
from .preview import run_preview

app = typer.Typer(name="chrome80he", no_args_is_help=True, add_completion=False,
                  help="Preview themes and manage CHROME-80HE lighting.")


@app.command("list")
def list_effects():
    """List effect names and required palette sizes in preview order."""
    for name, (_, colors) in MODES.items():
        typer.echo(f"{name:<22}  {colors} colors")


@app.command()
def preview(
    effect: Annotated[str, typer.Argument(help="Effect name from the list command.")],
    brightness: Annotated[float | None, typer.Option(min=0, max=100, help="Brightness percent.")] = None,
    speed: Annotated[float | None, typer.Option(min=0.05, max=8, help="Animation speed multiplier.")] = None,
    palette: Annotated[str | None, typer.Option(help="Comma-separated #RRGGBB colors in profile order.")] = None,
    fps: Annotated[int | None, typer.Option(min=1, max=120, help="Target frames per second.")] = None,
    seconds: Annotated[float, typer.Option(help="Preview duration in seconds.")] = 10,
    seed: Annotated[int, typer.Option(help="Random seed for repeatable patterns.")] = 80,
    profile: Annotated[Path | None, typer.Option(exists=True, dir_okay=False, readable=True,
                                                  help="JSON profile for the selected effect.")] = None,
):
    """Animate a verified ANSI layout in the terminal using the mock backend."""
    if effect not in MODES:
        raise typer.BadParameter("Unknown effect. Use the list command for available names.", param_hint="EFFECT")
    overrides = {}
    if brightness is not None:
        overrides["brightness"] = brightness / 100
    if speed is not None:
        overrides["speed"] = speed
    if fps is not None:
        overrides["fps"] = fps
    if palette is not None:
        overrides["palette"] = [color.strip() for color in palette.split(",")]
    try:
        run_preview(effect, seconds, seed, profile, overrides=overrides)
    except (ValueError, KeyError, OSError) as exc:
        raise typer.BadParameter(str(exc)) from exc


@app.command("menu")
@app.command()
def tui(live: Annotated[bool, typer.Option("--live", help="Use the physical ANSI 80HE. Default is mock.")] = False):
    """Open the interactive control menu, preview and telemetry."""
    from .tui import LightingApp

    LightingApp(live=live).run()


@app.command()
def theme(
    effect: Annotated[str | None, typer.Argument(help="Built-in effect name from list.")] = None,
    profile: Annotated[Path | None, typer.Option(exists=True, dir_okay=False, readable=True,
                                                  help="Custom JSON profile.")] = None,
):
    """Save a built-in or custom theme for the user service and graphical logins."""
    try:
        if effect is None:
            if profile is None:
                raise typer.BadParameter("Choose an effect from list or supply --profile.")
            effect = profile_effect(profile)
        message = user_service.save_theme(effect, profile)
    except (ValueError, KeyError, OSError, RuntimeError) as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(1) from exc
    typer.echo(message)


class ServiceAction(str, Enum):
    START = "start"
    STOP = "stop"
    STATUS = "status"


@app.command()
def service(
    action: Annotated[ServiceAction | None, typer.Argument(help="Manage the installed user service.")] = None,
    effect: Annotated[str | None, typer.Option(help="Foreground effect name from list.")] = None,
    live: Annotated[bool, typer.Option("--live", help="Use hardware in foreground mode. Default is mock.")] = False,
    profile: Annotated[Path | None, typer.Option(exists=True, dir_okay=False, readable=True,
                                                 help="Foreground custom JSON profile.")] = None,
):
    """Run a foreground session or start, stop or check the installed user service."""
    if action and (effect or live or profile):
        raise typer.BadParameter("Use --effect, --profile and --live only for a foreground session.")
    try:
        if action == ServiceAction.STATUS:
            typer.echo(user_service.service_status())
        elif action:
            typer.echo(user_service.service_action(action.value))
        else:
            from .service import main
            if effect is None:
                effect = profile_effect(profile) if profile is not None else "blackwall-breach"
            main(effect, live, profile)
    except (ValueError, KeyError, OSError, RuntimeError) as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(1) from exc


@app.command("help")
def help_examples():
    """Show command examples."""
    typer.echo(examples_text())


@app.command()
def manual():
    """Print the full local manual."""
    typer.echo(manual_text())


if __name__ == "__main__":
    app()
