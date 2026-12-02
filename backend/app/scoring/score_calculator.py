def calculate_seo_score(pages, broken_links):
    if not pages:
        return {
            "overall_score": 0,
            "grade": "N/A",
            "message": "No pages were successfully crawled."
        }

    total_pages = len(pages)

    # Metric 1: Title and meta description
    metadata_pass = sum(
        1 for page in pages
        if page["metadata"]["title"]["status"] == "PASS"
        and page["metadata"]["meta_description"]["status"] == "PASS"
    )

    metadata_score = (metadata_pass / total_pages) * 20

    # Metric 2: Broken internal links
    broken_count = len(broken_links)

    if broken_count == 0:
        link_score = 20
    else:
        link_score = 0

    # Metric 3: Heading structure
    heading_pass = sum(
        1 for page in pages
        if page["headings"]["status"] == "PASS"
    )

    heading_score = (heading_pass / total_pages) * 20

    # Metric 4: Image ALT text
    image_scores = []

    for page in pages:
        images = page["images"]

        if images["total_images"] > 0:
            image_scores.append(
                images["alt_coverage_percentage"] / 100
            )

    image_score = (
        sum(image_scores) / len(image_scores) * 20
        if image_scores else 20
    )

    # Metric 5: Indexability
    indexability_pass = sum(
        1 for page in pages
        if not page["indexability"]["noindex"]
    )

    indexability_score = (
        indexability_pass / total_pages
    ) * 20

    overall_score = round(
        metadata_score
        + link_score
        + heading_score
        + image_score
        + indexability_score,
        2
    )

    if overall_score >= 90:
        grade = "Excellent"
    elif overall_score >= 75:
        grade = "Good"
    elif overall_score >= 50:
        grade = "Needs Improvement"
    else:
        grade = "Poor"

    return {
        "overall_score": overall_score,
        "grade": grade,
        "metric_scores": {
            "metadata": round(metadata_score, 2),
            "broken_links": round(link_score, 2),
            "headings": round(heading_score, 2),
            "image_alt": round(image_score, 2),
            "indexability": round(indexability_score, 2)
        }
    }