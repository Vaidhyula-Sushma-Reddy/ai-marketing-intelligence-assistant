"""
Shared test helpers: a fake website served through httpx.MockTransport,
so crawler and link-checker tests run offline and give the same result
every time.
"""

import asyncio

import httpx
import pytest

from backend.app.crawler import fetcher
from backend.app.crawler.fetcher import make_client


BASE = "https://shop.example"

GOOD_DESCRIPTION = (
    "Acme Widgets builds smart home sensors, plugs and hubs that work "
    "together. Shop the full range online today."
)


def html_page(title, body="", description=GOOD_DESCRIPTION, robots=None):
    head = f"<title>{title}</title>"
    if description:
        head += f'<meta name="description" content="{description}">'
    if robots:
        head += f'<meta name="robots" content="{robots}">'
    return f"<html><head>{head}</head><body>{body}</body></html>"


class FakeSite:
    """
    routes maps a path to one of:
      ("html", body_text)          -> 200 text/html
      ("status", code)             -> that status code
      ("redirect", "/new-path")    -> 301 to the new path (or a full URL)
      ("file", content_type)       -> 200 with a non-HTML content type
      ("slow", seconds)            -> 200 HTML page, after a delay
      ("timeout_once", None)       -> a timeout on the first request, then a page
      ("slow_html", (seconds, html)) -> that HTML page, after a delay
      ("slow_file", seconds)       -> a file download (not HTML), after a delay
    Every request is recorded in .requests so tests can inspect them.
    """

    def __init__(self, routes, blocked_agents=(), latency=0.0):
        self.routes = routes
        self.blocked_agents = blocked_agents
        # Seconds added to every answer, like a slow network or proxy.
        self.latency = latency
        self.requests = []

    def handler(self, request: httpx.Request):
        self.requests.append(request)

        if self.latency:
            async def answer_later():
                await asyncio.sleep(self.latency)
                answer = self.respond(request)
                return await answer if asyncio.iscoroutine(answer) else answer
            return answer_later()

        return self.respond(request)

    def respond(self, request: httpx.Request):
        agent = request.headers.get("user-agent", "")
        if any(agent.startswith(blocked) for blocked in self.blocked_agents):
            return httpx.Response(403, text="bots not allowed")

        kind, value = self.routes.get(request.url.path, ("status", 404))

        if kind == "html":
            return httpx.Response(
                200, text=value, headers={"content-type": "text/html; charset=utf-8"}
            )
        if kind == "redirect":
            location = value if value.startswith("http") else BASE + value
            return httpx.Response(301, headers={"location": location})
        if kind == "timeout_once":
            # MockTransport ignores timeouts, so raise one ourselves.
            if self.fetched_paths().count(request.url.path) == 1:
                raise httpx.ReadTimeout("timed out", request=request)
            return httpx.Response(200, text="ok now", headers={"content-type": "text/html"})
        if kind == "slow_html":
            delay, page = value
            async def page_later():
                await asyncio.sleep(delay)
                return httpx.Response(200, text=page, headers={"content-type": "text/html"})
            return page_later()
        if kind == "slow_file":
            async def file_later():
                await asyncio.sleep(value)
                return httpx.Response(200, content=b"data", headers={"content-type": "application/gzip"})
            return file_later()
        if kind == "slow":
            async def respond_later():
                await asyncio.sleep(value)
                return httpx.Response(200, text="slow", headers={"content-type": "text/html"})
            return respond_later()
        if kind == "file":
            return httpx.Response(200, content=b"data", headers={"content-type": value})
        return httpx.Response(value, text="error")

    def fetched_paths(self):
        return [request.url.path for request in self.requests]

    def client(self, timeout=10.0):
        # The real client config (User-Agent, redirects) with a fake network.
        return make_client(transport=httpx.MockTransport(self.handler))


@pytest.fixture(autouse=True)
def no_dns(monkeypatch):
    # The fake site has no real DNS; skip the public-IP check in these tests.
    # (test_api.py tests the check itself with a literal private IP.)
    monkeypatch.setattr(fetcher, "validate_public_url", lambda url: None)
