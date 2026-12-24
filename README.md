# CHROME-80HE

CHROME-80HE is a Linux RGB lighting engine for the Wooting 80HE. It offers eight effects, mock previews, a Textual control panel and optional background lighting that gives up the device during Counter-Strike 2. The verified layout covers 88 ANSI LED addresses, including five under the spacebar.

Open the interactive control menu with `~/.local/bin/chrome-80he menu`. Use the effect list for previews, **Custom theme** to load JSON, and **Service** to apply the selection for login or control the user unit. **Help** opens examples and the full manual. The CLI also provides `theme`, `service start`, `service stop`, `service status`, `help` and `manual`. See the [full manual](MANUAL.md).

## User installation

Run the scripts as your desktop user from this checkout. The build uses Python 3, a C compiler, Make, pkg-config and the `hidapi-hidraw` development files. The installed command uses the Python 3 on your PATH and requires Typer. Textual and psutil support the control panel, and psutil is needed for live sessions. Check dependencies using `python3 -c 'import typer, textual, psutil'` and `pkg-config --modversion hidapi-hidraw`. Package installation is a separate step.

```fish
./scripts/install.sh
~/.local/bin/chrome-80he list
~/.local/bin/chrome-80he preview blackwall-breach --seconds 5
```

The default prefix is `~/.local`. The installer builds the pinned SDK in a temporary directory and copies the runtime, profiles, layout and library to `PREFIX/lib/chrome-80he`. It places the launcher in `PREFIX/bin`. Both scripts accept `--prefix PATH`. The installed copy runs independently of the checkout. Keep custom profiles in your own directory and pass their paths with `--profile`. An update checks for conflicting or locally changed files before replacing managed files.

## Optional systemd user service

Pass `--with-service` to include the unit under `PREFIX/share/systemd/user`. Installation leaves startup and enablement under your control. For example, these commands install the unit in the normal user search path and check its state:

```fish
./scripts/install.sh --with-service
systemctl --user daemon-reload
systemctl --user is-enabled chrome-80he.service
```

For a temporary prefix, the unit stays beneath that prefix. Use `systemd-analyze --user verify /absolute/prefix/share/systemd/user/chrome-80he.service` to validate it offline. For a mock foreground run, use `~/.local/bin/chrome-80he service` and press Ctrl+C to stop.

**Starting the installed unit opens the real keyboard.** After approval for live use, `systemctl --user start chrome-80he.service` runs the saved theme. A fresh installation defaults to BLACKWALL BREACH at 55% brightness and 30 FPS. The headless service checks for CS2 before discovery, releases ownership during the game, and handles unplug/retry through the same controller as the TUI. SIGTERM requests cleanup under the device lock. Use `systemctl --user stop chrome-80he.service` before switching to a live TUI session. Read status transitions with `journalctl --user -u chrome-80he.service`. To opt into future graphical logins, use `systemctl --user enable chrome-80he.service`.

## Uninstall

If you previously started or enabled the unit, run `systemctl --user disable --now chrome-80he.service` first. Then run `./scripts/uninstall.sh` with the same prefix used for install. If you installed the unit, reload the user manager afterward with `systemctl --user daemon-reload`. The uninstaller removes checksum-matching managed files and preserves modified and unrelated files.

## Preview from a checkout

Use the Typer CLI from the repository root. Preview animates the 88 verified ANSI LED addresses in a true-color terminal. The light bar remains unmapped.

```fish
python3 -m chrome80he list
python3 -m chrome80he preview blackwall-breach --brightness 80 --speed 1.5 --fps 30 --palette '#00FF41,#FF003C'
python3 -m chrome80he preview netrunner-data-stream --palette '#00F0FF,#FF00A0,#7928FF' --seconds 5
python3 -m chrome80he preview --help
```

The list command shows each effect's palette size. Supply colors in the order used by its JSON profile (for BLACKWALL BREACH, rain first and anomaly second). Quote the palette in Fish. Brightness accepts 0–100 percent, speed accepts 0.05–8× and FPS accepts 1–120. Preview defaults to ten seconds. Use `--seed` for repeatable motion, and `--profile PATH` to load a matching custom profile. Command-line overrides apply for one preview. Omitted settings come from the selected profile.

[Animated mock gallery](effects-preview.gif) · [Hardware observations](observations/ansi-80he.tsv) · [Development and hardware test record](DEVELOPMENT-PLAN.md)

## Textual control panel

From the checkout, launch `python3 -m chrome80he tui` in a true-color terminal. The default **Mock output** panel runs the eight effects on the verified 88-address matrix. Use the arrow keys to highlight a profile and Enter to apply it, Space to pause or resume output, and Q to quit. The title shows the selected backend. The panel displays the active profile, target FPS, brightness, speed, and current RGB state.

CPU and RAM are system-wide percentages. GPU is NVIDIA device 0 utilization from the optional `nvidia-smi` executable. Network download and upload are aggregate interface counter deltas in KiB/s. Sampling runs on a separate thread approximately every two seconds. A dash indicates a missing measurement or a counter that needs another sample.

Steam detection polls same-user Linux processes roughly twice a second, including executable names, Wine/Proton launch arguments and Steam app IDs inherited by processes. Other games appear by app ID. CS2 is identified by its executable or Steam app ID 730. Detection depends on the process metadata visible to the desktop user. While CS2 is detected, the controller releases RGB ownership, suppresses discovery and writes, and keeps telemetry running. When CS2 exits, it revalidates the keyboard and sends a full frame for the selected effect. Manual pause persists across game transitions. Output also pauses if the process scan fails or its latest result is three seconds old.

The TUI requires Textual, Typer and psutil. After explicit hardware approval, `python3 -m chrome80he tui --live` selects the physical ANSI 80HE. SDK reset is attempted under the per-user lock on suspension and exit. Reconnection uses capped backoff. A failed reset on a connected device is shown as a fault; restart the TUI after checking the keyboard.

## Native build and tests

The project local Linux sources in `vendor/wooting-rgb-sdk` come from [Wooting's SDK at b969abe](https://github.com/WootingKb/wooting-rgb-sdk/tree/b969abe7f1da578e144fbfd9c69cbbed3f6c1cec). The vendor directory includes the upstream MPL-2.0 license. With GCC, GNU Make, pkg-config and hidapi-hidraw development files available, build the library locally for the ABI tests:

```sh
make -C vendor/wooting-rgb-sdk/linux
cp vendor/wooting-rgb-sdk/linux/libwooting-rgb-sdk.so native/
python3 -m pytest -q
```

Tests require pytest and psutil and run offline. The CLI requires Typer. The legacy `python3 -m chrome80he.preview` entry point still uses Python's standard library. The separate `chrome80he.live_test` module opens the physical keyboard for a fixed ten-second BLACKWALL BREACH test. Each live test requires explicit user approval.


## Hardware verification

On the tested ANSI 80HE, BLACKWALL BREACH delivered 299 frames in a ten-second run at 80% brightness. I confirmed green rain, red anomalies and restoration of the white onboard profile. A separate CS2 cycle released the device, produced zero RGB frames during 163.3 seconds of suspension, and resumed after game exit. I also confirmed effect resumption and final white lighting. The color during CS2 was uncertain. Phase 6 service checks used mock output and temporary install prefixes.

<!-- Temporary test of the GitHub Actions pull_request trigger. -->
