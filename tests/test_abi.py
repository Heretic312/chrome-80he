"""Compile against the pinned headers. No entry point on the real SDK is invoked."""
import ctypes as C
import os
from pathlib import Path
import subprocess

from chrome80he.sdk import SIGNATURES, UsbMeta, load_sdk

PIN = "b969abe7f1da578e144fbfd9c69cbbed3f6c1cec"
ROOT = Path(__file__).resolve().parents[1]
C_TYPES = {
    None: "void",
    C.c_bool: "bool",
    C.c_char_p: "const char *",
    C.c_uint8: "uint8_t",
    C.c_uint: "unsigned int",
    C.c_int: "int",
    C.POINTER(UsbMeta): "WOOTING_USB_META *",
}


def test_compiler_agrees_with_ctypes(tmp_path):
    checkout = ROOT / "vendor/wooting-rgb-sdk"
    if override := os.environ.get("WOOTING_SDK_SOURCE"):
        checkout = Path(override)
        revision = subprocess.check_output(["git", "-C", checkout, "rev-parse", "HEAD"], text=True)
        assert revision.strip() == PIN
    source = ['#include "wooting-rgb-sdk.h"', '#include <stdio.h>', '#include <stddef.h>']
    for name, (result, args) in SIGNATURES.items():
        params = ", ".join(C_TYPES[arg] for arg in args) or "void"
        ptr = f"{C_TYPES[result]} (*)({params})"
        source.append(f'_Static_assert(_Generic(&{name}, {ptr}: 1, default: 0), "{name}");')
    for field, kind in UsbMeta._fields_:
        expr = f"((WOOTING_USB_META *)0)->{field}"
        source.append(f'_Static_assert(_Generic({expr}, {C_TYPES[kind]}: 1, default: 0), "{field}");')
    for symbol, expected in [
        ("DEVICE_KEYBOARD_80", 5), ("WOOTING_RGB_ROWS", 6), ("WOOTING_RGB_COLS", 21),
        ("LAYOUT_UNKNOWN", -1), ("LAYOUT_ANSI", 0), ("LAYOUT_ISO", 1), ("LAYOUT_JIS", 2),
        ("LAYOUT_ANSI_SPLIT", 3), ("LAYOUT_ISO_SPLIT", 4),
    ]:
        source.append(f'_Static_assert({symbol} == {expected}, "{symbol}");')
    source.append("int main(void) {")
    measures = ["sizeof(WOOTING_USB_META)", "_Alignof(WOOTING_USB_META)"]
    measures.extend(f"offsetof(WOOTING_USB_META, {field})" for field, _ in UsbMeta._fields_)
    source.extend(f'printf("%zu\\n", {expr});' for expr in measures)
    source.append("return 0; }")
    probe = tmp_path / "probe.c"
    probe.write_text("\n".join(source))
    exe = tmp_path / "probe"
    subprocess.run(["cc", "-std=c11", "-Wall", "-Werror", "-I", checkout / "src",
                    probe, "-o", exe], check=True)
    observed = subprocess.check_output([exe], text=True).splitlines()
    expected = [C.sizeof(UsbMeta), C.alignment(UsbMeta)]
    expected.extend(getattr(UsbMeta, field).offset for field, _ in UsbMeta._fields_)
    assert list(map(int, observed)) == expected


def test_local_library_exports_bound_symbols():
    lib = load_sdk()
    for name, (result, args) in SIGNATURES.items():
        assert getattr(lib, name).restype is result
        assert getattr(lib, name).argtypes == args
