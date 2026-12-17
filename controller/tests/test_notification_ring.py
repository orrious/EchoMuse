import asyncio
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

from em_notification import PRESETS, Ring


class NotificationTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.server = SimpleNamespace(device_id="office", mic_muted=False)
        self.send = AsyncMock()
        self.device = SimpleNamespace(led_anim_capable=True, timer_alarm_ringing=False,
                                      is_busy=lambda: False, control_ws=SimpleNamespace(send=self.send))
        self.ring = Ring(self.server, {"office": self.device}, self.root)

    async def test_presets_and_clear(self):
        self.assertEqual(self.ring.style, "Yellow slow pulse")
        self.ring.enabled = True
        for style, (pattern, colors, period) in PRESETS.items():
            self.ring.style = style
            await self.ring.refresh()
            anim = json.loads(self.send.call_args.args[0])["anim"]
            self.assertEqual((anim["pattern"], anim["colors"], anim["periodMs"]),
                             (pattern, colors, period))
        self.ring.enabled = False
        await self.ring.refresh()
        self.assertEqual(json.loads(self.send.call_args.args[0])["anim"], {"pattern": "off"})

    async def test_resume_and_ownership(self):
        self.ring.enabled = True
        self.device.timer_alarm_ringing = True
        await self.ring.refresh()
        self.send.assert_not_called()
        self.device.timer_alarm_ringing = False
        await self.ring.refresh()
        await self.ring.refresh()
        self.send.assert_awaited_once()
        self.device.notification_frame = (None, 0)
        self.ring.enabled = False
        await self.ring.refresh()
        self.send.assert_awaited_once()

    async def test_preference_survives_restart(self):
        self.ring.configure(False, "Green pulse")
        await asyncio.wait_for(self.ring.task, 2)
        self.assertEqual(Ring(self.server, {}, self.root).style, "Green pulse")
        self.send.assert_not_called()
