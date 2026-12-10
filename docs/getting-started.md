# Getting started

This guide takes a new Arduino Opta WiFi from the box to a working dashboard: flash the firmware, connect it to your WiFi, then name, switch and automate its outputs.

On an **Arduino GIGA R1 WiFi** the steps are the same with the `campo-controller-giga-…dfu` file; read the [GIGA guide](boards/giga.md) first for wiring, the BOOT0 button and the RGB status LED.

> The screenshots were taken from the real firmware running in the emulator (`make sim`), so a few values look different on a device: the IP address shows `127.0.0.1` and the firmware is labelled *(emulator)*. Pages and controls are the same.

## 1. Flash the firmware

You need an **Arduino Opta WiFi** (AFX00002), a USB-C data cable and [dfu-util](https://dfu-util.sourceforge.net/) (`brew install dfu-util` or `sudo apt install dfu-util`).

1. Download the latest `campo-controller-opta-<version>-micropython-<mp>.dfu` from the [Releases](../../../releases/latest) page. Optionally check it against `SHA256SUMS.txt` from the same page: `sha256sum -c SHA256SUMS.txt`.
2. Connect the Opta over USB and **double-press RESET**. The green LED fades in and out: the Opta is waiting for firmware.
3. Flash it:
   ```bash
   dfu-util -w -a 0 -d 2341: -s :leave -D campo-controller-opta-<version>-micropython-<mp>.dfu
   ```
   An error as the board detaches at the end is normal as long as `Download done` appears.

The Opta restarts. LEDs 1–4 run a light while it starts up, then the blue USER LED blinks slowly: it is in setup mode.

Updating later works the same way and keeps all settings.

## 2. Connect it to your WiFi

<img src="images/portal-phone.png" alt="Setup portal on a phone: nearby networks, network name and password fields, Connect button" width="300" align="right">

1. On a phone or laptop, join the WiFi network **`CampoController-XXXX`** (the last four characters differ per device).
2. The setup page opens by itself as a sign-in page. If it doesn't, open `http://192.168.4.1`.
3. Tap your network, enter its password and tap **Connect**. Under *Advanced* you can change the device name (hostname) first, e.g. `pump-house`.
4. The setup network disappears and the Opta joins your WiFi. Reconnect your phone to your own WiFi and open **`http://<hostname>.local`** (for example `http://campo-controller.local`) or the IP address your router shows for it.

With an **Ethernet cable** plugged in, you can skip this step: the Opta gets an address over DHCP and the dashboard is reachable right away.

If the Opta can't join the network (wrong password, router off), the setup network comes back and it retries the saved network every 10 minutes. To change the network later, **hold the USER button for 5 seconds**: LEDs 1–4 fill up one by one and the setup network opens.

<br clear="right">

## 3. The dashboard

![Dashboard: front panel LEDs, four output switches and eight input cards with voltages and counters](images/dashboard.png)

From top to bottom:

- **Header**: device name, the network it's on with signal strength, and **Settings**.
- **Front panel**: the six LEDs on the Opta, live, with what they currently mean. **Identify** blinks them all for 10 seconds so you can find this Opta in a cabinet.
- **Outputs**: tap a card to switch that relay. **All off** switches all four off.
- **Inputs**: the voltage on each input, whether it reads as ON (the dot), and its pulse count. An input is ON at or above the threshold set in Settings (5 V by default).

The dashboard follows your system's light or dark theme and works on phones:

<p>
<img src="images/dashboard-phone.png" alt="Dashboard on a phone" width="260">
&nbsp;
<img src="images/dashboard-dark.png" alt="Dashboard in the dark theme" width="520">
</p>

## 4. Name the inputs and outputs

![Settings dialog: device name, output and input names, ON threshold, API key](images/settings.png)

Open **Settings** to give the relays and inputs names you'll recognise (they also appear in OPC UA, MQTT and Home Assistant), change the ON threshold, and set a **REST API key**.

**Set an API key.** Without one, anyone on your network can switch the relays. With a key, the dashboard asks for it once per browser and scripts send it as `X-API-Key`. See [SECURITY.md](../SECURITY.md) for the rest of the recommended setup.

The collapsed sections hold the rest:

- **Counters**: a scale and unit per input, e.g. `0.2` `mm` for a rain gauge that tips every 0.2 mm, or `0.5` `L` for a flow meter.
- **Time & network**: your time zone (needed for schedules), Ethernet, Bluetooth LE and the watchdog.
- **Modbus** and **MQTT**: turn each on or off and set it up.

## 5. Automate

![Schedules and rules](images/automation.png)

Automation runs on the Opta itself, with or without a network.

- **Schedules** switch an output on and off at set times, on the days you pick. Switching by hand in between is kept until the next on or off time. The Opta sets its clock from the internet once it's online, so set your time zone in Settings first. The current device time shows above the schedules.
- **Rules** let an input drive an output: **follows** (output on while the input is on), **inverts**, **toggles** on each rising edge, or **pulses** the output for a number of seconds. Each rule can use its own voltage threshold.

Click **Save** under each list to store it on the Opta.

## 6. History and counters

![Last 24 hours chart for the rain gauge input](images/history.png)

**Last 24 hours** shows one input's voltage, with the times any output was on as a bar underneath. Pick the input in the top right. History is kept in memory, so it starts over after a restart. Counters are saved to flash every 6 hours by default.

## 7. Connect other systems

![Device, OPC UA and Modbus details](images/device-info.png)

At the bottom of the dashboard, **Device & integration** lists the firmware version, and the addresses and status of OPC UA, Modbus, MQTT and Bluetooth, with a ready-made `curl` example for the REST API. The details of every interface are in [Interfaces](interfaces.md):

- [REST API](interfaces.md#rest-api)
- [OPC UA](interfaces.md#opc-ua)
- [Modbus](interfaces.md#modbus)
- [MQTT and Home Assistant](interfaces.md#mqtt-and-home-assistant)
- [Bluetooth LE](interfaces.md#bluetooth-le)

## Start over (factory reset)

**Settings → Factory reset** erases everything the device has saved: the WiFi network and password, names, API key, MQTT, Modbus, schedules, rules and counters. Type `RESET` and tap **Erase all settings**. The firmware stays. The device restarts and opens its `CampoController-XXXX` setup network, as in step 2, even with an Ethernet cable plugged in. If an API key is set, the reset needs it. From a script:

```bash
curl -X POST -H 'X-API-Key: <key>' -d '{"confirm":"factory-reset"}' http://<hostname>.local/api/factory-reset
```

## Troubleshooting

| Symptom | What to do |
|---------|-----------|
| No `CampoController-XXXX` network | Hold USER for 5 s. If the reset LED is solid green, the Opta is already online: look for it in your router or at `http://campo-controller.local`. |
| `.local` address doesn't open | Some networks and older Android phones don't support mDNS. Use the IP address from your router. |
| The setup page asks for an API key | The Opta has a key and opened the setup network by itself because its WiFi was down. Enter the key, or hold USER for 5 s to set up without it. |
| Forgot the API key | Without the key the device can't be reset from the network. Connect USB, run `mpremote rm :/flash/config.json` and press RESET: it starts in setup mode with default settings. |
| Reset LED blinks red fast | The app hit an error and restarts in 5 s. If it keeps happening, connect USB, run `make repl` and [open an issue](../../../issues/new/choose) with the log. |
| `dfu-util` finds no device | Use a data cable, double-press RESET until the green LED fades, and on Windows install the WinUSB driver with Zadig. |
