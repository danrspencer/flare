---
title: The room automation
parent: Architecture
nav_order: 4
permalink: /architecture/room-automation/
---

# The room automation
{: .no_toc }

{: .internals }
> Part of [Architecture]({{ site.baseurl }}/architecture/), for contributors and the curious.
> Nothing here is needed to use FLARE.

`custom_components/flare/blueprints/flare.yaml` is the blueprint each room
automation is made from. It decides **when** a room updates and **whether**
a light may come on. The services decide **how**: what to send, to which
bulbs, and which lights to leave alone.

## Why the split falls where it does

A `condition:` can't call a service. So anything a condition needs has to
be a template or a native condition, and that keeps triggers, conditions
and occupancy in the blueprint. Anything that needs HA's registries
properly (which lights are the room's), or is fiddly enough to want unit
tests (grouping, override protection), is a service the blueprint calls in
its `action:`.

```mermaid
flowchart LR
    subgraph YAML["Blueprint (Jinja/YAML)"]
        tr["triggers"]
        co["the one top-level condition"]
        va["variables: occupancy, levels,<br/>idle, scenes, allow_turn_on"]
        ch["choose: off / self-heal / default"]
    end
    subgraph PY["Integration (Python)"]
        rt["flare.resolve_target"]
        sc["flare.compute_scene_coverage"]
        al["flare.apply_lighting"]
        to["flare.turn_off"]
        cc["flare.claims_clear"]
    end
    tr --> co --> rt --> va --> ch
    ch --> sc
    ch --> al
    ch --> to
    ch --> cc
```

## Triggers

| id | Fires on | Notes |
|---|---|---|
| `phase_change` | the schedule's Phase `event` entity | a real phase change, and once after setup |
| `tick` | `flare_tick` with this room's `tick_area` | the curve moves within a phase |
| `tick` | `time_pattern` every minute | only when the room names no area, chosen by `enabled:` |
| `extra` | Additional Trigger Entities (deprecated) | any state change of entities the user picked |
| `motion_on` | `occupancy.detected`, `motion.detected` | native triggers over `room_target` |
| `motion_off` | `occupancy.cleared`, `motion.cleared`, held for Wait time | per sensor |
| `recovered` | template: some room light reachable, held 5 s | all the room's lights were unreachable and one is back |
| `lux_dark` | template: the room stops reading too bright (some illuminance sensor at or below Lux Threshold) | a wake-up only; the action re-checks |
| `additional` | Additional Triggers, the user's own, last | by position: `trigger_id` is `additional` for any trigger at position 10 or later, whatever its own id |

The blueprint reads which trigger ran from `trigger_id`, never `trigger.id`: a user's trigger can
carry any id, `motion_on` included, and must never count as one of the blueprint's own.

`trigger_variables:` are the only variables available inside a trigger, so `tick_area` is computed
there as the first `area_id` in `room_target`. Because trigger templates are limited and cannot
call helpers like `area_devices()`, the `recovered` and `lux_dark` triggers expand `room_target`
inline in Jinja. That expansion is close enough for a wake-up trigger, and once the automation
runs, the action always resolves entities properly with `flare.resolve_target`.

## The action, step by step

```mermaid
flowchart TB
    start(["a trigger fires"]) --> cond{"top-level condition:<br/>a sensor Sensors From<br/>Areas leaves out?"}
    cond -->|"yes"| drop(["no run"])
    cond -->|"no"| rt["flare.resolve_target(room_target)<br/>→ room.entities"]
    rt --> vars["variables step:<br/>resolved_entities, levels, idle,<br/>occupancy, allow_turn_on, scenes"]
    vars --> stop{"motion_on, and nothing<br/>off or idle?"}
    stop -->|"yes"| s(["stop"])
    stop -->|"no"| stop2{"motion_off, and a sensor<br/>not clear for the Wait time?"}
    stop2 -->|"yes"| s2(["stop"])
    stop2 -->|"no"| choose{"choose"}
    choose -->|"motion_off"| off["flare.turn_off(turn_off_entities)<br/>then idle lights dimmed"]
    choose -->|"tick or phase_change, sensors clear<br/>for the Wait time, something still on"| heal["self-heal:<br/>flare.turn_off(entities_still_on)"]
    choose -->|"default"| cov["scene chosen?<br/>flare.compute_scene_coverage"]
    cov --> idle{"room_is_idle?"}
    idle -->|"yes"| idl["flare.apply_lighting(idle_entities,<br/>idle_levels)"]
    idle --> gate{"allow_turn_on<br/>and not room_is_idle"}
    idl --> gate
    gate -->|"yes"| scene["scene.turn_on, if due<br/>(never on a tick)"]
    scene --> apply["flare.apply_lighting(target_entities,<br/>curve, levels, force: manual_run)"]
    gate -->|"no"| release
    apply --> release["claims_clear for lights handed<br/>to a scene or a null level"]
```

### The variables chain

`variables:` render top to bottom, once, when the run starts, and an
undefined name fails silently (`x | length` is 0). So order matters, and
the chain reads like this:

```mermaid
flowchart LR
    room["room.entities"] --> res["resolved_entities<br/>(lights, minus flares)"]
    room --> occ["room_occupancy_entities<br/>(working sensors)"]
    room --> lux["room_lux_entities"] --> tb["too_bright"] --> lb["lux_blocked_entities"]
    res --> bl["brightness_levels<br/>(exclude lists + template)"] --> ho["hands_off_entities<br/>(null / false)"]
    res --> ib["idle_brightness"] --> ie["idle_entities"]
    ho --> ie
    lb --> ie
    occ --> ocw["occupancy_clear_for_wait"]
    ie --> idle["room_is_idle"]
    occ --> idle
    ocw --> idle
    res --> occd["occupied<br/>(any light on)"]
    occd --> atl["allow_turn_on"]
    ocw --> atl
    tb --> atl
```

### The gate

Exactly two things can switch a light on, `scene.turn_on` and
`flare.apply_lighting`, and both sit inside one `if allow_turn_on` block
in `default:`.

```
allow_turn_on = manual_run
             or trigger.id == 'motion_on'
             or occupied                       # a light in the room is already on
             or (trigger.id == 'lux_dark' and not too_bright
                 and a sensor is on)
```

It must never gain a new way to become true without the user asking for
it explicitly. `test_no_trigger_reaching_default_can_light_a_dark_empty_room`
sweeps every trigger against it.

The one exception is **idle brightness**, the nightlight: an empty room
settles to its idle levels outside the gate. It's gated on
`room_is_idle` instead, and the curve's gate is `allow_turn_on and not
room_is_idle`. Without that, an idle light being on would make `occupied`
true, and the next tick would ramp the nightlight straight back up.

### Why there's no delay anywhere in `action:`

Variables are a snapshot taken when the run starts. A delay before acting
would act on that snapshot. A 0–15 s jitter delay once relit a light
switched off by hand inside the window, because the run had already
decided the room was in use. `test_nothing_delays_the_action_before_it_decides`
pins it. A trigger's own `for:` (as `recovered` and `motion_off` have)
isn't a delay in this sense, because the run, and so its variables, starts
after it.

## What the blueprint passes the services

| Field | Value | Why |
|---|---|---|
| `room_id` | `this.entity_id`, or none with Override Protection off | names the room for override protection; none means track nothing |
| `room_entities` | `resolved_entities` | the room's lights, released together once all are off |
| `brightness_levels` | per-light 0–255, `null`/`false` for hands-off | from the exclude lists and Brightness Template |
| `force` | `manual_run` | a manual run takes back overridden lights |
| `prefer_rgb_color` | the phase is in Prefer RGB During | routes RGB-capable bulbs to `rgb_color` |
| `transition` | slow for background updates, quick for motion or a manual run | `script_transition` |

## Occupancy details

- `room_occupancy_entities` exists so the blueprint can tell whether the room has any working
  sensors at all. Home Assistant's `occupancy.is_detected` condition returns false when given zero
  entities, so without this guard a lights-only room would always look empty.
- Unavailable and unknown sensors are filtered out, so a room whose only sensor is offline is
  treated as sensorless rather than empty.
- `occupancy_clear_for_wait` is computed with an explicit `now() - last_changed` check rather than
  relying on a native `for:` condition, because `for:` depends on recorder priming after a
  restart and is not always reliable.
- When **Sensors From Areas** is off, the native occupancy and motion triggers still fire for
  every sensor in the target (since a trigger's `target:` cannot take templates), so the top-level
  `condition:` drops events from sensors that weren't picked directly by entity ID.
- Any sensor excluded via **Exclude target** (Home Assistant 2026.11+) never fires the native
  triggers and is omitted by `flare.resolve_target`, so the blueprint needs no custom exclusion
  logic for them. Only the `lux_dark` and `recovered` Jinja wake-up triggers ignore exclusions,
  because they expand the target manually.
