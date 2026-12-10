# Arduino GIGA R1 WiFi

> **Partly tested on hardware.** On a physical GIGA R1 WiFi (December 2026), WiFi scan and join, the REST API, OPC UA, MQTT and Bluetooth work; the setup network was checked by hand. The outputs and inputs on real wiring, and the 4 Relays Shield, are not checked yet. Please [report](../../CONTRIBUTING.md) what works and what doesn't.

The GIGA R1 WiFi has the same STM32H747 microcontroller and the same Murata WiFi/Bluetooth module as the Opta WiFi, and MicroPython supports it (`ARDUINO_GIGA`), so Campo Controller runs on it with the same features: dashboard, REST API, OPC UA, Modbus TCP, MQTT with Home Assistant, Bluetooth LE, automation, counters and history. Its I/O is the GIGA's own: 12 digital outputs and 12 analog inputs on its headers, and every interface shows exactly those.

- **Model:** Arduino GIGA R1 WiFi, ABX00063
- **Firmware file:** `campo-controller-giga-<version>-micropython-<mp>.dfu`
- **Built from:** MicroPython's `ARDUINO_GIGA` board ([boards/giga/](../../boards/giga)); pins and features in [src/app/boards/giga.py](../../src/app/boards/giga.py). To use other pins, edit that file and rebuild.

## Pinout

| Campo Controller | GIGA pins | Notes |
|---|---|---|
| Outputs 1–12 | D2–D13 | 3.3 V logic outputs, a few mA each: drive relay modules, not loads. The **Arduino 4 Relays Shield** (ASX00008) plugs into the Uno headers and uses D4, D7, D8, D12 = outputs 3, 6, 7, 11. D0/D1 (Serial1) are left free. |
| Inputs 1–12 | A0–A11 | **0–3.3 V only.** A8–A11 are the analog-only pins. Default ON threshold 1.65 V. For 12/24 V signals use an opto-isolated input board or a resistor divider, and set `DIVIDER` in `giga.py` to show real volts. |
| Button | BOOT0 | Hold it **5 s while running** to open the setup portal. Don't hold it while pressing RESET or plugging in: that starts the STM32's own ROM bootloader instead. |
| Status LED | RGB LED | Red/green: network (as the Opta's reset LED). Blue: setup mode, button held or a command arrived (as the Opta's USER LED). The colours mix when both are on. There are no per-output LEDs. |

## What differs from the Opta, interface by interface

| | Opta | GIGA |
|---|---|---|
| Dashboard | 4 relay cards Q1–Q4, 8 inputs I1–I8 (0–10 V), six front LEDs | 12 output cards D2–D13, 12 inputs A0–A11 (0–3.3 V), one RGB LED, BOOT0 button; no Ethernet, RS-485 or expansion settings |
| REST | `/api/outputs/1..4`, `/api/inputs/1..8`, `/api/expansions` | `/api/outputs/1..12`, `/api/inputs/1..12`; `/api/expansions` is 404; `ethernet` and `modbus.rtu` are refused in `/api/config` |
| OPC UA | `Relay1..4`, `Input1..8` | `Output1..12`, `Input1..12` |
| Modbus | TCP + RTU; coils 0–3, IR 0–25 | TCP only; coils 0–11, IR 0–37 (map in [Interfaces](../interfaces.md#modbus)) |
| MQTT / Home Assistant | `<base>/relay/<n>` | `<base>/output/<n>` |
| Bluetooth | outputs 1 byte, inputs 8 × mV + 1 byte | outputs 2 bytes, inputs 12 × mV + 2 bytes |

`GET /api/board` returns all of this for the board it runs on.

## Flashing

1. Download `campo-controller-giga-…dfu` from the [latest release](../../../../releases/latest).
2. Connect the GIGA's USB-C port and **double-press its RESET button**: the green LED fades in and out.
3. `dfu-util -w -a 0 -d 2341: -s :leave -D campo-controller-giga-<version>-micropython-<mp>.dfu`, or with a clone of this repository `make flash BOARD=giga`.
4. Join the `CampoController-XXXX` WiFi from a phone and pick your network, as on the Opta ([Getting started](../getting-started.md)).

The firmware replaces whatever ran on the GIGA before (an Arduino sketch or another MicroPython). To go back, upload a sketch from the Arduino IDE after a double-press of RESET.

Like on the Opta, the settings live in the MCU's internal flash (128 KB); the GIGA's 16 MB QSPI flash is not used.
