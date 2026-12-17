# EchoMuse notification handoff for the cloud agent

17 December 2026 · orrious/EchoMuse · branch `codex/notification-ring`

Start from this branch. The work is on the fork. The owner plans to decide
when to open an upstream PR. See [Notification ring](NOTIFICATION_RING.md)
for the category table, Home Assistant examples and operator instructions.

## Ownership and behavior

EchoMuse owns the system-wide notification library, the shared default and
the display priority. Supernotify routes messages and owns the inbox,
including persistence, snoozing, reminders and acknowledgments. Use the
[Supernotify pending notification contract](https://github.com/orrious/supernotify/blob/9bc34cee8e3ca9b5ede16ee212d44af9cf0c0e7e/docs/usage/pending.md).
Supernotify does not need EchoMuse priority numbers. Keep the two priority
systems independent.

A category switch represents one active request, regardless
of how many messages a sender associates with it. The sender decides when to
turn it off. Turning it off does not acknowledge a message.

- The controller and every compatible Dot expose the same ESPHome Notification
  Pattern choices. Changing any picker changes the shared default. Choosing
  Critical alone does not sound an alarm. Turning on the generic Notification
  Ring switch uses the selected default, which **can** sound that alarm.
- The controller also exposes one switch per available notification. Use
  `switch.echomuse_controller_notification_medium` for a system-wide Medium
  request. The category switches work independently of the picker. For household
  messages, the live `echomuse_controller` delivery targets Medium. Listen for `supernotify_inbox_changed` and query
  `supernotify.get_pending_notifications`. Count only rows where `person` is
  null. Keep the household switch on until that count reaches zero. Never
  infer the inbox state from one acknowledgment or one delivery event.
- The five profiles are Critical 100, High 80, Medium 20, Low 15 and Minimum 5.
  Clearing the winner resumes the next pending ring without replaying arrival.
  Ties favor the oldest request. Auto-clear defaults to off.
- Critical flashes red with a repeating alarm. Steady red is reserved for mute.
  Medium pulses yellow with silent pending audio.

## Code map

| File | Responsibility |
| --- | --- |
| [em_notification.py](em_notification.py) | Preferences, stable keys, phase validation, sound synthesis, ring playback and active request ranking |
| [em_esphome.py](em_esphome.py) | ControllerEndpoint, ControllerProtocol and satellite registration, switch requests, expiry timers and state updates |
| [em_routes_config.py](em_routes_config.py) | Admin settings, chime preview and single-device preview endpoints |
| [static/dashboard.jsx](static/dashboard.jsx) | NotificationSettings editor, browser preview and targeted Dot preview |
| [tests/test_notification_ring.py](tests/test_notification_ring.py) | Regression tests for defaults, persistence, priorities, previews, audio and ring behavior |

In Settings → Notifications, the plus button adds a notification. Edit changes
the name, priority, timeout, and separate Arrival and Pending ring and sound
settings. Delete is at the bottom of Edit. Deleting the selection picks the
first remaining option. The preview device sits below the picker. The round
color swatch follows the first pending color, so a customized Attention can
change color. ESPHome switch icons use Home Assistant's bell outline.

## Persistence and compatibility

`data/notification-settings.json` stores configuration. The independent
`data/notification-active.json` stores active category requests and deadlines.
Keep both outside Git. Do not use display labels as persistent keys. For
example, Medium uses `Supernotify · Medium` internally. Renaming changes the label.
Changed option lists require ESPHome rediscovery. A temporary unavailable
state is expected while clients reconnect.

The live library was pruned using the built-in deletion logic. Fresh installs
start with the five Supernotify profiles. Existing saved libraries retain
their configuration. Legacy animations remain available internally for older
phase references. Do not remove them from PRESETS without a migration.

## Verification and release status

From the controller directory run

```sh
python3 -m unittest discover -s tests -p test_notification_ring.py
git diff --check
```

The local run passed 21 tests. Additional isolated checks exercised the
compiled editor, admin API, simulated ESPHome clients, preemption, fallback
and timed clearing. Those external checks are separate from the repository
test suite. Verify the dashboard bundle is rebuilt from JSX when packaging.

The live controller was verified on the category implementation from
`d3e3836` with a saved seven-category library. All seven Dots and the
controller reported identical options. The shared selection is mutable.
The new fresh-install defaults and dashboard swatch were tested in a
separate image. Do not assume that publishing a commit deploys that image.
For further testing, use simulated endpoints first. A live category switch
can play on every connected Dot. Obtain permission before live audible tests.


## Household verification

The live household automation queries Supernotify after inbox changes,
Home Assistant startup and Info reconnection. Two distinct household test
messages kept Info on. Acknowledging the first left Info on, and acknowledging
the last turned it off. The generic ring remained off throughout. The test
used distinct notification IDs, titles and message bodies. Confirm both items
are pending before testing the first acknowledgment.

## Private indicators from Supernotify

Supernotify 2.22.0-beta.10 pairs with one controller using a separate
random 32-byte secret encoded as 64 hex characters. Store identical values
in EchoMuse data/supernotify.key and HA /config/.storage/echomuse-MAC.key.
Use the controller MAC in lowercase without separators. Restrict both files
to the service account and keep them out of Git. Restart the controller and
reload Supernotify after pairing. The live installation is already paired.

Only two ESPHome actions handle managed requests. Both take a signed packet
bound to the controller MAC, operation and timestamp. Keep clocks synchronized.
The signature authenticates the sender. Protect the network separately for
confidentiality. Recipient labels and target devices are in the catalog.

- managed_profiles_MAC replaces the paired owner's complete catalog on setup,
  reconnect or recipient edits. Each recipient has one stable group ID and
  five child references of the form group/priority. The controller resolves
  the editable priority settings at display time. A removed group loses all
  activations. Only approved override fields pass validation.
- managed_active_MAC replaces the active set on inbox changes and every
  40 seconds. Each opaque ID derives from recipient, notification ID and
  revision. Its value must reference an existing profile. Message bodies,
  titles and raw notification IDs stay in HA. If updates cease, managed
  indicators expire in 120 seconds. A restart begins with no managed
  activations until the next sync. Equal priority indicators rotate every
  four seconds and lower priorities resume without a new arrival.

The controller exposes GET and POST /api/notifications/active to admins.
Clear suppresses a managed ID through renewals and restarts until absent
from a signed active set. Disable persists per recipient. Neither action
changes the Supernotify inbox. Manual Dot rings, the controller ring and
system profile switches have separate off controls on the same page.
Household Medium remains controlled by the HA automation.
