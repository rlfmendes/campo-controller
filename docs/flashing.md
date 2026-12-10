# Flashing

How to install Campo Controller on an Arduino Opta WiFi or an Arduino GIGA R1 WiFi. The [Getting started guide](getting-started.md) has the same steps with screenshots, followed by WiFi setup and the dashboard.

## Flash a prebuilt release

You don't need a compiler to install Campo Controller. You need:

- an **Arduino Opta WiFi** (AFX00002; the RS485 and Lite models have no WiFi/Bluetooth radio), or an **Arduino GIGA R1 WiFi** (see the [GIGA guide](boards/giga.md) first),
- a **USB-C data cable** (some cables only charge),
- **dfu-util** 0.10 or newer: `brew install dfu-util` (macOS), `sudo apt install dfu-util` (Debian/Ubuntu), or the Windows build from [dfu-util.sourceforge.net](https://dfu-util.sourceforge.net/) (Windows may also need the WinUSB driver for the Opta's bootloader, installable with [Zadig](https://zadig.akeo.ie/)).

Then:

1. Download `campo-controller-<board>-<version>-micropython-<mp>.dfu` for your board (`opta` or `giga`) from the [latest release](../../../releases/latest) (or the `campo-controller-firmware-<board>` artifact of any [Build](../../../actions/workflows/build.yml) run). Each release also has `SHA256SUMS.txt` to check the download: `sha256sum -c SHA256SUMS.txt`.
2. Connect the board over USB and **double-press its RESET button**. The green LED starts fading in and out: it is in the bootloader.
3. Flash it:
   ```bash
   dfu-util -w -a 0 -d 2341: -s :leave -D campo-controller-<board>-<version>-micropython-<mp>.dfu
   ```
   An error message as the board detaches at the end is normal, as long as `Download done` appears. Press RESET once if the green LED keeps fading.
4. Join the `CampoController-XXXX` WiFi from a phone and pick your network (see below). No passwords, keys or other settings are built into the firmware: everything is entered on the device and stored in its `config.json`, which flashing a new version keeps.

With a clone of this repository, `make flash FILE=<file.dfu>` does steps 2 and 3 for you.

## Build and flash from source

The app is built into a custom MicroPython firmware, one per board, see [Firmware](development.md#firmware) for why.

```bash
make deploy              # build the Opta firmware (in Docker if there's no ARM compiler) and flash it
make deploy BOARD=giga   # same for the GIGA R1 WiFi
```

If the Opta is already running this firmware, `make flash` switches it to the bootloader over USB. Otherwise double-press its RESET button when asked (the green LED fades in and out). Then join the `CampoController-XXXX` WiFi network from a phone. The setup page opens. Pick your network and enter its password. The device restarts and joins it. With an Ethernet cable plugged in, the dashboard is reachable right away and the WiFi step can be skipped. Open `http://campo-controller.local` (mDNS, if your network supports it) or the IP address shown in your router.
