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
