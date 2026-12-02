from bs4 import BeautifulSoup


# Fewer visible characters than this, on a page that has scripts, means the
# real content is probably added by JavaScript in the browser.
MIN_VISIBLE_TEXT = 200


def analyze_content(html: str):
    """
    Does the HTML the server sends contain the page's content?

    This crawler (like many AI search crawlers) does not run JavaScript.
    If a page builds its content with JavaScript, the HTML is nearly empty:
    the other checks on that page (missing H1, no images...) may then
    describe the empty shell rather than what visitors see.
    """

    soup = BeautifulSoup(html, "html.parser")

    script_count = len(soup.find_all("script"))

    # Not visible content. <noscript> is removed too: its usual text is
    # "Please enable JavaScript", which is not the page's content.
    for tag in soup(["script", "style", "noscript", "template", "svg"]):
        tag.decompose()

    body = soup.body or soup
    text = " ".join(body.get_text(" ").split())

    return {
        "visible_text_length": len(text),
        "word_count": len(text.split()),
        "script_count": script_count,
        "likely_needs_javascript": len(text) < MIN_VISIBLE_TEXT and script_count > 0,
    }
