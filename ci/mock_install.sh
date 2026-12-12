#!/usr/bin/env bash
set -euo pipefail

if [[ $# -gt 1 || ( $# -eq 1 && $1 != --dry-run ) ]]; then
    echo 'Usage: bash ci/mock_install.sh [--dry-run]' >&2
    exit 2
fi
if [[ $# -eq 1 ]]; then
    echo 'Would install, preview, update and uninstall in a disposable prefix; no service or hardware commands.'
    exit 0
fi
if (( EUID == 0 )); then
    echo 'Refusing root execution' >&2
    exit 1
fi
if compgen -G '/dev/hidraw*' >/dev/null || [[ -d /dev/bus/usb ]]; then
    echo 'Refusing runner with USB device nodes' >&2
    exit 1
fi
root=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
prefix="$work/prefix with spaces"
mkdir -p "$work/home" "$work/xdg" "$work/guard"
export HOME="$work/home" XDG_CONFIG_HOME="$work/xdg"
printf '#!/bin/sh\nexit 125\n' > "$work/guard/systemctl"
chmod 755 "$work/guard/systemctl"
export PATH="$work/guard:$PATH"
cd "$root"
bash scripts/install.sh --prefix "$prefix"
launcher="$prefix/bin/chrome-80he"
lib="$prefix/lib/chrome-80he"
test -x "$launcher"
test -s "$lib/native/libwooting-rgb-sdk.so"
test ! -e "$prefix/share/systemd/user/chrome-80he.service"
cd "$work"
"$launcher" list | grep -F 'blackwall-breach'
"$launcher" preview blackwall-breach --seconds 0.2 --seed 80 | grep -F 'mock preview'
cd "$root"
bash scripts/install.sh --prefix "$prefix"
printf 'unrelated\n' > "$prefix/unrelated.txt"
printf '\nlocal edit\n' >> "$lib/MANUAL.md"
if bash scripts/install.sh --prefix "$prefix"; then
    echo 'Installer unexpectedly accepted a modified managed file' >&2
    exit 1
fi
grep -F 'local edit' "$lib/MANUAL.md"
bash scripts/uninstall.sh --prefix "$prefix"
test ! -e "$launcher"
test ! -e "$lib/native/libwooting-rgb-sdk.so"
grep -F 'local edit' "$lib/MANUAL.md"
grep -F 'unrelated' "$prefix/unrelated.txt"
bash scripts/uninstall.sh --prefix "$prefix"
echo 'PASS: isolated installation, mock preview, update conflict and uninstall'
