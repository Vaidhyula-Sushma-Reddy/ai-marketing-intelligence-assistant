# How I used AI

## Tools and what for

- **ChatGPT:** wrote the first version of the crawler, analyzers, scoring and web page (commit
  "Initial implementation"). Later I used it to discuss design questions (page limits, link
  checks, scoring) and to draft these documents.
- **Claude:** checked the project against the brief, then found bugs by running the app on a local
  test website with known problems. It wrote the fixes and tests, the live progress on the page,
  and the adaptive crawl. Each fix is its own commit. I ran every commit and tested it on real
  websites before keeping it.
- **Gemini (`gemini-3.5-flash-lite`):** inside the app, it writes the weekly action list from the
  crawler's findings.

## Where the AI was wrong, and how I noticed

1. **Pages were audited twice.**
   - In the first version, `/old` redirected to `/about`, and `/about` appeared twice in the page
     list.
   - Later, on quotes.toscrape.com, `/` and `/login` appeared under both `http://` and `https://`,
     because the site redirects some pages to `http://`.

   I noticed both by reading the page list.
2. **Working pages were reported as broken (403).** Link checks sent no User-Agent. The same URL
   was crawled fine as a page *and* listed as a broken link.
3. **Gemini stated a wrong number.** On youtube.com it wrote "update the 5 broken links returning
   500 errors", but the crawler had found 8. Now the LLM returns only a finding ID and action
   text, and every number on the page comes from the crawler.
4. **The crawl limits were a guess, and I changed them.** The first version stopped at 20 pages and
   60 seconds. On python.org it audited only 13 of the 20 pages, because link checks on download
   files used up the time.
   - I asked for pages to be shown as soon as they were ready, instead of after the full 60
     seconds.
   - I asked for an audit that adapts to the size of the site.
   - I set the final limits myself: at least 20 pages, up to 100 pages, 120 seconds, 5 page
     requests and 20 link checks at a time, and 10-second and 5-second timeouts.

   I also tried removing the time limit, then dropped the idea: a large site had no predictable
   end.
5. **Testing on sites built to break crawlers showed more mistakes:**
   - On crawler-test.com, a link redirecting to lumar.io was audited as one of the site's pages.
   - The JavaScript warning appeared on almost every short page.
   - An SVG icon's "Back Button" was reported as a page title.
   - On books.toscrape.com, nothing said the site had more than 100 pages, so the score looked like
     it described the whole site.

   Each one now has a fix and a test.
6. **A ChatGPT draft of these documents described features that were never built**, such as
   "Quick and Deep audit modes" and a weighted score. I checked the draft against the code and
   removed them.

## Checked without AI

I checked the Basecamp report by hand instead of trusting it:
- I recounted the score: 7 pages pass both title and meta, which gives 7/20 and a total of 87.
- I counted the long descriptions and titles against the per-page list.
- I opened the pricing page's source (Ctrl+U) and confirmed that the meta description really says
  "Paid plans run to /mo".

The brief says metric values must never come from the LLM, so the numbers were the part I most
needed to trust myself.

## With one more day

- Render JavaScript pages in a headless browser, so single-page apps are audited as visitors see
  them.
- Choose pages from `sitemap.xml` and across sections, and read `robots.txt`.
- Report duplicate titles and descriptions. crawler-test.com, quotes.toscrape.com and
  books.toscrape.com all have them.
- Weight the score by impact, and store audits to compare a site over time.
