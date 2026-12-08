# CHROME-80HE

Work one phase at a time using [the development plan](DEVELOPMENT-PLAN.md). Run the phase's offline checks, record results and distinguish source evidence from observations on the user's keyboard. Present Phase 1 for review before starting Phase 2.

Run as the desktop user. Obtain explicit approval before hardware tests (including discovery through the SDK), sudo, installing packages, modifying udev or changing system configuration. Keep service installation and activation opt-in. Limit the application to lighting. Firmware, actuation, Rapid Trigger, polling rate, remapping, macros, SOCD and gameplay automation are outside scope.

Verify ctypes declarations against both headers and the implementation at the pinned revision. Keep USB access in one serialized owner under a per-user process lock. Mock and preview must run with the native library absent. Use only verified layout entries for physical output. Keep reset and release inside the ownership interval, including on CS2 suspension. Treat an unplugged keyboard as unavailable for restoration.

Use elapsed monotonic time, default to 30 FPS, skip stale frames and avoid rapid full-board flashes. Keep process detection and telemetry off the frame deadline. Default tests must run without HID access.
