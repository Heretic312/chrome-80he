# CHROME-80HE manual

CHROME-80HE animates the verified ANSI Wooting 80HE key LEDs. Its mock preview runs in a terminal. The optional systemd user service drives the keyboard and releases it during Counter-Strike 2.

## Examples

```fish
chrome-80he menu
chrome-80he list
chrome-80he preview netrunner-data-stream --seconds 10
chrome-80he preview netrunner-data-stream --brightness 65 --speed 1.2 --fps 30
chrome-80he preview netrunner-data-stream --profile "$HOME/my-netrunner.json"
chrome-80he theme netrunner-data-stream
chrome-80he theme --profile "$HOME/my-netrunner.json"
chrome-80he service status
chrome-80he service stop
chrome-80he service start
chrome-80he manual
```

Use `~/.local/bin/chrome-80he` if the installer’s launcher directory is outside your PATH. From the checkout, replace `chrome-80he` with `python3 -m chrome80he`.

## Installation and login

From the checkout, run `./scripts/install.sh --with-service` as your desktop user to install the launcher, themes, manual and optional user unit. The script builds the pinned SDK locally. The README in the checkout lists build and Python dependencies.

Run `systemctl --user daemon-reload` after the initial install. Use `systemctl --user enable chrome-80he.service` to opt into graphical login startup. Use `systemctl --user disable chrome-80he.service` to turn off future login startup. Start and Stop in the menu change the current session's service state independently of login enablement.

## Interactive menu

Open `chrome-80he menu` or `chrome-80he tui`. Use the arrow keys and Enter to preview a built-in theme. Press F2 to load a custom profile, F3 to open service controls and F1 for examples and the full manual. Space pauses or resumes preview. Escape closes a dialog and Q exits the menu.

The telemetry panel shows CPU, NVIDIA GPU, RAM and aggregate network rates. Steam games appear by app ID, with CS2 shown by name.

The default menu uses mock output, so the service can keep running while you browse. Choose **Service → Apply theme** to save the current selection for the service and future logins. Applying restarts a running service. If the service is stopped, choose **Start** to use the saved theme now. **Stop** releases keyboard control and restores onboard lighting on a connected device. **Status** reports service state and login enablement.

Use `chrome-80he tui --live` for temporary direct keyboard output after stopping the service. Starting the service or applying a service theme from a live TUI pauses the TUI first. To resume direct output, stop the service and press Space.

## Custom themes

Copy a bundled JSON profile from `profiles/` in the checkout or `~/.local/lib/chrome-80he/profiles/` in a default installation. Save it outside the installation, then edit brightness, speed, FPS and colors. Keep the existing `effect` and `version` values. For example:

```json
{
  "version": 1,
  "effect": "NETRUNNER DATA STREAM",
  "brightness": 0.55,
  "speed": 1.0,
  "fps": 30,
  "palette": ["#00F0FF", "#FF00A0", "#7928FF"]
}
```

JSON brightness ranges from 0 to 1. Speed ranges from 0.05 to 8. FPS is an integer from 1 to 120. Colors use `#RRGGBB` strings. Match the bundled profile's color count and order. BLACKWALL BREACH uses separate `rain` and `anomaly` fields. A saved custom service theme loads its JSON file each time the unit starts, so keep it readable at its saved path. If you are testing from the checkout, update any older installed launcher before applying a custom theme to the service.

## Command reference

| Command | Behavior |
| --- | --- |
| `list` | List the eight built-in effect IDs and palette sizes. |
| `preview EFFECT` | Render a timed terminal preview using mock output. |
| `menu` or `tui` | Open the interactive preview, telemetry and service controls. |
| `theme EFFECT` | Save a built-in service theme. |
| `theme --profile PATH` | Save a custom service theme using the profile's effect. |
| `service start\|stop\|status` | Manage the installed systemd user service. |
| `service [--effect EFFECT] [--profile PATH] [--live]` | Run a foreground session until Ctrl+C. The default is a mock BLACKWALL BREACH session. |
| `help` | Show command examples. |
| `manual` | Print this manual. |

For preview options use `chrome-80he preview --help`. Preview defaults to ten seconds and supports `--profile`, `--seconds`, `--seed`, `--brightness` (0–100 percent), `--speed`, `--fps` and `--palette`. Quote comma-separated hex colors to protect the hash marks in Fish.

## Troubleshooting

- If the service is missing, install it with `--with-service` and reload the user manager. Run service commands in the same desktop user's session.
- If the service is running and the keyboard is white, check `journalctl --user -u chrome-80he.service -n 30 --no-pager`. `RGB suspended · CS2` indicates a game pause. When CS2 exits, the service checks the device again and resumes the selected theme.
- If output is unavailable, check that the ANSI 80HE is connected, close Wootility, and stop any other CHROME-80HE hardware session. The service retries after a USB reconnect.
- If a custom profile has moved or become unreadable, save a built-in theme or apply the profile again from its new path.
- Theme selection is saved in `zz-chrome-80he-theme.conf` in the unit’s user drop-in directory. If an administrator or earlier customization has a later override, inspect the effective unit with `systemctl --user cat chrome-80he.service`.

## Uninstall

Run `systemctl --user disable --now chrome-80he.service` before uninstalling. From the checkout, run `./scripts/uninstall.sh` using the original install prefix and then `systemctl --user daemon-reload`. Your custom JSON files and service overrides are user configuration and may be kept for a later installation.
