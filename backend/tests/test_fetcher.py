import asyncio

import httpx
import pytest

from backend.app.crawler import fetcher
from backend.app.crawler.fetcher import fetch_page, make_client


def fetch(handler):
    async def run():
        async with make_client(transport=httpx.MockTransport(handler)) as client:
            return await fetch_page("https://shop.example/", client)
    return asyncio.run(run())


def test_normal_page_is_read(monkeypatch):
    page = "<html><head><title>Café prices</title></head></html>"

    result = fetch(lambda request: httpx.Response(
        200, content=page.encode("utf-8"),
        headers={"content-type": "text/html; charset=utf-8"}))

    assert result["html"] == page


def test_huge_page_is_rejected_without_reading_it_all(monkeypatch):
    # Security: a 300 MB page used to be read whole (~1 GB of memory).
    monkeypatch.setattr(fetcher, "MAX_PAGE_BYTES", 1024)
    chunks_sent = []

    async def endless():
        while True:
            chunks_sent.append(1)
            yield b"x" * 512

    with pytest.raises(ValueError, match="larger than"):
        fetch(lambda request: httpx.Response(
            200, content=endless(), headers={"content-type": "text/html"}))

    assert len(chunks_sent) <= 4      # stopped early, not an endless read


def test_non_html_is_rejected():
    with pytest.raises(ValueError, match="did not return HTML"):
        fetch(lambda request: httpx.Response(
            200, content=b"%PDF", headers={"content-type": "application/pdf"}))
