#!/usr/bin/env bash
# Build the MicroPython unix port (the emulator the tests run the firmware
# in) plus mpy-cross, at the same version as the board firmware.
#
#   scripts/build-emulator.sh            # version from ./MICROPYTHON_VERSION
#   scripts/build-emulator.sh v1.29.0
#
# Output: .tools/<os>-<arch>/micropython and mpy-cross (separate builds for
# the Mac host and the Linux devcontainer, which share this folder)
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
VERSION="${1:-$(tr -d '[:space:]' < "$ROOT/MICROPYTHON_VERSION")}"
TOOLS="$ROOT/.tools/$(uname -s)-$(uname -m)"
SRC="$TOOLS/micropython-src"
mkdir -p "$TOOLS"

if [ -x "$TOOLS/micropython" ] && [ "$("$TOOLS/micropython" -c 'import sys;print("v%d.%d.%d"%sys.implementation.version[:3])')" = "$VERSION" ]; then
  echo "emulator $VERSION already built"
  exit 0
fi

echo ">> fetching MicroPython $VERSION"
rm -rf "$SRC"
git clone -q --depth 1 --branch "$VERSION" https://github.com/micropython/micropython.git "$SRC"
git -C "$SRC" submodule update -q --init --depth 1 lib/micropython-lib

# Newer compilers warn on code in older releases; don't fail the build on it.
# FFI/SSL/btree need extra libraries and aren't used by the firmware.
FLAGS=(MICROPY_PY_FFI=0 MICROPY_PY_SSL=0 MICROPY_PY_BTREE=0 "CFLAGS_EXTRA=-Wno-error -Wno-unknown-warning-option -Wno-unterminated-string-initialization")
JOBS="$(getconf _NPROCESSORS_ONLN 2>/dev/null || echo 2)"

echo ">> building mpy-cross"
make -s -C "$SRC/mpy-cross" -j"$JOBS" "CFLAGS_EXTRA=-Wno-error" >/dev/null
echo ">> building unix port"
make -s -C "$SRC/ports/unix" -j"$JOBS" "${FLAGS[@]}" >/dev/null

cp "$SRC/ports/unix/build-standard/micropython" "$TOOLS/micropython"
cp "$SRC/mpy-cross/build/mpy-cross" "$TOOLS/mpy-cross"
echo ">> done: $("$TOOLS/micropython" -c 'import sys;print(sys.version)')"
