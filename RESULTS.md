# Results

The main report is basecamp.com. It is followed by audits of other sites with different sizes and
problems. Every number comes from the app in this repository. The action lists were written by
Gemini `gemini-3.5-flash-lite` from the crawler's findings.

## Main report: basecamp.com

Run on 2026-12-02 with the settings at that time: **20 pages and 60 seconds**. The app now audits up
to 100 pages in 120 seconds, so a new run covers more of the site and can give a different score.

### Why Basecamp

- **It is a product marketing website.** Basecamp sells project-management software, and search
  traffic to its features, pricing and use-case pages turns into sign-ups. That is the situation the
  brief describes.
- **Its pages are plain HTML.** I checked with View Page Source: the headings and text are in the
  HTML the server sends. The crawler does not run JavaScript, so on this site it sees what visitors
  see.

### Overall score: 87 / 100 (Good)

| Metric | Points | What it measured |
|---|---|---|
| Title and meta description | 7 / 20 | 7 of 20 pages pass both rules |
| Broken internal links | 20 / 20 | 0 broken links; every link found on the 20 pages was checked |
| H1 heading | 20 / 20 | Every page has exactly one non-empty H1 |
| Image ALT text | 20 / 20 | No image is missing an `alt` attribute |
| Indexability | 20 / 20 | No page is blocked with `noindex` |

### Per-page results

Title rule: 30–60 characters. Meta description rule: 70–160 characters. All 20 pages have one H1
(PASS), no images missing ALT text, a canonical tag and no `noindex`.

| # | Page | Title (chars) | Meta description (chars) |
|---|---|---|---|
| 1 | `/` | 8 FAIL (too short) | 183 FAIL (too long) |
| 2 | `/pricing` | 18 FAIL (too short) | 128 PASS (but see finding 1) |
| 3 | `/features` | 53 PASS | 300 FAIL (too long) |
| 4 | `/paths` | 40 PASS | 147 PASS |
| 5 | `/ai` | 78 FAIL (too long) | 170 FAIL (too long) |
| 6 | `/reliable` | 48 PASS | 236 FAIL (too long) |
| 7 | `/live` | 32 PASS | 79 PASS |
| 8 | `/projects/website-redesign-project` | 54 PASS | 168 FAIL (too long) |
| 9 | `/projects/product-launch` | 52 PASS | 135 PASS |
| 10 | `/projects/content-calendar` | 54 PASS | 151 PASS |
| 11 | `/projects/fall-marketing-campaign` | 61 FAIL (too long) | 167 FAIL (too long) |
| 12 | `/projects/print-catalog` | 51 PASS | 165 FAIL (too long) |
| 13 | `/projects/new-hire-onboarding` | 57 PASS | 137 PASS |
| 14 | `/projects/company-retreat` | 53 PASS | 155 PASS |
| 15 | `/projects/customer-interviews` | 57 PASS | 190 FAIL (too long) |
| 16 | `/projects/opening-a-second-location` | 63 FAIL (too long) | 152 PASS |
| 17 | `/projects/warehouse-reorganization` | 62 FAIL (too long) | 149 PASS |
| 18 | `/projects/podcast-production` | 56 PASS | 171 FAIL (too long) |
| 19 | `/projects/trade-show` | 48 PASS | 161 FAIL (too long) |
| 20 | `/projects/annual-report` | 51 PASS | 157 PASS |

### Action list

| Priority | Issue | Pages | Action |
|---|---|---|---|
| MEDIUM | Meta descriptions longer than 160 characters | 10 | Rewrite the affected meta descriptions to fall within the optimal limit of 70 to 160 characters to prevent truncation in search results. |
| MEDIUM | Titles longer than 60 characters | 4 | Condense the titles to ensure they stay under the 60-character limit, keeping them concise and relevant for search engine display. |
| MEDIUM | Titles shorter than 30 characters | 2 | Expand the short titles so they meet the recommended minimum length of 30 characters while accurately describing the page content. |

### What I take from this report

1. **The pricing page's description is broken, even though it passes.**
   - It reads "Paid plans run to /mo, all fixed price with no per-user fees." The price is missing:
     the page itself lists plans from $29/mo to $199/mo.
   - At 128 characters it passes the length rule, so the metric cannot see the problem.
   - It is the most valuable fix on the site, because this text can appear in Google results.
2. **One template causes most of the failures.** The `/projects/*` pages account for 3 of the 4
   long titles and 6 of the 10 long descriptions, most of them only 1–11 characters over.
   Shortening the template fixes them all at once.
3. **The homepage title is just "Basecamp" (8 characters).** For a well-known brand that can be
   deliberate, but "Basecamp: project management software" would also reach people who search
   for the category.
4. **87 "Good" overstates the site.** Only 7 of 20 pages pass title and meta, but each of the other
   four metrics is perfect and worth the same 20 points.
5. **The sample leans on one section.** 11 of the 20 pages are `/projects/*` examples, because
   links are followed in page order.

## Other sites, with the current version (up to 100 pages, 120 seconds)

| Site | Pages | Score | What it shows |
|---|---|---|---|
| python.org | 100 (page limit and time limit reached) | 50.22 Needs Improvement | 1 broken link (on `/psf/grants/`) costs all 20 broken-link points. 97 pages have descriptions under 70 characters. Only 52 pages have exactly one H1; the homepage has five. |
| books.toscrape.com | 100 of more than 1,000 | 80 Good | No page passes metadata: 54 have no meta description, and the 46 book pages put the whole book blurb (up to 3,411 characters) in it. `/` and `/index.html` are the same page under two addresses. |
| worker-pay-book.vercel.app (my React app) | 1 | 60 Needs Improvement | The server sends an empty page that React fills in. There are 0 characters of text, no H1 and no links to follow, so the app shows the JavaScript warning. A static `<h1>`, text and a longer title in `index.html` would fix it. |

## Sites that found bugs in the app

- **youtube.com:** the same page was audited three times under different URLs, and the
  JavaScript-built pages looked empty.
- **quotes.toscrape.com:** pages were audited twice, once under `http://` and once under
  `https://`.
- **crawler-test.com:** this site is built to break crawlers. The app correctly found:
  - 70 broken links, one for each error status code;
  - noindex set in the meta tag, in the HTTP header, and as "none";
  - redirect loops, listed as "could not be checked".

  It also exposed three bugs:
  - an external site (lumar.io) was audited as one of the site's pages;
  - the JavaScript warning appeared on almost every page;
  - an SVG icon's title was reported as a page title.
- **books.toscrape.com:** nothing said the site had more than 100 pages, so the score looked like
  it described the whole site. A note now says when the page limit is reached.

Each of these bugs has a fix and a test. AI_USAGE.md describes them.
