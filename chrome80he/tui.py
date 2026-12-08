"""Interactive effect selection, process-aware RGB output and host telemetry."""
import asyncio
from contextlib import nullcontext
from pathlib import Path
from queue import Empty, SimpleQueue
import threading
import signal
import time

from rich.text import Text
from textual import work
from textual.app import App, ComposeResult
from textual.containers import Horizontal, VerticalScroll
from textual.widgets import Button, Footer, Header, OptionList, Static

from . import user_service
from .control import Controller
from .effects import MODES, profile_effect
from .gamewatch import scan_games
from .renderer import MockBackend
from .telemetry import Telemetry
from .tui_menu import CustomTheme, HelpMenu, ServiceMenu


def mock_session(layout):
    return nullcontext(MockBackend(layout))


def hardware_session(layout):
    from .live_test import session
    return session(layout, external_monitor=True)


def percent(value):
    return "—" if value is None else f"{value:.0f}%"


def rate(value):
    return "—" if value is None else f"{value / 1024:,.1f} KiB/s"


class LightingApp(App):
    TITLE = "CHROME-80HE"
    BINDINGS = [
        ("f1", "show_help", "Help"),
        ("f2", "custom_theme", "Custom theme"),
        ("f3", "service_menu", "Service"),
        ("space", "toggle_output", "Pause / resume"),
        ("q", "quit", "Quit"),
    ]
    CSS = """
    Screen { background: #0b1115; color: #c4d4dc; }
    Header { background: #16292d; color: #00f0ff; }
    Footer { background: #16292d; }
    #panels { height: auto; }
    #menu { height: auto; }
    #menu Button { min-width: 0; margin-right: 1; }
    #modes { width: 30; height: 13; border: round #37676d; }
    #display { width: 1fr; height: auto; padding: 0 1; }
    #mode { color: #fcee0a; text-style: bold; }
    #matrix { height: 6; margin: 1 0; }
    #status { color: #00f0ff; }
    #host { height: auto; border-top: solid #37676d; padding: 1; }
    #games { padding: 0 1; }
    Screen.narrow #panels { layout: vertical; }
    Screen.narrow #modes { width: 1fr; height: 6; }
    Screen.narrow #display { width: 1fr; }
    """

    def __init__(self, *, live=False, open_output=None, games_reader=scan_games, telemetry=None):
        super().__init__()
        self.controller = Controller(open_output or (hardware_session if live else mock_session))
        self.backend_name = "Hardware" if live else "Mock"
        self.games_reader = games_reader
        self.telemetry = telemetry or Telemetry()
        self.names = tuple(MODES)
        self.live = live
        self.profile_path: Path | None = None
        self.service_busy = False
        self.frame_timer = None
        self.previous_frame = None
        self.previous_status = None
        self.stop_readers = threading.Event()
        self.samples = SimpleQueue()

    def compose(self) -> ComposeResult:
        yield Header()
        with VerticalScroll():
            with Horizontal(id="menu"):
                yield Button("Custom theme", action="app.custom_theme", compact=True)
                yield Button("Service", action="app.service_menu", compact=True)
                yield Button("Help", action="app.show_help", compact=True)
            with Horizontal(id="panels"):
                yield OptionList(*(n.replace("-", " ").upper() for n in self.names), id="modes")
                with VerticalScroll(id="display"):
                    yield Static(id="mode")
                    yield Static(id="matrix")
                    yield Static(id="status", markup=False)
            yield Static("Steam · checking", id="games", markup=False)
            yield Static("Sampling CPU, GPU, RAM and network…", id="host", markup=False)
        yield Footer()

    def on_mount(self):
        self.sub_title = f"{self.backend_name} output · ANSI 80HE"
        menu = self.query_one("#modes", OptionList)
        menu.border_title = "Effects · Enter to apply"
        menu.highlighted = self.names.index(self.controller.name)
        menu.focus()
        self.apply_mode(self.controller.name)
        self.readers = []
        for kind, reader, interval in (("games", self.games_reader, 0.5),
                                       ("metrics", self.telemetry.sample, 2.0)):
            worker = threading.Thread(target=self.poll, args=(kind, reader, interval),
                                      name=f"chrome80he-{kind}", daemon=True)
            worker.start()
            self.readers.append(worker)
        self.set_interval(0.1, self.refresh_samples)
        self.loop = asyncio.get_running_loop()
        self.signals = {}
        for sig in (signal.SIGTERM, signal.SIGHUP):
            previous = signal.getsignal(sig)
            try:
                self.loop.add_signal_handler(sig, self.exit)
            except (NotImplementedError, RuntimeError, ValueError):
                continue
            self.signals[sig] = previous

    def on_resize(self, event):
        self.default_screen.set_class(event.size.width < 72, "narrow")

    def on_unmount(self):
        self.stop_readers.set()
        self.controller.release()
        for worker in getattr(self, "readers", ()):
            worker.join(timeout=1)
        for sig, previous in getattr(self, "signals", {}).items():
            self.loop.remove_signal_handler(sig)
            signal.signal(sig, previous)

    def poll(self, kind, reader, interval):
        while not self.stop_readers.is_set():
            started = time.monotonic()
            try:
                value = reader()
            except OSError:
                value = None
            self.samples.put((kind, started, value))
            self.stop_readers.wait(interval)

    def refresh_samples(self):
        if not self.is_running:
            return
        while True:
            try:
                kind, started, value = self.samples.get_nowait()
            except Empty:
                break
            if kind == "games":
                self.controller.observe(value, started)
                if value is None:
                    label = "process scan unavailable"
                else:
                    labels = ["Counter-Strike 2"] if value.cs2 else []
                    labels.extend(f"App {game}" for game in value.ids if game != "730")
                    label = ", ".join(labels) or "no game detected"
                self.query_one("#games", Static).update("Steam · " + label)
            elif value is None:
                self.query_one("#host", Static).update("Telemetry unavailable")
            else:
                self.query_one("#host", Static).update(
                    f"CPU {percent(value.cpu)}    GPU {percent(value.gpu)}    RAM {percent(value.ram)}\n"
                    f"Network   ↓ {rate(value.rx)}    ↑ {rate(value.tx)}")
        self.paint()

    def apply_mode(self, name: str, path: Path | None = None) -> None:
        self.controller.select(name, path)
        self.profile_path = path
        profile = self.controller.profile
        title = name.replace("-", " ").upper()
        if path is not None:
            title += f" · {path.name}"
        self.query_one("#mode", Static).update(
            Text(f"{title}\n{profile.brightness:.0%}   {profile.fps} FPS   {profile.speed:g}×")
        )
        if self.frame_timer:
            self.frame_timer.stop()
        self.frame_timer = self.set_interval(1 / profile.fps, self.refresh_frame)
        self.paint()

    def on_option_list_option_selected(self, event):
        self.apply_mode(self.names[event.option_index])

    def action_custom_theme(self) -> None:
        self.push_screen(CustomTheme(), self.load_custom_theme)

    def load_custom_theme(self, value: str | None) -> None:
        if value is None:
            return
        try:
            path = Path(value).expanduser().resolve(strict=True)
            self.apply_mode(profile_effect(path), path)
        except (ValueError, KeyError, OSError, RuntimeError) as exc:
            self.notify(str(exc), title="Cannot load profile", severity="error", markup=False)

    def action_show_help(self) -> None:
        self.push_screen(HelpMenu())

    def action_service_menu(self) -> None:
        if self.service_busy:
            self.notify("A service command is still running.")
            return
        label = self.profile_path.name if self.profile_path else self.controller.name
        self.push_screen(ServiceMenu(label), self.manage_service)

    def manage_service(self, action: str | None) -> None:
        if action is None:
            return
        if self.live and action in {"start", "apply-theme"}:
            self.controller.paused = True
            self.controller.check_gate()
            self.paint()
            if self.controller.fault:
                self.notify(self.controller.fault, severity="error", markup=False)
                return
            self.notify("Live TUI output paused for the service.")
        self.service_busy = True
        self.run_service_command(action, self.controller.name, self.profile_path)

    @work
    async def run_service_command(self, action: str, effect: str, profile: Path | None) -> None:
        try:
            if action == "apply-theme":
                result = await asyncio.to_thread(user_service.save_theme, effect, profile)
            elif action == "status":
                result = await asyncio.to_thread(user_service.service_status)
            else:
                result = await asyncio.to_thread(user_service.service_action, action)
            self.notify(result, timeout=8, markup=False)
        except (ValueError, KeyError, OSError, RuntimeError) as exc:
            self.notify(str(exc), title="Service command failed", severity="error", timeout=10, markup=False)
        finally:
            self.service_busy = False

    def action_toggle_output(self):
        c = self.controller
        c.paused = not c.paused
        c.check_gate()
        self.paint()

    def refresh_frame(self):
        if not self.is_running:
            return
        self.controller.tick()
        self.paint()

    def paint(self):
        c = self.controller
        if self.previous_status != c.status:
            self.query_one("#status", Static).update(c.status)
            self.previous_status = c.status
        if self.previous_frame == c.frame:
            return
        self.previous_frame = c.frame
        image = Text()
        for row in range(c.layout.rows):
            if row:
                image.append("\n")
            for col in range(c.layout.columns):
                if (row, col) in c.layout.labels:
                    rgb = c.frame.get((row, col), (25, 35, 40))
                    image.append("██", style="#%02x%02x%02x" % rgb)
                else:
                    image.append("  ")
        self.query_one("#matrix", Static).update(image)
