#!/bin/sh
set -eu
exec python3 -B "$(dirname "$0")/manage_install.py" uninstall "$@"
