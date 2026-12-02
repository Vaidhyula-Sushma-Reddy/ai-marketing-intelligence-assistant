# AI Marketing Intelligence Assistant

A small app for a marketing team: enter a website URL, and it crawls the site,
reports five SEO metrics per page, gives an overall SEO score, and uses an LLM
to turn the findings into a short, prioritised action list for this week.

All metric values and the score come from the crawler. The LLM only orders the
findings and writes the action text (see [DECISIONS.md](DECISIONS.md)).

- Results for the site I chose: [RESULTS.md](RESULTS.md)
- Assumptions and open questions: [DECISIONS.md](DECISIONS.md)
- How I used AI tools: [AI_USAGE.md](AI_USAGE.md)

## Setup

Requires Python 3.10+ (tested on 3.10 and 3.12, Linux).

```bash
git clone <this-repo-url>
cd ai-marketing-intelligence-assistant
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env        # then put your Gemini API key in .env
```

`GEMINI_API_KEY` is optional. Without it (or if Gemini fails), the app still
works and uses a rule-based action list; the response says which was used and why.

**Behind a proxy:** the app uses the standard `HTTPS_PROXY` / `HTTP_PROXY`
environment variables for both crawling and Gemini. If your proxy needs a login,
include it in those variables, or requests fail with `407 Proxy Authentication Required`.

## Run the app

```bash
uvicorn backend.app.main:app --reload
```

- Web page: http://127.0.0.1:8000/ui/
- API docs (interactive): http://127.0.0.1:8000/docs

### API

`POST /audit/crawl` with `{"url": "https://example.com"}`

```bash
curl -s -X POST http://127.0.0.1:8000/audit/crawl \
  -H "Content-Type: application/json" \
  -d '{"url": "https://basecamp.com"}'
```

Response (shortened):

```json
{
  "pages_crawled": 20,
  "stopped_early": false,
  "seo_score": {"overall_score": 87, "grade": "Good", "metric_scores": {"metadata": 7, "broken_links": 20, "headings": 20, "image_alt": 20, "indexability": 20}},
  "pages": [{"url": "...", "metadata": {"title": {"value": "...", "present": true, "length": 8, "status": "FAIL", "reason": "TOO_SHORT"}, "meta_description": {...}}, "headings": {...}, "images": {...}, "indexability": {...}, "content": {...}}],
  "broken_links": [{"url": "...", "source_page": "...", "status_code": 404}],
  "unverified_links": [{"url": "...", "source_page": "...", "reason": "Rate limited by the website (HTTP 429)"}],
  "duplicates_skipped": [{"url": "...", "canonical_url": "..."}],
  "findings": [{"id": "meta_too_long", "priority": "MEDIUM", "issue": "...", "page_count": 10, "pages": ["..."]}],
  "ai_recommendations": {"source": "gemini", "recommendations": [{"finding_id": "...", "priority": "...", "issue": "...", "pages": ["..."], "action": "..."}]}
}
```

| Request | Response |
|---|---|
| Valid public URL | `200` with the audit JSON |
| Not a URL, missing `url`, or not http/https | `422` with the validation message |
| Private or local address (e.g. `127.0.0.1`) | `400` "Private or restricted website addresses are not allowed." |
| Site unreachable / no HTML pages | `502` with the reason |
| Safety-net timeout (normally not reached) | `504` |

## Run the tests

```bash
pytest
```

69 tests, all offline: a fake website is served through `httpx.MockTransport`,
so results are the same every run. They cover valid input (a full audit through
the real endpoint), invalid input (422/400), and edge cases: exact pass-rule
boundaries (29/30/60/61 and 69/70/160/161 characters), redirects (including to
another domain), canonical duplicates and tracking links, HTTP 429, JavaScript-only
pages, empty H1s, slow links and the time budget, and an LLM answer that tries
to invent an issue or a page.

## Architecture

```
web page (frontend/, served at /ui/)
        |
        v
POST /audit/crawl  (backend/app/main.py)
  1. validate URL (public http/https only)
  2. crawl_website  (crawler/site_crawler.py)
        - fetcher.py       one HTTP client: User-Agent, redirect + private-IP checks
        - link_checker.py  status of every internal link (5 s each, shared cache)
        - analyzers/       per page: metadata, headings, images, indexability, content
        Up to 20 pages, links in page order, 60 s time budget (partial results after that)
  3. score_calculator.py   overall score from the 5 metrics (crawler data only)
  4. findings.py           group problems by issue, sorted by priority
  5. ai/recommendations.py Gemini picks and words up to 5 actions;
                           priority, issue and pages are copied from the findings
        |
        v
JSON response
```

Stack: Python, FastAPI, httpx, BeautifulSoup, Gemini (`gemini-3.5-flash-lite`,
free tier). No database: each audit is computed fresh.

## Project structure

```
backend/app/
  main.py                  API endpoint, error handling, serves the web page
  crawler/                 fetcher, site crawler, link checker
  analyzers/               one file per metric (+ content/JavaScript check)
  scoring/                 score calculator, findings
  ai/recommendations.py    LLM prompt, validation, rule-based fallback
backend/tests/             69 automated tests (conftest.py has the fake website)
frontend/                  index.html, app.js, style.css
```

## Known limitations

- Pages built with JavaScript are read as the server sends them (no browser).
  They are flagged with a warning, but their other results may describe an empty page.
- 20 pages and 60 seconds per audit; links found on those pages are all checked.
- `robots.txt` is not read.
