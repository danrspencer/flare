<img src="https://raw.githubusercontent.com/danrspencer/flare/main/custom_components/flare/brand/icon.png" alt="" width="88">

# FLARE

**F**lexible **L**ighting **A**utomation & **R**econciliation **E**ngine.

Lighting for Home Assistant that follows the shape of your day. By default it's bright and cool to help you wake
up, warms through the afternoon, dims as evening comes, and sits low and warm once the house is asleep — and
every one of those is yours to change.

Rooms light up as people come in and go dark once they've left, or dim to a nightlight instead of going out.
Hand a room to a scene and FLARE fills in whatever the scene doesn't cover, and a light you change yourself is
left alone until the room next goes dark. Each room can also have a light of its own for Siri, Alexa or Google,
so "turn on the kitchen" lights the room for the time of day, not at whatever the bulbs were last set to.

[![Active installations](https://img.shields.io/badge/dynamic/json?url=https%3A%2F%2Fanalytics.home-assistant.io%2Fcustom_integrations.json&query=%24.flare.total&label=active%20installs&color=41bdf5)](https://analytics.home-assistant.io/custom_integrations)
[![GitHub stars](https://img.shields.io/github/stars/danrspencer/flare.svg?style=flat&label=stars)](https://github.com/danrspencer/flare/stargazers)
[![Downloads](https://img.shields.io/github/downloads/danrspencer/flare/total.svg)](https://github.com/danrspencer/flare/releases)
[![Latest release](https://img.shields.io/github/release/danrspencer/flare.svg)](https://github.com/danrspencer/flare/releases)
[![Home Assistant 2026.11.0 or newer](https://img.shields.io/badge/Home%20Assistant-2026.11.0%2B-41bdf5.svg)](https://danrspencer.github.io/flare/installation/)

[![Open your Home Assistant instance and open FLARE in the Marketplace](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=danrspencer&repository=flare&category=integration)

[![Setting FLARE up: installing it from the Marketplace, one schedule per floor, every room with lights set up, then the FLARE Lighting dashboard](https://raw.githubusercontent.com/danrspencer/flare/main/docs/assets/img/setup.gif)](https://danrspencer.github.io/flare/installation/)

## 📖 [Read the documentation](https://danrspencer.github.io/flare/)

The quickest way to see what this actually does is the
**[interactive curve playground](https://danrspencer.github.io/flare/playground/)**: move the schedule and
curve settings around and watch the day's lighting change.

- **[Quickstart](https://danrspencer.github.io/flare/installation/)** — installing FLARE and setting up your rooms
- **[Dashboard](https://danrspencer.github.io/flare/dashboard/)** — the ready-made dashboard, and its views for a dashboard of your own
- **[Guides](https://danrspencer.github.io/flare/guides/)** — examples, templates, override protection, scene handoff and voice assistants
- **[Reference](https://danrspencer.github.io/flare/reference/)** — every blueprint input, schedule and flare entity, override protection, and services, with examples of using them in your own automations
- **[Contributing](CONTRIBUTING.md)** — repository layout and the test suite

## Why four phases, not a continuous curve

Most adaptive lighting follows the sun's position. That means evening lighting at 4pm in winter, and bright
light until 9pm in summer, whatever time you actually get up and go to bed.
FLARE works from your schedule instead, using four named phases. With the default settings they work like this:

- **Morning** is there to help you wake up. It starts at a fixed time, not at sunrise, because work and school
  don't start at sunrise either. Bright, cool-white light in the morning
  wakes you up better, and there is [some research](https://pubmed.ncbi.nlm.nih.gov/36058557/) to back that up.
  Mostly, though, very cool light is just enough eyeball caffeine to get you as far as the coffee machine.
- **Day** is the long middle stretch, gradually warming as it runs toward evening so the eventual transition
  doesn't feel abrupt.
- **Evening** is when relaxed, warm lighting takes over. It's the one phase that follows the sun, starting at
  sunset, but no earlier and no later than limits you set: a 4pm winter sunset doesn't start the evening while
  you're still at work, and a 10pm midsummer sunset doesn't mean evening never arrives.
- **Night** isn't tied to any solar event at all — it's just what the house should look like once everyone's
  asleep: dim and warm, the lighting you want on at 3am without waking yourself up further.

## How it fits together

Install FLARE from the Marketplace and add it: it sets each room up with an automation from its blueprint. The blueprint covers
what most rooms want; if it doesn't do what you need, everything it uses is an ordinary Home Assistant entity or
action, so you can change it or write your own — see the
[examples](https://danrspencer.github.io/flare/guides/examples/).

## Acknowledgements

| | |
|---|---|
| [Home Assistant](https://www.home-assistant.io) | The whole platform. FLARE has no runtime dependencies beyond it, and uses its colour utilities for the Kelvin→RGB and mired conversions. |
| [pytest-homeassistant](https://pypi.org/project/pytest-homeassistant/) | Runs the integration tests against a real Home Assistant. |
| [just-the-docs](https://just-the-docs.com) | The documentation site's Jekyll theme. |
| [He et al., 2023](https://pubmed.ncbi.nlm.nih.gov/36058557/) | The morning-light research cited above. |

## AI disclosure

Written with [Claude Code](https://claude.com/claude-code). Commits carry a
`Co-Authored-By` trailer where Claude wrote them.

## License

[MIT](LICENSE)
