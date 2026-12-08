# CHROME-80HE development plan

## Phase 1 findings

The development shell exposes CachyOS x86-64, kernel 7.3.7-2-cachyos, KDE on Wayland and UID 1000. The login shell is Fish 4.9.3. The CPU reports i5-11600KF and the PCI inventory lists an RTX 3060 Ti LHR. Python 3.14.10, GCC 16.2.1, GNU Make 4.4.1, systemd 262 and pytest 9.2.0 are present. Python can locate Typer, Textual and psutil. pkg-config resolves hidapi-hidraw 0.15.0. A local 70-wooting.rules grants seat-based uaccess for vendor 31e3. Effective per-device access requires a live check.

The official SDK checkout is pinned to b969abe7f1da578e144fbfd9c69cbbed3f6c1cec. Its Linux Makefile links hidapi-hidraw and supports an in-tree shared library build. The Phase 1 make dry run resolves the two C compilation steps and shared-library link. [Linux Makefile](https://github.com/WootingKb/wooting-rgb-sdk/blob/b969abe7f1da578e144fbfd9c69cbbed3f6c1cec/linux/Makefile)

The USB implementation recognizes the Wooting 80HE and reports DEVICE_KEYBOARD_80, six rows, 17 columns and a v2 interface. The SDK provides a layout enum including an unknown result. The bundled keyboard diagram includes a numpad and does not establish the 80HE's occupied positions or light-bar addresses. The metadata structure exposes no firmware version. Record the version displayed in Wootility and test compatibility on that version. [USB implementation](https://github.com/WootingKb/wooting-rgb-sdk/blob/b969abe7f1da578e144fbfd9c69cbbed3f6c1cec/src/wooting-usb.c) · [USB header](https://github.com/WootingKb/wooting-rgb-sdk/blob/b969abe7f1da578e144fbfd9c69cbbed3f6c1cec/src/wooting-usb.h) · [Matrix illustration](https://github.com/WootingKb/wooting-rgb-sdk/blob/b969abe7f1da578e144fbfd9c69cbbed3f6c1cec/resources/keyboard-matrix-rows-columns.png)

The full-array setter uses a 21-column RGB input stride, including on the 80HE. A packed 6 × 17 × 3 input would permit an out-of-bounds native read. The single-cell setter also indexes the native matrix without checking bounds. Validate coordinates in Python, disable auto-update, stage changed cells and flush once per changed frame. The connection predicate can return a cached handle. A failed write is a disconnect signal. Close attempts RGB reset across enumerated devices and ORs their results. An aggregate success cannot verify restoration on a specific keyboard. [RGB implementation](https://github.com/WootingKb/wooting-rgb-sdk/blob/b969abe7f1da578e144fbfd9c69cbbed3f6c1cec/src/wooting-rgb-sdk.c) · [RGB header](https://github.com/WootingKb/wooting-rgb-sdk/blob/b969abe7f1da578e144fbfd9c69cbbed3f6c1cec/src/wooting-rgb-sdk.h)

## Proposed architecture

- Effects consume elapsed time, a seeded random source where needed, a versioned JSON profile and physical LED positions. A layout file associates verified SDK addresses with physical positions so a sweep moves smoothly across gaps. Track layout provenance and omit unverified LEDs.
- A renderer applies brightness once, caps cadence and discards missed deadlines. The in-memory backend feeds terminal preview and deterministic tests. The ctypes backend alone loads the pinned shared object, copies native metadata and translates frames to staged SDK calls.
- A session controller serializes discovery, output, suspension and cleanup. Acquire an advisory flock in XDG_RUNTIME_DIR before any native access. Hold it through cleanup. On a failed write invalidate the handle and frame cache, retry discovery with capped backoff and recheck identity and layout before a fresh frame. Before discovery, preflight device inventory read-only to avoid the SDK's cross-device reset behavior. Reject ambiguous setups. Verify targeted release semantics in Phase 2 before enabling multi-device operation.
- Typer and Textual use the same controller and profile validation. Preview runs independently of hardware ownership. A second hardware client reports the active owner. Textual shows the preview, selected profile, device status and telemetry.
- Sample CPU, RAM and network counters at a slow independent cadence. Read GPU telemetry through an optional NVIDIA provider and show unavailable samples gracefully. Detect Steam games using same-user process metadata. Check for already-running CS2 before SDK discovery, then monitor native and Proton launches. On detection, stop frames, restore onboard lighting and close. Suppress discovery and reconnect until CS2 exits. Process polling has a detection delay, which the UI and tests should reflect.

## Delivery phases and acceptance checks

1. **Inspection and design.** Inspect source, headers, build prerequisites, rule text and diagram. Dry-run the Linux build. Review this plan before continuing.
2. **SDK and layout.** Build in the checkout without installation. Check exported symbols, then compare ctypes sizes and field offsets with a C probe. After hardware approval, verify active-seat ACLs, device identity, reported layout and installed firmware. Observe low-brightness single-cell probes, record physical keys, holes and any addressable light bar, and identify unsupported cells. Verify onboard restoration after normal exit and SIGTERM, then test unplug/replug and target reselection. Document the specific layout and firmware tested. Leave unverified variants disabled.
3. **Renderer and BLACKWALL BREACH.** Implement preview, mock and digital rain with #00FF41, sparse #FF003C anomalies and 55% default brightness. Test seeded frames, bounds, scaling, frame skipping, one flush per changed frame, retry backoff and fresh frames after reconnection.
4. **Effects and CLI.** Add NIGHT CITY SCANNER (#FCEE0A/#00F0FF), NETRUNNER DATA STREAM (#00F0FF/#FF00A0/#7928FF), ARASAKA LOCKDOWN (#FF002B/#55000D/#FFFFFF), RELIC MALFUNCTION (#FF0055/#00E5FF/#4433FF), KIROSHI OPTICS (cyan sweeps), SANDEVISTAN (gold trails) and MAXTAC ALERT (alternating red/blue zones with gradual transitions). Test all eight effects across brightness, speed, palette and FPS settings, invalid profiles and CLI mock runs.
5. **TUI and integrations.** Exercise Textual headlessly. Test unavailable telemetry, network counter resets, Steam process identification, CS2 present at launch, CS2 start during rendering, exit and reconnect during suspension. Assert no SDK operations while suspended after release.
6. **Delivery.** Provide an optional systemd user unit, install/uninstall scripts, README and pytest suite. Test scripts under a temporary user prefix, verify unit syntax, signal cleanup and lock contention, and document manual hardware results. Request approval before installing packages or applying service or system changes.

## Phase 2 offline results

Built the unmodified pinned checkout with `make -C work/wooting-rgb-sdk/linux` from the workspace root. The project-local copy at `native/libwooting-rgb-sdk.so` links to libhidapi-hidraw.so.0 and libc.so.6. Its SHA-256 for this build is `fbfa00e49bfb4f345b89f948b48a06652b3cdff2e11535648e20f8d67f113173`. The adjacent LICENSE covers the upstream library.

From the CHROME-80HE directory, run `python3 -m pytest -q` for the offline suite. Set WOOTING_SDK_SOURCE to the pinned source checkout if running in a different directory layout. The C probe checks the layout of WOOTING_USB_META, enum values and all seven bound function prototypes. The library-load test resolves symbols without calling them. Discovery tests use a temporary USB inventory and a substitute SDK. All 15 tests passed locally.

For the approved live discovery step, the Python entry point is `chrome80he.detection.detect()`. It returns a copied model/layout/dimensions snapshot and releases the device before returning. Discovery sends the SDK's color-init command and reads configuration. Closing attempts to restore onboard lighting. Sysfs preflight checks for a lone standard 80HE, and a per-user lock serializes CHROME-80HE instances. Preflight and native enumeration are separate operations. Keep the USB topology stable during the live check because a newly attached Wooting could also receive color init and reset.

Pending approval and observation: effective device access, real model and layout, firmware version, physical LED coordinates, disconnect/reconnect and visible onboard restoration. The detection snapshot contains no physical key map.

## Phase 2 live detection result

On 2026-12-06, one approved discovery run as desktop UID 1000 opened exactly one SDK device. It reported Wooting 80HE, ANSI, 6 rows × 17 columns. Cleanup via wooting_rgb_close() returned true. Visible onboard restoration, firmware version and physical LED positions remain unverified. The run ended after cleanup without mapping LEDs or rendering effects.

### Row 3 observation during mapping

The observer reported Caps Lock, A, S, D, F, G, H, J, K, L, semicolon, apostrophe and Enter in that order during the first row 3 test. Enter visibly dimmed then, but the observer did not see it dim during the repeat. Its column is unresolved. During individual repeats of columns 12–16, the keys stayed white. After the column 16 reset, the observer noticed a dim light-bar segment and could not identify the segment or when it first dimmed. The SDK returned success from close. Visible restoration of the light bar remains unconfirmed. Mapping paused with the probe process closed.

## ANSI mapping pass completed

All 102 SDK addresses were probed. The final probe at (5,16) dimmed Right Arrow. The SDK reported a successful reset and released the device. Visible restoration of the light bar remains unverified. Enter and the light bar remain unmapped at the observer's request.

[Individual and slot-aligned observations](observations/ansi-80he.tsv) record the coordinates, probe color, visible response and SDK cleanup result. A white response means no change was seen. It does not establish a missing LED. On row 5, columns 4 through 8 visibly affected the spacebar at the left, center, center, below N and below M respectively.

The first row 4 pass yielded the ordered observations Shift, Z, X, C, V, B, N, M, comma, period, slash, gap, Right Shift and Up Arrow. Their timing did not identify every column. Individual repeats established slash at column 11, Right Shift at 14 and Up Arrow at 15. Preserve the remaining sequence as evidence without inferring addresses from adjacency. The same distinction applies to the first row 3 sequence recorded above.

### Individual follow-up and usable ANSI layout

The [observed ANSI layout](layouts/80he-ansi.json) supersedes the provisional row 3 and row 4 sequences for application use. Enter is confirmed at (3,14), Tab at (2,0), Esc at (0,0), F1 at (0,1) and F2 at (0,2). All 102 positions now have coordinate-specific observations. Render only addresses with a label. Two separate spacebar addresses looked central to the observer. A null entry means no physical target was identified.

The light bar remains unmapped. The follow-up at (3,16) showed no visible transition. The pinned SDK README's light-bar matrix example refers to the UwU. No supported per-segment 80HE address was established during this test. The final key probe reported a successful reset and closed the SDK.

## Phase 3 offline results

Run `python3 -m chrome80he.preview` from this project in a true-color terminal. The default preview runs for ten seconds. Use `--seconds`, `--seed`, or `--profile path/to/profile.json` to change the run. The [version 1 profile](profiles/blackwall-breach.json) sets brightness, speed, FPS, rain color and anomaly color. Redirected output runs the same renderer and prints a summary. The [five-second preview capture](blackwall-preview.gif) samples every other frame of a seeded 30 FPS render.

The renderer reads all 88 identified LED addresses from the verified layout and uses matrix positions for the rain. It preserves the five observed spacebar addresses and leaves null positions and the light bar out. The mock received 60 changed frames in a two-second default run. The offline suite passed 25 tests, including diff-only flushes, skipped deadlines, backoff, full-frame replay after a simulated disconnect, seeded motion, zero brightness and preview with the native library absent. A pseudo-terminal smoke test exercised color output and terminal restoration. Live effect testing remains pending separate approval.

## Eight-mode implementation and live BLACKWALL test

All eight screenshot modes are available through the mock preview and matching JSON profiles. Terminals use the verified ANSI matrix rather than the illustrative rectangular grid in the reference. One explicitly authorized BLACKWALL BREACH run used a temporary 80% renderer scale and targeted 30 FPS. It completed 299 flushes in 10.000 seconds across 88 verified addresses. The SDK returned true from close/reset. The user observed green digital rain with red anomalies and confirmed that the keyboard returned to its white onboard lighting afterward. The light bar remains unmapped. The saved BLACKWALL profile defaults to 55%. The other seven modes were verified offline.

## Phase 4 CLI acceptance

The Typer entry point is `python3 -m chrome80he`. The `list` command reports all eight effect names and palette sizes. The `preview` command accepts a profile and temporary brightness, speed, palette and frame-rate overrides. All eight previews were exercised with the mock backend. The offline suite covers option validation, frame-level overrides, preservation of custom profiles, and a command run with SDK and detection imports blocked.

## Phase 5 TUI acceptance

The Textual panel supports all eight profiles and uses the mock backend by default. Separate low-rate readers collect Steam process state and CPU, GPU, RAM, and network measurements. The output controller serializes rendering, reset, lock release and reopening. Automated checks exercised startup with CS2 already active, CS2 launching mid-render, native and Proton process fixtures, suspension during disconnection, retry and full-frame resume, manual pause, small-terminal layout and clean TUI shutdown. A fake SDK verified reset under the lock and zero SDK calls during suspension. Physical CS2 launch/exit behavior remains untested.

## Live CS2 suspension cycle

On 2026-12-06 the desktop TUI controller ran one live cycle with the verified ANSI layout and the saved BLACKWALL BREACH profile (55%, 30 FPS target). It started writing at 0.5 s, detected CS2 and released the SDK at 25.1 s with 739 successful frame writes, then resumed at 188.4 s with frame 740. No frames were written during the observed 163.3 s suspension. After another 15 seconds the test closed the second SDK session at 203.5 s with 1,185 successful writes in total. Both close/reset calls returned success and the controller finished without a fault. The observer was unsure about the in-game color.

After quitting CS2, the observer confirmed that BLACKWALL BREACH visibly resumed and that white onboard lighting returned at the end.

## Phase 6 delivery

Added an opt-in graphical-session user unit, an independent headless entry point using the shared CS2-aware controller, and prefix-scoped install/uninstall scripts. Tested the local SDK build and installed launcher in a temporary prefix containing a space. The generated unit passed offline systemd user verification. Acceptance checks exercise CLI listing, mock preview, SIGTERM shutdown, mock CS2 release/resume, conflict handling, reinstall and removal while preserving unrelated and locally edited files. Service installation, enablement and activation are separate operations. The real user manager reported the unit absent and inactive.

## Theme and service menu acceptance

The Textual menu and CLI expose built-in effects, JSON profiles, service status, start and stop controls, examples and the bundled manual. Applying a theme writes a user override and restarts an active unit. The unit keeps its existing login enablement. The mock TUI tests cover custom profile loading, service actions, and the full manual. The temporary-prefix installer tests cover the packaged manual and a headless mock session using a custom profile. The 74-test offline suite passed. Offline systemd verification accepted a generated drop-in with spaces, percent signs and quotes in the profile filename.

## Live theme menu verification

The installed menu stopped the user service and the journal reported output release. The user confirmed white onboard lighting. Start resumed NETRUNNER DATA STREAM. An existing manual override took priority over the menu's original drop-in, so the menu now saves its selection in a drop-in that loads after the conventional manual override. The installed menu applied KIROSHI OPTICS and then restored NETRUNNER DATA STREAM. Both invocations reported active RGB output. The user service stayed enabled at login.
