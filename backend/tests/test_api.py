import pytest
from fastapi.testclient import TestClient

from backend.app import main


client = TestClient(main.app)


def test_invalid_url_returns_422():
    response = client.post("/audit/crawl", json={"url": "not-a-valid-url"})

    assert response.status_code == 422


def test_missing_url_returns_422():
    response = client.post("/audit/crawl", json={})

    assert response.status_code == 422


def test_private_address_returns_400():
    # Regression: this used to return a misleading 502 "could not crawl".
    # The real check runs here (no mocking): 127.0.0.1 needs no DNS lookup.
    response = client.post("/audit/crawl", json={"url": "http://127.0.0.1:8000/"})

    assert response.status_code == 400
    assert "not allowed" in response.json()["detail"]


def test_valid_url_returns_full_audit_json(monkeypatch):
    # Valid input, end to end through the endpoint, with the network faked:
    # the crawler result is fixed so score and actions can be checked exactly.
    page = {
        "url": "https://shop.example/",
        "status_code": 200,
        "metadata": {
            "title": {"value": "Short", "present": True, "length": 5, "status": "FAIL", "reason": "TOO_SHORT"},
            "meta_description": {"value": None, "present": False, "length": 0, "status": "FAIL", "reason": "MISSING"},
        },
        "headings": {"h1_count": 1, "status": "PASS", "reason": "OK"},
        "images": {"total_images": 0, "missing_alt": 0, "alt_coverage_percentage": 100.0},
        "indexability": {"noindex": False},
    }

    async def fake_crawl(url, max_pages, **options):
        return {
            "starting_url": url, "pages_crawled": 1, "max_pages": max_pages,
            "pages": [page],
            "broken_links": [{"url": "https://shop.example/gone", "source_page": "https://shop.example/", "status_code": 404}],
            "unverified_links": [], "errors": [], "unique_links_checked": 1,
        }

    monkeypatch.setattr(main, "validate_public_url", lambda url: None)
    monkeypatch.setattr(main, "crawl_website", fake_crawl)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.setattr(main, "load_dotenv", lambda: None)

    response = client.post("/audit/crawl", json={"url": "https://shop.example"})
    data = response.json()

    assert response.status_code == 200
    # metadata 0 + broken links 0 + headings 20 + images 20 + indexability 20
    assert data["seo_score"]["overall_score"] == 60
    assert [f["id"] for f in data["findings"]] == ["broken_links", "meta_missing", "title_too_short"]
    assert data["ai_recommendations"]["source"] == "rule_based"
    assert data["ai_recommendations"]["recommendations"][0]["finding_id"] == "broken_links"


def test_web_page_is_served():
    response = client.get("/ui/")

    assert response.status_code == 200
    assert "AI Marketing Intelligence Assistant" in response.text


def read_events(response_text):
    """Parse Server-Sent Events text into a list of (event, data) pairs."""
    import json

    events = []
    for block in response_text.strip().split("\n\n"):
        lines = dict(line.split(": ", 1) for line in block.splitlines())
        events.append((lines["event"], json.loads(lines["data"])))
    return events


def test_stream_sends_progress_then_the_same_result(monkeypatch):
    page = {
        "url": "https://shop.example/",
        "metadata": {
            "title": {"status": "PASS", "reason": "OK"},
            "meta_description": {"status": "PASS", "reason": "OK"},
        },
        "headings": {"status": "PASS", "reason": "OK"},
        "images": {"total_images": 0, "missing_alt": 0, "alt_coverage_percentage": 100.0},
        "indexability": {"noindex": False},
    }

    async def fake_crawl(url, max_pages, on_progress=None, **options):
        await on_progress({"stage": "crawling", "url": url, "pages_done": 0, "max_pages": max_pages})
        return {"pages": [page], "broken_links": [], "unverified_links": [], "errors": []}

    monkeypatch.setattr(main, "validate_public_url", lambda url: None)
    monkeypatch.setattr(main, "crawl_website", fake_crawl)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)

    with client.stream("POST", "/audit/stream", json={"url": "https://shop.example"}) as response:
        assert response.status_code == 200
        assert response.headers["content-type"].startswith("text/event-stream")
        events = read_events(response.read().decode())

    kinds = [kind for kind, _ in events]
    stages = [data["stage"] for kind, data in events if kind == "progress"]

    assert kinds[-1] == "result"
    assert stages == ["crawling", "scoring", "writing_actions"]
    assert events[-1][1]["seo_score"]["overall_score"] == 100


def test_stream_reports_crawl_failure_as_error_event(monkeypatch):
    async def failing_crawl(url, max_pages, **options):
        return {"pages": [], "broken_links": [], "unverified_links": [],
                "errors": [{"error": "connection refused"}]}

    monkeypatch.setattr(main, "validate_public_url", lambda url: None)
    monkeypatch.setattr(main, "crawl_website", failing_crawl)

    with client.stream("POST", "/audit/stream", json={"url": "https://shop.example"}) as response:
        events = read_events(response.read().decode())

    assert events[-1][0] == "error"
    assert events[-1][1]["status"] == 502
    assert "connection refused" in events[-1][1]["detail"]


def test_stream_rejects_bad_input_before_streaming():
    assert client.post("/audit/stream", json={"url": "not-a-url"}).status_code == 422
    assert client.post("/audit/stream", json={"url": "http://127.0.0.1:8000/"}).status_code == 400


@pytest.mark.parametrize("value, expected", [
    (None, 120.0),       # unset: the default 120 seconds
    ("", 120.0),
    ("90", 90.0),
    ("0", None),         # zero or negative: no time limit
    ("ten", 120.0),      # not a number: ignored, default used
])
def test_audit_time_budget_setting(monkeypatch, value, expected):
    if value is None:
        monkeypatch.delenv("AUDIT_TIME_BUDGET", raising=False)
    else:
        monkeypatch.setenv("AUDIT_TIME_BUDGET", value)

    assert main.audit_time_budget() == expected


def test_expired_certificate_is_explained_in_plain_words():
    # info.cern.ch showed only "[SSL: CERTIFICATE_VERIFY_FAILED] certificate
    # verify failed: certificate has expired (_ssl.c:1000)".
    raw = "[SSL: CERTIFICATE_VERIFY_FAILED] certificate verify failed: certificate has expired (_ssl.c:1000)"

    message = main.explain_crawl_error(raw)

    assert message.startswith("its HTTPS certificate has expired")
    assert "http://" in message
    assert raw in message                     # the technical detail is kept
    assert main.explain_crawl_error("Connection refused") == "Connection refused"
