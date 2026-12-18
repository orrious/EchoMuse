"""Managed leases have a narrower contract than profile registration."""
import hashlib
import hmac
import json
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch

from em_managed import Managed, Source
from echomuse_client import EchoMuseClient
from types import SimpleNamespace
from em_notification import Preferences


class ManagedTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.prefs = Preferences(self.root / "settings.json")
        self.m = Source(self.root, "example")
        self.secret = b"test" * 12
        self.m.key.write_bytes(self.secret)
        self.mac = "02ec12345678"
        self.group = "a" * 32
        self.first, self.second = "b" * 32, "c" * 32
        self.profiles = {self.group: {"label": "Example", "dots": [self.mac], "color": [1, 2, 3]}}
        self.rows = {key: self.group + "/medium" for key in (self.first, self.second)}
        self.send("profiles", self.profiles)

    def send(self, action, rows):
        body = json.dumps(dict(version=1, owner="example", mac=self.mac, action=action, stamp=time.time_ns(), rows=rows))
        wire = hmac.new(self.secret, body.encode(), hashlib.sha256).hexdigest() + "." + body
        self.m.receive(self.mac, action, wire)
        return wire

    def test_clearing_survives_renewal_and_restart(self):
        self.send("active", self.rows)
        self.assertEqual(len(self.m.snapshot(self.prefs)[self.mac]), 1)
        self.m.control("clear", self.first)
        self.m = Source(self.root, "example")
        self.assertFalse(self.m.requests)
        self.send("active", self.rows)
        self.assertEqual([item[0] for item in self.m.visible()], [self.second])
        self.m.control("clear", self.second)
        self.send("active", self.rows)
        self.assertFalse(self.m.snapshot(self.prefs))
        self.send("active", {})
        self.assertFalse(self.m.cleared)

    def test_disable_delete_and_expiry(self):
        self.send("active", self.rows)
        self.m.control("disable", self.group)
        self.send("active", self.rows)
        self.assertFalse(list(self.m.visible()))
        self.m.control("enable", self.group)
        self.assertEqual(len(list(self.m.visible())), 2)
        with patch("em_managed.time.time", return_value=self.m.until + 1):
            self.assertFalse(self.m.snapshot(self.prefs))
        self.send("profiles", {})
        self.assertFalse(self.m.requests)
        with self.assertRaises(ValueError):
            self.send("active", self.rows)

    def test_reject_forgery_replay_and_free_form(self):
        wire = self.send("active", self.rows)
        for invalid in (wire, wire.replace("medium", "critical"), "unsigned"):
            with self.assertRaises(ValueError):
                self.m.receive(self.mac, "active", invalid)
        for invalid in ("other/medium", self.group + "/urgent", {"color": [5, 6, 7]}):
            with self.assertRaises(ValueError):
                self.send("active", {self.first: invalid})
        with self.assertRaises(ValueError):
            self.send("profiles", {self.group: dict(self.profiles[self.group], priority=999)})
        self.assertEqual(self.m.requests, self.rows)


class PairedTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.registry = Managed(self.root)
        self.prefs = Preferences(self.root / "settings.json")
        self.mac = "02ec00000001"
        self.packets = []

        async def call(domain, service, data, blocking):
            self.assertEqual(domain, "esphome")
            self.assertTrue(blocking)
            action = service.removeprefix("echomuse_controller_managed_").removesuffix("_" + self.mac)
            self.packets.append(data["packet"])
            self.registry.receive(self.mac, action, data["packet"])

        self.hass = SimpleNamespace(services=SimpleNamespace(async_call=call))
        self.a, self.b = [EchoMuseClient(self.hass, self.mac, owner, self.registry.pair(owner).encode())
                          for owner in ("washer", "security")]
        for client in (self.a, self.b):
            await client.register("ready", {"dots": ["*"], "label": "Ready"})
            await client.activate("same", "ready", "low")

    async def test_same_ids_isolated_across_owners(self):
        self.assertEqual(len(self.registry.snapshot(self.prefs)["*"]), 2)
        await self.a.register("ready", {"dots": ["*"], "label": "Changed"})
        self.assertEqual(self.registry.groups["security:ready"]["label"], "Ready")
        await self.a.clear("same")
        self.assertEqual(self.registry.snapshot(self.prefs)["*"], [("low", (), "security:ready")])
        await self.a.delete("ready")
        self.assertEqual(list(self.registry.groups), ["security:ready"])
        self.registry.control("clear", "security:same")
        await self.b.renew()
        self.assertFalse(self.registry.snapshot(self.prefs))
        self.registry = Managed(self.root)
        await self.b.renew()
        self.assertFalse(self.registry.snapshot(self.prefs))

    async def test_owner_binding_and_revocation(self):
        forged = EchoMuseClient(self.hass, self.mac, "security", self.a._secret)
        with self.assertRaises(ValueError):
            await forged.sync({}, {})
        with self.assertRaises(ValueError):
            self.registry.pair("../bad")
        with self.assertRaises(ValueError):
            self.registry.pair("security")
        self.registry.revoke("washer")
        with self.assertRaises(ValueError):
            await self.a.renew()
        self.assertEqual(len(self.registry.snapshot(self.prefs)["*"]), 1)
        self.assertNotIn("washer", Managed(self.root).sources)

    async def test_expiry_and_disable_are_independent(self):
        self.registry.sources["washer"].until = time.time() - 1
        await self.b.renew()
        self.assertEqual(self.registry.snapshot(self.prefs)["*"], [("low", (), "security:ready")])
        self.registry.control("disable", "security:ready")
        await self.a.renew()
        self.assertEqual(self.registry.snapshot(self.prefs)["*"], [("low", (), "washer:ready")])
