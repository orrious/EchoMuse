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
        self.enabled = False
        self.task = None
        self.wake = asyncio.Event()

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
            if not self.enabled and not self.wake.is_set():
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
        if self.enabled and not self.server.mic_muted:
            if device.is_busy() or device.timer_alarm_ringing:
                return
            if owner == self.style and now < until:
                return
            style = self.style
            pattern, colors, period = PRESETS[style]
            anim = dict(pattern=pattern, colors=colors, periodMs=period, ttlSec=25)
        elif owner is None:
            return
        device.notification_frame = (style, now + 12)
        try:
            await device.control_ws.send(json.dumps(dict(type="led_anim", anim=anim)))
        except Exception:
            device.notification_frame = (owner, 0)
            raise
        LOG.info("[%s] Notification ring sent: %s", self.server.device_id, style or "off")
