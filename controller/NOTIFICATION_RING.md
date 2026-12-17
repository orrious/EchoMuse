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
The other choices borrow status colors. Red can resemble microphone mute,
and selecting it does not mute the microphone. Voice and timer feedback take priority.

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

## Audible patterns

In Settings → Notifications, choose a pattern and set **Sound for this pattern**.
Preview in browser plays locally even when household audio is disabled.
Enable **Audible notifications** to play a chime on the Echos. The audio
switch defaults to off for existing and new installations. Choose Silent
to opt a pattern out. Exported styles include the sound name.

A new ring activation plays the selected cue once. A light refresh, a change
to settings or another send while the switch stays on does not replay it.
Busy and muted devices skip the chime. Playback uses each Echo's normal volume.
