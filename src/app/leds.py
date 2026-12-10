# Status codes on the status LEDs (Opta: six front LEDs; GIGA: the RGB
# LED shows reset + USER, and has no LEDs 1-4).
#
#   reset LED (network)   green solid      online: WiFi joined or Ethernet link
#                         green blinking   joining WiFi
#                         red solid        no network
#                         red fast blink   app error, restarting
#   USER LED (blue)       slow blink       setup portal (access point) is on
#                         solid            USER button held
#                         short flash      a command switched an output
#   LEDs 1-4              relay states, except:
#                         running light    starting up
#                         filling 1..4     USER button held (portal at 4)
#                         all blinking     identify (from the dashboard)
from .compat import asyncio, ticks_ms, ticks_diff
from .hw import NUM_QLEDS
from .boards import BOARD

TICK_MS = 100
HOLD_MS = 5000  # same as core.LONG_PRESS_MS


def _lit(pattern, n):
    if pattern == "solid" or pattern == "flash":
        return True
    if pattern == "blink":  # 1 Hz
        return (n // 5) % 2 == 0
    if pattern == "fast":  # 2.5 Hz
        return (n // 2) % 2 == 0
    return False


class Leds:
    def __init__(self, app):
        self.app = app
        self.starting = True
        self._identify_until = None
        self._flash_until = None
        self._n = 0

    # ---- events -----------------------------------------------------
    def flash(self):
        """Blink the USER LED once (a command arrived)."""
        self._flash_until = ticks_ms() + 150

    def identify(self, seconds=10):
        """Blink all status LEDs together, to find this board in a cabinet."""
        self._identify_until = ticks_ms() + int(seconds * 1000)

    def _active(self, until):
        return until is not None and ticks_diff(until, ticks_ms()) > 0

    # ---- what the LEDs mean right now --------------------------------
    def describe(self):
        app = self.app
        w = app.wifi
        if self._active(self._identify_until):
            d = {
                "reset": {"color": "green", "pattern": "blink"},
                "user": {"pattern": "blink"},
                "text": "Identifying: all LEDs blink together",
            }
            if NUM_QLEDS:
                d["q"] = {"mode": "identify", "pattern": "blink"}
            return d
        # reset LED: network
        if w.lan_up():
            reset = {"color": "green", "pattern": "solid"}
            text = "Online via Ethernet (%s)" % w.lan_ip()
        elif w.mode == "sta" and w.sta_connected():
            reset = {"color": "green", "pattern": "solid"}
            text = "Online via WiFi '%s'" % app.cfg["wifi"]["ssid"]
        elif w.mode == "connecting":
            reset = {"color": "green", "pattern": "fast"}
            text = "Joining WiFi '%s'" % app.cfg["wifi"]["ssid"]
        else:
            reset = {"color": "red", "pattern": "solid"}
            text = "No network"
        # USER LED
        if app.button_ms > 0:
            user = {"pattern": "solid"}
            text = "%s button held: setup portal in %.0f s" % (BOARD.BUTTON_NAME, max(0, (HOLD_MS - app.button_ms) / 1000))
        elif w.mode == "portal":
            user = {"pattern": "blink"}
            text = "Setup mode: join WiFi '%s'" % w.ap_ssid
        elif self._active(self._flash_until):
            user = {"pattern": "flash"}
        else:
            user = {"pattern": "off"}
        # LEDs 1-4 (Opta only)
        if app.button_ms > 0:
            q = {"mode": "countdown", "lit": min(NUM_QLEDS, app.button_ms * NUM_QLEDS // HOLD_MS + 1)}
        elif self.starting:
            q = {"mode": "startup"}
            text = "Starting up · " + text
        else:
            q = {"mode": "relays"}
        d = {"reset": reset, "user": user, "text": text}
        if NUM_QLEDS:
            d["q"] = q
        return d

    # ---- drive the hardware -------------------------------------------
    def render(self, d=None):
        io = self.app.io
        n = self._n
        d = d or self.describe()
        r = d["reset"]
        on = _lit(r["pattern"], n)
        io.led("green", on and r["color"] == "green")
        io.led("red", on and r["color"] == "red")
        io.led("user", _lit(d["user"]["pattern"], n))
        if "q" not in d:
            return
        q = d["q"]
        mode = q["mode"]
        if mode == "relays":
            if not io.q_follow:
                io.q_leds(None)
        elif mode == "identify":
            io.q_leds([_lit("blink", n)] * NUM_QLEDS)
        elif mode == "startup":
            k = (n // 2) % NUM_QLEDS
            io.q_leds([i == k for i in range(NUM_QLEDS)])
        elif mode == "countdown":
            io.q_leds([i < q["lit"] for i in range(NUM_QLEDS)])

    def state(self):
        d = self.describe()
        io = self.app.io
        now = {"red": io.led_on["red"], "green": io.led_on["green"], "user": io.led_on["user"]}
        if NUM_QLEDS:
            now["q"] = list(io.led_on["q"])
        d["now"] = now
        d["panel"] = BOARD.STATUS_LED  # "front" (Opta: 6 LEDs) or "rgb" (GIGA: one RGB LED)
        return d

    async def run(self):
        while True:
            self._n += 1
            try:
                self.render()
            except Exception as e:
                print("leds:", e)
            await asyncio.sleep(TICK_MS / 1000)
