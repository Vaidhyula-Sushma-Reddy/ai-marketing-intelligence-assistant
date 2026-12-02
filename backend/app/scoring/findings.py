"""
Turn per-page crawler results into a short list of findings grouped by issue.

"14 pages have meta descriptions that are too short" is something a
marketer can act on; 14 separate per-page lines are not. The findings are
built here, in Python, from crawler data only. The LLM later chooses the
order and writes the actions, but cannot change which pages are affected.
"""


PRIORITY_ORDER = {"HIGH": 0, "MEDIUM": 1, "LOW": 2}

# finding id -> (priority, issue, default action used when the LLM is unavailable)
FINDING_TYPES = {
    "broken_links": (
        "HIGH", "Broken internal links",
        "Fix each broken URL or redirect it to the right page, then update the links that point to it.",
    ),
    "noindex": (
        "HIGH", "Pages blocked from search results (noindex)",
        "Confirm these pages should be hidden from Google; if not, remove the noindex directive.",
    ),
    "title_missing": (
        "HIGH", "Pages with no title tag",
        "Write a 30-60 character title for each page with the product name and main keyword.",
    ),
    "meta_missing": (
        "HIGH", "Pages with no meta description",
        "Write a 70-160 character meta description that says what the page offers and why to click.",
    ),
    "needs_javascript": (
        "MEDIUM", "Pages whose content only appears with JavaScript",
        "Make sure the main text, title and headings are in the HTML the server sends "
        "(server-side rendering or pre-rendering). Many AI search crawlers do not run "
        "JavaScript, and results for these pages may describe an empty page.",
    ),
    "title_too_long": (
        "MEDIUM", "Titles longer than 60 characters",
        "Shorten these titles to 60 characters so Google does not cut them off.",
    ),
    "title_too_short": (
        "MEDIUM", "Titles shorter than 30 characters",
        "Expand these titles to 30-60 characters with the product name and a key benefit.",
    ),
    "meta_too_long": (
        "MEDIUM", "Meta descriptions longer than 160 characters",
        "Trim these descriptions to 160 characters, keeping the main message first.",
    ),
    "meta_too_short": (
        "MEDIUM", "Meta descriptions shorter than 70 characters",
        "Expand these descriptions to 70-160 characters with a clear benefit and call to action.",
    ),
    "h1_missing": (
        "MEDIUM", "Pages with no H1 heading",
        "Add one H1 per page that states the page's main topic.",
    ),
    "h1_empty": (
        "MEDIUM", "Pages with an empty H1 heading",
        "Put the page's main topic as text inside the H1.",
    ),
    "h1_multiple": (
        "LOW", "Pages with more than one H1 heading",
        "Keep one H1 for the main topic and change the others to H2.",
    ),
    "images_missing_alt": (
        "LOW", "Images without ALT text",
        "Add short ALT text describing each product image.",
    ),
}


def _page_finding_ids(page):
    """Which finding types apply to one crawled page."""

    ids = []

    title_reason = page["metadata"]["title"]["reason"]
    if title_reason != "OK":
        ids.append(f"title_{title_reason.lower()}")

    meta_reason = page["metadata"]["meta_description"]["reason"]
    if meta_reason != "OK":
        ids.append(f"meta_{meta_reason.lower()}")

    heading_reason = page["headings"]["reason"]
    if heading_reason != "OK":
        ids.append(f"h1_{heading_reason.lower()}")

    if page["images"]["missing_alt"] > 0:
        ids.append("images_missing_alt")

    if page["indexability"]["noindex"]:
        ids.append("noindex")

    if page.get("content", {}).get("likely_needs_javascript"):
        ids.append("needs_javascript")

    return ids


def build_findings(pages, broken_links):
    affected_pages = {}

    for page in pages:
        for finding_id in _page_finding_ids(page):
            affected_pages.setdefault(finding_id, []).append(page["url"])

    findings = []

    for finding_id, urls in affected_pages.items():
        priority, issue, action = FINDING_TYPES[finding_id]
        findings.append({
            "id": finding_id,
            "priority": priority,
            "issue": issue,
            "page_count": len(urls),
            "pages": urls,
            "default_action": action,
        })

    if broken_links:
        # Group by broken URL: one broken footer link should be one item
        # ("found on 20 pages"), not 20 items.
        found_on = {}
        status = {}

        for link in broken_links:
            found_on.setdefault(link["url"], []).append(link["source_page"])
            status[link["url"]] = link["status_code"]

        priority, issue, action = FINDING_TYPES["broken_links"]
        source_pages = sorted({link["source_page"] for link in broken_links})

        findings.append({
            "id": "broken_links",
            "priority": priority,
            "issue": issue,
            "page_count": len(source_pages),
            "pages": source_pages,
            "default_action": action,
            "broken_urls": [
                {"url": url, "status_code": status[url], "found_on": sorted(set(pages_list))}
                for url, pages_list in found_on.items()
            ],
        })

    # Most serious first; within a priority, the issue on most pages first;
    # on a tie, the order of FINDING_TYPES (so the result never depends on
    # which page happened to be crawled first).
    type_order = list(FINDING_TYPES)
    findings.sort(key=lambda f: (
        PRIORITY_ORDER[f["priority"]], -f["page_count"], type_order.index(f["id"])
    ))

    return findings
