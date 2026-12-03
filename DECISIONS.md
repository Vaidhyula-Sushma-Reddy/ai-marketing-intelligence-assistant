# Decisions

## Assumptions

- **How much of a site to audit: at least 20 pages, then up to 100 pages within 120 seconds.**
  The first version stopped at 20 pages. I asked whether 20 pages say anything about a site with
  hundreds of pages, and I also asked to remove the limits. Without them, a big site has no
  predictable end, and the user waits with nothing on screen. I kept both limits, for two reasons:
  the page limit sets how big the audit is, and the time limit sets how long the user waits.
  1. The first 20 pages are crawled before anything else starts.
  2. The crawl then continues to 100 pages, while links are checked in parallel (5 page requests
     and 20 link checks at a time).
  3. A small site finishes in seconds. A large one stops at 100 pages or 120 seconds with what it
     has.

  Each page appears on screen as soon as it is audited.
- **The score describes the audited pages, not the whole site,** and the result says so: a note
  shows when the 100-page limit or the time limit was reached.
- **Crawling a page and checking its links are separate jobs.** The links are checked by
  requesting each one once, page links before file downloads.
- **Same site = same host, ignoring `www.`** It is decided from where the first page lands, so
  twitter.com → x.com still works. A link that redirects to another website is not audited.
- **One page = one address.** Tracking parameters (`utm_*`, `gclid`) are removed. `http://` and
  `https://` copies count as one page, and pages sharing a canonical URL are audited once.
- **Length = characters as displayed,** after collapsing spaces and line breaks. An empty tag
  counts as missing. An `<svg>` icon's `<title>` is not the page title.
- **Chosen metrics:**
  - *Indexability:* a `noindex` page cannot appear in search at all.
  - *H1:* states what the page is about. Exactly one H1 with text is required.
  - *Image ALT text:* image search and accessibility. `alt=""` counts as decorative.
- **Score:** 20 points per metric, using the share of pages that pass. A page counts for metadata
  only if both the title and the description pass. Broken links are all-or-nothing, because the
  brief's pass rule is "zero broken links". Grades: ≥ 90 Excellent, ≥ 75 Good, ≥ 50 Needs
  Improvement.
- **No database.** Each audit is computed fresh.

## Unclear or missing in the brief, and how I resolved it

- **How many pages is "crawl the site"?** It isn't given. I chose 20 to 100 pages in 120 seconds,
  as described above. All the limits are named settings in the code.
- **Is a link that could not be checked broken?** A timeout, HTTP 429 ("too fast") or a redirect
  loop doesn't prove a link is broken. Such links are retried once and then listed as "could not
  be checked", separate from broken links and not counted in the score.
- **No score formula.** I used equal weights, because the brief gives no reason to rank the
  metrics.
- **"Short, prioritised list": how short?** At most 5 actions, grouped by issue, with priorities
  set by fixed rules. The LLM returns only a finding ID and action text, so it cannot change
  pages, counts or the score.
- **Characters or pixels?** Google cuts titles by pixel width. I counted characters, because the
  pass rule is written in characters.

## Three choices I would revisit

1. **Equal score weights.** One broken link costs as much as 97 bad descriptions: python.org loses
   all 20 broken-link points for a single broken link. Weighting by impact would be more honest.
2. **Which pages get audited.** Pages are taken in link order from the home page, so one section
   can fill the sample (basecamp.com: 11 of 20 pages were `/projects/*`). Reading `sitemap.xml`
   and capping pages per section would give a fairer sample.
3. **Length-only rules.** Basecamp's pricing description passes at 128 characters but reads "Paid
   plans run to /mo": the price is missing. A check for duplicates and broken placeholders would
   catch problems like this.

Also known: `robots.txt` is not read, and JavaScript pages are flagged but not rendered.
