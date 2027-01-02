"""A blueprint can't share a template between two triggers, so the Room
Target expansion is written out twice. The copies have to stay the same but
for what's meant to differ."""

import re

from tests.support import load_blueprint


def _expansion(template: str) -> list[str]:
    """The statements turning Room Target into entities: from the namespace
    to the areas' entities. The YAML folds the template's lines, so it's
    read tag by tag."""
    tags = re.findall(r"{%.*?%}", template)
    start = next(i for i, tag in enumerate(tags) if tag.startswith("{% set ns = namespace(entities=[]"))
    end = next(i for i, tag in enumerate(tags) if "area_entities(a)" in tag)
    return tags[start : end + 2]


def test_recovered_and_lux_dark_expand_the_target_the_same_way():
    """lux_dark's one extra line leaves out everything but named entities
    with Sensors From Areas off."""
    triggers = {t.get("id"): t for t in load_blueprint()["trigger"] if t.get("platform") == "template"}
    recovered = _expansion(triggers["recovered"]["value_template"])
    lux_dark = _expansion(triggers["lux_dark"]["value_template"])

    assert [line for line in lux_dark if line != "{% elif not use_area_sensors %}"] == recovered
    assert len(lux_dark) == len(recovered) + 1
