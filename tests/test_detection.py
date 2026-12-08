import ctypes as C
from unittest.mock import Mock

import pytest

from chrome80he import detection as d
from chrome80he.sdk import UsbMeta


@pytest.fixture
def offline(tmp_path, monkeypatch):
    bus = tmp_path / "usb"
    bus.mkdir()
    real_path = d.Path
    monkeypatch.setattr(d, "Path", lambda path: bus if path == "/sys/bus/usb/devices" else real_path(path))
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path))
    monkeypatch.setattr(d.os, "geteuid", lambda: 1000)
    sdk = Mock()
    loader = Mock(return_value=sdk)
    monkeypatch.setattr(d, "load_sdk", loader)
    meta = UsbMeta(True, b"Wooting 80HE", 6, 17, 116, 5, True, 1, False, False)
    sdk.wooting_usb_get_device_meta.return_value = C.pointer(meta)
    sdk.wooting_rgb_kbd_connected.return_value = True
    sdk.wooting_usb_device_count.return_value = 1
    sdk.wooting_rgb_close.return_value = True
    return bus, loader, sdk, meta


def usb(bus, name, vendor, product):
    entry = bus / name
    entry.mkdir()
    (entry / "idVendor").write_text(vendor)
    (entry / "idProduct").write_text(product)


@pytest.mark.parametrize("pid", ["1400", "1401", "1402"])
def test_supported_snapshot(offline, pid):
    bus, _, sdk, meta = offline
    usb(bus, "1-2", "31e3", pid)
    (bus / "1-2:1.0").mkdir()
    info = d.detect()
    meta.layout = -1
    assert info == d.DeviceInfo("Wooting 80HE", "ISO", 6, 17)
    sdk.wooting_rgb_close.assert_called_once_with()


def test_no_target(offline):
    bus, loader, _, _ = offline
    usb(bus, "usb1", "1d6b", "0002")
    assert d.detect() is None
    loader.assert_not_called()


@pytest.mark.parametrize("vendor,pid", [("31e3", "1400"), ("03eb", "ff01"), ("31e3", "1410")])
def test_multiple_candidates(offline, vendor, pid):
    bus, loader, _, _ = offline
    usb(bus, "1-2", "31e3", "1402")
    usb(bus, "1-3", vendor, pid)
    with pytest.raises(d.DetectionError, match="one Wooting"):
        d.detect()
    loader.assert_not_called()


def test_lock_precedes_discovery(offline):
    bus, loader, _, _ = offline
    usb(bus, "1-2", "31e3", "1400")
    with d._ownership(), pytest.raises(d.DetectionError, match="Another"):
        d.detect()
    loader.assert_not_called()
    assert d.detect().model == "Wooting 80HE"


@pytest.mark.parametrize("fault", ["count", "null", "wrong model", "restore", "open"])
def test_failure_cleanup(offline, fault):
    bus, _, sdk, meta = offline
    usb(bus, "1-2", "31e3", "1400")
    if fault == "count":
        sdk.wooting_usb_device_count.return_value = 2
    elif fault == "null":
        sdk.wooting_usb_get_device_meta.return_value = C.POINTER(UsbMeta)()
    elif fault == "wrong model":
        meta.model = b"Wooting 80HE+"
    elif fault == "restore":
        sdk.wooting_rgb_close.return_value = False
    else:
        sdk.wooting_rgb_kbd_connected.return_value = False
        sdk.wooting_usb_device_count.return_value = 0
    with pytest.raises(d.DetectionError):
        d.detect()
    assert sdk.wooting_rgb_close.call_count == (0 if fault == "open" else 1)
