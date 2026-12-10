#!/usr/bin/env bash
# Build the Campo Controller firmware for one board, or all of them:
# MicroPython (version in ./MICROPYTHON_VERSION) with this app frozen in.
#
#   scripts/build-firmware.sh [opta|giga|all]      (default: opta)
#
# Each board lives in boards/<board>/: board.env (which MicroPython board
# it is built from) and manifest.py (frozen modules). Its pins and features
# are in src/app/boards/<board>.py. Changes from the stock MicroPython build:
#   - filesystem on the MCU's internal flash (128 KB) instead of the external
#     QSPI chip, which corrupts data on some Optas
#   - the app and its web pages are frozen into the firmware
#   - OpenAMP (M4 core RPC) removed to make room; Bluetooth stays
#   - cyw43-driver (WiFi/Bluetooth) v2.0.0, MIT licensed, instead of the
#     non-commercial version MicroPython pins
#
# Uses arm-none-eabi-gcc if installed (devcontainer, CI), otherwise builds
# inside Docker so nothing is installed on the host.
#
# Output: firmware/campo-controller-<board>-<micropython version>.dfu
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
VERSION="$(tr -d '[:space:]' < MICROPYTHON_VERSION)"
NAME="${1:-opta}"

if [ "$NAME" = all ]; then
  for b in boards/*/board.env; do
    "$0" "$(basename "$(dirname "$b")")"
  done
  exit 0
fi
[ -f "boards/$NAME/board.env" ] || {
  echo "unknown board '$NAME' (have: $(ls boards | grep -v common | tr '\n' ' '))" >&2; exit 1; }

if ! command -v arm-none-eabi-gcc >/dev/null; then
  command -v docker >/dev/null || { echo "need arm-none-eabi-gcc or Docker" >&2; exit 1; }
  IMAGE=campo-controller-builder
  if ! docker image inspect "$IMAGE" >/dev/null 2>&1; then
    echo ">> building the $IMAGE Docker image (one time)"
    docker build -q -t "$IMAGE" -f scripts/firmware.Dockerfile scripts >/dev/null
  fi
  echo ">> building inside Docker"
  # Git in the container may not trust the mounted checkout: read the
  # commit (shown in the web pages' footer) here and pass it in.
  if command -v python3 >/dev/null; then
    # shellcheck disable=SC2046
    export $(python3 scripts/stage.py --env)
  fi
  exec docker run --rm -v "$ROOT:/work" -w /work -u "$(id -u):$(id -g)" -e HOME=/tmp \
    -e CAMPO_COMMIT -e CAMPO_COMMIT_DATE -e CAMPO_DIRTY \
    "$IMAGE" scripts/build-firmware.sh "$NAME"
fi

# shellcheck disable=SC1090
. "boards/$NAME/board.env"
TOOLS="$ROOT/.tools/$(uname -s)-$(uname -m)"
MP="$TOOLS/micropython-fw"
JOBS="$(nproc 2>/dev/null || getconf _NPROCESSORS_ONLN)"

if [ "$(cat "$MP/.version" 2>/dev/null)" != "$VERSION" ]; then
  echo ">> fetching MicroPython $VERSION"
  rm -rf "$MP"
  git clone -q --depth 1 --branch "$VERSION" https://github.com/micropython/micropython.git "$MP"
  echo "$VERSION" > "$MP/.version"
fi
# Submodules for this board (the Opta and the GIGA need the same ones).
if [ ! -f "$MP/.submodules-$UPSTREAM" ]; then
  make -s -C "$MP/ports/stm32" BOARD="$UPSTREAM" submodules >/dev/null
  touch "$MP/.submodules-$UPSTREAM"
fi
# WiFi/Bluetooth driver: MicroPython pins cyw43-driver 055d642, whose license
# forbids commercial use. v2.0.0 is MIT licensed; its SDIO interface changed,
# so MicroPython's stm32 SDIO glue is patched to match (boards/common/patches).
CYW43_VERSION="v2.0.0+fa9627e"
CYW43_COMMIT=fa9627e6076c61b58632289a36fcab4811f32c3a  # v2.0.0 + fixes, incl. rejoin after an AP-initiated disassociation
CYW43="$MP/lib/cyw43-driver"
if [ "$(git -C "$CYW43" rev-parse HEAD)" != "$CYW43_COMMIT" ]; then
  echo ">> using cyw43-driver $CYW43_VERSION (MIT)"
  git -C "$CYW43" fetch -q --depth 1 origin "$CYW43_COMMIT"
  git -C "$CYW43" checkout -q "$CYW43_COMMIT"
fi
for p in boards/common/patches/micropython-"$VERSION"-*.patch; do
  [ -f "$p" ] || continue
  if ! git -C "$MP" apply --reverse --check "$ROOT/$p" 2>/dev/null; then
    echo ">> patching MicroPython: $(basename "$p")"
    git -C "$MP" apply "$ROOT/$p"
  fi
done
make -s -C "$MP/mpy-cross" -j"$JOBS" >/dev/null

echo ">> [$NAME] staging app"
python3 scripts/stage.py build/stage | sed 's/^/   /'

BNAME="CAMPO_CONTROLLER_$(echo "$NAME" | tr '[:lower:]' '[:upper:]')"
echo ">> [$NAME] generating board $BNAME from $UPSTREAM"
BOARD="$ROOT/build/board/$BNAME"
rm -rf "$BOARD"
mkdir -p "$(dirname "$BOARD")"
cp -r "$MP/ports/stm32/boards/$UPSTREAM" "$BOARD"
H="$BOARD/mpconfigboard.h"
grep -q 'MICROPY_HW_ENABLE_INTERNAL_FLASH_STORAGE    (0)' "$H" || { echo "mpconfigboard.h changed upstream; update this script" >&2; exit 1; }
sed -i 's/MICROPY_HW_ENABLE_INTERNAL_FLASH_STORAGE    (0)/MICROPY_HW_ENABLE_INTERNAL_FLASH_STORAGE    (1)/' "$H"
sed -i "s/#define MICROPY_HW_BOARD_NAME.*/#define MICROPY_HW_BOARD_NAME       \"Campo Controller ($TITLE)\"/" "$H"
# ROMFS (GIGA) lives on the QSPI flash, which isn't used any more.
sed -i 's/#define MICROPY_HW_ROMFS_ENABLE_EXTERNAL_QSPI .*/#define MICROPY_HW_ROMFS_ENABLE_EXTERNAL_QSPI       (0)/; s/#define MICROPY_HW_ROMFS_ENABLE_PART0 .*/#define MICROPY_HW_ROMFS_ENABLE_PART0               (0)/' "$H"
cat >> "$H" <<'EOH'

// campo-controller: frozen boot hook (writes main.py, USB serial only)
#define MICROPY_BOARD_FROZEN_BOOT_FILE "campo_boot.py"
EOH
# The QSPI block device isn't used any more.
sed -i '1i #include "py/mpconfig.h"\n#if !MICROPY_HW_ENABLE_INTERNAL_FLASH_STORAGE' "$BOARD/bdev.c"
echo '#endif' >> "$BOARD/bdev.c"
MK="$BOARD/mpconfigboard.mk"
# Bluetooth stays (NimBLE); the M4 core RPC (OpenAMP) isn't used: drop it for space.
sed -i 's/^MICROPY_PY_OPENAMP = 1/MICROPY_PY_OPENAMP = 0/; s/^MICROPY_PY_OPENAMP_REMOTEPROC = 1/MICROPY_PY_OPENAMP_REMOTEPROC = 0/' "$MK"
cp "boards/$NAME/manifest.py" boards/common/campo_boot.py "$BOARD/"
printf '# Generated by scripts/build-firmware.sh: which board profile the app uses.\nNAME = "%s"\n' "$NAME" > "$BOARD/campo_board.py"
cp -r build/stage/app "$BOARD/app"

echo ">> [$NAME] compiling firmware (a few minutes)"
# Always a clean build: dependency files written through Docker's file
# sharing sometimes end up truncated, which breaks incremental builds.
OUTDIR="$ROOT/build/fw-$NAME"
rm -rf "$OUTDIR"
make -s -C "$MP/ports/stm32" BOARD="$BNAME" BOARD_DIR="$BOARD" BUILD="$OUTDIR" -j"$JOBS" \
  MICROPY_MANIFEST_ARDUINO_LIB_DIR="$MP/lib/arduino-lib" >/dev/null

mkdir -p firmware
OUT="firmware/campo-controller-$NAME-$VERSION.dfu"
cp "$OUTDIR/firmware.dfu" "$OUT"
TEXT=$(arm-none-eabi-size "$OUTDIR/firmware.elf" | awk 'NR==2{print $1+$2}')
echo ">> [$NAME] done: $OUT"
echo "   code size $((TEXT / 1024)) KB of $FLASH_KB KB"
