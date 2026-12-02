import asyncio
import logging
from pathlib import Path

import httpx
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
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


# Complete SEO audit endpoint
@app.post("/audit/crawl")
async def crawl_website_api(request: AuditRequest):

    try:
        # Step 0: Reject private/blocked addresses up front with a clear 400.
        # (Inside the crawler this error was swallowed per page and the user
        # got a misleading 502 "could not crawl".)
        await asyncio.to_thread(validate_public_url, str(request.url))

        # Step 1: Crawl website
        result = await asyncio.wait_for(
            crawl_website(
                str(request.url),
                max_pages=20,
                time_budget=60
            ),
            # Safety net only: the crawler itself stops after ~60 s and
            # returns partial results, so this should not normally fire.
            timeout=120
        )

        # Step 2: Check whether any pages were crawled
        if not result["pages"]:
            reason = (
                result["errors"][0]["error"] if result["errors"] else "no HTML pages found"
            )
            raise HTTPException(
                status_code=502,
                detail=f"Could not crawl this website: {reason}"
            )

        # Step 3: Calculate SEO score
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


# Serve the web page from the same server: one command runs everything,
# and the page calls the API on the same origin (no CORS needed).
app.mount("/ui", StaticFiles(directory=FRONTEND_DIR, html=True), name="ui")
