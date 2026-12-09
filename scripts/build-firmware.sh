#!/usr/bin/env bash
# Build the CAMPO_CONTROLLER firmware: MicroPython (version in ./MICROPYTHON_VERSION)
# for the Arduino Opta with this app frozen in.
#
# Differences from the stock ARDUINO_OPTA build:
#   - filesystem on the MCU's internal flash (128 KB) instead of the external
#     QSPI chip, which corrupts data on some Optas
#   - the app and its web pages are frozen into the firmware
#   - OpenAMP (M4 core RPC) removed to make room; Bluetooth stays
#
# Uses arm-none-eabi-gcc if installed (devcontainer), otherwise builds inside
# Docker so nothing is installed on the host.
#
# Output: firmware/CAMPO_CONTROLLER-<version>.dfu
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
VERSION="$(tr -d '[:space:]' < MICROPYTHON_VERSION)"

if ! command -v arm-none-eabi-gcc >/dev/null; then
  command -v docker >/dev/null || { echo "need arm-none-eabi-gcc or Docker" >&2; exit 1; }
  IMAGE=campo-controller-builder
  if ! docker image inspect "$IMAGE" >/dev/null 2>&1; then
    echo ">> building the $IMAGE Docker image (one time)"
    docker build -q -t "$IMAGE" -f scripts/firmware.Dockerfile scripts >/dev/null
  fi
  echo ">> building inside Docker"
  exec docker run --rm -v "$ROOT:/work" -w /work -u "$(id -u):$(id -g)" -e HOME=/tmp \
    "$IMAGE" scripts/build-firmware.sh "$@"
fi

TOOLS="$ROOT/.tools/$(uname -s)-$(uname -m)"
MP="$TOOLS/micropython-fw"
JOBS="$(nproc 2>/dev/null || getconf _NPROCESSORS_ONLN)"

if [ "$(cat "$MP/.version" 2>/dev/null)" != "$VERSION" ]; then
  echo ">> fetching MicroPython $VERSION"
  rm -rf "$MP"
  git clone -q --depth 1 --branch "$VERSION" https://github.com/micropython/micropython.git "$MP"
  make -s -C "$MP/ports/stm32" BOARD=ARDUINO_OPTA submodules >/dev/null
  echo "$VERSION" > "$MP/.version"
fi
make -s -C "$MP/mpy-cross" -j"$JOBS" >/dev/null

echo ">> staging app"
python3 scripts/stage.py build/stage >/dev/null

echo ">> generating board CAMPO_CONTROLLER"
BOARD="$ROOT/build/board/CAMPO_CONTROLLER"
rm -rf "$BOARD"
mkdir -p "$(dirname "$BOARD")"
cp -r "$MP/ports/stm32/boards/ARDUINO_OPTA" "$BOARD"
H="$BOARD/mpconfigboard.h"
grep -q 'MICROPY_HW_ENABLE_INTERNAL_FLASH_STORAGE    (0)' "$H" || { echo "mpconfigboard.h changed upstream; update this script" >&2; exit 1; }
sed -i 's/MICROPY_HW_ENABLE_INTERNAL_FLASH_STORAGE    (0)/MICROPY_HW_ENABLE_INTERNAL_FLASH_STORAGE    (1)/' "$H"
sed -i 's/#define MICROPY_HW_BOARD_NAME.*/#define MICROPY_HW_BOARD_NAME       "Campo Controller (Arduino Opta)"/' "$H"
cat >> "$H" <<'EOF'

// campo-controller: frozen boot hook (writes main.py, USB serial only)
#define MICROPY_BOARD_FROZEN_BOOT_FILE "opta_boot.py"
EOF
# The QSPI block device isn't used any more.
sed -i '1i #include "py/mpconfig.h"\n#if !MICROPY_HW_ENABLE_INTERNAL_FLASH_STORAGE' "$BOARD/bdev.c"
echo '#endif' >> "$BOARD/bdev.c"
MK="$BOARD/mpconfigboard.mk"
# Bluetooth stays (NimBLE); the M4 core RPC (OpenAMP) isn't used: drop it for space.
sed -i 's/^MICROPY_PY_OPENAMP = 1/MICROPY_PY_OPENAMP = 0/; s/^MICROPY_PY_OPENAMP_REMOTEPROC = 1/MICROPY_PY_OPENAMP_REMOTEPROC = 0/' "$MK"
cp board/manifest.py board/opta_boot.py "$BOARD/"
cp -r build/stage/app "$BOARD/app"

echo ">> compiling firmware (a few minutes)"
# Always a clean build: dependency files written through Docker's file
# sharing sometimes end up truncated, which breaks incremental builds.
rm -rf "$ROOT/build/fw"
make -s -C "$MP/ports/stm32" BOARD=CAMPO_CONTROLLER BOARD_DIR="$BOARD" BUILD="$ROOT/build/fw" -j"$JOBS" \
  MICROPY_MANIFEST_ARDUINO_LIB_DIR="$MP/lib/arduino-lib" >/dev/null

mkdir -p firmware
OUT="firmware/CAMPO_CONTROLLER-$VERSION.dfu"
cp build/fw/firmware.dfu "$OUT"
TEXT=$(arm-none-eabi-size build/fw/firmware.elf | awk 'NR==2{print $1+$2}')
echo ">> done: $OUT"
echo "   code size $((TEXT / 1024)) KB of 1280 KB"
