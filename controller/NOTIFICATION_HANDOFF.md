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
  `switch.echomuse_controller_notification_info` for a system-wide Info
  request. The category switches work independently of the picker. For household
  messages, the live `echomuse_controller` delivery targets Info. Listen for `supernotify_inbox_changed` and query
  `supernotify.get_pending_notifications`. Count only rows where `person` is
  null. Keep the household switch on until that count reaches zero. Never
  infer the inbox state from one acknowledgment or one delivery event.
- Priority from highest to lowest is Critical 100, Warning 80, Attention 60,
  Reminder 50, Personal 40, Info 20 and Success 10. A higher priority hides
  the lower request. Clearing the winner resumes the pending phase of the next
  request without a second arrival sound. Oldest category wins ties.
  Success expires after 10 seconds and Attention after 60 seconds by default.
  Auto-clear applies to category switches, including time spent hidden.
- Critical flashes with a red fade and repeating synthesized alarm. Steady red
  is reserved for microphone mute. Attention uses cyan. Info uses a yellow
  pulse with synchronized pending audio at 1%. Audible notifications must be
  enabled. Synthesized cues are approximations. No live alarm was used in testing.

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
example, Info uses `Yellow slow pulse` internally. Renaming changes the label.
Changed option lists require ESPHome rediscovery. A temporary unavailable
state is expected while clients reconnect.

The live library was pruned using the built-in deletion logic. Fresh installs
also start with only the seven categories. Existing saved libraries retain
their configuration. Legacy animations remain available for restore and older
phase references. Do not remove them from PRESETS without a migration.

## Verification and release status

From the controller directory run

```sh
python3 -m unittest discover -s tests -p test_notification_ring.py
git diff --check
```

The local run passed 19 tests. Additional isolated checks exercised the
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

The recipient editor in Supernotify 2.22.0-beta.6 discovers EchoMuse through
Home Assistant's ESPHome entries. Select a controller, then All Dots or
one or more of its voice endpoints and an RGB color. This is opt-in. It
does not change the Voice Match Speaker mapping or the shared picker.

The controller advertises an ESPHome action named `private_rings_<controller MAC>`
with a single string argument, `indicators`. A complete JSON snapshot maps
a lowercase 12-digit Dot MAC (or `*` for the fleet) to a list of RGB triples.
For example, `{"*":[[0,255,255]]}` requests cyan on all compatible Dots.
An empty object clears private requests. No speaker names, message IDs or
text are needed. The service is separate from the household Info switch.

Supernotify refreshes on inbox changes, service registration and every
40 seconds. The controller expires stale requests after 120 seconds.
Private pulses are silent. Colors rotate every four seconds at Info priority
on each selected Dot. Equal-priority household Info joins the rotation.
Higher-priority requests take precedence. The indicator disappears when
the last pending personal copy leaves the inbox or is snoozed. Reading
clears only messages configured with clear_on_read.

The live test verified seven private pulse commands, an unchanged household
switch and seven clear commands after a test acknowledgment. Controller
logs verify dispatch, not physical LED output. No test item remains pending.
