from bs4 import BeautifulSoup


# A page with less visible text than this MAY have its content added by
# JavaScript. Little text alone is not enough: many real pages are short.
MIN_VISIBLE_TEXT = 200

# Almost no text at all, on a page with scripts: the content must come
# from JavaScript (worker-pay-book.vercel.app had 0 characters).
NEARLY_EMPTY_TEXT = 50

# This much inline script on a short page usually holds the page's data,
# which JavaScript then turns into content (YouTube, Next.js, the JS
# version of quotes.toscrape.com). A tag-manager snippet is about 400.
INLINE_SCRIPT_DATA = 2000

# Elements that JavaScript frameworks fill in: React (#root), Vue (#app),
# Next.js (#__next), Nuxt (#__nuxt), Angular (<app-root>).
APP_ROOT_IDS = {"root", "app", "__next", "__nuxt", "svelte", "q-app"}


def analyze_content(html: str):
    """
    Does the HTML the server sends contain the page's content?

    This crawler (like many AI search crawlers) does not run JavaScript.
    If a page builds its content with JavaScript, the HTML is nearly empty:
    the other checks on that page (missing H1, no images...) may then
    describe the empty shell rather than what visitors see.
    """

    soup = BeautifulSoup(html, "html.parser")

    scripts = soup.find_all("script")
    script_count = len(scripts)

    # Inline code (not <script src>), but not JSON-LD structured data,
    # which describes the page for search engines and builds nothing.
    inline_script_chars = sum(
        len(script.get_text())
        for script in scripts
        if not script.get("src") and (script.get("type") or "").lower() != "application/ld+json"
    )

    # Not visible content. <noscript> is removed too: its usual text is
    # "Please enable JavaScript", which is not the page's content.
    for tag in soup(["script", "style", "noscript", "template", "svg"]):
        tag.decompose()

    body = soup.body or soup
    text = " ".join(body.get_text(" ").split())

    empty_app_root = any(
        not element.get_text(strip=True)
        for element in body.find_all(
            lambda tag: tag.name == "app-root" or tag.get("id") in APP_ROOT_IDS
        )
    )

    # Short page + scripts is not enough: crawler-test.com has hundreds of
    # short, plain HTML pages with only a tag-manager script. Also require
    # a sign that JavaScript builds the content.
    likely_needs_javascript = (
        script_count > 0
        and len(text) < MIN_VISIBLE_TEXT
        and (
            len(text) < NEARLY_EMPTY_TEXT
            or empty_app_root
            or inline_script_chars >= INLINE_SCRIPT_DATA
        )
    )

    return {
        "visible_text_length": len(text),
        "word_count": len(text.split()),
        "script_count": script_count,
        "likely_needs_javascript": likely_needs_javascript,
    }
