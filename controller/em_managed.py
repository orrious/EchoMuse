"""Paired integration catalogs and expiring, reference-only indicator leases."""
import hashlib
import hmac
import json
from pathlib import Path
import re
import secrets
import time

from em_notification import CHIMES, PRIORITY_STYLES

LEASE = 120
TOKEN = re.compile("[a-zA-Z0-9_][a-zA-Z0-9_.-]{0,95}")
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


class Source:
    def __init__(self, root, owner):
        self.owner = owner
        self.key = root / (owner + ".key")
        self.path = root / (owner + ".json")
        data = json.loads(self.path.read_text()) if self.path.exists() else {}
        self.groups = data.get("groups", {})
        self.disabled = set(data.get("disabled", []))
        self.cleared = set(data.get("cleared", []))
        self.requests = {}
        self.until = 0
        self.last = max(time.time_ns(), data.get("last", 0))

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
        if not isinstance(packet, dict) or set(packet) != {"version", "owner", "mac", "action", "stamp", "rows"}:
            raise ValueError("Invalid envelope")
        stamp, rows = packet["stamp"], packet["rows"]
        if (packet["owner"] != self.owner or packet["version"] != 1 or packet["mac"] != mac or packet["action"] != action or type(stamp) is not int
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
                if group not in self.groups or level not in PRIORITY_STYLES:
                    raise ValueError("Unknown profile")
            changed = self.cleared - rows.keys()
            self.cleared.intersection_update(rows)
            self.requests = rows
            self.until = time.time() + LEASE
        else:
            raise ValueError("Unknown operation")
        self.last = stamp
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
            if PRIORITY_STYLES[level] not in prefs.available():
                continue
            item = (level, tuple(row.get("color", [])), self.owner + ":" + group)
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

OWNER = re.compile("[a-z][a-z0-9_-]{0,47}")


class Managed:
    """The controller, never the caller, assigns the namespace and credential."""

    def __init__(self, root=Path("data")):
        self.root = root / "notification-sources"
        self.sources = {p.stem: Source(self.root, p.stem) for p in self.root.glob("*.key")
                        if OWNER.fullmatch(p.stem)}

    def pair(self, owner):
        if not OWNER.fullmatch(owner) or owner in self.sources:
            raise ValueError("Choose a new lowercase integration ID")
        self.root.mkdir(mode=0o700, parents=True, exist_ok=True)
        source = Source(self.root, owner)
        secret = secrets.token_hex(32)
        with source.key.open("x") as f:
            source.key.chmod(0o600)
            f.write(secret)
        self.sources[owner] = source
        return secret

    def revoke(self, owner):
        source = self.sources[owner]
        source.path.unlink(missing_ok=True)
        source.key.unlink()
        del self.sources[owner]

    def receive(self, mac, action, wire):
        if len(wire) > 65536:
            raise ValueError("Oversized packet")
        packet = json.loads(wire.split(".", 1)[-1])
        if not isinstance(packet, dict) or packet.get("owner") not in self.sources:
            raise ValueError("Unknown integration")
        source = self.sources[packet["owner"]]
        source.receive(mac, action, wire)
        return source

    @property
    def groups(self):
        return {owner + ":" + key: row for owner, source in self.sources.items()
                for key, row in source.groups.items()}

    def control(self, action, key):
        owner, local = key.split(":", 1)
        self.sources[owner].control(action, local)

    def snapshot(self, prefs):
        targets = {}
        for source in self.sources.values():
            for dot, items in source.snapshot(prefs).items():
                targets.setdefault(dot, []).extend(items)
        return targets

    def next_deadline(self):
        now = time.time()
        return min((s.until for s in self.sources.values() if s.requests and s.until > now), default=now)
