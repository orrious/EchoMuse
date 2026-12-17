"""Paired Supernotify catalog and expiring, reference-only indicator leases."""
import hashlib
import hmac
import json
from pathlib import Path
import re
import time

from em_notification import CHIMES, SN_STYLES

LEASE = 120
TOKEN = re.compile("[0-9a-f]{32}")
DOT = re.compile("[0-9a-f]{12}")


def validate_group(key, row):
    required = {"label", "dots"}
    optional = {"color", "motion", "period", "sound", "volume", "frequency"}
    if (not TOKEN.fullmatch(key) or not isinstance(row, dict)
            or not required <= row.keys() <= required | optional):
        raise ValueError("Invalid profile")
    dots = row["dots"]
    if (not isinstance(row["label"], str) or not 1 <= len(row["label"]) <= 100
            or not isinstance(dots, list) or not 1 <= len(dots) <= 128
            or (dots != ["*"] and not all(isinstance(d, str) and DOT.fullmatch(d) for d in dots))):
        raise ValueError("Invalid target")
    if "color" in row:
        rgb = row["color"]
        if not (isinstance(rgb, list) and len(rgb) == 3 and any(rgb)
                and all(type(n) is int and 0 <= n <= 255 for n in rgb)):
            raise ValueError("Invalid color")
    if row.get("motion", "pulse") not in ("pulse", "flash", "spin", "rotate", "solid"):
        raise ValueError("Invalid motion")
    if row.get("sound", "Silent") not in CHIMES:
        raise ValueError("Unknown sound")
    for field, low, high in (("volume", 0, 100), ("frequency", 1, 12), ("period", 400, 10000)):
        if field in row and (type(row[field]) is not int or not low <= row[field] <= high):
            raise ValueError("Invalid " + field)


class Managed:
    def __init__(self, root=Path("data")):
        self.key = root / "supernotify.key"
        self.path = root / "managed-notifications.json"
        data = json.loads(self.path.read_text()) if self.path.exists() else {}
        self.groups = data.get("groups", {})
        self.disabled = set(data.get("disabled", []))
        self.cleared = set(data.get("cleared", []))
        self.requests = {}
        self.until = 0
        self.last = max(time.time_ns(), data.get("last", 0))
        self.paired = self.key.exists()

    def save(self):
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(dict(groups=self.groups, disabled=sorted(self.disabled),
                                       cleared=sorted(self.cleared), last=self.last)))
        tmp.replace(self.path)

    def receive(self, mac, action, wire):
        if not self.key.exists() or len(wire) > 65536:
            raise ValueError("Unpaired or oversized")
        secret = self.key.read_bytes().strip()
        signature, body = wire.split(".", 1)
        expected = hmac.new(secret, body.encode(), hashlib.sha256).hexdigest()
        if len(secret) < 32 or not hmac.compare_digest(signature, expected):
            raise ValueError("Bad signature")
        packet = json.loads(body)
        if not isinstance(packet, dict) or set(packet) != {"mac", "action", "stamp", "rows"}:
            raise ValueError("Invalid envelope")
        stamp, rows = packet["stamp"], packet["rows"]
        if (packet["mac"] != mac or packet["action"] != action or type(stamp) is not int
                or abs(time.time_ns() - stamp) > 60_000_000_000 or stamp <= self.last
                or not isinstance(rows, dict) or len(rows) > 512):
            raise ValueError("Stale or invalid update")
        if action == "profiles":
            for key, row in rows.items():
                validate_group(key, row)
            changed = rows != self.groups
            self.groups = rows
            self.disabled.intersection_update(rows)
            self.requests = {k: v for k, v in self.requests.items() if v.split("/")[0] in rows}
        elif action == "active":
            for key, ref in rows.items():
                if not TOKEN.fullmatch(key) or not isinstance(ref, str):
                    raise ValueError("Invalid activation")
                group, level = ref.split("/")
                if group not in self.groups or level not in SN_STYLES:
                    raise ValueError("Unknown profile")
            changed = self.cleared - rows.keys()
            self.cleared.intersection_update(rows)
            self.requests = rows
            self.until = time.time() + LEASE
        else:
            raise ValueError("Unknown operation")
        self.last = stamp
        self.paired = True
        if changed:
            self.save()

    def visible(self):
        if self.until <= time.time():
            return
        for key, ref in self.requests.items():
            group, level = ref.split("/")
            if key not in self.cleared and group not in self.disabled:
                yield key, group, level

    def snapshot(self, prefs):
        targets = {}
        for _, group, level in self.visible():
            row = self.groups[group]
            if SN_STYLES[level] not in prefs.available():
                continue
            item = (level, tuple(row.get("color", [])), group)
            for target in row["dots"]:
                if item not in targets.setdefault(target, []):
                    targets[target].append(item)
        return targets

    def control(self, action, key):
        if action == "clear" and key in self.requests:
            self.cleared.add(key)
        elif action in ("disable", "enable") and key in self.groups:
            if action == "disable":
                self.disabled.add(key)
            else:
                self.disabled.discard(key)
        else:
            raise ValueError("Unknown managed indicator")
        self.save()
