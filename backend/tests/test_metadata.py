from backend.app.analyzers.metadata_analyzer import analyze_metadata


def test_metadata_with_valid_lengths():
    html = """
    <html>
        <head>
            <title>Best Running Shoes for Everyday Training</title>
            <meta name="description"
            content="Discover comfortable running shoes for beginners and experienced runners. Compare different styles and find your perfect fit today.">
        </head>
    </html>
    """

    result = analyze_metadata(html)

    assert result["title"]["status"] == "PASS"
    assert result["meta_description"]["status"] == "PASS"


def test_missing_metadata():
    html = "<html><head></head><body>Hello</body></html>"

    result = analyze_metadata(html)

    assert result["title"]["status"] == "FAIL"
    assert result["meta_description"]["status"] == "FAIL"

import pytest


def page_with(title=None, description=None):
    head = ""
    if title is not None:
        head += f"<title>{title}</title>"
    if description is not None:
        head += f'<meta name="description" content="{description}">'
    return f"<html><head>{head}</head><body></body></html>"


@pytest.mark.parametrize("length, status, reason", [
    (29, "FAIL", "TOO_SHORT"),
    (30, "PASS", "OK"),
    (60, "PASS", "OK"),
    (61, "FAIL", "TOO_LONG"),
])
def test_title_length_boundaries(length, status, reason):
    result = analyze_metadata(page_with(title="a" * length))

    assert result["title"]["length"] == length
    assert result["title"]["status"] == status
    assert result["title"]["reason"] == reason


@pytest.mark.parametrize("length, status, reason", [
    (69, "FAIL", "TOO_SHORT"),
    (70, "PASS", "OK"),
    (160, "PASS", "OK"),
    (161, "FAIL", "TOO_LONG"),
])
def test_description_length_boundaries(length, status, reason):
    result = analyze_metadata(page_with(description="a" * length))

    assert result["meta_description"]["length"] == length
    assert result["meta_description"]["status"] == status
    assert result["meta_description"]["reason"] == reason


def test_title_whitespace_is_collapsed_before_counting():
    # Regression (bug #2): newline + indentation inside <title> was counted,
    # so this 29-character title was measured as 39 and wrongly passed.
    result = analyze_metadata(page_with(title="About\n          Acme Widgets: our story"))

    assert result["title"]["value"] == "About Acme Widgets: our story"
    assert result["title"]["length"] == 29
    assert result["title"]["status"] == "FAIL"


def test_missing_and_empty_are_reported_as_missing():
    result = analyze_metadata(page_with(title="   ", description=""))

    assert result["title"]["present"] is False
    assert result["title"]["reason"] == "MISSING"
    assert result["meta_description"]["reason"] == "MISSING"


def test_svg_title_in_body_is_not_the_page_title():
    html = (
        "<html><head><title>Acme Widgets - Smart Home Products for Everyone</title></head>"
        "<body><svg><title>icon</title></svg></body></html>"
    )

    assert analyze_metadata(html)["title"]["value"].startswith("Acme Widgets")


def test_svg_icon_title_is_not_the_page_title():
    # crawler-test.com/titles/svg_title: the page has no <title> in <head>,
    # only an icon's <title>Back Button</title>, which was reported as
    # the page title.
    html = (
        "<html><head></head><body>"
        "<svg><title>Back Button</title><path d='M0 0'/></svg>"
        "<h1>Page</h1></body></html>"
    )

    result = analyze_metadata(html)

    assert result["title"]["reason"] == "MISSING"
    assert result["title"]["length"] == 0
