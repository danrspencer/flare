"""Whether a light shows a target: the one place a light's reported values
are compared with what was asked for. Override protection asks it (is this
still what FLARE set?) and so does grouping (does this need sending?), so
the two can't drift apart.

A target is what a write asked for: `{"brightness", "color_temp_kelvin"}`
or `{"brightness", "rgb_color"}`. (`{"state": "off"}` is an off-claim,
which override protection handles before values come into it.)

Reading a light:

- Brightness is `brightness`, 0-255.
- Colour temperature is `color_temp_kelvin`, which HA gives only in
  COLOR_TEMP mode. In a colour mode (hs, xy, rgb...) HA gives `xy_color`,
  with `rgb_color` and `hs_color` worked out from the bulb's report, and a
  white there is read as Kelvin from `xy_color` with HA's
  `color_xy_to_temperature`, if it's within MAX_WHITE_DUV of the Planckian
  locus. Never by comparing RGB: HA's Kelvin->RGB and xy->RGB conversions
  disagree by ~13 in red at 6500K, so a bulb showing exactly what was
  asked would read as something else. A Zigbee bulb asked for more than its
  advertised range often reports in xy.
- RGB is `rgb_color`, compared only against an RGB target, by its
  difference summed over the three channels, so a shift spread across them
  counts as much as one in a single channel. Never in COLOR_TEMP mode,
  where HA works `rgb_color` out from the Kelvin: 3200K reports exactly the
  curve's RGB for 3200K, which a bulb in a colour mode shows far warmer.
- Only what the light can show: HA's light.turn_on drops a brightness for
  a light without one (on/off) and a colour for one without colour or
  colour temperature (a dimmer), so neither is compared there. A light
  whose colour modes aren't known is compared on everything.

A target is compared as HA sends it (`sent()`). A light with colour but
neither colour temperature nor RGBWW (an RGB LED strip) can't show Kelvin,
so HA's light.turn_on turns a Kelvin target into a colour itself
(`color_temperature_to_hs`), and the light shows that colour, not the
Kelvin: its xy reads 2700K back as ~1870K. For such a light a Kelvin target
is the RGB HA sends it, compared by the RGB rule, and what it shows is its
`rgb_color`. (RGBWW is sent `color_temperature_to_rgbww` and stays on the
Kelvin read.)

Comparing, for a Kelvin target:

- Within the Kelvin tolerance, or the same mired: Zigbee bulbs speak
  mireds and HA floors both conversions, so 4373K reads back as 4385K.
- Against the target as asked, or clamped to the bulb's advertised range.
  Advertised ranges aren't always honest (spots advertising 4000K show
  6575K), while an honest bulb parks at its ceiling, so either is accepted.

The minimum changes (`Tolerance.min_brightness_change`, percent of the
target, and `min_color_temp_change`, mireds) widen the match, for override
protection and grouping alike: a light that close is neither worth a write
nor changed by someone else. Bulbs often report back a little off what they
were sent (4312K for 4294K, from xy or their own Kelvin steps)."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Optional

from homeassistant.components.light import (
    ColorMode,
    brightness_supported,
    color_supported,
    color_temp_supported,
)
from homeassistant.util.color import color_hs_to_RGB as _hs_to_rgb
from homeassistant.util.color import color_temperature_kelvin_to_mired as _kelvin_to_mired
from homeassistant.util.color import color_temperature_to_hs as _kelvin_to_hs
from homeassistant.util.color import color_xy_to_temperature as _xy_to_kelvin

from ..const import (
    ATTR_BRIGHTNESS,
    ATTR_COLOR_MODE,
    ATTR_COLOR_TEMP_KELVIN,
    ATTR_MAX_COLOR_TEMP_KELVIN,
    ATTR_MIN_COLOR_TEMP_KELVIN,
    ATTR_RGB_COLOR,
    ATTR_SUPPORTED_COLOR_MODES,
    ATTR_XY_COLOR,
)

# Brightness points a bulb's report can be off by rounding, whatever the
# percentage: 5% of a dim target is under one point.
BRIGHTNESS_FLOOR = 2
# An RGB target's summed channel difference allowed per mired of colour
# tolerance: across the curve's whites, 5 mireds moves the channels by 4-12
# in total. Never below RGB_FLOOR, the most a bulb's report drifts in HA's
# RGB -> xy -> RGB round trip.
RGB_PER_MIRED = 2
RGB_FLOOR = 4

# How far a reported colour can sit from the line of whites (Duv, in CIE
# 1960 uv) and still count as a colour temperature. Coloured light sits far
# beyond it: pink ~0.05, green ~0.15.
MAX_WHITE_DUV = 0.02


@dataclass(frozen=True)
class Tolerance:
    min_brightness_change: float = 0  # percent of the target
    min_color_temp_change: float = 0  # mireds


def shows(attributes: Mapping, target: Optional[Mapping], tolerance: Tolerance = Tolerance()) -> bool:
    """Whether a light reporting `attributes` shows `target`. A target
    without a brightness and a colour never matches."""
    if not target or target.get(ATTR_BRIGHTNESS) is None:
        return False
    return not differs(attributes, target, tolerance)


def differs(attributes: Mapping, target: Mapping, tolerance: Tolerance = Tolerance()) -> list[str]:
    """Which of a target's values a light reporting `attributes` doesn't
    show: "brightness", "color", both or neither."""
    target = sent(attributes, target)
    values = []
    modes = attributes.get(ATTR_SUPPORTED_COLOR_MODES)
    brightness = target.get(ATTR_BRIGHTNESS)
    if (
        brightness is not None
        and (not modes or brightness_supported(modes))
        and not _brightness_matches(attributes.get(ATTR_BRIGHTNESS), brightness, tolerance)
    ):
        values.append("brightness")
    if (not modes or color_supported(modes) or color_temp_supported(modes)) and not _color_matches(
        attributes, target, tolerance
    ):
        values.append("color")
    return values


def _color_matches(attributes: Mapping, target: Mapping, tolerance: Tolerance) -> bool:
    if target.get(ATTR_RGB_COLOR) is not None:
        return attributes.get(ATTR_COLOR_MODE) != ColorMode.COLOR_TEMP and _rgb_matches(
            attributes.get(ATTR_RGB_COLOR), target[ATTR_RGB_COLOR], tolerance
        )
    if target.get(ATTR_COLOR_TEMP_KELVIN) is None:
        return False
    current = reported_kelvin(attributes)
    if current is None:
        return False
    asked = int(target[ATTR_COLOR_TEMP_KELVIN])
    reachable = _clamp(asked, attributes.get(ATTR_MIN_COLOR_TEMP_KELVIN), attributes.get(ATTR_MAX_COLOR_TEMP_KELVIN))
    return _kelvin_matches(current, asked, tolerance) or (
        reachable != asked and _kelvin_matches(current, reachable, tolerance)
    )


def _kelvin_sent_as_colour(attributes: Mapping) -> bool:
    """Whether HA's light.turn_on sends this light a Kelvin target as the
    colour `color_temperature_to_hs` gives (`light/helper.py`): it has a
    colour mode, but neither colour temperature nor RGBWW."""
    modes = attributes.get(ATTR_SUPPORTED_COLOR_MODES)
    if not modes:
        return False
    modes = {str(mode) for mode in modes}
    return ColorMode.COLOR_TEMP not in modes and ColorMode.RGBWW not in modes and color_supported(modes)


def sent(attributes: Mapping, target: Optional[Mapping]) -> Optional[Mapping]:
    """`target` as HA's light.turn_on sends it to a light reporting
    `attributes`: a Kelvin target becomes the RGB `color_temperature_to_hs`
    gives, for a light that can't show Kelvin. Anything else as it is."""
    if not target or target.get(ATTR_COLOR_TEMP_KELVIN) is None or not _kelvin_sent_as_colour(attributes):
        return target
    as_sent = {key: value for key, value in target.items() if key != ATTR_COLOR_TEMP_KELVIN}
    as_sent[ATTR_RGB_COLOR] = list(_hs_to_rgb(*_kelvin_to_hs(int(target[ATTR_COLOR_TEMP_KELVIN]))))
    return as_sent


def shown(attributes: Mapping) -> dict:
    """What a light shows, as a target: its brightness and Kelvin, or its
    rgb_color if it isn't showing a white or can't show Kelvin."""
    target = {ATTR_BRIGHTNESS: attributes.get(ATTR_BRIGHTNESS)}
    kelvin = None if _kelvin_sent_as_colour(attributes) else reported_kelvin(attributes)
    if kelvin is not None:
        target[ATTR_COLOR_TEMP_KELVIN] = kelvin
    elif attributes.get(ATTR_RGB_COLOR) is not None:
        target[ATTR_RGB_COLOR] = list(attributes[ATTR_RGB_COLOR])
    return target


# What a light reports about its brightness and colour, as reported(), for
# explaining an override after the fact.
REPORTED_ATTRIBUTES = (
    ATTR_COLOR_MODE,
    ATTR_SUPPORTED_COLOR_MODES,
    ATTR_BRIGHTNESS,
    ATTR_COLOR_TEMP_KELVIN,
    ATTR_XY_COLOR,
    ATTR_RGB_COLOR,
    ATTR_MIN_COLOR_TEMP_KELVIN,
    ATTR_MAX_COLOR_TEMP_KELVIN,
)


def reported(attributes: Mapping) -> dict:
    """A light's brightness and colour attributes as it reports them, raw,
    with sequences as lists so they can be saved."""
    values = {}
    for name in REPORTED_ATTRIBUTES:
        value = attributes.get(name)
        if name == ATTR_SUPPORTED_COLOR_MODES and value is not None:
            value = sorted(map(str, value))
        elif isinstance(value, (list, tuple)):
            value = list(value)
        values[name] = value
    return values


def reported_kelvin(attributes: Mapping) -> Optional[int]:
    """The colour temperature a light reports: `color_temp_kelvin`, or a
    white's `xy_color` read as Kelvin. None if there's neither."""
    kelvin = _as_int(attributes.get(ATTR_COLOR_TEMP_KELVIN))
    if kelvin is not None:
        return kelvin
    xy = attributes.get(ATTR_XY_COLOR)
    if not isinstance(xy, (list, tuple)) or len(xy) != 2:
        return None
    try:
        x, y = float(xy[0]), float(xy[1])
        kelvin = _xy_to_kelvin(x, y)
    except (TypeError, ValueError, ZeroDivisionError):
        return None
    return kelvin if _duv(x, y, kelvin) <= MAX_WHITE_DUV else None


def _brightness_matches(current, asked: int, tolerance: Tolerance) -> bool:
    current = _as_int(current)
    if current is None:
        return False
    allowed = max(BRIGHTNESS_FLOOR, asked * tolerance.min_brightness_change / 100)
    return abs(current - asked) <= allowed


def _kelvin_matches(current: int, asked: int, tolerance: Tolerance) -> bool:
    if current <= 0 or asked <= 0:
        return False
    if _kelvin_to_mired(current) == _kelvin_to_mired(asked):
        return True
    return abs(1_000_000 / current - 1_000_000 / asked) <= tolerance.min_color_temp_change


def _rgb_matches(current, asked, tolerance: Tolerance) -> bool:
    if not isinstance(current, (list, tuple)) or len(current) != 3:
        return False
    try:
        difference = sum(abs(int(c) - int(a)) for c, a in zip(current, asked))
    except (TypeError, ValueError):
        return False
    return difference <= max(RGB_FLOOR, RGB_PER_MIRED * tolerance.min_color_temp_change)


def _clamp(kelvin: int, min_kelvin, max_kelvin) -> int:
    """`kelvin` within the bulb's advertised range, where it gives one."""
    lo, hi = _as_int(min_kelvin) or 0, _as_int(max_kelvin) or 0
    if lo > 0:
        kelvin = max(kelvin, lo)
    if hi > 0:
        kelvin = min(kelvin, hi)
    return kelvin


def _duv(x: float, y: float, kelvin: int) -> float:
    """Distance from the Planckian locus at `kelvin`, in CIE 1960 uv."""
    u, v = _xy_to_uv(x, y)
    locus_u, locus_v = _xy_to_uv(*_planckian_xy(min(max(kelvin, 1667), 25000)))
    return ((u - locus_u) ** 2 + (v - locus_v) ** 2) ** 0.5


def _planckian_xy(kelvin: float) -> tuple[float, float]:
    """The Planckian locus' xy: Kim et al.'s cubic fit, 1667-25000K."""
    t = kelvin
    if t <= 4000:
        x = -0.2661239e9 / t**3 - 0.2343589e6 / t**2 + 0.8776956e3 / t + 0.179910
    else:
        x = -3.0258469e9 / t**3 + 2.1070379e6 / t**2 + 0.2226347e3 / t + 0.240390
    if t <= 2222:
        y = -1.1063814 * x**3 - 1.34811020 * x**2 + 2.18555832 * x - 0.20219683
    elif t <= 4000:
        y = -0.9549476 * x**3 - 1.37418593 * x**2 + 2.09137015 * x - 0.16748867
    else:
        y = 3.0817580 * x**3 - 5.87338670 * x**2 + 3.75112997 * x - 0.37001483
    return x, y


def _xy_to_uv(x: float, y: float) -> tuple[float, float]:
    d = -2 * x + 12 * y + 3
    return 4 * x / d, 6 * y / d


def _as_int(value) -> Optional[int]:
    try:
        return int(value)
    except (TypeError, ValueError):
        return None
