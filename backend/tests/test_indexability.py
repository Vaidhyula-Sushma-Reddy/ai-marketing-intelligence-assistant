import pytest

from backend.app.analyzers.indexability_analyzer import analyze_indexability


def page(meta_name="robots", content=None):
    meta = f'<meta name="{meta_name}" content="{content}">' if content else ""
    return f"<html><head>{meta}</head><body></body></html>"


@pytest.mark.parametrize("content", ["noindex", "NoIndex, follow", "none"])
def test_noindex_meta_variants(content):
    # Regression (bug #5): content="none" means noindex+nofollow but was missed.
    assert analyze_indexability(page(content=content))["noindex"] is True


def test_googlebot_meta_tag_counts():
    assert analyze_indexability(page(meta_name="googlebot", content="noindex"))["noindex"] is True


def test_x_robots_tag_header_counts():
    result = analyze_indexability(page(), headers={"X-Robots-Tag": "googlebot: noindex"})

    assert result["noindex"] is True
    assert result["noindex_source"] == "X-Robots-Tag header"


def test_indexable_page_passes():
    result = analyze_indexability(page(content="index, follow"), headers={})

    assert result["noindex"] is False
    assert result["status"] == "PASS"
