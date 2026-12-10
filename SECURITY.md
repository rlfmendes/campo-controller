# Security

Campo Controller switches real equipment: pumps, gates, heaters. Please report anything that lets someone switch an output, change the device's settings or read its secrets without permission.

## Reporting a vulnerability

**Please don't open a public issue.** Report it privately through GitHub instead:

1. Open the [Security tab](../../security) of this repository.
2. Click **Report a vulnerability** and describe what you found, how to reproduce it and the firmware version (shown in the dashboard under *Device*).

You'll get an answer within 7 days. Once a fix is released, the advisory is published and you are credited unless you'd rather not be.

## Supported versions

Only the latest release gets security fixes. Updating keeps your settings (see [Flashing a prebuilt release](README.md#flashing-a-prebuilt-release)).

## Security model

Campo Controller is built for a **trusted local network**, the way most PLCs are. Know what that means before you connect it:

| Interface | Protection |
|-----------|-----------|
| Web dashboard and REST API | Reads are open. Writes need the API key **once you set one** (Settings › REST API key). Writes from a web page on another site are refused (CSRF), and other sites can't call the API from a browser unless you allow their origin with `cors_origin`. |
| Setup portal (WiFi access point) | Open network by default. On a new device, or after holding the USER button for 5 s, anyone who joins can pick the WiFi network. When the portal opens by itself because the saved WiFi is down, changing the network needs the API key. Set `ap.password` (8–63 characters) to make the setup network WPA2. |
| OPC UA (port 4840) | SecurityPolicy None: no encryption. Anonymous, or a username and password that travel **in clear text**. |
| Modbus TCP (502) / RTU | No authentication (the protocol has none). Anyone who can reach the port can switch the relays. Turn it off (`modbus.tcp: false`) if you don't use it. |
| MQTT | Plain TCP, no TLS. Use a broker on your own network with a username and password. Anyone who can publish to `<base>/relay/<n>/set` can switch the relays. |
| Bluetooth LE | No pairing. With an API key set, writes need the key written to the auth characteristic first; the key travels unencrypted over the air. Turn Bluetooth off (`ble.enabled: false`) if you don't use it. |
| USB | Full access (REPL, flashing). Anyone with physical access to the board can reflash it. |

Secrets (WiFi password, API key, OPC UA and MQTT passwords) are stored in clear text in `config.json` on the board's internal flash. The REST API never returns them, only whether they are set.

The dashboard and setup pages load their fonts from Google Fonts when the browser has internet access, so Google sees that a page was opened (not what's on it). Without internet they fall back to system fonts.

There are no over-the-air updates: new firmware is only installed over USB.

### Recommended setup

- **Set an API key** right after setup (Settings › REST API key).
- Keep the board on a trusted network or VLAN. **Never forward its ports to the internet.** For remote access use a VPN (WireGuard, Tailscale) or an MQTT broker you control.
- Turn off the protocols you don't use: Modbus TCP (`modbus.tcp`), Bluetooth (`ble.enabled`), MQTT. Set `opcua_user` and `opcua_password` if OPC UA clients other than your own could reach the board.
- Set `ap.password` if the board is somewhere strangers can get within WiFi range.
- Wire safety interlocks (emergency stops, float switches that must cut a pump) in hardware, not only in rules or schedules.
