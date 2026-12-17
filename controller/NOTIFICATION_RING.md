# Notification ring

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
    desk_office:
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
    echomuse_office:
      transport: generic
      action: switch.turn_on
      inclusion: [explicit]
      target:
        entity_id: switch.office_office_voice_assistant_notification_ring
```

```yaml
alias: Office EchoMuse notification ring
mode: restart
trace:
  stored_traces: 0
triggers:
  - trigger: event
    event_type: notification_desk_changed
  - trigger: homeassistant
    event: start
  - trigger: state
    entity_id: switch.office_office_voice_assistant_notification_ring
    to: ["on", "off"]
  - trigger: time_pattern
    minutes: "/1"
actions:
  - delay:
      seconds: 1
  - action: notification_desk.get_pending
    data: {}
    response_variable: inbox
  - variables:
      desired: "{{ 'on' if inbox.notifications | selectattr('audience','eq','household') | list | count else 'off' }}"
  - condition: template
    value_template: "{{ states('switch.office_office_voice_assistant_notification_ring') in ['on','off'] and not is_state('switch.office_office_voice_assistant_notification_ring', desired) }}"
  - action: "switch.turn_{{ desired }}"
    target:
      entity_id: switch.office_office_voice_assistant_notification_ring
```

Send both deliveries together. Acknowledge the returned id using
supernotify.acknowledge with notification_id, or clear the message in Desk.

```yaml
action: supernotify.notify
data:
  message: A household reminder
  delivery_selection: fixed
  delivery: [desk_office, echomuse_office]
```
