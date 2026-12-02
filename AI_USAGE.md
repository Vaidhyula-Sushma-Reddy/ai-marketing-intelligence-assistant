# How I used AI

## Tools and what for

- - **ChatGPT and GitHub Copilot:**first version of the crawler, analyzers, scoring and web page (commit "Initial implementation").
- **Claude:** checked the project against the brief, found bugs by running the
  crawler against a local test website with known problems, and wrote the fixes and
  tests. Each fix is its own commit with the problem, how it was found, and the
  change. I reviewed and ran every commit before keeping it.
- **Gemini (`gemini-3.5-flash-lite`):** inside the app, turns the crawler's findings
  into the weekly action list.

## Where the AI was wrong, and how I noticed

1. **The first version audited the same page twice after a redirect.** `/old`
   redirected to `/about`, and `/about` appeared twice, doubling its issues in the
   score and the action list. Noticed by running the audit on a test site with a
   redirect and seeing a duplicate URL in the page list.
2. **Working pages were reported as broken (403).** Page fetches sent the app's
   User-Agent but link checks did not, so a site that blocks unknown bots returned
   403 only to the link checker. Noticed because the same URL was crawled fine as a
   page *and* listed as a broken link.
3. **Gemini stated a wrong number.** On youtube.com it wrote "update the 5 broken
   links returning 500 errors"; the crawler had found 8 (five 500s, three 404s).
   The prompt sent only 5 example URLs. Noticed by comparing the action text with the
   broken-link list on the same page. Fix: the LLM now returns only a finding ID and
   action text, is told not to state counts, and all numbers on the page come from
   the crawler.
4. **The AI's own fixes needed fixing.** A new time limit marked 27 basecamp.com
   links "not checked" although the audit finished early; a real run showed it,
   and a retry pass now uses the time left. A first version of the duplicate check
   would still audit a page twice if the copy was crawled before the original;
   a test for that order caught it before it was committed.

## Checked without AI

I checked the Basecamp report by hand instead of trusting it: I recounted the score (7 pages pass both title and meta
→ 7/20, total 87), counted the long descriptions and titles against the per-page
list, and opened the pricing page's source (Ctrl+U) to confirm the meta description
really says "Paid plans run to /mo". The brief says metric values must never come
from the LLM, so the numbers were the part I most needed to trust myself.

## With one more day

- Render JavaScript pages in a headless browser, so single-page apps are audited
  as visitors see them.
- Pick the 20 pages from `sitemap.xml` and across sections, and read `robots.txt`.
- Weight the score by impact, and store audits to compare a site over time.
- Reject LLM actions whose text contains a number other than the rule limits.
