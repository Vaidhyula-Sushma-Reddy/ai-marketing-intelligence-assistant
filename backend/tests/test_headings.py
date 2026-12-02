import pytest

from backend.app.analyzers.heading_analyzer import analyze_headings


@pytest.mark.parametrize("html, reason", [
    ("<h1>Smart home hubs</h1>", "OK"),
    ("<h2>No main heading</h2>", "MISSING"),
    ("<h1></h1>", "EMPTY"),          # regression (bug #6): this used to PASS
    ("<h1>   </h1>", "EMPTY"),
    ("<h1>One</h1><h1>Two</h1>", "MULTIPLE"),
    ('<h1><img src="logo.png" alt="Acme Widgets"></h1>', "OK"),
])
def test_h1_rules(html, reason):
    result = analyze_headings(html)

    assert result["reason"] == reason
    assert result["status"] == ("PASS" if reason == "OK" else "FAIL")
