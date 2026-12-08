# Toolchain for building the Opta firmware (used by scripts/build-firmware.sh
# when arm-none-eabi-gcc isn't installed, e.g. on a Mac host).
FROM ubuntu:24.04
RUN apt-get update \
 && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
      build-essential git python3 ca-certificates gcc-arm-none-eabi libnewlib-arm-none-eabi \
 && rm -rf /var/lib/apt/lists/*
