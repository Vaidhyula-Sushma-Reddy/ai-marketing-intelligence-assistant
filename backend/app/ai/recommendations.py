import asyncio
import json
import logging
import os

import httpx


logger = logging.getLogger(__name__)

# The brief asks for a SHORT list a marketer can act on this week.
MAX_ACTIONS = 5

# What a Gemini error status usually means, shown with the fallback list.
GEMINI_STATUS_HINTS = {
    400: " (request rejected: check the model name)",
    401: " (API key not valid)",
    403: " (API key not allowed to use this model)",
    404: " (model not found: check the model name)",
    429: " (rate limit or daily free-tier quota reached: try again later)",
    500: " (Gemini server error: try again)",
    503: " (Gemini is overloaded: try again)",
}

# "Overloaded" and server errors are usually over in seconds: try once more
# before falling back to the rule-based list.
GEMINI_RETRY_STATUSES = {500, 503}
GEMINI_RETRY_SECONDS = 2.0

GEMINI_URL = (
    "https://generativelanguage.googleapis.com/v1beta/"
    "models/gemini-3.5-flash-lite:generateContent"
)


def _to_recommendation(finding, action):
    # Priority, issue and pages always come from the crawler's finding.
    # Only the action text can come from the LLM.
    return {
        "finding_id": finding["id"],
        "priority": finding["priority"],
        "issue": finding["issue"],
        "page_count": finding["page_count"],
        "pages": finding["pages"],
        "action": action,
    }


def create_fallback_recommendations(findings, reason="LLM not used"):
    """Rule-based action list: findings are already sorted by priority."""

    return {
        "source": "rule_based",
        "fallback_reason": reason,
        "recommendations": [
            _to_recommendation(finding, finding["default_action"])
            for finding in findings[:MAX_ACTIONS]
        ],
    }


def build_prompt(findings):
    # Send a compact summary, not every page's full JSON: fewer tokens and
    # less material for the model to misread.
    summary = []

    for finding in findings:
        item = {
            "finding_id": finding["id"],
            "priority": finding["priority"],
            "issue": finding["issue"],
            "pages_affected": finding["page_count"],
            "example_pages": finding["pages"][:3],
        }

        if "broken_urls" in finding:
            # Send the TOTAL count. Sending only 5 examples made Gemini write
            # "the 5 broken links returning 500" when there were 8 (5x500, 3x404).
            item["broken_url_count"] = len(finding["broken_urls"])
            item["example_broken_urls"] = [
                {"url": b["url"], "status": b["status_code"]}
                for b in finding["broken_urls"][:5]
            ]

        summary.append(item)

    return f"""You are an SEO consultant helping a marketing team plan this week's work.

These findings come from a website crawler. They are facts; do not add,
remove or change any number, page or issue.

{json.dumps(summary, indent=2)}

Choose up to {MAX_ACTIONS} findings to act on this week, most important first.
Include every HIGH priority finding. For each, write one concrete action
(1-2 sentences) a marketer could do this week.

The app shows the affected pages and counts next to your action, from the
crawler. So in the action text:
- do NOT state how many pages, links or errors are affected
- do NOT name or describe which pages are affected
- you may mention the pass rules (title 30-60 characters, meta description
  70-160 characters)

Return ONLY a JSON array. Each item: {{"finding_id": "<one of the ids above>", "action": "<text>"}}
"""


def parse_llm_actions(text, findings):
    """
    Validate the LLM's answer against the crawler's findings.
    Unknown or repeated finding_ids are dropped, so the LLM cannot
    invent an issue or a page.
    """

    by_id = {finding["id"]: finding for finding in findings}

    items = json.loads(text)

    if not isinstance(items, list):
        raise ValueError("LLM did not return a JSON array.")

    recommendations = []
    used = set()

    for item in items:
        if not isinstance(item, dict):
            continue

        finding_id = item.get("finding_id")
        action = item.get("action")

        if finding_id not in by_id or finding_id in used:
            continue

        if not isinstance(action, str) or not action.strip():
            continue

        used.add(finding_id)
        recommendations.append(_to_recommendation(by_id[finding_id], action.strip()[:500]))

        if len(recommendations) == MAX_ACTIONS:
            break

    if not recommendations:
        raise ValueError("LLM returned no usable actions.")

    return recommendations


async def generate_recommendations(findings):
    """Prioritised action list from Gemini, or the rule-based fallback."""

    if not findings:
        return {"source": "rule_based", "fallback_reason": "No issues found", "recommendations": []}

    api_key = os.getenv("GEMINI_API_KEY")

    if not api_key:
        return create_fallback_recommendations(findings, "GEMINI_API_KEY is not set")

    try:
        async with httpx.AsyncClient(timeout=30.0) as client:
            request = {
                "contents": [{"parts": [{"text": build_prompt(findings)}]}],
                "generationConfig": {"responseMimeType": "application/json"},
            }

            for attempt in (1, 2):
                response = await client.post(
                    GEMINI_URL, headers={"x-goog-api-key": api_key}, json=request
                )

                if attempt == 1 and response.status_code in GEMINI_RETRY_STATUSES:
                    logger.info("Gemini returned HTTP %s, retrying once", response.status_code)
                    await asyncio.sleep(GEMINI_RETRY_SECONDS)
                    continue

                break

            response.raise_for_status()

            parts = response.json()["candidates"][0]["content"]["parts"]
            # Skip "thought" parts some Gemini models can return.
            text = "".join(part.get("text", "") for part in parts if not part.get("thought"))

            return {
                "source": "gemini",
                "recommendations": parse_llm_actions(text, findings),
            }

    except httpx.HTTPStatusError as error:
        # Gemini answered with an error status. Say which one, so the user
        # knows whether to wait (quota) or fix the key or model name.
        status = error.response.status_code
        logger.warning("Gemini returned HTTP %s: %s", status, error.response.text[:300])
        return create_fallback_recommendations(
            findings, f"Gemini returned HTTP {status}{GEMINI_STATUS_HINTS.get(status, '')}"
        )

    except (httpx.HTTPError, KeyError, IndexError, ValueError, TypeError) as error:
        # Never fail the audit because of the LLM; say why it was not used.
        logger.warning("Gemini failed, using rule-based actions: %r", error)
        return create_fallback_recommendations(
            findings, f"Gemini request failed: {type(error).__name__}"
        )
