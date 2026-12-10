# Campo Controller

[![Build](https://github.com/rlfmendes/campo-controller/actions/workflows/build.yml/badge.svg)](https://github.com/rlfmendes/campo-controller/actions/workflows/build.yml)
[![Latest release](https://img.shields.io/github/v/release/rlfmendes/campo-controller?sort=semver)](https://github.com/rlfmendes/campo-controller/releases/latest)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

**Open-source firmware that turns an Arduino Opta WiFi PLC, or an Arduino GIGA R1 WiFi, into a connected controller for the land: wells and pumps, irrigation, gates, lights, rain gauges and flow meters.** Switch it from your phone, wire it into the systems you already run, and let it keep working when the network doesn't.

Everything runs on the board itself. The dashboard, the setup page, the automation and every protocol are built into the firmware, so there is nothing to host, no cloud and no account to make. Campo Controller is a Campo Alegro Land Automation product, built on MicroPython and MIT licensed.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/dashboard-opta-dark.png">
  <img src="docs/images/dashboard-opta.png" alt="Campo Controller dashboard on an Opta named pump-house: status LEDs, four relays named Well pump, Irrigation, Gate and Lights, and eight inputs including a tank float, a rain gauge counting 7.4 mm and a flow meter counting 1240 L">
</picture>

<sub>The real dashboard, captured from the firmware running in the emulator (`make sim`) with sample names and readings. On a device the IP address and network are your own.</sub>

## What can you do with it

Anything you can switch with a relay and watch with a sensor or a contact. Some examples:

| | Wire it like this | Let it do this |
|---|---|---|
| **Wells and pumps** | Pump contactor on a relay, a float switch or pressure switch on an input | Switch the pump from your phone. A rule stops it when the tank is full (*invert*) or runs it while the pressure is low (*follow*), with or without a network. |
| **Irrigation** | Valves or zone controllers on the outputs (4 relays on the Opta, up to 12 zones on the GIGA) | Water on a timetable by day of the week, e.g. 06:30–07:15 on weekdays, and switch a zone by hand when you need to. |
| **Gates and doors** | Opener on a relay, a closed-position contact on an input | A *pulse* rule gives the opener a few seconds' push when a button or remote receiver on another input is pressed. Switch it from the dashboard, Home Assistant or a phone over Bluetooth, and see at a glance whether the gate is closed. |
| **Lighting** | Barn, yard or greenhouse lights on a relay | Turn them on in the evening and off at night on a schedule, or let a motion sensor on an input switch them (*follow* or a timed *pulse*). |
| **Rain, water and energy metering** | Rain gauge, flow meter or energy meter pulse output on an input | Count pulses (up to about 10 per second) in your own units, 0.2 mm per rain-gauge tip or litres per pulse, and see the last 24 hours on a chart. |
| **Greenhouses, barns and pump houses** | Fans, heaters, misters on outputs; level, temperature or humidity sensors with a voltage output on inputs | Switch a fan or heater when a sensor crosses its own threshold, and read every value remotely. |
| **SCADA, PLC and smart-home integration** | Your network | Read inputs and switch outputs from Home Assistant (MQTT discovery), Node-RED, Ignition or UaExpert (OPC UA), any Modbus master, or your own scripts (REST). |

The rules are simple on purpose: an input follows, inverts, toggles or pulses an output, and schedules switch outputs at set times. For anything more involved, let Home Assistant or Node-RED do the thinking and use Campo Controller as their I/O. It is not a safety controller: don't use it for anything where a failure could hurt someone, and wire mains loads through a properly rated contactor.

## What the firmware does

- **Web dashboard** in a light or dark theme that works on phones: switch outputs, watch input voltages and states live, and name everything by what it does in the field.
- **Setup from a phone**: with no WiFi saved, it opens its own `CampoController-XXXX` network and the setup page pops up. Hold the button for 5 seconds to open it again. Ethernet works too (Opta).
- **Speaks your systems**: [REST API, OPC UA, Modbus TCP (and RTU over RS-485 on the Opta), MQTT with Home Assistant discovery, and Bluetooth LE](docs/interfaces.md).
- **Automation without a network**: [schedules](docs/automation.md) by time and day of the week, and input → output rules (follow, invert, toggle, timed pulse), running on the board.
- **Pulse counters and 24 h history** on every input, with your own scale and unit.
- **Built to keep going**: hardware watchdog, retries the saved WiFi if it can't join it, outputs start OFF after a restart, settings kept across firmware updates, and Opta expansion modules.
- **One firmware per board, one app**: each board has a profile, and every interface shows only that board's own I/O (`GET /api/board` describes it).
- **Try it without hardware**: the same firmware runs in an emulator with simulated I/O (`make sim`), and the full test suite runs against it.

## Screenshots

All screenshots are the real web pages served by the firmware, captured in the emulator.

| Schedules, rules and history | Setup page on a phone |
|---|---|
| <img src="docs/images/automation-history.png" alt="Automation: a weekday irrigation schedule and an evening lighting schedule, a rule that stops the well pump when the tank is full, and a chart of the tank level over time" width="560"> | <img src="docs/images/portal-phone.png" alt="Setup page on a phone: nearby networks, password field and Connect button" width="240"> |

**Arduino GIGA R1 WiFi** (12 outputs, 12 analog inputs), set up as a greenhouse controller:

<img src="docs/images/dashboard-giga.png" alt="Dashboard on a GIGA R1 WiFi named greenhouse: an RGB status LED, twelve outputs D2 to D13 named Zone 1 to Zone 6, Mister, Fan, Heater, Lights, Pump and Vent, and twelve analog inputs A0 to A11" width="800">

More in the [Getting started guide](docs/getting-started.md): settings, device info and naming inputs and outputs.

## Supported boards

| | [Arduino Opta WiFi](docs/boards/opta.md) | [Arduino GIGA R1 WiFi](docs/boards/giga.md) |
|---|---|---|
| Outputs | 4 built-in 10 A relays | 12 digital outputs (3.3 V) for relay modules or the 4 Relays Shield |
| Inputs | 8, 0–10 V / 24 V digital | 12 analog, **0–3.3 V only** |
| Ethernet, RS-485, expansion modules | yes | no |
| Tested on hardware | [partly](docs/boards/opta.md#tested-on-hardware) | partly: WiFi, REST, OPC UA, MQTT and Bluetooth; [outputs and inputs not yet](docs/boards/giga.md) |

## Quick start

Try it without a board, in the emulator:

```bash
git clone https://github.com/rlfmendes/campo-controller && cd campo-controller
make sim               # dashboard at http://localhost:8080 (BOARD=giga for the GIGA)
```

On a board: download the `.dfu` for your board from the [latest release](../../releases/latest), double-press RESET, flash it with `dfu-util`, then join the `CampoController-XXXX` WiFi from a phone and pick your network. The [Getting started guide](docs/getting-started.md) walks through it with screenshots, and [Flashing](docs/flashing.md) has the full steps.

## Documentation

- [Getting started](docs/getting-started.md): flashing, WiFi setup, the dashboard, naming, factory reset and troubleshooting
- [Flashing](docs/flashing.md): prebuilt releases and building from source
- [Interfaces](docs/interfaces.md): REST API, OPC UA, Modbus, MQTT and Home Assistant, Bluetooth LE
- [Automation, counters and history](docs/automation.md)
- Boards: [Opta WiFi](docs/boards/opta.md) (I/O, front LEDs, test status), [GIGA R1 WiFi](docs/boards/giga.md) (pinout, differences), [adding a board](boards/README.md)
- [Development](docs/development.md): emulator, tests, firmware build, releases, code layout

## Security

Campo Controller is meant for a trusted local network: set an API key, don't expose it to the internet, and turn off the protocols you don't use. [SECURITY.md](SECURITY.md) has the details and how to report a vulnerability privately.

## Contributing

Issues and pull requests are welcome, see [CONTRIBUTING.md](CONTRIBUTING.md). Reports from real hardware are especially useful.

## License

The code in this repository is under the [MIT License](LICENSE).

The firmware it builds (`.dfu`) also contains [MicroPython](https://github.com/micropython/micropython) (MIT) and the libraries MicroPython compiles in for the Opta and the GIGA, each under its own license: see [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md), which is attached to every release. All of them permit commercial use and redistribution, provided their notices are kept.

- The **CYW43 WiFi/Bluetooth driver** (Copyright (C) 2019-2026 George Robotics Pty Ltd) is built at v2.0.0 plus later upstream fixes (`fa9627e`), all under the MIT License. MicroPython v1.29.0 pins an older version whose license is non-commercial only; the build replaces it (see `scripts/build-firmware.sh`).

Arduino, Opta and GIGA are trademarks of Arduino S.r.l.; this project is not affiliated with Arduino.
