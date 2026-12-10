# Interfaces

Every interface exposes only the I/O of the board the firmware runs on. `GET /api/board` describes it. Campo Controller is meant for a trusted local network: read [SECURITY.md](../SECURITY.md) before you connect it to anything that matters.

## REST API

All bodies are JSON. If `api_key` is set, write calls need `X-API-Key: <key>` (or `?key=`); reads stay open. Writes from a web page on another site are refused; to call the API from your own web app, set `cors_origin` to its origin (e.g. `https://dash.example`, or `*` for any).

| Method & path                | Description |
|------------------------------|-------------|
| `GET /api/board`             | the board: model, outputs and inputs (count, kind, pin labels, voltage range), button, LEDs, peripherals, OPC UA node names, MQTT topic word, Modbus map |
| `GET /api/io`                | outputs, inputs, button, uptime and counters in one call |
| `GET /api/outputs[/<n>]`     | output state(s): `{"id","label","name","state"}`, label = Q1–Q4 (Opta) or D2–D13 (GIGA) |
| `PUT /api/outputs/<n>`       | `{"state": true \| false \| "toggle"}` (also `?state=on`) |
| `PUT /api/outputs`           | `{"states": [true, null, "toggle", false]}` (`null` = unchanged) |
| `GET /api/inputs[/<n>]`      | `{"id","label","name","voltage","state"}`; state = voltage ≥ `input_threshold`; label = I1–I8 or A0–A11 |
| `GET /api/status`            | device, network, OPC UA and service info |
| `GET /api/services`          | MQTT, Modbus, Bluetooth, automation, watchdog status |
| `GET /api/counters`          | pulse counters: `{"count","value","unit"}` (value = count × scale) |
| `PUT /api/counters/<1-8>`    | `{"count": 0}` set one counter; `POST /api/counters/reset` resets all |
| `GET /api/history`           | last 24 h every 5 min: `t`, `voltages[8][]`, relay and input bitmasks |
| `GET /api/automation`        | clock, schedules, rules, last action |
| `PUT /api/schedules`         | `[{"relay":1,"on":"06:30","off":"07:15","days":[0,1,2,3,4]}]` (0 = Monday, `[]` = every day) |
| `PUT /api/rules`             | `[{"input":1,"relay":2,"mode":"follow\|invert\|toggle\|pulse","seconds":5,"threshold":7.5}]` |
| `GET /api/expansions`        | Opta only (404 elsewhere): detected expansion modules; `PUT /api/expansions/<n>` `{"outputs": 0b1010}` |
| `GET /api/config` / `PUT /api/config` | names, hostname, threshold, api_key, `cors_origin`, `ap{ssid,password}` (setup network; password 8–63 chars makes it WPA2), opcua_user/password, timeouts, `tz_offset`, `ethernet` (Opta), `watchdog`, `counter_scale`/`counter_unit`/`counter_save_minutes`, `modbus{}`, `mqtt{}`, `ble{}` (`restart_required` in the reply says when a restart is needed) |
| `POST /api/factory-reset`    | `{"confirm": "factory-reset"}` erases all settings and restarts into the setup portal (needs the API key if one is set) |
| `GET /api/wifi/scan`         | nearby networks |
| `POST /api/wifi`             | `{"ssid","password","hostname"?}`: save and join |
| `POST /api/reboot`           | restart |

```bash
curl http://campo-controller.local/api/io
curl -X PUT -d '{"state":true}' http://campo-controller.local/api/outputs/1
```

## OPC UA

Endpoint `opc.tcp://<ip>:4840`, SecurityPolicy **None**. Anonymous by default. Set `opcua_user` / `opcua_password` in the config to require a username instead (the password is sent unencrypted, so use it only on a trusted network).

| Node                                  | Type    | Access |
|---------------------------------------|---------|--------|
| `ns=1;s=Relay1` … `Relay4` (Opta) / `Output1` … `Output12` (GIGA) | Boolean | read/write |
| `ns=1;s=Input1` … `Input8` (Opta) / … `Input12` (GIGA) | Boolean | read |
| `ns=1;s=Input1_Voltage` … | Float (V) | read |
| `ns=1;s=UserButton` (USER on the Opta, BOOT0 on the GIGA) | Boolean | read |
| `ns=1;s=Uptime`                       | UInt32 (s) | read |
| `ns=1;s=Model`                        | String | read |

Namespace 1 is `urn:campoalegro:campo-controller`. Browse path: `Objects/CampoController/{Outputs,Inputs}`. Display names follow the names set in the dashboard.

## Modbus

TCP on port 502 (`modbus.tcp`, `modbus.port`) and, on the Opta when `modbus.rtu` is on, RTU on the RS-485 port (`baud`, `parity` N/E/O, 8 data bits, 1 stop bit, unit id `modbus.unit`). Addresses are 0-based and follow the board's I/O (`GET /api/board` → `modbus`):

| Table              | Opta    | GIGA    | Content |
|--------------------|---------|---------|---------|
| Coils              | 0–3     | 0–11    | outputs (read/write) |
| Discrete inputs    | 0–7, 8  | 0–11, 12 | inputs, then the button |
| Input registers    | 0–7     | 0–11    | input voltage in mV |
|                    | 8–23    | 12–35   | pulse counters, 32 bit, high word first |
|                    | 24–25   | 36–37   | uptime in seconds, 32 bit |
| Holding registers  | 0       | 0       | outputs as a bitmask (bit 0 = output 1, read/write) |

Function codes 1, 2, 3, 4, 5, 6, 15 and 16.

## MQTT and Home Assistant

Settings › MQTT: broker host/port, user/password, topic prefix. Topics (`<base>` = `<prefix>/<hostname>`, by default `campo/campo-controller`):

| Topic | Payload |
|-------|---------|
| `<base>/status` | `online` / `offline` (retained, last will) |
| `<base>/relay/<n>` | `ON` / `OFF` (retained); `<base>/output/<n>` on the GIGA |
| `<base>/relay/<n>/set` | send `ON`, `OFF` or `TOGGLE`; `<base>/output/<n>/set` on the GIGA |
| `<base>/input/<n>` | `ON` / `OFF` (retained) |
| `<base>/input/<n>/voltage` | volts |
| `<base>/input/<n>/count` | scaled counter |

Changes go out immediately, and everything again every `mqtt.interval` seconds (60). With discovery on, Home Assistant lists the board as a device with one switch per output and a binary sensor, voltage and counter per input (Opta: 4 and 8; GIGA: 12 and 12). QoS 0, no TLS: use it on a local broker.

## Bluetooth LE

The board advertises with its hostname. Service `6f700000-0c5a-4b3e-9e15-0a1c5a1e0001`; characteristics differ in the first group (`6f70XXXX-…`):

| UUID prefix | Access | Content |
|-------------|--------|---------|
| `6f700002`  | read/write/notify | outputs bitmask, little-endian (Opta 1 byte, GIGA 2 bytes) |
| `6f700003`  | read/notify | inputs: N × uint16 mV (little-endian) + state bitmask (Opta 8 + 1 byte, GIGA 12 + 2 bytes) |
| `6f700004`  | write | WiFi setup: `{"ssid":"…","password":"…"}` |
| `6f700005`  | write | API key, when one is set (unlocks writes for this connection) |
| `6f700006`  | read | `{"name","ip","version","board","outputs","inputs"}` |

Any generic BLE app (nRF Connect, LightBlue) can use it.
