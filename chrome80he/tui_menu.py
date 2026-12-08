"""Dialogs shared by the Textual and CLI-launched menus."""
from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.screen import ModalScreen
from textual.widgets import Button, Input, Markdown, Static

from .guide import examples_text, manual_text

DIALOG_CSS = """
ModalScreen { align: center middle; }
.dialog {
    width: 70; max-width: 95%; height: auto; max-height: 90%;
    background: #16292d; border: round #37676d; padding: 1;
}
.dialog Horizontal { height: auto; }
.dialog Button { min-width: 0; margin-right: 1; }
"""


class CustomTheme(ModalScreen[str]):
    BINDINGS = [("escape", "dismiss", "Close")]
    DEFAULT_CSS = DIALOG_CSS

    def compose(self) -> ComposeResult:
        with Vertical(classes="dialog"):
            yield Static("Custom JSON profile")
            yield Input(placeholder="Path to a JSON profile", id="profile-path")
            yield Button("Load profile", id="load-profile", variant="primary")

    def _accept(self) -> None:
        path = self.query_one(Input).value.strip()
        if path:
            self.dismiss(path)
        else:
            self.notify("Enter a path to a JSON profile.", severity="warning")

    def on_input_submitted(self) -> None:
        self._accept()

    def on_button_pressed(self) -> None:
        self._accept()


class ServiceMenu(ModalScreen[str]):
    BINDINGS = [("escape", "dismiss", "Close")]
    DEFAULT_CSS = DIALOG_CSS

    def __init__(self, theme: str):
        super().__init__()
        self.theme = theme

    def compose(self) -> ComposeResult:
        with Vertical(classes="dialog"):
            yield Static(f"Service theme to save: {self.theme}", markup=False)
            yield Static("Apply theme updates the login selection and restarts a running service.")
            with Horizontal():
                yield Button("Status", id="status")
                yield Button("Start", id="start")
                yield Button("Stop", id="stop")
            yield Button("Apply theme", id="apply-theme", variant="primary")

    def on_button_pressed(self, event: Button.Pressed) -> None:
        self.dismiss(event.button.id)


class HelpMenu(ModalScreen[None]):
    BINDINGS = [("escape", "dismiss", "Close")]
    DEFAULT_CSS = DIALOG_CSS + """
    HelpMenu .dialog { height: 90%; }
    HelpMenu VerticalScroll { height: 1fr; }
    """

    def compose(self) -> ComposeResult:
        with Vertical(classes="dialog"):
            with Horizontal():
                yield Button("Examples", id="examples")
                yield Button("Full manual", id="full-manual")
                yield Button("Close", id="close")
            with VerticalScroll():
                yield Markdown(examples_text(), open_links=False)

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "close":
            self.dismiss()
            return
        guide = self.query_one(Markdown)
        guide.update(manual_text() if event.button.id == "full-manual" else examples_text())
        self.query_one(VerticalScroll).scroll_home(animate=False)
