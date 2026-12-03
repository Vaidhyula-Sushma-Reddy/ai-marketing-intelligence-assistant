# AI Marketing Intelligence Assistant

AI Marketing Intelligence Assistant is a web application for marketing teams that audits how well a product website is set up for search. The user enters a website URL, the app crawls the site, reports five SEO metrics for every page, calculates an overall SEO score, and uses an LLM (Google Gemini) to turn the findings into a short, prioritised action list a marketer can act on this week.

All metric values and the score are calculated by the crawler. The LLM only orders the findings and writes the action text; it cannot change any number, page or score.

Related documents:

- [RESULTS.md](RESULTS.md): the website I audited (basecamp.com), why I chose it, and the full report
- [DECISIONS.md](DECISIONS.md): assumptions, unclear parts of the brief, and choices to revisit
- [AI_USAGE.md](AI_USAGE.md): how I used AI tools, where they were wrong, and how I caught it
- [CHALLENGES.md](CHALLENGES.md): most prominent problems i faced while doing this project
## Features

- Crawls up to 20 pages of a website, following links in the order they appear on the page (navigation first)
- Checks every page for five SEO metrics: title and meta description, broken internal links, H1 heading, image ALT text, and indexability
- Shows the title and meta description text, their lengths, and the reason they fail (MISSING, TOO_SHORT, TOO_LONG)
- Lists every broken internal link (HTTP 4xx/5xx) with the page it was found on
- Calculates an overall SEO score out of 100 with a per-metric breakdown and a grade
- Uses Gemini to create a prioritised action list of at most 5 items, grouped by issue
- Falls back to a rule-based action list if Gemini is unavailable, and says why
- Flags pages whose content only appears with JavaScript (an AI-search signal: many AI crawlers do not run JavaScript)
- Skips duplicate pages (same canonical URL, or tracking parameters such as `utm_source`)
- Returns partial results instead of failing when a site is slow (60-second time budget)
- Treats rate-limited links (HTTP 429) and timeouts as "could not be checked", not as broken
- REST API that returns the full audit as structured JSON, with clear error responses
- Simple web page served by the same server
- 69 automated tests that run offline

## Technologies Used

| Component | Technology |
|---|---|
| Programming language | Python 3.10+ |
| Backend framework | FastAPI |
| Web server | Uvicorn |
| HTTP client (crawling, link checks, Gemini) | httpx |
| HTML parsing | BeautifulSoup4 |
| Request validation | Pydantic |
| LLM | Google Gemini (`gemini-3.5-flash-lite`, free tier) |
| Configuration | python-dotenv (`.env` file) |
| Frontend | HTML, CSS, JavaScript |
| Testing | pytest, FastAPI TestClient, httpx MockTransport |
| Database | None (each audit is computed fresh) |

## Project Architecture

The application is organised in layers:

1. **Interface layer:** a web page (`frontend/`) served at `/ui/`, and the REST API (`backend/app/main.py`)
2. **Validation layer:** checks the URL is a valid public http/https address (`schemas/url_schema.py`, `crawler/fetcher.py`)
3. **Crawler layer:** fetches pages and checks links (`crawler/site_crawler.py`, `crawler/fetcher.py`, `crawler/link_checker.py`)
4. **Analysis layer:** one analyzer per metric, run on each page's HTML (`analyzers/`)
5. **Scoring layer:** overall score and grouped findings, from crawler data only (`scoring/score_calculator.py`, `scoring/findings.py`)
6. **AI layer:** Gemini turns the findings into a weekly action list; its answer is validated (`ai/recommendations.py`)

### Application Flow

User enters a website URL on the web page (or calls the API)

↓

FastAPI validates the URL (public http/https address only)

↓

Crawler fetches the first page and follows redirects

↓

Analyzers check the page: title and meta, H1, images, indexability, JavaScript content

↓

Link checker requests every internal link on the page and records broken ones

↓

Working HTML links are queued; the crawler repeats until 20 pages or 60 seconds

↓

Score calculator computes the overall score from the five metrics

↓

Findings groups problems by issue and sorts them by priority

↓

Gemini orders the findings and writes one action for each (at most 5)

↓

Audit is returned as JSON and shown on the web page

## SEO Metrics and Scoring

| Metric | Why it matters to the business | How it is measured | Good / bad |
|---|---|---|---|
| Title and meta description (mandatory) | They are the headline and text people see in Google results; they decide whether someone clicks. | `<title>` in `<head>` and `<meta name="description">`; characters counted after collapsing spaces and line breaks. | Good: title 30–60 characters, description 70–160. Bad: missing, too short or too long. |
| Broken internal links (mandatory) | A broken link loses the visitor and wastes the search engine's crawl on dead pages. | Every internal link on the crawled pages is requested (redirects followed, 5-second timeout). | Good: zero 4xx/5xx. 429 and timeouts are "unverified", not broken. |
| Indexability | A page with `noindex` cannot appear in search at all, so all other SEO work on it is wasted. | `noindex` or `none` in `<meta name="robots">` or `<meta name="googlebot">`, or in the X-Robots-Tag header. | Good: no noindex on pages meant to be found. Bad: noindex on a page that should rank. |
| H1 heading | The H1 tells visitors and search engines what the page is about. | `<h1>` tags that contain text (or an image with ALT text). | Good: exactly one non-empty H1. Bad: none, empty, or more than one. |
| Image ALT text | Brings image-search traffic, helps search engines and AI understand images, and is an accessibility requirement. | `<img>` tags without an `alt` attribute. `alt=""` counts as a decorative image (the Lighthouse/axe rule). | Good: no images missing ALT text. |

### Why these three metrics

The brief asks for the three metrics that matter most to a marketing team. I chose
them in order of what blocks results first: can the page be found at all, then is it
understood, then is every part of it usable.

**1. Indexability: can the page appear in search at all?**
- *Why it matters:* a page with `noindex` is removed from Google, and from AI search
  tools that rely on search indexes. Every other SEO fix on that page is wasted, and a
  `noindex` left over from a staging site can silently hide a product page.
- *How I measure it:* the page is blocked if `noindex` or `none` appears in
  `<meta name="robots">`, in `<meta name="googlebot">`, or in the `X-Robots-Tag` HTTP header.
- *Good:* no `noindex` on pages meant to be found. *Bad:* `noindex` on any page that
  should bring visitors (product, pricing, features).

**2. H1 heading: is it clear what the page is about?**
- *Why it matters:* the H1 is the page's main headline. Search engines and AI answer
  engines use it to understand the topic, and visitors use it to confirm they landed
  on the right page.
- *How I measure it:* count the `<h1>` tags that contain text (or an image with ALT
  text, such as a logo used as the heading).
- *Good:* exactly one non-empty H1. *Bad:* none, an empty `<h1></h1>`, or several
  (the main topic becomes unclear).

**3. Image ALT text: are product images usable by search engines and every visitor?**
- *Why it matters:* ALT text is how search engines, AI tools and screen readers
  understand an image. It brings image-search traffic, and accessibility is a legal
  requirement in many places, so missing ALT text is also a brand risk.
- *How I measure it:* `<img>` tags with no `alt` attribute. `alt=""` is the correct
  way to mark a decorative image, so it is not counted as missing.
- *Good:* no images missing ALT text. *Bad:* any image without an `alt` attribute;
  the score uses the share of images covered.

**Metrics I considered but did not choose**
- *Page speed / Core Web Vitals:* important, but needs a real browser and gives
  unstable numbers on a shared or proxied network, so it would not be reliable here.
- *Mobile-friendliness:* also needs a browser to render the page.
- *Structured data (schema.org):* useful for rich results and AI search; it is my
  first candidate for a sixth metric. Instead, the app flags pages whose content only
  appears with JavaScript, which many AI crawlers cannot see (reported, not scored).

### Overall Score Calculation

Each metric is worth 20 points, for a total of 100.

```text
metadata      = (pages where title AND meta description pass) / total pages × 20
broken_links  = 20 if there are no broken links, otherwise 0
headings      = (pages with exactly one non-empty H1) / total pages × 20
coverage      = images with an alt attribute / images on the page × 100   (per page)
image_alt     = average coverage of pages that have images / 100 × 20
                (pages without images are left out; 20 if no page has images)
indexability  = (pages without noindex) / total pages × 20
overall score = metadata + broken_links + headings + image_alt + indexability
```

Grades: 90–100 Excellent, 75–89 Good, 50–74 Needs Improvement, below 50 Poor. If no page can be crawled, the score is 0 and the grade is N/A.

Example (basecamp.com, 20 pages): 7 + 20 + 20 + 20 + 20 = 87, Good. Unverified links, the JavaScript warning, skipped duplicates and canonical tags are reported but do not change the score.
## Project Structure

```text
ai-marketing-intelligence-assistant/
├── backend/
│   ├── app/
│   │   ├── main.py                      # API endpoints, error handling, serves the web page
│   │   ├── schemas/
│   │   │   └── url_schema.py            # request model (URL validation)
│   │   ├── crawler/
│   │   │   ├── fetcher.py               # HTTP client, User-Agent, private-address checks
│   │   │   ├── site_crawler.py          # crawl loop, duplicates, time budget
│   │   │   └── link_checker.py          # broken / unverified links
│   │   ├── analyzers/
│   │   │   ├── metadata_analyzer.py     # title and meta description
│   │   │   ├── heading_analyzer.py      # H1
│   │   │   ├── image_analyzer.py        # image ALT text
│   │   │   ├── indexability_analyzer.py # noindex, canonical
│   │   │   ├── content_analyzer.py      # JavaScript-only content
│   │   │   └── link_analyzer.py         # internal links, tracking parameters
│   │   ├── scoring/
│   │   │   ├── score_calculator.py      # overall score and grade
│   │   │   └── findings.py              # problems grouped by issue
│   │   └── ai/
│   │       └── recommendations.py       # Gemini prompt, validation, fallback
│   └── tests/                           # 69 automated tests (conftest.py = fake website)
├── frontend/
│   ├── index.html
│   ├── app.js
│   └── style.css
├── .env.example
├── pytest.ini
├── requirements.txt
├── README.md
├── RESULTS.md
├── DECISIONS.md
└── AI_USAGE.md
```

## Installation and Setup

### Quick start (one command, Linux / macOS)

```bash
git clone https://github.com/<your-username>/ai-marketing-intelligence-assistant.git
cd ai-marketing-intelligence-assistant
./run.sh          # sets everything up, asks for a Gemini key once, starts the app
./run.sh test     # runs the automated tests
```

The first run asks for a Gemini API key (free at https://aistudio.google.com/apikey).
Press Enter to skip: the app then uses a rule-based action list. The steps below do the
same thing by hand.

On Windows, follow the steps below, but activate the environment with
`venv\Scripts\activate` and copy the example file with `copy .env.example .env`.

### 1. Clone the repository

```bash
git clone https://github.com/<your-username>/ai-marketing-intelligence-assistant.git
cd ai-marketing-intelligence-assistant
```

### 2. Create a virtual environment

```bash
python3 -m venv venv
```

### 3. Activate the virtual environment

For Ubuntu/Linux:

```bash
source venv/bin/activate
```

### 4. Install dependencies

```bash
pip install -r requirements.txt
```

### 5. Configure the Gemini API key

Copy the example file and add your key (free from Google AI Studio):

```bash
cp .env.example .env
```

```env
GEMINI_API_KEY=your_gemini_api_key_here
```

Do not commit the `.env` file; it is already listed in `.gitignore`. The key is optional: without it, the app uses the rule-based action list.

### 6. Run the application

```bash
uvicorn backend.app.main:app --reload
```

Open the web page:

```text
http://127.0.0.1:8000/ui/
```

Interactive API documentation:

```text
http://127.0.0.1:8000/docs
```

## Example Websites to Audit

- `https://basecamp.com`: product marketing site with plain HTML pages (the site in RESULTS.md)
- `https://zerodha.com`: product site with plain HTML pages
- `https://youtube.com`: JavaScript-heavy site; shows duplicate handling, the JavaScript warning and partial results
- A single-page React app: shows the "content only appears with JavaScript" warning

## API Endpoints

| Method | Endpoint | Description |
|---|---|---|
| POST | `/audit/crawl` | Main endpoint: crawls the website and returns the full SEO audit as JSON |
| GET | `/ui/` | Web page |
| GET | `/docs` | Interactive API documentation (Swagger UI) |
| GET | `/` | Status message and links |
| GET | `/health` | Health check |
| POST | `/audit/validate` | Development helper: checks a URL is valid |
| POST | `/audit/fetch` | Development helper: fetches one page and shows the start of its HTML |

Example request:

```json
{
  "url": "https://basecamp.com"
}
```

Example response (shortened):

```json
{
  "pages_crawled": 20,
  "stopped_early": false,
  "seo_score": {
    "overall_score": 87,
    "grade": "Good",
    "metric_scores": {"metadata": 7, "broken_links": 20, "headings": 20, "image_alt": 20, "indexability": 20}
  },
  "pages": [
    {
      "url": "https://basecamp.com/pricing",
      "metadata": {
        "title": {"value": "Basecamp — Pricing", "present": true, "length": 18, "status": "FAIL", "reason": "TOO_SHORT"},
        "meta_description": {"value": "...", "present": true, "length": 128, "status": "PASS", "reason": "OK"}
      },
      "headings": {"h1_count": 1, "status": "PASS", "reason": "OK"},
      "images": {"missing_alt": 0, "alt_coverage_percentage": 100.0},
      "indexability": {"noindex": false, "canonical_present": true},
      "content": {"likely_needs_javascript": false}
    }
  ],
  "broken_links": [],
  "unverified_links": [],
  "duplicates_skipped": [],
  "findings": [
    {"id": "meta_too_long", "priority": "MEDIUM", "issue": "Meta descriptions longer than 160 characters", "page_count": 10, "pages": ["..."]}
  ],
  "ai_recommendations": {
    "source": "gemini",
    "recommendations": [
      {"finding_id": "meta_too_long", "priority": "MEDIUM", "issue": "...", "page_count": 10, "pages": ["..."], "action": "..."}
    ]
  }
}
```

Error responses:

| Request | Response |
|---|---|
| Not a URL, missing `url`, or not http/https | `422` with the validation message |
| Private or local address (for example `127.0.0.1`) | `400` "Private or restricted website addresses are not allowed." |
| Website unreachable or no HTML pages | `502` with the reason |
| Safety-net timeout (normally not reached) | `504` |

## Security and Validation

- Only `http` and `https` URLs are accepted
- Every request, including each redirect hop, is checked against private and local IP addresses, so the crawler cannot be used to reach internal systems
- Only pages that return HTML are analysed
- The crawler sends its own User-Agent (`AIMarketingSEOAuditBot/1.0`)
- Limits: 20 pages per audit, 60-second time budget, 5-second timeout per link, at most 10 link checks at a time
- The LLM's answer is validated: unknown or repeated findings are dropped, and priority, issue, pages and counts are always copied from the crawler's data
- The web page escapes all text from websites before displaying it (no HTML injection)
- The Gemini API key is read from `.env`, which is not committed

## Automated Testing

```bash
pytest
```

The tests run offline: `conftest.py` serves a fake website through `httpx.MockTransport`, so results are the same on every run. They cover:

- Valid input: a full audit through the real endpoint, and valid URL formats
- Invalid input: bad URL and missing URL (422), private address (400)
- Pass-rule boundaries: titles of 29/30/60/61 and descriptions of 69/70/160/161 characters
- Whitespace in titles, missing and empty tags
- Broken links (404, 500) with their source page; User-Agent on link checks; HTTP 429
- Redirects, including to another domain; the same page reached by a redirect
- Canonical duplicates and tracking parameters
- Empty, missing and multiple H1s; images with and without ALT text
- noindex in meta tags and the X-Robots-Tag header
- Pages whose content only appears with JavaScript
- Slow links, the time budget, and the retry pass for unchecked links
- Score calculation and grouped findings
- An LLM answer that tries to invent an issue or a page, and an LLM answer that is not JSON

**Current test result:** 77 passed

## Known Limitations

- Pages built with JavaScript are read as the server sends them (no browser); they are flagged with a warning, but their other results may describe an empty page
- At most 20 pages per audit; which pages are chosen depends on link order on the page
- Title and description checks look at length only, not at the quality of the text
- `robots.txt` is not read
- The score weights all five metrics equally
- No history: audits are not stored

## Future Improvements

- Render JavaScript pages with a headless browser
- Choose pages from `sitemap.xml` and across site sections
- Read and respect `robots.txt`
- Weight the score by business impact
- Store audits in a database to compare a site over time
- Check titles and descriptions for duplicates and broken placeholders
- Reject LLM actions whose text contains numbers other than the rule limits

## Author

Developed by Vaidhyula Sushma Reddy, final-year B.Tech Computer Science Engineering student at Rajiv Gandhi University of Knowledge Technologies (RGUKT), Basar, as part of the AI Marketing Intelligence Assistant assignment.

## Troubleshooting

1. If the web page does not show the latest changes, press **Ctrl + Shift + R** to reload it without the browser cache.
2. If you see a JSON message instead of the web page, open `http://127.0.0.1:8000/ui/` (with `/ui/` at the end).
3. If `pip install` fails with "externally-managed-environment", the virtual environment is not active: run `source venv/bin/activate`.
4. If audits or `pip` fail with `407 Proxy Authentication Required`, your network uses a proxy that needs a login: set `HTTP_PROXY` and `HTTPS_PROXY` (with your username and password) in the same terminal before starting the app.
5. If every website fails with "Could not find the website address", your network may not resolve website names directly (common behind a proxy). Try another network.

If the action list says "Rule-based fallback", the reason is shown next to it (for example, a missing API key or a failed Gemini request).

If an audit says it reached its time limit, the report covers only the pages it reached; links it had no time to check are listed under "Links that could not be checked".
