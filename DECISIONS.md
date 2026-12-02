# Decisions

## Assumptions

- **"Crawl the site" = up to 20 HTML pages, 60 seconds**, links followed in page
  order so navigation comes first (alphabetical order skipped /pricing on
  basecamp.com). After 60 seconds the audit returns what it has, marked as partial.
- **Same site = same host, ignoring `www.`**, decided from where the first page
  lands after redirects (twitter.com → x.com still works).
- **One page = one canonical URL.** Tracking parameters (`utm_*`, `gclid`, ...)
  are removed; pages whose canonical URL was already audited are skipped.
- **Length = characters as displayed**, after collapsing spaces and line breaks.
- **Empty tag = missing.** `<title> </title>` is reported as MISSING.
- **Chosen metrics:** indexability (a `noindex` page cannot appear in search at
  all), H1 (states the page topic), image ALT text (image search, accessibility).
  Measured: `noindex`/`none` in robots or googlebot meta tags or the X-Robots-Tag
  header; exactly one H1 with text (or an image with ALT); `<img>` with no `alt`
  attribute. `alt=""` counts as decorative, not missing (the Lighthouse/axe rule).
  More than one H1 fails: allowed in HTML5, but one main topic is clearer.
- - **Score:** 20 points per metric; per-page metrics score the share of pages
  passing. A page counts for metadata only if title *and* description pass: both
  appear together in a search result. Broken links are all-or-nothing (20 or 0)
  because the brief's pass rule is "zero broken links". Grades: ≥ 90 Excellent,
  ≥ 75 Good, ≥ 50 Needs Improvement.
- **No database.** Each audit is computed fresh; nothing needs to be stored.
- **Bonus AI-search signal (not scored):** pages with almost no text in the HTML
  but with scripts are flagged; many AI crawlers do not run JavaScript.

## Unclear or missing in the brief, and how I resolved it

- **Is HTTP 429 a broken link?** The brief says 4xx is broken, but 429 means "you
  are crawling too fast". I retry once, then list it as *unverified*, not broken.
  Timeouts are unverified too.
- **"Top 5 metrics": top for whom?** I chose by impact on a marketing team: can
  the page be found at all, then is it understood.
- **No score formula given.** Equal weights, documented above, because the brief
  gives no reason to rank the metrics.
- **"Short, prioritised list": how short?** At most 5 actions, grouped by issue
  ("10 pages have long descriptions"), not one line per page. Priority labels come
  from fixed rules; the LLM orders and words them. It returns only a finding ID and
  action text, so it cannot change pages, counts or the score; unknown IDs are dropped.
- **Characters vs pixels.** Google cuts titles by pixel width; I used characters
  because the pass rule is written in characters.

## Three choices I would revisit

1. **Equal score weights.** basecamp.com scores 87 "Good" with only 7 of 20 pages
   passing title and meta. Weighting by impact (indexability and broken links
   higher), or scoring per page, would give a more honest number.
2. **Which 20 pages get audited.** Page order filled 11 of 20 slots with similar
   `/projects/*` pages. Using `sitemap.xml` or capping pages per section would
   give a fairer sample.
3. **Length-only rules for titles and descriptions.** The pricing page's description
   passes at 128 characters but reads "Paid plans run to /mo": the price is missing.
   A check for duplicates and broken placeholders (or an LLM review of the *text*,
   with the crawler still owning every number) would catch this.

Also known: `robots.txt` is not read, and JavaScript-built pages are not rendered.
