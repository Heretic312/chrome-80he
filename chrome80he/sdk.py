"""Private bindings for the pinned Linux RGB SDK. Loading resolves symbols only."""
import ctypes as C
from pathlib import Path

LIBRARY = Path(__file__).resolve().parents[1] / "native/libwooting-rgb-sdk.so"


class UsbMeta(C.Structure):
    _fields_ = [
        ("connected", C.c_bool),
        ("model", C.c_char_p),
        ("max_rows", C.c_uint8),
        ("max_columns", C.c_uint8),
        ("led_index_max", C.c_uint8),
        ("device_type", C.c_uint),
        ("v2_interface", C.c_bool),
        ("layout", C.c_int),
        ("uses_small_packets", C.c_bool),
        ("uses_multi_report", C.c_bool),
    ]


# The device-type enum has only nonnegative members on the pinned GCC ABI.
# The layout enum includes LAYOUT_UNKNOWN (-1).
SIGNATURES = {
    "wooting_rgb_kbd_connected": (C.c_bool, ()),
    "wooting_usb_device_count": (C.c_uint8, ()),
    "wooting_usb_get_device_meta": (C.POINTER(UsbMeta), (C.c_uint8,)),
    "wooting_rgb_close": (C.c_bool, ()),
    "wooting_rgb_array_auto_update": (None, (C.c_bool,)),
    "wooting_rgb_array_set_single": (C.c_bool, (C.c_uint8,) * 5),
    "wooting_rgb_array_update_keyboard": (C.c_bool, ()),
}


def load_sdk():
    sdk = C.CDLL(str(LIBRARY))
    for name, (result, args) in SIGNATURES.items():
        function = getattr(sdk, name)
        function.restype = result
        function.argtypes = args
    return sdk
