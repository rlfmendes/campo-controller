# Local automation, runs without any network:
#
# schedules: [{"relay": 1, "on": "06:30", "off": "07:15", "days": [0,1,2,3,4]}]
#   The relay switches on/off when a window starts/ends (days: 0 = Monday,
#   empty or missing = every day). Manual changes in between are kept.
#
# rules: [{"input": 1, "relay": 2, "mode": "follow", "threshold": 5.0, "seconds": 5}]
#   follow  relay = input        invert  relay = not input
#   toggle  flip relay on each rising edge
#   pulse   relay on for "seconds" on each rising edge
#   "threshold" (volts) is optional, default = the global input threshold.
#   "relay" is the output number 1..N on every board (N = 4 on the Opta, 12 on the GIGA).
import time

from .compat import unix_time, ticks_ms, ticks_diff
from .hw import NUM_RELAYS, NUM_INPUTS

MODES = ("follow", "invert", "toggle", "pulse")


def _minutes(hhmm):
    h, _, m = str(hhmm).partition(":")
    return (int(h) % 24) * 60 + int(m or 0) % 60


def validate_schedules(items):
    out = []
    if not isinstance(items, list) or len(items) > 16:
        raise ValueError("schedules: a list of at most 16 entries")
    for s in items:
        relay = int(s["relay"])
        if not 1 <= relay <= NUM_RELAYS:
            raise ValueError("schedule relay must be 1..%d" % NUM_RELAYS)
        on, off = _minutes(s["on"]), _minutes(s["off"])
        days = [int(d) for d in s.get("days") or [] if 0 <= int(d) <= 6]
        out.append(
            {
                "relay": relay,
                "on": "%02d:%02d" % divmod(on, 60),
                "off": "%02d:%02d" % divmod(off, 60),
                "days": days,
                "enabled": bool(s.get("enabled", True)),
            }
        )
    return out


def validate_rules(items):
    out = []
    if not isinstance(items, list) or len(items) > 16:
        raise ValueError("rules: a list of at most 16 entries")
    for r in items:
        inp, relay, mode = int(r["input"]), int(r["relay"]), r.get("mode", "follow")
        if not 1 <= inp <= NUM_INPUTS or not 1 <= relay <= NUM_RELAYS:
            raise ValueError("rule input 1..%d, relay 1..%d" % (NUM_INPUTS, NUM_RELAYS))
        if mode not in MODES:
            raise ValueError("rule mode must be one of " + ", ".join(MODES))
        rule = {"input": inp, "relay": relay, "mode": mode, "enabled": bool(r.get("enabled", True))}
        if r.get("threshold") not in (None, ""):
            rule["threshold"] = float(r["threshold"])
        if mode == "pulse":
            rule["seconds"] = max(0.1, float(r.get("seconds", 1)))
        out.append(rule)
    return out


def local_time(cfg):
    """(weekday Mon=0, minutes since midnight, valid) in the configured time zone."""
    t = unix_time() + cfg["tz_offset"] * 60
    tm = time.gmtime(int(t) - (946684800 if time.gmtime(0)[0] == 2000 else 0))
    valid = tm[0] >= 2024  # clock not set yet (no NTP) -> don't run schedules
    return tm[6], tm[3] * 60 + tm[4], valid


def _in_window(s, wday, minute):
    on, off = _minutes(s["on"]), _minutes(s["off"])
    days = s["days"]
    if on <= off:
        return on <= minute < off and (not days or wday in days)
    # crosses midnight: the window started on the previous day after `on`
    if minute >= on:
        return not days or wday in days
    if minute < off:
        return not days or (wday - 1) % 7 in days
    return False


class Automation:
    def __init__(self, app):
        self.app = app
        self._sched_state = {}  # index -> last in-window state
        self._rule_prev = {}  # index -> last input condition
        self._pulses = {}  # relay index -> ticks deadline
        self.last_action = ""

    def reset(self):
        """Rules/schedules changed: start edge detection from the current inputs."""
        self._sched_state = {}
        self._rule_prev = {}
        samples = self.app.inputs_cache()
        for k, r in enumerate(self.app.cfg["rules"]):
            v, s = samples[r["input"] - 1]
            self._rule_prev[k] = v >= r["threshold"] if "threshold" in r else s

    def _act(self, relay, state, why):
        if self.app.io.get_relay(relay) != state:
            self.app.set_relay(relay, state, "auto")
            self.last_action = "%s -> relay %d %s" % (why, relay + 1, "on" if state else "off")
            print("auto:", self.last_action)

    def on_inputs(self, samples):
        """Called with [(volts, state)] after every input sample."""
        cfg = self.app.cfg
        for k, r in enumerate(cfg["rules"]):
            if not r.get("enabled", True):
                continue
            v, s = samples[r["input"] - 1]
            if "threshold" in r:
                s = v >= r["threshold"]
            prev = self._rule_prev.get(k)
            self._rule_prev[k] = s
            relay = r["relay"] - 1
            mode = r["mode"]
            why = "rule %d" % (k + 1)
            if mode == "follow":
                if prev is None or s != prev:
                    self._act(relay, s, why)
            elif mode == "invert":
                if prev is None or s != prev:
                    self._act(relay, not s, why)
            elif s and prev is False:
                if mode == "toggle":
                    self._act(relay, not self.app.io.get_relay(relay), why)
                elif mode == "pulse":
                    self._act(relay, True, why)
                    self._pulses[relay] = ticks_ms() + int(r["seconds"] * 1000)
        now = ticks_ms()
        for relay, deadline in list(self._pulses.items()):
            if ticks_diff(now, deadline) >= 0:
                del self._pulses[relay]
                self._act(relay, False, "pulse end")

    def tick(self):
        """Called about once a second for the schedules."""
        cfg = self.app.cfg
        wday, minute, valid = local_time(cfg)
        if not valid:
            return
        for k, s in enumerate(cfg["schedules"]):
            if not s.get("enabled", True):
                continue
            inside = _in_window(s, wday, minute)
            prev = self._sched_state.get(k)
            self._sched_state[k] = inside
            if prev is not None and inside != prev:
                self._act(s["relay"] - 1, inside, "schedule %d" % (k + 1))
            elif prev is None and inside:
                self._act(s["relay"] - 1, True, "schedule %d" % (k + 1))

    def status(self):
        wday, minute, valid = local_time(self.app.cfg)
        return {
            "time": "%02d:%02d" % divmod(minute, 60) if valid else None,
            "weekday": wday if valid else None,
            "clock_set": valid,
            "schedules": len(self.app.cfg["schedules"]),
            "rules": len(self.app.cfg["rules"]),
            "last_action": self.last_action,
        }
