# Managed notifications for Home Assistant integrations

EchoMuse owns the profile library, system priorities, reserved colors, mute
rules and active indicators. Integrations own their messages. They register
profiles separately from activating them. Each paired integration has its own
key, profile IDs, notification IDs, administrative blocks and expiration timer.

## Pair a source

1. Open **EchoMuse Controller → Settings → Notifications → Managed profiles**.
2. Enter a stable integration ID such as `laundry` and choose **Pair integration**.
   Use 1–48 lowercase letters, digits, hyphens or underscores, starting with a letter.
3. Copy the one-time key into the integration's secret storage. Supply the
   controller MAC shown on that page. Keep the key out of automations, logs
   and browser storage. One writer should control each ID.
4. To rotate credentials, revoke and pair again. Revocation immediately
   removes this source's profiles and indicators, including disabled settings.

## Home Assistant client

Copy [echomuse_client.py](echomuse_client.py) into the integration. It uses
Home Assistant's existing ESPHome registration. No custom service on the
controller is required per integration. Create one client per paired controller
and reuse it for the integration's lifetime.

```python
from .echomuse_client import EchoMuseClient

client = EchoMuseClient(hass, controller_mac, "laundry", key_bytes)
await client.register("finished", {
    "label": "Laundry finished",
    "dots": ["*"],
    "color": [90, 20, 130],
    "motion": "pulse",
    "period": 4000,
    "sound": "Silent",
})
await client.activate("load-123", "finished", "medium")
# Call every 40 seconds while the source still owns the outstanding requests.
await client.renew()
# When the load is collected
await client.clear("load-123")
```

Call register again to update a profile. Calling `await client.delete("finished")`
also clears its requests. For integrations with an existing persistent inbox,
prefer `await client.sync(profiles, active)` on startup, on changes and every
40 seconds. Both dictionaries represent **all** of that owner's desired state.
For instance, active can be `{"load-123": "finished/medium"}`. Use
`force=True` after ESPHome reconnects. Reconstruct desired state from your
own records on startup. An empty dictionary clears that owner's corresponding
set. Never create a separate client for each message.

- IDs are 1–96 letters, digits, underscores, dots or hyphens, starting with
  a letter, digit or underscore. Use a different ID for a new revision.
- Each profile requires a label (1–100 characters) and dots, either
  `["*"]` or a list of lowercase 12-digit MACs. Optional RGB color must
  be visible. System color overrides take precedence.
- Pending overrides include motion (solid, pulse, flash, spin or rotate),
  period (400–10000 ms per cycle), sound (a controller chime name), volume
  (0–100), and frequency (one sound per 1–12 cycles). Flash is constrained
  to 800–1800 ms. Omit a field to inherit the system setting.
- Each activation selects critical, high, medium, low or minimum. The
  controller determines the numeric rank. Equal ranks rotate. Multiple
  notifications on the same profile and priority share a visual indicator.
- **Active notifications → Clear** suppresses that ID across renewals and
  restarts until the owner omits it. It does not acknowledge a message.
  **Disable** blocks the profile. A missed lease removes that integration's
  indicators after 120 seconds. Other integrations continue independently.

## ESPHome wire contract, version 1

Send the profile catalog to `esphome.echomuse_controller_managed_profiles_MAC`
before the activation set to `esphome.echomuse_controller_managed_active_MAC`.
Replace MAC with the 12 lowercase hex digits. The single string field
`packet` contains the lowercase HMAC-SHA256 hex digest, a dot and the exact
UTF-8 JSON body. Use the displayed key as ASCII bytes. The signed fields
are version (1), owner, mac, action (profiles or active), stamp (increasing
Unix nanoseconds within 60 seconds) and rows (the corresponding dictionary).
Limit each set to 512 entries and the packet to 65536 characters.

These ESPHome actions are one-way. Successful dispatch does not guarantee
acceptance. Verify registration and renewal on the controller. Invalid
signatures, stale updates and unknown references cannot update a lease.
Keep clocks synchronized. Authentication does not encrypt the payload.
Use non-sensitive labels and IDs. No message text is required.
