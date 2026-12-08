# Opta I/O — MicroPython firmware for the Arduino Opta WiFi

MicroPython application for the **Arduino Opta WiFi** (AFX00002) PLC:

- **WiFi setup portal**: a captive access point (`Opta-XXXX`) opens automatically when no WiFi is configured, when the saved network can't be joined, or when the **USER button is held for 5 seconds**. Phones and laptops get the setup page as a sign-in popup.
- **Web dashboard** (`http://<device-ip>/`) in the Campo Alegro design: toggle the 4 relays and watch the 8 inputs (voltage + digital state) live, in a light or dark theme. Works on phones.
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

The app is built into a custom MicroPython firmware (`OPTA_IO`), see [Firmware](#firmware) for why.

```bash
make deploy   # build the firmware (in Docker if there's no ARM compiler) and flash it
```

When asked, double-press the Opta's RESET button (the green LED fades in and out). Then join the `Opta-XXXX` WiFi network from a phone. The setup page opens. Pick your network and enter its password. The device restarts and joins it. Open `http://opta.local` (mDNS, if your network supports it) or the IP address shown in your router.

## Development

Open the folder in the devcontainer. It installs everything: `dfu-util`, a Python venv with pytest/asyncua/mpremote, and builds the MicroPython unix-port **emulator** at the version pinned in [`MICROPYTHON_VERSION`](MICROPYTHON_VERSION). On a Mac/Linux host the same `make` targets work.

```bash
make test         # full test suite, firmware running in the MicroPython emulator
make sim          # run the firmware locally: http://localhost:8080, opc.tcp://localhost:4840
make sim-portal   # same, starting in setup-portal mode
make test-cpython # tests with the firmware under CPython (no emulator build needed)
make sim SIM_HTTP=18080 SIM_OPCUA=14840   # other ports, e.g. if 8080 is taken
```

### Simulator

`make sim` runs the real firmware with simulated relays, inputs and USER button. In the devcontainer, VS Code forwards the web port (8080) and the OPC UA port (4840) to your machine, so you can open the dashboard in your browser and connect any OPC UA client (UaExpert, Node-RED…) to `opc.tcp://localhost:4840`. If VS Code picks a different local port, use that one: the server answers with whatever address the client connected to.

In the emulator the dashboard shows a **Simulator** panel with a voltage slider per input and a hold-to-press USER button (hold 5 s to see the setup portal). The same controls are available over REST:

```bash
curl -X POST -d '{"voltages":[9.5,0,24]}' localhost:8080/api/sim/inputs
curl -X POST -d '{"pressed":true}'        localhost:8080/api/sim/button
```

Emulator builds live in `.tools/<os>-<arch>/`, so the Mac host and the Linux devcontainer keep separate builds of the shared folder.

> **USB in the devcontainer:** USB pass-through (for `make flash`) works with Docker on Linux. Docker Desktop on macOS/Windows can't pass USB devices through: build in the container (`make firmware`), flash on the host (`brew install dfu-util`, then `make flash`).

## Firmware

`make firmware` builds MicroPython (version in [`MICROPYTHON_VERSION`](MICROPYTHON_VERSION)) for the Opta with these changes from the stock `ARDUINO_OPTA` build (see [scripts/build-firmware.sh](scripts/build-firmware.sh)):

- **Filesystem on the MCU's internal flash** (about 110 KB) instead of the external QSPI chip. On some Optas MicroPython's QSPI driver corrupts stored data (seen on v1.25–v1.29; files come back with flipped bits).
- **App and web pages frozen into the firmware.** [scripts/stage.py](scripts/stage.py) turns `src/www` into `app/assets.py`. The filesystem only holds `config.json` and a one-line `main.py`, which a frozen boot hook ([board/opta_boot.py](board/opta_boot.py)) writes on every boot.
- **USB serial only:** the filesystem is never exposed as a USB drive.
- **No Bluetooth**, to make room (about 1080 of 1280 KB used).

Without `arm-none-eabi-gcc` the build runs in Docker (image `opta-fw-builder`, from [scripts/firmware.Dockerfile](scripts/firmware.Dockerfile)), so nothing gets installed on the host. The devcontainer has the compiler.

```bash
make firmware        # -> firmware/OPTA_IO-<version>.dfu
make flash           # flash it (double-press RESET); settings on the Opta are kept
make deploy          # both
make test-stage      # tests against the firmware-shaped tree (pages from app/assets.py)
make repl            # Opta log / REPL
make flash-test      # ERASES the Opta's settings, then tests its storage
```

### Upgrading MicroPython

```bash
make firmware-latest              # newest stable release
make firmware-version             # what the Opta runs now
make upgrade VERSION=v1.30.0      # pin it, rebuild the emulator, run the tests, build + flash
```

To go back, run `make upgrade` with the old version.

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
  www/               dashboard and setup portal pages (Campo Alegro design, logo)
tests/               pytest suite against the emulator (asyncua as OPC UA client)
board/               OPTA_IO firmware: frozen-module manifest and boot hook
scripts/             build-emulator, build-firmware (+ Dockerfile), stage, firmware (flash), flash_test
```

## Notes

- Input voltage uses the Opta's divider factor (`V = Vadc / 0.3034`). The ADC tops out around 10.9 V, so 24 V signals show as `>10` and read as ON.
- Outputs start OFF after every boot.
- The setup portal retries the saved WiFi every `portal_timeout` seconds (default 600) if nobody is using it, so a router outage at power-up doesn't strand the device.
- Runs on a physical Opta WiFi (boot, setup portal, storage). Relays, inputs and the WiFi join are not yet checked on hardware.
