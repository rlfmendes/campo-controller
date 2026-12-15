#!/usr/bin/env bash
# Devcontainer post-create: toolchain for building, testing and flashing.
set -euo pipefail
cd "$(dirname "$0")/.."

sudo apt-get update -qq
sudo DEBIAN_FRONTEND=noninteractive apt-get install -y -qq \
  build-essential git pkg-config python3-venv python3-pip dfu-util curl \
  gcc-arm-none-eabi libnewlib-arm-none-eabi >/dev/null  # ARM toolchain for `make firmware`

# Rebuild the venv if its python doesn't run here (made on another OS, or a
# half-finished earlier attempt). VENV comes from devcontainer.json.
venv="${VENV:-.venv-container}"
if [ -e "$venv" ] && ! "$venv/bin/python" -c '' 2>/dev/null; then
  echo "removing unusable venv: $venv"
  rm -rf "$venv"
fi
VENV="$venv" make venv
make emulator
echo "ready: run 'make test' (emulator tests) or 'make sim' (run the firmware locally)"
