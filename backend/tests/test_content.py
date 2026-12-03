from backend.app.analyzers.content_analyzer import analyze_content
from backend.app.scoring.findings import build_findings


APP_SHELL = (
    '<html><head><title>App</title><script src="/bundle.js"></script></head>'
    '<body><div id="root"></div><noscript>Please enable JavaScript to use this app.</noscript></body></html>'
)

NORMAL_PAGE = (
    "<html><body><h1>Smart home hubs</h1><p>"
    + "Acme hubs connect your sensors, plugs and lights in one simple app. " * 5
    + "</p><script>analytics()</script></body></html>"
)


def test_javascript_app_shell_is_flagged():
    # Edge case seen on youtube.com: the HTML is an empty shell filled in
    # by JavaScript, so "missing H1" etc. describe the shell, not the page.
    result = analyze_content(APP_SHELL)

    assert result["likely_needs_javascript"] is True
    assert result["visible_text_length"] == 0   # <noscript> text is not content


def test_normal_page_with_scripts_is_not_flagged():
    assert analyze_content(NORMAL_PAGE)["likely_needs_javascript"] is False


def test_short_page_without_scripts_is_not_flagged():
    # Little text but no JavaScript: what we see is the real page.
    assert analyze_content("<html><body><h1>Hi</h1></body></html>")["likely_needs_javascript"] is False


def test_flagged_page_becomes_a_finding():
    page = {
        "url": "https://s.com/app",
        "metadata": {"title": {"reason": "OK"}, "meta_description": {"reason": "OK"}},
        "headings": {"reason": "OK"},
        "images": {"missing_alt": 0},
        "indexability": {"noindex": False},
        "content": analyze_content(APP_SHELL),
    }

    assert [f["id"] for f in build_findings([page], [])] == ["needs_javascript"]


def test_short_plain_page_with_only_a_tag_manager_is_not_flagged():
    # Seen on crawler-test.com: short, plain HTML test pages with only a
    # Google Tag Manager snippet were all flagged as JavaScript pages.
    page = (
        "<html><head><script>(function(w,d,s,l,i){w[l]=w[l]||[];"
        "w[l].push({'gtm.start':new Date().getTime()});})"
        "(window,document,'script','dataLayer','GTM-XXXX');</script></head>"
        "<body><a href='/'>Crawler Test two point oh!</a><h1>Duplicate title</h1>"
        "<p>NDi0wOkT20ZUeAnIVb66</p>"
        "<noscript><iframe src='https://www.googletagmanager.com/ns.html'></iframe></noscript>"
        "</body></html>"
    )

    assert analyze_content(page)["likely_needs_javascript"] is False


def test_short_page_whose_data_is_in_an_inline_script_is_flagged():
    # Like quotes.toscrape.com/js/: the quotes are a JavaScript array that
    # a script writes into the page, so the HTML has only the header.
    data = '{"text": "A quote that only JavaScript puts on the page.", "author": "Someone"},' * 40
    page = (
        "<html><body><h1>Quotes to Scrape</h1>"
        f"<script>var data = [{data}]; for (var q of data) document.write(q.text);</script>"
        "</body></html>"
    )

    assert analyze_content(page)["likely_needs_javascript"] is True
