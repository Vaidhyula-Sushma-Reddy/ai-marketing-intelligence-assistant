import asyncio
import json

import pytest

from backend.app.ai.recommendations import (
    MAX_ACTIONS,
    create_fallback_recommendations,
    generate_recommendations,
    parse_llm_actions,
)
from backend.app.scoring.findings import build_findings


def make_page(url, title="OK", meta="OK", h1="OK", missing_alt=0, noindex=False):
    return {
        "url": url,
        "metadata": {"title": {"reason": title}, "meta_description": {"reason": meta}},
        "headings": {"reason": h1},
        "images": {"missing_alt": missing_alt},
        "indexability": {"noindex": noindex},
    }


def broken(url, source, status=404):
    return {"url": url, "source_page": source, "status_code": status}


def test_findings_group_pages_by_issue_and_sort_by_priority():
    pages = [make_page(f"https://s.com/{i}", meta="TOO_SHORT") for i in range(8)]
    pages.append(make_page("https://s.com/x", missing_alt=2))

    findings = build_findings(pages, [broken("https://s.com/404", "https://s.com/0")])

    assert [f["id"] for f in findings] == ["broken_links", "meta_too_short", "images_missing_alt"]
    assert findings[1]["page_count"] == 8


def test_same_broken_url_on_many_pages_is_one_finding():
    links = [broken("https://s.com/old", f"https://s.com/{i}") for i in range(5)]

    finding = build_findings([], links)[0]

    assert len(finding["broken_urls"]) == 1
    assert len(finding["broken_urls"][0]["found_on"]) == 5


def test_fallback_keeps_broken_links_when_many_pages_fail():
    # Regression (bug #7): per-page items were added first and the list was
    # cut at 10, so broken links (HIGH priority) were dropped.
    pages = [make_page(f"https://s.com/{i}", title="TOO_SHORT", meta="MISSING", h1="MULTIPLE")
             for i in range(20)]
    findings = build_findings(pages, [broken("https://s.com/404", "https://s.com/0")])

    result = create_fallback_recommendations(findings)
    ids = [r["finding_id"] for r in result["recommendations"]]

    assert "broken_links" in ids
    assert len(ids) <= MAX_ACTIONS
    assert len(ids) == len(set(ids))  # no duplicates


def test_llm_cannot_invent_findings_or_pages():
    findings = build_findings([make_page("https://s.com/a", meta="MISSING")], [])
    llm_text = json.dumps([
        {"finding_id": "made_up_issue", "action": "Do something"},
        {"finding_id": "meta_missing", "action": "Write descriptions", "pages": ["https://evil.com"]},
        {"finding_id": "meta_missing", "action": "Duplicate"},
    ])

    recommendations = parse_llm_actions(llm_text, findings)

    assert len(recommendations) == 1
    assert recommendations[0]["pages"] == ["https://s.com/a"]   # from the crawler, not the LLM
    assert recommendations[0]["action"] == "Write descriptions"


def test_llm_garbage_raises_so_fallback_is_used():
    findings = build_findings([make_page("https://s.com/a", meta="MISSING")], [])

    with pytest.raises(ValueError):
        parse_llm_actions("Sure! Here are some tips...", findings)


def test_without_api_key_uses_rule_based_and_says_why(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    findings = build_findings([make_page("https://s.com/a", meta="MISSING")], [])

    result = asyncio.run(generate_recommendations(findings))

    assert result["source"] == "rule_based"
    assert "GEMINI_API_KEY" in result["fallback_reason"]


def test_prompt_has_full_broken_link_count_and_forbids_llm_counts():
    # Regression (seen on youtube.com): only 5 of 8 broken URLs were sent,
    # and Gemini wrote "the 5 broken links returning 500". Counts must come
    # from the crawler, not the LLM.
    from backend.app.ai.recommendations import build_prompt

    links = [broken(f"https://s.com/gone{i}", "https://s.com/") for i in range(8)]
    prompt = build_prompt(build_findings([], links))

    assert '"broken_url_count": 8' in prompt
    assert "do NOT state how many" in prompt


def test_gemini_error_status_is_shown_in_the_fallback_reason(monkeypatch):
    # Seen on a python.org run: the page only said "Gemini request failed:
    # HTTPStatusError", which doesn't tell the user to wait or fix the key.
    import httpx
    from backend.app.ai import recommendations

    real_client = httpx.AsyncClient
    quota_exceeded = httpx.MockTransport(lambda request: httpx.Response(429, json={"error": "quota"}))
    monkeypatch.setattr(recommendations.httpx, "AsyncClient",
                        lambda **options: real_client(transport=quota_exceeded, **options))
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    findings = build_findings([make_page("https://s.com/a", meta="MISSING")], [])

    result = asyncio.run(generate_recommendations(findings))

    assert result["source"] == "rule_based"
    assert result["fallback_reason"].startswith("Gemini returned HTTP 429")
    assert "quota" in result["fallback_reason"]
    assert result["recommendations"][0]["finding_id"] == "meta_missing"


def gemini_answers(monkeypatch, statuses):
    """Fake Gemini: answer with these statuses in turn (200 = valid actions)."""
    import httpx
    from backend.app.ai import recommendations

    answers = iter(statuses)
    actions = json.dumps([{"finding_id": "meta_missing", "action": "Write a meta description."}])

    def answer(request):
        status = next(answers)
        if status == 200:
            return httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": actions}]}}]})
        return httpx.Response(status, json={"error": {"status": "UNAVAILABLE"}})

    real_client = httpx.AsyncClient
    monkeypatch.setattr(recommendations.httpx, "AsyncClient",
                        lambda **options: real_client(transport=httpx.MockTransport(answer), **options))
    monkeypatch.setattr(recommendations, "GEMINI_RETRY_SECONDS", 0)
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    findings = build_findings([make_page("https://s.com/a", meta="MISSING")], [])
    return asyncio.run(generate_recommendations(findings))


def test_gemini_overloaded_once_is_retried(monkeypatch):
    # Seen on quotes.toscrape.com: Gemini said 503 "high demand", and the
    # audit fell back to the rule-based list although a retry would work.
    result = gemini_answers(monkeypatch, [503, 200])

    assert result["source"] == "gemini"
    assert result["recommendations"][0]["finding_id"] == "meta_missing"


def test_gemini_overloaded_twice_falls_back(monkeypatch):
    result = gemini_answers(monkeypatch, [503, 503])

    assert result["source"] == "rule_based"
    assert result["fallback_reason"].startswith("Gemini returned HTTP 503")
