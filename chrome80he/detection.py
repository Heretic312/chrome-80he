"""One-shot, unprivileged detection. Calling detect() opens the SDK device."""
import fcntl
import os
import stat
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

from .sdk import load_sdk


class DetectionError(RuntimeError):
    """Discovery, ownership, or restoration could not be confirmed."""


@dataclass(frozen=True)
class DeviceInfo:
    model: str
    layout: str
    rows: int
    columns: int


LAYOUTS = {-1: "unknown", 0: "ANSI", 1: "ISO", 2: "JIS", 3: "ANSI split", 4: "ISO split"}


def _single_target(root):
    """Check USB device descriptors in sysfs before SDK-wide enumeration."""
    candidates = []
    for entry in root.iterdir():
        if ":" in entry.name:  # USB interfaces have no vendor/product files
            continue
        vendor = (entry / "idVendor").read_text().strip().lower()
        if vendor in {"31e3", "03eb"}:
            product = (entry / "idProduct").read_text().strip().lower()
            if vendor == "31e3" or product in {"ff01", "ff02"}:
                candidates.append((vendor, product))
    if not candidates:
        return False
    if len(candidates) != 1 or candidates[0] not in {
        ("31e3", "1400"), ("31e3", "1401"), ("31e3", "1402")
    }:
        raise DetectionError("Discovery requires one Wooting device, a standard 80HE.")
    return True


@contextmanager
def _ownership():
    runtime = os.environ.get("XDG_RUNTIME_DIR")
    if not runtime:
        raise DetectionError("An active user runtime directory is required.")
    directory = Path(runtime)
    info = directory.stat()
    if not directory.is_absolute() or info.st_uid != os.getuid() or info.st_mode & 0o077:
        raise DetectionError("Expected a private, user-owned XDG_RUNTIME_DIR.")
    path = directory / "chrome-80he.lock"
    fd = os.open(path, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise DetectionError("Unexpected lock file type.")
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise DetectionError("Another CHROME-80HE instance owns the keyboard.") from exc
        yield
    finally:
        os.close(fd)  # Keep the inode so future callers contend on the same lock.


def detect() -> DeviceInfo | None:
    """Return copied metadata, or None if no Wooting is present. May send color init."""
    if os.geteuid() == 0:
        raise DetectionError("Run discovery as the desktop user.")
    with _ownership():
        if not _single_target(Path("/sys/bus/usb/devices")):
            return None
        sdk = load_sdk()
        try:
            if not sdk.wooting_rgb_kbd_connected():
                raise DetectionError("80HE found in sysfs but SDK open failed. Check access or reconnect.")
            if sdk.wooting_usb_device_count() != 1:
                raise DetectionError("Device inventory changed during discovery.")
            pointer = sdk.wooting_usb_get_device_meta(0)
            if not pointer:
                raise DetectionError("No metadata for the detected device.")
            meta = pointer.contents
            if not (meta.connected and meta.model == b"Wooting 80HE" and meta.device_type == 5
                    and meta.v2_interface and (meta.max_rows, meta.max_columns) == (6, 17)):
                raise DetectionError("SDK metadata does not identify the expected 80HE.")
            return DeviceInfo(meta.model.decode("ascii"), LAYOUTS.get(meta.layout, "unknown"),
                              meta.max_rows, meta.max_columns)
        finally:
            # Enumeration itself sends COLOR_INIT. Reset any opened devices
            # even if metadata validation failed.
            if sdk.wooting_usb_device_count() and not sdk.wooting_rgb_close():
                raise DetectionError("SDK cleanup failed. Onboard lighting restoration is unconfirmed.")
