# AI Marketing Intelligence Assistant

AI Marketing Intelligence Assistant is a web application for marketing teams. It audits how well a
product website is set up for search:
1. The user enters a website URL.
2. The app crawls the site and reports five SEO metrics for every page, showing each page as soon as
   it is audited.
3. It calculates an overall SEO score.
4. An LLM (Google Gemini) turns the findings into a short, prioritised action list that a marketer
   can act on this week.

The crawler calculates every metric value and the score. The LLM only writes the action text: it
cannot change any number, page or score.

Related documents:

- [RESULTS.md](RESULTS.md): the main audit (basecamp.com), why I chose it, and audits of other sites
- [DECISIONS.md](DECISIONS.md): assumptions, unclear parts of the brief, and choices to revisit
- [AI_USAGE.md](AI_USAGE.md): how I used AI tools, where they were wrong, and how I caught it
- [CHALLENGES.md](CHALLENGES.md): the most important problems I faced and how I fixed them

## Features

- **Adapts to the size of the website.** The first 20 pages are crawled before anything else
  starts. The crawl then continues to at most 100 pages, while links are checked in parallel. A
  small site finishes in seconds; a large one stops at 100 pages or 120 seconds.
- **Shows each page as soon as it is audited,** with live progress ("Checked 376 of 5,150 links
  found so far") and the action list typed out at the end.
- Checks every page for five SEO metrics: title and meta description, broken internal links, H1
  heading, image ALT text, and indexability.
- Shows the title and meta description text, their lengths, and why they fail (MISSING, TOO_SHORT,
  TOO_LONG).
- Lists every broken internal link (HTTP 4xx/5xx) with the page it was found on.
- Calculates an overall SEO score out of 100, with a per-metric breakdown and a grade.
- Puts the results in this order: score, action list, broken links, then page-by-page details.
- Says when the result covers only part of the site (page limit or time limit reached).
- Uses Gemini to create a prioritised action list of at most 5 items, grouped by issue. If Gemini
  is overloaded, it retries once.
- Falls back to a rule-based action list if Gemini is unavailable, and says why.
- Flags pages whose content only appears with JavaScript. This is an AI-search signal, because many
  AI crawlers do not run JavaScript.
- Audits each page once, even when it appears:
  - under a redirect;
  - with tracking parameters (`utm_source`);
  - under both `http://` and `https://`;
  - under another URL with the same canonical tag.
- Does not audit pages that a link redirects to on another website.
- Lists rate-limited links (HTTP 429), timeouts and redirect loops under "Could not be checked",
  not as broken.
- Provides a REST API that returns the full audit as JSON, a streaming endpoint for live progress,
  and clear error messages.
- Includes 110 automated tests that run offline.

## Technologies Used

| Component | Technology |
|---|---|
| Programming language | Python 3.10+ (tested on 3.11, 3.12 and 3.13) |
| Backend framework | FastAPI |
| Web server | Uvicorn |
| HTTP client (crawling, link checks, Gemini) | httpx (async) |
| HTML parsing | BeautifulSoup4 |
| Request validation | Pydantic |
| LLM | Google Gemini (`gemini-3.5-flash-lite`, free tier) |
| Live progress | Server-Sent Events |
| Configuration | python-dotenv (`.env` file) |
| Frontend | HTML, CSS, JavaScript |
| Testing | pytest, FastAPI TestClient, httpx MockTransport |
| Database | None (each audit is computed fresh) |

## Project Architecture

The application is organised in layers:

1. **Interface layer:** a web page (`frontend/`) served at `/ui/`, and the REST API (`backend/app/main.py`)
2. **Validation layer:** checks that the URL is a valid public http/https address (`schemas/url_schema.py`, `crawler/fetcher.py`)
3. **Crawler layer:** fetches pages and checks links (`crawler/site_crawler.py`, `crawler/fetcher.py`, `crawler/link_checker.py`)
4. **Analysis layer:** one analyzer per metric, run on each page's HTML (`analyzers/`)
5. **Scoring layer:** overall score and grouped findings, from crawler data only (`scoring/score_calculator.py`, `scoring/findings.py`)
6. **AI layer:** Gemini turns the findings into a weekly action list, and its answer is validated (`ai/recommendations.py`)

### Application Flow

User enters a website URL on the web page (or calls the API)

↓

FastAPI validates the URL (public http/https address only)

↓

The crawler audits the first 20 pages, up to 5 at a time, following links in page order (navigation first). Each page appears on screen when it is done.

↓

The crawl continues up to 100 pages, while 20 workers check every link found (page links before file downloads)

↓

It stops when there is nothing left, 100 pages are audited, or 120 seconds have passed

↓

Links that timed out are retried once; each link is classified as working, broken or could not be checked

↓

The score calculator computes the overall score from the five metrics

↓

Findings group problems by issue and sort them by priority

↓

Gemini writes one action for each of the top findings (at most 5)

↓

The audit is returned as JSON and shown on the web page

## SEO Metrics and Scoring

| Metric | Why it matters to the business | How it is measured | Good / bad |
|---|---|---|---|
| Title and meta description (mandatory) | They are the headline and text people see in Google results, and they decide whether someone clicks. | `<title>` (not an SVG icon's title) and `<meta name="description">`. Characters are counted after collapsing spaces and line breaks. | Good: title 30–60 characters, description 70–160. Bad: missing, too short or too long. |
| Broken internal links (mandatory) | A broken link loses the visitor and wastes the search engine's crawl on dead pages. | Every internal link on the audited pages is requested once (redirects followed, 5-second timeout). | Good: zero 4xx/5xx. 429, timeouts and redirect loops are "could not be checked", not broken. |
| Indexability | A page with `noindex` cannot appear in search at all, so all other SEO work on it is wasted. | `noindex` or `none` in `<meta name="robots">` or `<meta name="googlebot">`, or in the X-Robots-Tag header. | Good: no noindex on pages meant to be found. Bad: noindex on a page that should rank. |
| H1 heading | The H1 tells visitors and search engines what the page is about. | `<h1>` tags that contain text (or an image with ALT text). | Good: exactly one non-empty H1. Bad: none, empty, or more than one. |
| Image ALT text | It brings image-search traffic, helps search engines and AI understand images, and is an accessibility requirement. | `<img>` tags without an `alt` attribute. `alt=""` counts as a decorative image (the Lighthouse/axe rule). | Good: no images missing ALT text. |

### Why these three metrics

The brief asks for the three metrics that matter most to a marketing team. I chose them in the
order of what blocks results first: can the page be found at all, then is it understood, then is
every part of it usable.

**1. Indexability: can the page appear in search at all?**
- *Why it matters:* a page with `noindex` is removed from Google, and from the AI search tools that
  rely on search indexes. Every other SEO fix on that page is then wasted. A `noindex` left over
  from a staging site can silently hide a product page.
- *How I measure it:* the page is blocked if `noindex` or `none` appears in `<meta name="robots">`,
  in `<meta name="googlebot">`, or in the `X-Robots-Tag` HTTP header.
- *Good:* no `noindex` on pages meant to be found. *Bad:* `noindex` on any page that should bring
  visitors (product, pricing, features).

**2. H1 heading: is it clear what the page is about?**
- *Why it matters:* the H1 is the page's main headline. Search engines and AI answer engines use it
  to understand the topic, and visitors use it to confirm they are on the right page.
- *How I measure it:* I count the `<h1>` tags that contain text, or an image with ALT text such as
  a logo used as the heading.
- *Good:* exactly one non-empty H1. *Bad:* none, an empty `<h1></h1>`, or several, which makes
  the main topic unclear.

**3. Image ALT text: are product images usable by search engines and every visitor?**
- *Why it matters:* ALT text is how search engines, AI tools and screen readers understand an
  image. It brings image-search traffic. Accessibility is a legal requirement in many places, so
  missing ALT text is also a brand risk.
- *How I measure it:* `<img>` tags with no `alt` attribute. `alt=""` is the correct way to mark a
  decorative image, so it is not counted as missing.
- *Good:* no images missing ALT text. *Bad:* any image without an `alt` attribute. The score uses
  the share of images covered.

**Metrics I considered but did not choose**
- *Page speed / Core Web Vitals:* important, but it needs a real browser, and the numbers are
  unstable on a shared or proxied network, so it would not be reliable here.
- *Mobile-friendliness:* also needs a browser to render the page.
- *Structured data (schema.org):* useful for rich results and AI search, and my first candidate for
  a sixth metric. Instead, the app flags pages whose content only appears with JavaScript, which
  many AI crawlers cannot see. This is reported, not scored.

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

Grades: 90–100 Excellent, 75–89 Good, 50–74 Needs Improvement, below 50 Poor. If no page can be
crawled, the score is 0 and the grade is N/A. The score describes the audited pages, and the result
says when the page or time limit was reached.

Example (basecamp.com, 20-page run): 7 + 20 + 20 + 20 + 20 = 87, Good. These are reported but do
not change the score: links that could not be checked, the JavaScript warning, skipped duplicates,
and canonical tags.

## Settings

| Setting | Value | Where |
|---|---|---|
| Pages crawled before anything else | 20 | `BASE_PAGES` in `main.py` |
| Maximum pages per audit | 100 | `MAX_PAGES` in `main.py` |
| Maximum audit time | 120 seconds | `AUDIT_TIME_BUDGET` environment variable (`0` = no limit) |
| Page requests at once | 5 | `PAGE_FETCH_CONCURRENCY` in `site_crawler.py` |
| Link checks at once | 20 | `LINK_CHECK_CONCURRENCY` in `site_crawler.py` |
| Timeout per page / per link | 10 s / 5 s | `site_crawler.py`, `link_checker.py` |
| Largest page read | 5 MB | `MAX_PAGE_BYTES` in `fetcher.py` |

Example: `AUDIT_TIME_BUDGET=60 ./run.sh` limits audits to 60 seconds.

## Project Structure

```text
ai-marketing-intelligence-assistant/
├── backend/
│   ├── app/
│   │   ├── main.py                      # API endpoints, live progress, error handling, serves the web page
│   │   ├── schemas/
│   │   │   └── url_schema.py            # request model (URL validation)
│   │   ├── crawler/
│   │   │   ├── fetcher.py               # HTTP client, User-Agent, private-address checks, 5 MB cap
│   │   │   ├── site_crawler.py          # adaptive crawl, duplicates, link-check workers, time budget
│   │   │   └── link_checker.py          # broken / could-not-be-checked links, retries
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
│   │       └── recommendations.py       # Gemini prompt, retry, validation, fallback
│   └── tests/                           # 110 automated tests (conftest.py = fake website)
├── frontend/
│   ├── index.html
│   ├── app.js                           # live progress, results, typing animation
│   └── style.css
├── .env.example
├── .gitignore
├── pytest.ini
├── requirements.txt
├── run.sh                               # one-command setup and start
├── README.md
├── RESULTS.md
├── DECISIONS.md
├── AI_USAGE.md
└── CHALLENGES.md
```

## Installation and Setup

### Quick start (one command, Linux / macOS)

```bash
git clone https://github.com/<your-username>/ai-marketing-intelligence-assistant.git
cd ai-marketing-intelligence-assistant
./run.sh          # sets everything up, asks for a Gemini key once, starts the app
./run.sh test     # runs the automated tests
```

The first run asks for a Gemini API key, which is free at https://aistudio.google.com/apikey.
Press Enter to skip it: the app then uses a rule-based action list. The steps below do the same
thing by hand.

On Windows, follow the steps below, but activate the environment with `venv\Scripts\activate` and
copy the example file with `copy .env.example .env`.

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

Do not commit the `.env` file; it is already listed in `.gitignore`. The key is optional: without
it, the app uses the rule-based action list.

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

| Website | What it shows |
|---|---|
| `https://basecamp.com` | Product marketing site with plain HTML pages (the main report in RESULTS.md) |
| `https://quotes.toscrape.com` | Small, clean site that finishes quickly |
| `https://books.toscrape.com` | Large site (1,000+ pages): the 100-page limit, and meta descriptions that are far too long |
| `https://crawler-test.com` | Built to break crawlers: many broken links, noindex variants, redirect loops |
| `https://www.python.org` | Large site with many download links; reaches both the page limit and the time limit |
| A single-page React app | The "content only appears with JavaScript" warning |

## API Endpoints

| Method | Endpoint | Description |
|---|---|---|
| POST | `/audit/crawl` | Main endpoint: crawls the website and returns the full SEO audit as JSON |
| POST | `/audit/stream` | The same audit, with live progress as Server-Sent Events (used by the web page) |
| GET | `/ui/` | Web page |
| GET | `/docs` | Interactive API documentation (Swagger UI) |
| GET | `/` | Status message and links |
| GET | `/health` | Health check |
| POST | `/audit/validate` | Development helper: checks that a URL is valid |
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
  "max_pages": 100,
  "page_limit_reached": false,
  "stopped_early": false,
  "time_budget_seconds": 120,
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
| Website unreachable or no HTML pages | `502` with the reason; an expired HTTPS certificate is explained in plain words |
| Safety-net timeout (normally not reached) | `504` |

## Security and Validation

- Only `http` and `https` URLs are accepted.
- Every request, including each redirect hop, is checked against private and local IP addresses,
  so the crawler cannot be used to reach internal systems.
- HTTPS certificates are always verified; a site with an expired certificate is refused with a
  clear message.
- Only pages that return HTML are analysed, and each page is read up to 5 MB.
- The crawler sends its own User-Agent (`AIMarketingSEOAuditBot/1.0`).
- Limits: 100 pages and 120 seconds per audit, 5 page requests and 20 link checks at a time,
  10-second timeout per page and 5-second timeout per link, at most 5 redirects.
- The LLM's answer is validated: unknown or repeated findings are dropped, and the priority, issue,
  pages and counts are always copied from the crawler's data.
- The web page escapes all text from websites before displaying it, so no HTML can be injected.
- The Gemini API key is read from `.env`, which is not committed. `run.sh` starts the app on
  `127.0.0.1` only.

## Automated Testing

```bash
pytest
```

The tests run offline: `conftest.py` serves a fake website through `httpx.MockTransport`, so the
results are the same on every run. They cover:

- Valid input: a full audit through the real endpoints (JSON and streaming), and valid URL formats
- Invalid input: bad URL and missing URL (422), private address (400)
- Pass-rule boundaries: titles of 29/30/60/61 characters and descriptions of 69/70/160/161 characters
- Whitespace in titles, missing and empty tags, an SVG icon's title
- Broken links (404, 500) with their source page; User-Agent on link checks; HTTP 429; timeouts retried once
- Redirects, including to another domain; a link redirecting to another website; the same page reached by a redirect
- Canonical duplicates, tracking parameters, and `http://` / `https://` copies of a page
- Empty, missing and multiple H1s; images with and without ALT text
- noindex in meta tags and in the X-Robots-Tag header
- JavaScript-only pages, and short plain pages that must not be flagged
- The adaptive crawl: the first 20 pages before link checks, up to the page limit, small sites finishing early, the time budget
- Score calculation and grouped findings
- An LLM answer that tries to invent an issue or a page; an LLM answer that is not JSON; Gemini overloaded once (retried) or twice (fallback)

**Current test result:** 110 passed

## Known Limitations

- Pages built with JavaScript are read as the server sends them (no browser). They are flagged with
  a warning, but their other results may describe an empty page.
- At most 100 pages per audit. Which pages are chosen depends on the link order on each page, so
  one section can fill the sample.
- Title and description checks look at length only, not at the quality of the text, and duplicates
  are not reported.
- `robots.txt` is not read.
- The score weights all five metrics equally.
- No history: audits are not stored.

## Future Improvements

- Render JavaScript pages with a headless browser
- Choose pages from `sitemap.xml` and across site sections
- Read and respect `robots.txt`
- Report duplicate titles and descriptions
- Weight the score by business impact
- Store audits in a database to compare a site over time
- Reject LLM actions whose text contains numbers other than the rule limits

## Author

Developed by Vaidhyula Sushma Reddy, final-year B.Tech Computer Science Engineering student at
Rajiv Gandhi University of Knowledge Technologies (RGUKT), Basar, as part of the AI Marketing
Intelligence Assistant assignment.

## Troubleshooting

1. If the web page does not show the latest changes, press **Ctrl + Shift + R** to reload it
   without the browser cache.
2. If you see a JSON message instead of the web page, open `http://127.0.0.1:8000/ui/` (with `/ui/`
   at the end).
3. If `pip install` fails with "externally-managed-environment", the virtual environment is not
   active: run `source venv/bin/activate`.
4. If audits or `pip` fail with `407 Proxy Authentication Required`, your network uses a proxy that
   needs a login. Set `HTTP_PROXY` and `HTTPS_PROXY` (with your username and password) in the same
   terminal before starting the app.
5. If every website fails with "Could not find the website address", your network may not resolve
   website names directly (common behind a proxy). Try another network.
6. If a site fails with "its HTTPS certificate has expired", the site's certificate is out of date.
   Try the `http://` address if the site supports it.

If the action list says "Rule-based fallback", the reason is shown next to it, for example a
missing API key or Gemini being overloaded.

A green note above the score means the audit covers part of the site: the 100-page limit or the
time limit was reached. Links that could not be checked in time are listed under "Links that could
not be checked".



## AI Recommendations and API Usage

The application uses the **Google Gemini API** to generate AI-based SEO improvement suggestions.

### How AI Suggestions Work
- After crawling the website, the application analyzes each page separately.
- It generates page-specific recommendations based on the SEO issues found on that page.
- Suggestions are displayed as actionable items under the corresponding page.
- Each action explains what needs to be improved, helping users understand how to fix SEO issues.
- The AI recommendations are based on the crawler's findings. The SEO metrics and overall score are calculated by the application itself, not by Gemini.

### Gemini API Usage and Free-Tier Limits

The deployed application on Render uses a Gemini API key configured through environment variables.

- Gemini's free-tier usage has request and quota limits.
- If the free-tier quota is exhausted, AI recommendations may temporarily stop generating.
- In that situation, users can configure their own Gemini API key in the environment variables and run the application again.
- If the deployed API quota is unavailable, users can also run the project locally with their own API key to generate recommendations.

**Note:** SEO crawling, metric analysis and score calculation are separate from Gemini. Therefore, the audit results can still be generated even when AI recommendations are unavailable. The AI-generated suggestions are an additional feature to help users decide what actions to take.
## Troubleshooting and Known Limitations

1. **Gemini API quota exceeded:** If the free-tier API limit is reached, AI-generated suggestions may not be available temporarily. Configure your own valid Gemini API key to continue using AI recommendations.

2. **Website not accessible:** Some websites may block automated requests or require authentication. The crawler may not be able to audit those pages.

3. **Crawl timeout:** Large websites may take longer to crawl. The application uses page and time limits to prevent very long audits.

4. **JavaScript-rendered content:** The crawler reads the HTML returned by the website. Content loaded dynamically using JavaScript may not be detected.

5. **Redirects and temporary errors:** Timeouts, HTTP 429 responses and redirect loops are handled separately from confirmed broken links.

6. **AI recommendation availability:** SEO scores and metric results are calculated independently. If Gemini is unavailable, the audit results can still be displayed, subject to the application's fallback behaviour.
