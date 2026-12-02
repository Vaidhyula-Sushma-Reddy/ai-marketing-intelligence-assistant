from backend.app.analyzers.heading_analyzer import analyze_headings
from backend.app.analyzers.image_analyzer import analyze_images
from backend.app.analyzers.link_analyzer import extract_internal_links


def test_heading_analyzer():
    html = "<h1>Welcome</h1><h2>About Us</h2>"

    result = analyze_headings(html)

    assert result["h1_count"] == 1 if "h1_count" in result else result["heading_counts"]["h1"] == 1
    assert result["status"] == "PASS"


def test_image_analyzer():
    html = """
    <img src="one.jpg" alt="Running shoes">
    <img src="two.jpg">
    """

    result = analyze_images(html)

    assert result["total_images"] == 2
    assert result["missing_alt"] == 1
    assert result["alt_coverage_percentage"] == 50.0


def test_internal_link_extraction():
    html = """
    <a href="/about">About</a>
    <a href="https://google.com">Google</a>
    """

    links = extract_internal_links(html, "https://example.com")

    assert "https://example.com/about" in links
    assert not any("google.com" in link for link in links)