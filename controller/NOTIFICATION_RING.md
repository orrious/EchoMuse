# Notification ring

## Controller broadcasts

Open Settings → Notifications as an administrator. Enable notifications, choose
a controller pattern, or use Create style to start from the current selection.
Import JSON opens a preview. Save and select adds the style to the controller
and refreshes its ESPHome connection. Export style downloads a single style.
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

## Individual controls

On a satellite supporting led_anim, open its Home Assistant device page.
Notification Pattern saves the choice per device in the controller data directory.
Notification Ring turns the selected light on or off silently. Yellow slow pulse
approximates the [Echo notification cue](https://digprjsurvey.amazon.com/csad/help/node/GKLDRFT7FP4FZE56).
Steady red is reserved for microphone mute. Choose Critical red flash for
urgent notifications. The ring fades up over half a second and back down
over the next half second using the device animation engine. The legacy Red steady selection migrates
to this pattern. Voice and timer feedback take priority. Both yellow presets
use device RGB (145, 75, 0) to compensate for green-heavy LEDs.

## Household example

Replace the switch entity in both examples. Merge the deliveries into Supernotify,
then use the second block as a Home Assistant automation. This dedicates the switch
to all pending household messages. Snoozed and personal copies do not light it.
Enable acknowledgment events in Notification Desk for signed-in Supernotify acknowledgments.

```yaml
supernotify:
  delivery:
    desk_household:
      transport: generic
      action: notification_desk.create
      inclusion: [explicit]
      target_required: never
      options:
        raw: true
      data:
        notification_id: "{{ notification_id }}"
        audience: household
        priority: "{{ notification_priority }}"
    echomuse_controller:
      transport: generic
      action: switch.turn_on
      inclusion: [explicit]
      target:
        entity_id: switch.echomuse_controller_notification_ring
```

```yaml
alias: EchoMuse Controller notification ring
mode: restart
trace:
  stored_traces: 0
triggers:
  - trigger: event
    event_type: notification_desk_changed
  - trigger: homeassistant
    event: start
  - trigger: state
    entity_id: switch.echomuse_controller_notification_ring
    from: "unavailable"
    to: ["on", "off"]
actions:
  - delay:
      seconds: 1
  - action: notification_desk.get_pending
    data: {}
    response_variable: inbox
  - variables:
      desired: "{{ 'on' if inbox.notifications | selectattr('audience','eq','household') | list | count else 'off' }}"
  - condition: template
    value_template: "{{ states('switch.echomuse_controller_notification_ring') in ['on','off'] and not is_state('switch.echomuse_controller_notification_ring', desired) }}"
  - action: "switch.turn_{{ desired }}"
    target:
      entity_id: switch.echomuse_controller_notification_ring
```

Send both deliveries together. Acknowledge the returned id using
supernotify.acknowledge with notification_id, or clear the message in Desk.

```yaml
action: supernotify.notify
data:
  message: A household reminder
  delivery_selection: fixed
  delivery: [desk_household, echomuse_controller]
```

## Arrival and pending cues

In Settings → Notifications, select a style, then choose a ring and sound
for each phase. Use this style follows the selected pattern. Ring references
use only the animation, so they cannot trigger chains of other profiles.
Import referenced custom rings before importing a profile that uses them.

- Arrival plays once when the switch turns on and lasts 1.5 seconds.
- Pending repeats until cleared. Gentle pulse follows the bright half of each
  pulsing ring cycle. The sound swells to the light peak and fades to silence.
  Preview pending runs for 15 seconds. Other chimes skip fast cycles
  to avoid overlap. Non-pulsing patterns repeat their cue every four seconds.

Yellow slow pulse starts with steady yellow and Silver bells. Pending uses
a four-second yellow pulse and Gentle pulse at 10% signal amplitude. These
are approximate EchoMuse defaults. Adjust the pending level independently.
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

## Preview a pattern

Under Settings → Notifications, use Preview device beside Controller pattern.
Choose This browser or a connected Dot. Offline Dots appear disabled. Preview
pattern plays arrival and pending for 15 seconds. Preview arrival and Preview
pending use the same destination. Stop preview ends playback early.

A Dot preview is silent unless Include sound is checked. This affects only
the preview, independently of household audio. The device still honors mute.
The preview uses the current pattern or unsaved draft. It never creates an
inbox entry or changes the saved pattern. Selecting a new Controller pattern
itself still changes the household default.

## Edit or rename a pattern

Select a built-in or custom pattern and choose Edit pattern. Change its name,
animation, palette, timing, brightness, and each phase's sound and volume.
Volume scales the cue relative to the Dot's playback volume. Zero silences
that phase. A phase set to Use this style follows your edited colors. A
phase that points to another ring uses that ring's animation and colors.

Preview on a Dot or in the browser before saving. Save changes updates the
existing pattern. Cancel discards the draft. Restore default resets one
built-in pattern, including its original name, sounds and levels.

Pattern references use stable internal identifiers. Home Assistant's ESPHome
pickers refresh on rename through a brief reconnect. Update any external
automation that selects an option by its old display name.
