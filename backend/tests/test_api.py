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
