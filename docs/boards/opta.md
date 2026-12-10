# Arduino Opta WiFi

The reference board for Campo Controller. The [Getting started guide](../getting-started.md) and the reference pages in [docs/](..) describe the Opta; the [GIGA guide](giga.md) covers what is different there.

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

**Flashing:** connect USB-C, double-press RESET (the green LED fades in and out), then `dfu-util -w -a 0 -d 2341: -s :leave -D <file>.dfu`, or `make flash`. Details in [Flashing](../flashing.md).

## Inputs

Input voltage uses the Opta's divider factor (`V = Vadc / 0.3034`). The ADC tops out around 10.9 V, so 24 V signals show as `>10` and read as ON.

## Front LEDs

The six LEDs on the front report the status. The dashboard shows them live under **Front panel**, with an **Identify** button that blinks all six for 10 s so you can find the Opta in a cabinet (`POST /api/identify`, state in `GET /api/leds`).

| LED | Shows | Meaning |
|-----|-------|---------|
| Reset (green/red) | green, solid | online: WiFi joined or Ethernet cable connected |
| | green, blinking | joining WiFi |
| | red, solid | no network |
| | red, fast blinking | the app hit an error and restarts in 5 s |
| USER (blue) | slow blink | setup mode: join the `CampoController-XXXX` WiFi to configure |
| | solid | USER button held |
| | short flash | a command switched an output (web, REST, Modbus, MQTT, OPC UA, Bluetooth) |
| 1–4 (green) | relay states | normally |
| | running light | starting up |
| | filling 1 → 4 | USER button held; at 4 (5 s) the setup portal opens |
| | all blinking with the others | Identify |

## Tested on hardware

Checked on a physical Opta WiFi: boot, setup portal, WiFi join (retried up to 3 times; the first try sometimes fails), NTP clock, storage, the dashboard and LED state, and the startup of Modbus TCP, Bluetooth advertising and the watchdog. Relays, inputs, the physical LED colours, Ethernet, RS-485, MQTT against a real broker, a phone over Bluetooth and expansion modules are not yet checked on hardware. Please [report](../../CONTRIBUTING.md) what works and what doesn't.
