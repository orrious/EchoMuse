# Notification ring

## Controller broadcasts

Open Settings → Notifications as an administrator. Enable notifications, choose
a notification, or use Add notification to start a new one.
Import JSON opens a preview. Save and select adds the style to the controller
and refreshes its ESPHome connection. Export notification downloads the selected configuration.
For example, save this as amber.json and import it.

```json
{"name":"Amber","pattern":"pulse","colors":[[140,80,0]],"periodMs":2800}
```

The controller advertises an independent ESPHome endpoint on TCP 16000
(one below EM_ESPHOME_PORT_BASE). Allow access only from trusted clients on
your home network. Add EchoMuse Controller via ESPHome discovery in HA.

- Notifications Enabled controls whether rings may light. A pending request
  resumes if re-enabled before it is cleared.
- Notification Pattern selects the shared style, including imported styles.
- Notification Ring broadcasts to all compatible devices, including those
  reconnecting during a notification. Turn it off to release the broadcast.
  This switch reports the requested state. Individual switches retain their
  own requests. Controller broadcasts take precedence while active.

The style library and settings persist in the controller data directory.
Use the automation below to restore outstanding household requests after restart.

## Category switches

Each notification has a switch on the **EchoMuse Controller** ESPHome device.
Turn on **Notification Medium** for a delivery, then **Notification Critical** for
a failure. Both stay on. The red ring takes precedence on every compatible Dot.
Turning off Critical resumes the pending yellow pulse without replaying its
arrival. Turning off Medium clears that request. Switching a category off does
not acknowledge a message in another application.

| Category | Priority | Ring | Arrival | Pending audio | Auto-clear |
| --- | ---: | --- | --- | --- | --- |
| Critical | 100 | Fading red flash | Alarm | Repeating alarm | Off |
| High | 80 | Orange pulse | Warning double | Silent | Off |
| Medium | 20 | Slow yellow pulse | Classic | Silent | Off |
| Low | 15 | Blue pulse | Silent | Silent | Off |
| Minimum | 5 | Slow blue pulse | Silent | Silent | Off |

Use **Settings → Notifications → Edit** to change priority (0–100) and
auto-clear seconds (0 keeps the switch active). The controller saves active
category requests across restarts. Auto-clear starts on activation, including
time spent behind a higher priority. The oldest category wins a tie. Switching
a category on again refreshes its timeout. Priority changes apply immediately.
The original Notification Ring switch still uses the shared selection and
stays on until its caller turns it off. It competes at the selected priority.
The picker remains the default selection while category requests are active.

Only EchoMuse evaluates these priorities. They do not affect delivery,
expiration, snoozing or acknowledgment in other integrations. Use dedicated
life-safety alarms independently of EchoMuse.

## Individual controls

On a satellite supporting led_anim, open its Home Assistant device page.
Notification Pattern mirrors the controller. Changing it on any Dot updates the
controller and every compatible Dot. Adding, renaming, deleting or restoring a
notification refreshes all ESPHome option lists. Legacy per-device choices are ignored.
Notification Ring turns the selected light on or off silently. Yellow slow pulse
approximates the [Echo notification cue](https://digprjsurvey.amazon.com/csad/help/node/GKLDRFT7FP4FZE56).
Steady red is reserved for microphone mute. Choose Critical red flash for
urgent notifications. The ring fades up over half a second and back down
over the next half second using the device animation engine. The legacy Red steady selection migrates
to this pattern. Voice and timer feedback take priority. Both yellow presets
use device RGB (145, 75, 0) to compensate for green-heavy LEDs.

## Household example

Use the [Supernotify inbox](https://github.com/orrious/supernotify/blob/9bc34cee8e3ca9b5ede16ee212d44af9cf0c0e7e/docs/usage/pending.md)
for persistence and acknowledgment. The household delivery and automation both use the Medium switch.
Keep the generic ring separate. It follows the shared default and can sound
an alarm when Critical is selected.

Merge this explicit delivery into the existing Supernotify configuration.

```yaml
supernotify:
  delivery:
    echomuse_controller:
      transport: generic
      action: switch.turn_on
      inclusion: [explicit]
      target:
        entity_id: switch.echomuse_controller_notification_medium
```

```yaml
alias: EchoMuse Controller notification ring
mode: restart
trace:
  stored_traces: 0
triggers:
  - trigger: event
    event_type: supernotify_inbox_changed
  - trigger: homeassistant
    event: start
  - trigger: state
    entity_id: switch.echomuse_controller_notification_medium
    from: "unavailable"
    to: ["on", "off"]
actions:
  - delay:
      seconds: 1
  - action: supernotify.get_pending_notifications
    data: {}
    response_variable: inbox
  - variables:
      desired: "{{ 'on' if inbox.notifications | selectattr('person','none') | list | count else 'off' }}"
  - condition: template
    value_template: "{{ states('switch.echomuse_controller_notification_medium') in ['on','off'] and not is_state('switch.echomuse_controller_notification_medium', desired) }}"
  - action: "switch.turn_{{ desired }}"
    target:
      entity_id: switch.echomuse_controller_notification_medium
```

A successful delivery with `persistent: true` creates a pending message.
Use a distinct ID for each independent message. Reusing an ID replaces the
current message. Keep private deliveries off the household switch.

```yaml
action: supernotify.notify
data:
  notification_id: household_reminder
  message: A household reminder
  persistent: true
  pending_for: household
  clear_on_read: false
  delivery_selection: fixed
  delivery: [echomuse_controller]
```

Acknowledge through the Supernotify inbox or `supernotify.acknowledge_notification`.
The event carries no message data. The query excludes snoozed messages by
default. Its household rows have a null `person`. Acknowledging one of two
household reminders leaves the ring active. The last acknowledgment, snooze
or expiry turns it off. Resuming a reminder lights it again.

## Arrival and pending cues

Select Edit notification under Settings → Notifications. Each phase has its own
ring colors, motion, speed, brightness, sound and volume. Speed is displayed
as seconds per cycle or full rotation. Steady rings have no speed control.
Saving or exporting a pattern captures the actual settings of both phases.
Older patterns that use ring references are resolved when opened.

- Arrival plays once when the switch turns on and lasts 1.5 seconds.
- Under **Pending → Sound frequency**, choose how often the sound repeats
  relative to the ring. With a four-second pulse, 1/4× plays every sixteen seconds.
  This changes repetition only. Gentle pulse still follows the bright half
  of the selected cycle. Spin and Rotate use full rotations. Steady uses a
  four-second base. Flash defaults to 1/4× and other motions to 1×.
  To avoid overlapping chimes, the editor skips intervals under 1.5 seconds
  except for synchronized Gentle pulse. The preview lasts 15 seconds, so
  longer intervals may play only once.

Audio is opt-in. Muted or busy Echos skip playback. Choose Silent for either
phase to disable its sound. Sound previews follow the selected preview device.

## Classic notification sounds

Echo 01 · Classic, Echo 02 · Rising and Echo 03 · Resonant are synthesizer
approximations of the three notification references in Amazon's
[Alexa Voice Service SDK](https://github.com/alexa/avs-device-sdk/tree/84aabe99d0205610dfd30fbd5be134c92fd332e9/ApplicationUtilities/Resources/Audio/include/Audio/Data).
The [notification factory](https://github.com/alexa/avs-device-sdk/blob/84aabe99d0205610dfd30fbd5be134c92fd332e9/ApplicationUtilities/Resources/Audio/src/NotificationsAudioFactory.cpp)
selects 01 as the SDK default. Specific products and cloud-supplied sounds may
vary. The controller synthesizes each from overlapping sine waves and individual
amplitude curves. No Amazon recordings are bundled. Classic is the yellow
slow pulse arrival default unless you have already saved another sound.

## Preview a notification

Under Settings → Notifications, use Preview device beside Notification.
Choose This browser or a connected Dot. Offline Dots appear disabled. Preview
notification plays arrival and pending for 15 seconds. Preview arrival and Preview
pending use the same destination. Stop preview ends playback early.

Browser and Dot previews always use the configured sounds and volumes, even
when household audio is off. Silent phases, zero volume and device mute still apply.
The preview uses the current pattern or unsaved draft. It never creates an
inbox entry or changes the saved pattern. Selecting a new Notification
itself still changes the household default.

## Edit or rename a notification

Select a built-in or custom pattern and choose Edit notification. Change its name,
animation, palette, timing, brightness, and each phase's sound and volume.
Volume scales the cue relative to the Dot's playback volume. Zero silences
that phase. Changes to one phase leave the other phase intact.

Preview on a Dot or in the browser before saving. Save changes updates the
existing pattern. Cancel discards the draft. Restore default resets one
built-in pattern, including its original name, sounds and levels.

Pattern references use stable internal identifiers. Home Assistant's ESPHome
pickers refresh on rename through a brief reconnect. Update any external
automation that selects an option by its old display name.


## Delete a notification

In Edit, select Delete notification and confirm. The controller and all
Dots switch to the first remaining notification. Keep at least one available.
Custom notifications are permanently removed. Deleted built-in notifications
can be restored with their factory settings from Deleted built-in notifications.
Check Home Assistant automations that select the deleted name. This operation
does not delete any messages in the Supernotify inbox.

## Supernotify priorities and private colors

Open **Supernotify → Recipients → Edit → EchoMuse** on a person. Select the
controller, choose **All Dots** or individual Dots, and optionally pick a color. Set
the controller to **Disabled** to opt out. Anyone near the selected devices
can see that color.

| Supernotify priority | EchoMuse notification | Factory rank | Arrival sound | Pending sound |
| --- | --- | ---: | --- | --- |
| Critical | Critical | 100 | Alarm | Repeating alarm |
| High | High | 80 | Warning double | Silent |
| Medium | Medium | 20 | Classic | Silent |
| Low | Low | 15 | Silent | Silent |
| Minimum | Minimum | 5 | Silent | Silent |

Edit the corresponding notification in EchoMuse. Leave **Override recipient
color** off to retain each recipient’s color. Enable it to apply the
configured Arrival and Pending colors for that priority to all recipients.
Each profile controls motion, speed, brightness, sounds and volumes. Critical
shares the existing Critical profile. Minimum starts at 30% brightness.
Steady red stays reserved for mute. The inbox controls when a private
indicator clears. Household Medium remains independent. See the
[private indicator contract](NOTIFICATION_HANDOFF.md#private-indicators-from-supernotify).

## Managing active indicators

See [ESPHome actions](MANAGED_NOTIFICATIONS.md) to connect an integration.
In Settings → Notifications, open **Managed profiles** to review Supernotify
recipients, target Dots, inherited priorities and pending overrides. Disable
a recipient to stop displaying their indicators until you re-enable them.
Configure pending motion, ring cycle, sound, volume and sound frequency in
Supernotify. Flash cycles are limited to 800–1800 ms. The system priority
can override recipient color. Arrival keeps the system sound and motion.

**Active notifications** lists each private copy separately, including ones
waiting behind higher priorities. Clear hides that copy on its target Dots.
Another pending copy can keep the same ring visible. Use Supernotify to
acknowledge, snooze or dismiss the message. Clearing a household switch
turns it off until the owning automation requests it again.
