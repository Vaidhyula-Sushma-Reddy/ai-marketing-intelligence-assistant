import os
import json
import httpx


def create_fallback_recommendations(audit_result):
    """Create recommendations if Gemini is unavailable."""

    recommendations = []

    for page in audit_result.get("pages", []):
        url = page["url"]
        metadata = page["metadata"]

        if metadata["title"]["status"] == "FAIL":
            recommendations.append({
                "priority": "HIGH",
                "issue": "Title tag needs improvement",
                "page": url,
                "action": "Add a title between 30 and 60 characters."
            })

        if metadata["meta_description"]["status"] == "FAIL":
            recommendations.append({
                "priority": "HIGH",
                "issue": "Meta description needs improvement",
                "page": url,
                "action": "Add a meta description between 70 and 160 characters."
            })

        if page["headings"]["status"] == "FAIL":
            recommendations.append({
                "priority": "MEDIUM",
                "issue": "Heading structure needs improvement",
                "page": url,
                "action": "Add exactly one clear H1 heading."
            })

        if page["images"]["missing_alt"] > 0:
            recommendations.append({
                "priority": "MEDIUM",
                "issue": "Images are missing ALT text",
                "page": url,
                "action": "Add meaningful ALT text to images."
            })

        if page["indexability"]["noindex"]:
            recommendations.append({
                "priority": "HIGH",
                "issue": "Page has a noindex directive",
                "page": url,
                "action": "Review whether search engines should index this page."
            })

    for link in audit_result.get("broken_links", []):
        recommendations.append({
            "priority": "HIGH",
            "issue": "Broken internal link",
            "page": link["source_page"],
            "action": f"Fix or remove the link: {link['url']}"
        })

    return recommendations[:10]


async def generate_recommendations(audit_result):
    """Generate prioritized SEO recommendations using Gemini."""

    api_key = os.getenv("GEMINI_API_KEY")

    fallback = create_fallback_recommendations(audit_result)

    if not api_key:
        return {
            "source": "python_fallback",
            "recommendations": fallback
        }

    summary = {
        "seo_score": audit_result.get("seo_score"),
        "pages": audit_result.get("pages", []),
        "broken_links": audit_result.get("broken_links", [])
    }

    prompt = f"""
You are an experienced SEO consultant.

Analyze the following website SEO audit findings:

{json.dumps(summary, indent=2)}

Generate up to 10 prioritized recommendations for the marketing team.

Return ONLY a valid JSON array.

Each array item must contain:
- priority: HIGH, MEDIUM, or LOW
- issue: short description of the SEO problem
- page: affected page URL
- action: specific action the marketing team should take

Rules:
1. Use only the supplied audit findings.
2. Do not invent problems.
3. Prioritize serious SEO problems first.
4. Give practical actions that can be completed by a marketing team.
5. Do not calculate or modify the SEO score.
6. If there are no problems, return an empty array.
"""

    api_url = (
        "https://generativelanguage.googleapis.com/v1beta/"
        "models/gemini-3.5-flash-lite:generateContent"
    )


    try:
        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.post(
                api_url,
                headers={
                    "x-goog-api-key": api_key
                },
                json={
                    "contents": [
                        {
                            "parts": [
                                {"text": prompt}
                            ]
                        }
                    ],
                    "generationConfig": {
                        "responseMimeType": "application/json"
                    }
                }
            )

            response.raise_for_status()

            data = response.json()

            ai_text = data["candidates"][0]["content"]["parts"][0]["text"]

            recommendations = json.loads(ai_text)

            if not isinstance(recommendations, list):
                raise ValueError("Gemini returned an invalid response.")

            valid_recommendations = []

            for item in recommendations[:10]:
                if (
                    isinstance(item, dict)
                    and item.get("priority") in ["HIGH", "MEDIUM", "LOW"]
                    and isinstance(item.get("issue"), str)
                    and isinstance(item.get("page"), str)
                    and isinstance(item.get("action"), str)
                ):
                    valid_recommendations.append(item)

            return {
                "source": "gemini",
                "recommendations": valid_recommendations
            }

    except (httpx.HTTPError, KeyError, IndexError, ValueError, TypeError):
        return {
            "source": "python_fallback",
            "recommendations": fallback
        }