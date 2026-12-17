"""Low-priority, renewable device-side notification lights."""
import asyncio
import hashlib
import json
import logging
from pathlib import Path

LOG = logging.getLogger(__name__)
PRESETS = {
    "Yellow slow pulse": ("pulse", [[145, 110, 0]], 4000),
    "Yellow steady": ("solid", [[145, 110, 0]], 0),
    "Green pulse": ("pulse", [[0, 130, 5]], 1800),
    "Green spin": ("spin", [[0, 160, 10], [0, 55, 3]], 100),
    "Orange spin": ("spin", [[170, 45, 0], [60, 15, 0]], 100),
    "Cyan on blue": ("solid", [[0, 125, 160]] * 2 + [[0, 0, 90]] * 10, 0),
    "Blue with spinning cyan": ("rotate", [[0, 120, 160]] * 2 + [[0, 0, 90]] * 10, 110),
    "Purple pulse": ("pulse", [[95, 0, 135]], 2500),
    "White spin": ("spin", [[100]*3, [35]*3], 110),
    "Red steady": ("solid", [[130, 0, 0]], 0),
}


class Ring:
    def __init__(self, server, devices, root=Path("data")):
        self.server = server
        self.devices = devices
        key = hashlib.sha256(server.device_id.encode()).hexdigest()[:24]
        self.path = root / f"notification-{key}.txt"
        self.style = next(iter(PRESETS))
        if self.path.exists():
            saved = self.path.read_text().strip()
            if saved in PRESETS:
                self.style = saved
        self.broadcast = False
        self.enabled = False
        self.task = None
        self.wake = asyncio.Event()

    def set_broadcast(self, enabled):
        if enabled != self.broadcast:
            self.broadcast = enabled
            self.configure(self.enabled, self.style)

    def configure(self, enabled, style):
        if style not in PRESETS:
            return
        if style != self.style:
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(style)
            tmp.replace(self.path)
            self.style = style
        self.enabled = enabled
        self.wake.set()
        if self.task is None or self.task.done():
            self.task = asyncio.create_task(self.run())

    async def run(self):
        while True:
            self.wake.clear()
            try:
                await self.refresh()
            except Exception:
                LOG.exception("Notification ring write failed on %s", self.server.device_id)
            if not (self.enabled or self.broadcast) and not self.wake.is_set():
                return
            try:
                await asyncio.wait_for(self.wake.wait(), 1)
            except asyncio.TimeoutError:
                pass

    async def refresh(self):
        device = self.devices.get(self.server.device_id)
        if not device or not device.led_anim_capable:
            return
        now = asyncio.get_running_loop().time()
        owner, until = getattr(device, "notification_frame", (None, 0))
        anim = {"pattern": "off"}
        style = None
        if preferences.data["enabled"] and (self.enabled or self.broadcast) and not self.server.mic_muted:
            if device.is_busy() or device.timer_alarm_ringing:
                return
            style = preferences.data["style"] if self.broadcast else self.style
            pattern, colors, period = preferences.animation() if self.broadcast else PRESETS[style]
            frame = (style, pattern, colors, period)
            if owner == frame and now < until:
                return
            anim = dict(pattern=pattern, colors=colors, periodMs=period, ttlSec=25)
        elif owner is None:
            return
        device.notification_frame = (frame if style else None, now + 12)
        try:
            await device.control_ws.send(json.dumps(dict(type="led_anim", anim=anim)))
        except Exception:
            device.notification_frame = (owner, 0)
            raise
        LOG.info("[%s] Notification ring sent: %s", self.server.device_id, style or "off")


class Preferences:
    """User styles are data, never executable animation code."""

    def __init__(self, path=Path("data/notification-settings.json")):
        self.path = path
        self.data = dict(enabled=True, style=next(iter(PRESETS)), custom={})

    def load(self):
        if self.path.exists():
            self.data = self.validate(json.loads(self.path.read_text()))

    @staticmethod
    def validate(data):
        import re

        if not isinstance(data, dict) or type(data.get("enabled")) is not bool:
            raise ValueError("Choose whether to enable notifications.")
        custom = data.get("custom")
        if not isinstance(custom, dict) or len(custom) > 24:
            raise ValueError("Choose up to 24 custom styles.")
        names = {name.casefold() for name in PRESETS}
        clean = {}
        for name, spec in custom.items():
            if (not isinstance(name, str) or not re.fullmatch(r"[\w][\w .-]{0,39}", name)
                    or name.strip() != name or name.casefold() in names):
                raise ValueError("Use a unique style name of 1–40 characters.")
            names.add(name.casefold())
            if not isinstance(spec, dict) or spec.get("pattern") not in ("solid", "pulse", "spin", "rotate"):
                raise ValueError("Choose solid, pulse, spin or rotate.")
            colors = spec.get("colors")
            if not isinstance(colors, list) or not 1 <= len(colors) <= 12 or any(
                not isinstance(c, list) or len(c) != 3 or
                any(type(x) is not int or not 0 <= x <= 255 for x in c) for c in colors
            ):
                raise ValueError("Use 1–12 RGB colors with channels from 0 to 255.")
            period = spec.get("periodMs")
            pattern = spec["pattern"]
            if pattern == "spin" and len(colors) != 2:
                raise ValueError("Spin needs a head and a trail color.")
            if pattern == "solid":
                period = 0
            elif type(period) is not int or not (400 if pattern == "pulse" else 50) <= period <= 10000:
                raise ValueError("Use 400–10000 ms for pulses or 50–10000 ms per rotation step.")
            clean[name] = dict(pattern=pattern, colors=colors, periodMs=period)
        style = data.get("style")
        if not isinstance(style, str) or (style not in PRESETS and style not in clean):
            raise ValueError("Select a valid notification style.")
        return dict(enabled=data["enabled"], style=style, custom=clean)

    def save(self, data):
        clean = self.validate(data)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(clean))
        tmp.replace(self.path)
        self.data = clean

    def options(self):
        return [*PRESETS, *self.data["custom"]]

    def animation(self):
        style = self.data["style"]
        if style in PRESETS:
            return PRESETS[style]
        spec = self.data["custom"][style]
        return spec["pattern"], spec["colors"], spec["periodMs"]


preferences = Preferences()
