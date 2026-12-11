# Automation, counters and history

Everything here runs on the board itself, with or without a network. The [Getting started guide](getting-started.md#5-automate) shows the dashboard side; the REST endpoints are in [Interfaces](interfaces.md#rest-api).

- **Schedules** switch a relay on at `on` and off at `off` (a window may cross midnight). They need the clock, which is set over NTP once the board is online; set `tz_offset` (minutes from UTC) in Settings. Manual switching in between is kept until the next start or end.
- **Rules** act on an input (optionally with their own voltage threshold): `follow`, `invert`, `toggle` on each rising edge, or `pulse` the relay for N seconds. They run on the board, with or without a network.
- **Counters** count rising edges on every input, sampled every 50 ms (up to about 10 pulses/s). Set a scale and unit per input (e.g. 0.2 mm per rain-gauge tip). They are saved to flash every `counter_save_minutes` (default 6 h) and before a restart from the API. The internal flash wears out after about 10 000 writes, so keep this coarse.
- **History** keeps one sample of every input voltage and the relay states every 5 minutes for 24 hours, in RAM (lost on restart).

## After a restart

- Outputs start OFF after every boot.
- If the saved WiFi can't be joined, the setup portal opens and retries the saved network every `portal_timeout` seconds (default 600) if nobody is using it, so a router outage at power-up doesn't strand the device.
- Settings are kept, counters restart from their last save (see above), and the 24 h history starts over.
