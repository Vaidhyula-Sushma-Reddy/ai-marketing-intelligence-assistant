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