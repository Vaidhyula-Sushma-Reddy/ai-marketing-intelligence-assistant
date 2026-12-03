import asyncio
import os
import json
import logging
from pathlib import Path

import httpx
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from fastapi.staticfiles import StaticFiles
from dotenv import load_dotenv

from backend.app.schemas.url_schema import AuditRequest
from backend.app.crawler.fetcher import fetch_page, validate_public_url
from backend.app.crawler.site_crawler import crawl_website
from backend.app.scoring.score_calculator import calculate_seo_score
from backend.app.scoring.findings import build_findings
from backend.app.ai.recommendations import (
    generate_recommendations,
    create_fallback_recommendations
)

# Load environment variables
load_dotenv()

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")

logger = logging.getLogger(__name__)

FRONTEND_DIR = Path(__file__).resolve().parents[2] / "frontend"

# Create FastAPI application
app = FastAPI(
    title="AI Marketing Intelligence Assistant",
    description="An API that crawls websites and checks important SEO metrics.",
    version="1.0.0"
)

# Enable CORS for frontend
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://127.0.0.1:5500",
        "http://localhost:5500"
    ],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


# Home endpoint
@app.get("/")
def home():
    return {
        "message": "Welcome to AI Marketing Intelligence Assistant!",
        "status": "running",
        "web_page": "/ui/",
        "api_docs": "/docs"
    }


# Health endpoint
@app.get("/health")
def health_check():
    return {
        "status": "healthy"
    }


# Validate URL endpoint
@app.post("/audit/validate")
def validate_url(request: AuditRequest):
    return {
        "message": "URL is valid!",
        "url": str(request.url)
    }


# Fetch website endpoint
@app.post("/audit/fetch")
async def fetch_website(request: AuditRequest):
    try:
        result = await fetch_page(str(request.url))

        return {
            "message": "Website fetched successfully!",
            "url": result["url"],
            "status_code": result["status_code"],
            "html_length": len(result["html"]),
            "html_preview": result["html"][:500]
        }

    except ValueError as error:
        raise HTTPException(
            status_code=400,
            detail=str(error)
        )

    except httpx.HTTPError as error:
        raise HTTPException(
            status_code=502,
            detail=f"Could not fetch website: {str(error)}"
        )


# Audit settings. An audit ends as soon as its work is done; these are
# upper limits, so small sites finish in seconds.
DEFAULT_TIME_BUDGET = 120.0   # seconds; AUDIT_TIME_BUDGET overrides, 0 = no limit
MAX_PAGES = 100               # pages audited at most
BASE_PAGES = 20               # pages crawled first, before link checks start


def audit_time_budget():
    """
    Seconds an audit may take: AUDIT_TIME_BUDGET from the environment, or
    120 by default. 0 (or less) = no time limit, for slow networks where a
    complete audit matters more than waiting.
    """

    value = os.getenv("AUDIT_TIME_BUDGET", "").strip()

    if not value:
        return DEFAULT_TIME_BUDGET

    try:
        seconds = float(value)
    except ValueError:
        logger.warning("Ignoring AUDIT_TIME_BUDGET=%r: not a number", value)
        return DEFAULT_TIME_BUDGET

    return seconds if seconds > 0 else None


def explain_crawl_error(error_text):
    """
    Put common connection errors in plain words, keeping the technical
    message after them. (info.cern.ch: "[SSL: CERTIFICATE_VERIFY_FAILED]
    certificate verify failed: certificate has expired".)
    """

    if "CERTIFICATE_VERIFY_FAILED" in error_text:
        problem = (
            "its HTTPS certificate has expired"
            if "expired" in error_text
            else "its HTTPS certificate could not be verified"
        )
        return (
            f"{problem}, so a secure connection is not possible (browsers show "
            f"a security warning for it too). If the site also works over "
            f"http://, try that address. Details: {error_text}"
        )

    return error_text


async def run_audit(url: str, progress=None):
    """
    The whole audit, shared by /audit/crawl (one JSON answer) and
    /audit/stream (live progress, then the same JSON).
    progress: optional async function called with progress events.
    Raises HTTPException with the right status code on failure.
    """

    async def report(event):
        if progress is not None:
            await progress(event)

    try:
        # Step 0: Reject private/blocked addresses up front with a clear 400.
        # (Inside the crawler this error was swallowed per page and the user
        # got a misleading 502 "could not crawl".)
        await asyncio.to_thread(validate_public_url, url)

        # Step 1: Crawl website. The crawler stops after the time budget
        # (120 s by default) and returns partial results. The wait_for is only
        # a safety net, a minute beyond the budget; no budget, no net.
        budget = audit_time_budget()

        result = await asyncio.wait_for(
            crawl_website(
                url,
                max_pages=MAX_PAGES,
                base_pages=BASE_PAGES,
                time_budget=budget,
                on_progress=progress
            ),
            timeout=None if budget is None else budget + 60
        )

        # Step 2: Check whether any pages were crawled
        if not result["pages"]:
            reason = (
                explain_crawl_error(result["errors"][0]["error"])
                if result["errors"] else "no HTML pages found"
            )
            raise HTTPException(
                status_code=502,
                detail=f"Could not crawl this website: {reason}"
            )

        # Step 3: Calculate SEO score
        await report({"stage": "scoring"})

        score = calculate_seo_score(
            result["pages"],
            result["broken_links"]
        )

        result["seo_score"] = score

        # Step 4: Group problems by issue (crawler data only)
        findings = build_findings(
            result["pages"],
            result["broken_links"]
        )

        result["findings"] = findings

        # Step 5: LLM turns the findings into a short action list
        await report({"stage": "writing_actions"})

        try:
            ai_result = await asyncio.wait_for(
                generate_recommendations(findings),
                timeout=30
            )

        except asyncio.TimeoutError:
            ai_result = create_fallback_recommendations(
                findings, "Gemini timed out"
            )

        result["ai_recommendations"] = ai_result

        return result

    except HTTPException:
        raise

    except ValueError as error:
        raise HTTPException(
            status_code=400,
            detail=str(error)
        )

    except asyncio.TimeoutError:
        raise HTTPException(
            status_code=504,
            detail="Website crawling took too long. Please try again."
        )

    except httpx.HTTPError as error:
        raise HTTPException(
            status_code=502,
            detail=f"Website request failed: {str(error)}"
        )

    except Exception:
        # Log the details for the developer; don't show internal error
        # messages (file paths, library internals) to API users.
        logger.exception("Unexpected error during audit")
        raise HTTPException(
            status_code=500,
            detail="SEO audit failed because of an unexpected error. Please try again."
        )


# Complete SEO audit endpoint: one JSON answer when the audit is finished.
@app.post("/audit/crawl")
async def crawl_website_api(request: AuditRequest):
    return await run_audit(str(request.url))


# Same audit, streamed as Server-Sent Events, so the web page can show what
# is happening during the seconds (up to 120 by default) an audit takes:
#   event: progress  {"stage": "crawling", "url": ..., "pages_done": 4, "max_pages": 100}
#   event: progress  {"stage": "page_done", "page": {...}, "pages_crawled": 5}
#   event: progress  {"stage": "pages_done", "pages": [...], "pages_crawled": 100}
#   event: progress  {"stage": "checking_links", "checked": 376, "total": 5150}
#   event: progress  {"stage": "rechecking_links" | "scoring" | "writing_actions"}
#   event: result    the same JSON as /audit/crawl
#   event: error     {"status": 502, "detail": "..."}
# Only progress is streamed. The LLM's action list is sent inside the final
# result, AFTER it has been validated against the crawler's findings.
@app.post("/audit/stream")
async def stream_audit_api(request: AuditRequest):
    url = str(request.url)

    # Blocked addresses get a normal 400 before any streaming starts.
    try:
        await asyncio.to_thread(validate_public_url, url)
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))

    queue = asyncio.Queue()

    async def on_progress(event):
        await queue.put(("progress", event))

    async def audit_worker():
        try:
            await queue.put(("result", await run_audit(url, on_progress)))
        except HTTPException as error:
            await queue.put(("error", {"status": error.status_code, "detail": error.detail}))

    async def events():
        worker = asyncio.create_task(audit_worker())

        try:
            while True:
                kind, data = await queue.get()
                yield f"event: {kind}\ndata: {json.dumps(data)}\n\n"

                if kind != "progress":
                    break

        finally:
            # The browser closed the connection (or we finished): stop the audit.
            worker.cancel()

    return StreamingResponse(
        events(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


# Serve the web page from the same server: one command runs everything,
# and the page calls the API on the same origin (no CORS needed).
app.mount("/ui", StaticFiles(directory=FRONTEND_DIR, html=True), name="ui")
