# Arduino GIGA R1 WiFi

> **Not tested on hardware yet.** The GIGA firmware builds in CI and its board profile runs in the emulator (`make sim BOARD=giga`), but nobody has flashed it onto a physical GIGA. Please [report](../../CONTRIBUTING.md) what works and what doesn't.

The GIGA R1 WiFi has the same STM32H747 microcontroller and the same Murata WiFi/Bluetooth module as the Opta WiFi, and MicroPython supports it (`ARDUINO_GIGA`), so Campo Controller runs on it unchanged: the dashboard, REST API, OPC UA, Modbus TCP, MQTT with Home Assistant, Bluetooth LE, automation, counters and history all work the same, with the same 4 outputs and 8 inputs. What it doesn't have is the Opta's industrial I/O, so you add it.

- **Model:** Arduino GIGA R1 WiFi, ABX00063
- **Firmware file:** `campo-controller-giga-<version>-micropython-<mp>.dfu`
- **Built from:** MicroPython's `ARDUINO_GIGA` board ([boards/giga/](../../boards/giga)); pins and features in [src/app/boards/giga.py](../../src/app/boards/giga.py).

## Wiring

| Campo Controller | GIGA pin | Notes |
|---|---|---|
| Output 1 | D4 | The pins of the **Arduino 4 Relays Shield** (ASX00008), which plugs into the GIGA's Uno headers. Any relay module that switches on a 3.3 V logic high works too. |
| Output 2 | D7 | |
| Output 3 | D8 | |
| Output 4 | D12 | |
| Inputs 1–8 | A0–A7 | **0–3.3 V only.** Default ON threshold 1.65 V. For 12/24 V signals use an opto-isolated input board or a resistor divider, and set `DIVIDER` in `giga.py` to show real volts. |
| Button | BOOT0 | Hold it **5 s while running** to open the setup portal. Don't hold it while pressing RESET or plugging in: that starts the STM32's own ROM bootloader instead. |
| Status LED | RGB LED | Red/green: network (as the Opta's reset LED). Blue: setup mode or a command arrived (as the Opta's USER LED). The colours mix when both are on. There are no LEDs 1–4: the dashboard hides them. |

Not available on the GIGA, and hidden in the dashboard's settings: **Ethernet**, **Modbus RTU on RS-485** and **Opta expansion modules**. Modbus TCP still works.

## Flashing

1. Download `campo-controller-giga-…dfu` from the [latest release](../../../../releases/latest).
2. Connect the GIGA's USB-C port and **double-press its RESET button**: the green LED fades in and out.
3. `dfu-util -w -a 0 -d 2341: -s :leave -D campo-controller-giga-<version>-micropython-<mp>.dfu`, or with a clone of this repository `make flash BOARD=giga`.
4. Join the `CampoController-XXXX` WiFi from a phone and pick your network, as on the Opta ([Getting started](../getting-started.md)).

The firmware replaces whatever ran on the GIGA before (an Arduino sketch or another MicroPython). To go back, upload a sketch from the Arduino IDE after a double-press of RESET.

Like on the Opta, the settings live in the MCU's internal flash (128 KB); the GIGA's 16 MB QSPI flash is not used.
