"""Template rendering is plain substitution, never evaluation (DOC-09 §3 "sandboxed")."""

from telalaki.modules.notifications.api import render
from telalaki.modules.notifications.routing import birr


def test_render_substitutes_known_names_only() -> None:
    assert render(
        "Trip {{reference}} by {{ driver_name }}", {"reference": "TL-1", "driver_name": "Abebe"}
    ) == ("Trip TL-1 by Abebe")
    assert render("{{missing}}!", {}) == "!"
    hostile = "{{reference.__class__}} {% for x in y %} {{7*7}}"
    assert render(hostile, {"reference": "TL-1"}) == hostile


def test_amounts_in_birr() -> None:
    assert birr(100_800) == "1,008.00"
    assert birr(5) == "0.05"
