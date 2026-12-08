# Opta I/O — MicroPython firmware for the Arduino Opta WiFi

MicroPython application for the **Arduino Opta WiFi** (AFX00002) PLC:

- **WiFi setup portal**: a captive access point (`Opta-XXXX`) opens automatically when no WiFi is configured, when the saved network can't be joined, or when the **USER button is held for 5 seconds**. Phones and laptops get the setup page as a sign-in popup.
- **Web dashboard** (`http://<device-ip>/`): toggle the 4 relays and watch the 8 inputs (voltage + digital state) live, in a light or dark theme. Works on phones.
- **REST API** (JSON) for the same I/O, with an optional API key.
- **OPC UA server** (`opc.tcp://<device-ip>:4840`) with browse, read, write and subscriptions. Tested with asyncua; written to work with UaExpert, Node-RED, Ignition and similar clients.
- **Emulator**: the firmware runs unchanged on MicroPython's unix port with simulated I/O, so everything is tested without hardware.

## Status LED

| LED                      | Meaning                               |
|--------------------------|---------------------------------------|
| green, solid             | connected to WiFi                     |
| green, blinking          | joining WiFi                          |
| blue, blinking           | setup portal active                   |
| blue → red while holding | USER button held (portal at 5 s)      |
| red                      | WiFi lost / not connected             |

## Quick start

```bash
# 1. put MicroPython on the Opta (double-press RESET first, green LED fades)
make upgrade              # latest stable; or: make upgrade VERSION=v1.29.0
# 2. or, if MicroPython is already on it, just copy the app
make deploy
```

Then join the `Opta-XXXX` WiFi network from a phone. The setup page opens. Pick your network and enter its password. The device restarts and joins it. Open `http://opta.local` (mDNS, if your network supports it) or the IP address shown in your router.

## Development

Open the folder in the devcontainer. It installs everything: `dfu-util`, `arduino-cli`, a Python venv with pytest/asyncua/mpremote, and builds the MicroPython unix-port **emulator** at the version pinned in [`MICROPYTHON_VERSION`](MICROPYTHON_VERSION). On a Mac/Linux host the same `make` targets work.

```bash
make test         # full test suite, firmware running in the MicroPython emulator
make sim          # run the firmware locally: http://localhost:8080, opc.tcp://localhost:4840
make sim-portal   # same, starting in setup-portal mode
make test-cpython # tests with the firmware under CPython (no emulator build needed)
```

In the emulator, extra endpoints drive the simulated hardware:

```bash
curl -X POST -d '{"voltages":[9.5,0,24]}' localhost:8080/api/sim/inputs
curl -X POST -d '{"pressed":true}'        localhost:8080/api/sim/button
```

> **USB in the devcontainer:** USB pass-through (for `deploy`/`upgrade`) works with Docker on Linux. Docker Desktop on macOS/Windows can't pass USB devices through. Run `make deploy` / `make upgrade` on the host there (`brew install dfu-util`, `pip install mpremote`).

## Upgrading MicroPython

```bash
make firmware-latest                 # newest stable release on micropython.org
make firmware-version                # what the Opta is running now
make upgrade                         # download latest .dfu → flash → redeploy app → pin version
make upgrade VERSION=v1.28.0         # a specific release (also for downgrades)
make firmware-build VERSION=v1.29.0  # build from source (needs gcc-arm-none-eabi)
make firmware-flash FILE=firmware/ARDUINO_OPTA-v1.29.0-custom.dfu
make emulator                        # rebuild the emulator to match MICROPYTHON_VERSION
```

Flashing uses DFU: double-press the Opta's RESET button so the green LED fades in and out, and the script waits for the device. Files on the Opta's flash (app, `config.json`) survive a firmware upgrade. After `make upgrade`, run `make emulator && make test` so the tests use the same MicroPython version.

## REST API

All bodies are JSON. If `api_key` is set, write calls need `X-API-Key: <key>` (or `?key=`); reads stay open.

| Method & path                | Description |
|------------------------------|-------------|
| `GET /api/io`                | outputs, inputs, button, uptime in one call |
| `GET /api/outputs[/<1-4>]`   | relay state(s) |
| `PUT /api/outputs/<1-4>`     | `{"state": true \| false \| "toggle"}` (also `?state=on`) |
| `PUT /api/outputs`           | `{"states": [true, null, "toggle", false]}` (`null` = unchanged) |
| `GET /api/inputs[/<1-8>]`    | `{"id","name","voltage","state"}`; state = voltage ≥ `input_threshold` |
| `GET /api/status`            | device, network and OPC UA info |
| `GET /api/config` / `PUT /api/config` | names, hostname, threshold, api_key, opcua_user/password, timeouts |
| `GET /api/wifi/scan`         | nearby networks |
| `POST /api/wifi`             | `{"ssid","password","hostname"?}`: save and join |
| `POST /api/reboot`           | restart |

```bash
curl http://opta.local/api/io
curl -X PUT -d '{"state":true}' http://opta.local/api/outputs/1
```

## OPC UA

Endpoint `opc.tcp://<ip>:4840`, SecurityPolicy **None**. Anonymous by default. Set `opcua_user` / `opcua_password` in the config to require a username instead (the password is sent unencrypted, so use it only on a trusted network).

| Node                                  | Type    | Access |
|---------------------------------------|---------|--------|
| `ns=1;s=Relay1` … `Relay4`            | Boolean | read/write |
| `ns=1;s=Input1` … `Input8`            | Boolean | read |
| `ns=1;s=Input1_Voltage` … `Input8_Voltage` | Float (V) | read |
| `ns=1;s=UserButton`                   | Boolean | read |
| `ns=1;s=Uptime`                       | UInt32 (s) | read |

Namespace 1 is `urn:arduino:opta`. Browse path: `Objects/Opta/{Outputs,Inputs}`. Display names follow the names set in the dashboard.

## Layout

```
src/                 copied to the Opta's flash
  main.py, boot.py
  app/core.py        boot logic, WiFi/portal modes, USER button, LEDs
  app/hw.py          Opta I/O (relays, inputs, button, LEDs) + simulation
  app/wifi.py        station / access point (CYW43)
  app/dns.py         captive-portal DNS
  app/http.py        tiny asyncio HTTP server
  app/web.py         pages + REST API
  app/opcua.py       OPC UA binary server
  app/config.py      config.json handling
  www/               dashboard and setup portal pages
tests/               pytest suite against the emulator (asyncua as OPC UA client)
scripts/             build-emulator, deploy, firmware (download/build/flash/upgrade)
```

## Notes

- Input voltage uses the Opta's divider factor (`V = Vadc / 0.3034`). The ADC tops out around 10.9 V, so 24 V signals show as `>10` and read as ON.
- Outputs start OFF after every boot.
- The setup portal retries the saved WiFi every `portal_timeout` seconds (default 600) if nobody is using it, so a router outage at power-up doesn't strand the device.
- Not yet tested on a physical Opta. Hardware pin names come from MicroPython's `ARDUINO_OPTA` board definition.
