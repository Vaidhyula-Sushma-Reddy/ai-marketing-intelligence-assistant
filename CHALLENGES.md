# Challenges: problems I found and how I fixed them

The most important problems in this project, how each was found, and the fix.
Every fix is its own commit; the commit message explains the problem in more detail
(`git log --oneline`). How AI tools were involved is described in [AI_USAGE.md](AI_USAGE.md).

## AI / LLM

| # | Problem | How it was found | Fix | Commit |
|---|---|---|---|---|
| 1 | Gemini stated a wrong number: "5 broken links returning 500" when the crawler found 8 | Compared the action text with the broken-link list on a youtube.com run | The LLM gets the full count and is told not to state numbers; every number shown comes from the crawler | Stop the LLM from stating counts in action text |
| 2 | The LLM could invent pages or issues, and its list was one item per page | Code review: the LLM's `page` field was trusted as-is | Python builds the findings; the LLM returns only a finding ID and action text; unknown IDs are dropped; at most 5 actions | Rework action list: grouped findings, short, LLM can't invent pages |
| 3 | Broken links (HIGH priority) were dropped from the action list | Test site: 3 of 5 broken links missing | The list was cut at 10 before sorting; now findings are grouped by issue and sorted first | Rework action list: grouped findings, short, LLM can't invent pages |

## Crawler correctness

| # | Problem | How it was found | Fix | Commit |
|---|---|---|---|---|
| 4 | The same page was audited twice after a redirect (`/old` → `/about`) | Test site with a redirect; reproduced on the old code (the log shows `/old` landing on `/about` again) | Track the final URL after redirects | Don't analyse the same page twice after a redirect |
| 5 | The same page was audited 3 times (`/x`, `/intl/.../x`, `?utm_...`) | youtube.com run | Strip tracking parameters; audit each canonical URL once | Audit each page once: strip tracking parameters, respect canonical URLs |
| 6 | `/pricing` was never audited | basecamp.com run: the 20 pages ran alphabetically from `/about` to `/guides` | Links are crawled in page order, so navigation comes first | Crawl links in the order they appear on the page |
| 7 | A start URL redirecting to another domain gave only 1 page (e.g. twitter.com → x.com) | Test with a fake rebranded site | The site is decided from where the first page lands; `www.` counts as the same site | Follow the site when the start URL redirects to another domain |
| 8 | 404 pages and PDFs used crawl slots and were reported twice | Test site: 4 of 11 slots wasted | Only links checked as working HTML pages are crawled | Only crawl links that were checked as working HTML pages |

## Metric accuracy

| # | Problem | How it was found | Fix | Commit |
|---|---|---|---|---|
| 9 | Working pages were reported as broken (403) | The same URL was crawled fine but listed as broken | The link checker sent no User-Agent; one shared HTTP client now | Fix false 403 broken links |
| 10 | HTTP 429 (rate limited) was counted as broken | Test site with a rate-limited page | Retry once, then report as "unverified" (see DECISIONS.md) | Treat HTTP 429 as unverified instead of broken |
| 11 | A 29-character title was measured as 39 and passed | Test page with a title split over two lines | Collapse whitespace before counting; tests at 29/30/60/61 and 69/70/160/161 | Measure title/description length after collapsing whitespace |
| 12 | noindex was missed (`content="none"`, googlebot tag, HTTP header) | Test page with `robots="none"` | Parse every directive in meta tags and the `X-Robots-Tag` header | Detect all noindex signals |
| 13 | An empty `<h1></h1>` passed | Test page | An H1 must contain text (or an image with ALT text) | Fail empty H1 headings |
| 14 | Pages built with JavaScript were reported as "missing H1, no images" | youtube.com homepage and my own React app | Detect almost-empty HTML; show a warning and a finding (an AI-search signal) | Flag pages whose content only appears with JavaScript |

## Reliability on slow sites and networks

| # | Problem | How it was found | Fix | Commit |
|---|---|---|---|---|
| 15 | A slow site ended with "took too long" and all results were lost | youtube.com through a campus proxy | 60-second budget; partial results marked "stopped early" | Return partial results within a time budget |
| 16 | One slow page used the whole time budget | Test site with 200 links that never answer | Each page's link checks may use at most 25% of the time | Limit link-check time per page |
| 17 | Links were "not checked" though time was left; one slow answer was repeated on 20 pages | basecamp.com: 27 links, then `/about` listed 20 times | Retry pass with the remaining time; timeouts retried once; each link shown once | Retry links a page had no time to check; Retry timed-out links once |

## Security

| # | Problem | How it was found | Fix | Commit |
|---|---|---|---|---|
| 18 | The crawler could reach private addresses through redirects; private IPs got a misleading 502 | Code review; test with `127.0.0.1` | Every redirect hop is checked; a clear 400 is returned up front | Fix false 403 broken links; Return 400 for private/blocked URLs |
| 19 | One huge page could crash the server (a 300 MB page used 971 MB of memory) | Security review, measured | Pages are streamed and capped at 5 MB (40 MB peak for the same test) | Security: cap page size at 5 MB |

## Submission readiness

| # | Problem | How it was found | Fix | Commit |
|---|---|---|---|---|
| 20 | The project could not be submitted as it was: no Git history, no documents, no `requirements.txt`, and the API key and venv were in the zip | Checked the project against the brief | Git repository with one commit per fix, the four documents, `requirements.txt`, and `run.sh` for a one-command start; the API key is never in the repository | Add requirements.txt; Add run.sh |
