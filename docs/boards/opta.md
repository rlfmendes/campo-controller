# Arduino Opta WiFi

The reference board for Campo Controller. Everything in the [README](../../README.md) and the [Getting started guide](../getting-started.md) describes the Opta.

- **Model:** Arduino Opta WiFi, AFX00002. The Opta RS485 and Opta Lite have no WiFi/Bluetooth radio and can't run this firmware.
- **Firmware file:** `campo-controller-opta-<version>-micropython-<mp>.dfu`
- **Built from:** MicroPython's `ARDUINO_OPTA` board ([boards/opta/](../../boards/opta)); pins and features in [src/app/boards/opta.py](../../src/app/boards/opta.py).

| Campo Controller | Opta |
|---|---|
| Outputs 1–4 | relays Q1–Q4 (10 A); OPC UA `Relay1..4`, MQTT `<base>/relay/<n>` |
| Inputs 1–8 | I1–I8: 0–10 V analog, 24 V signals read as ON (default threshold 5 V) |
| Button | USER (hold 5 s for the setup portal, or hold it while powering up) |
| Status LEDs | reset LED (red/green), USER LED (blue), LEDs 1–4 above the relays |
| Ethernet | yes, DHCP |
| Modbus RTU | RS-485 port |
| Expansions | Opta digital and analog expansion modules on the AUX port |

**Flashing:** connect USB-C, double-press RESET (the green LED fades in and out), then `dfu-util -w -a 0 -d 2341: -s :leave -D <file>.dfu`, or `make flash`.
