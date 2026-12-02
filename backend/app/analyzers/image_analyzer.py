from bs4 import BeautifulSoup


def analyze_images(html: str):
    soup = BeautifulSoup(html, "html.parser")

    images = soup.find_all("img")

    total_images = len(images)

    missing_alt = 0

    for image in images:
        alt_text = image.get("alt")

        if alt_text is None or not alt_text.strip():
            missing_alt += 1

    images_with_alt = total_images - missing_alt

    if total_images == 0:
        status = "NOT_APPLICABLE"
        percentage = 0
    else:
        percentage = round(
            (images_with_alt / total_images) * 100, 2
        )

        status = "PASS" if missing_alt == 0 else "FAIL"

    return {
        "total_images": total_images,
        "images_with_alt": images_with_alt,
        "missing_alt": missing_alt,
        "alt_coverage_percentage": percentage,
        "status": status
    }