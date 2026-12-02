from backend.app.scoring.score_calculator import calculate_seo_score


def test_empty_pages():
    result = calculate_seo_score([], [])

    assert result["overall_score"] == 0
    assert result["grade"] == "N/A"


def test_perfect_score():
    pages = [
        {
            "metadata": {
                "title": {"status": "PASS"},
                "meta_description": {"status": "PASS"}
            },
            "headings": {"status": "PASS"},
            "images": {
                "total_images": 1,
                "alt_coverage_percentage": 100
            },
            "indexability": {"noindex": False}
        }
    ]

    result = calculate_seo_score(pages, [])

    assert result["overall_score"] == 100