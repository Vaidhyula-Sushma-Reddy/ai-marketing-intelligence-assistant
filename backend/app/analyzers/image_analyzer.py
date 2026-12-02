from bs4 import BeautifulSoup


def analyze_images(html: str):
    soup = BeautifulSoup(html, "html.parser")

    images = soup.find_all("img")

    total_images = len(images)

    # No alt attribute at all: screen readers and search engines get nothing.
    missing_alt = sum(1 for image in images if image.get("alt") is None)

    # alt="" is the correct way to mark a decorative image (icons, spacers),
    # so it is not counted as missing. This matches the accessibility rule
    # used by Lighthouse/axe. It is reported separately so a marketer can
    # check none of them are product images.
    empty_alt = sum(
        1 for image in images
        if image.get("alt") is not None and not image.get("alt").strip()
    )

    images_with_alt = total_images - missing_alt

    if total_images == 0:
        status = "NOT_APPLICABLE"
        percentage = 100.0
    else:
        percentage = round(
            (images_with_alt / total_images) * 100, 2
        )

        status = "PASS" if missing_alt == 0 else "FAIL"

    return {
        "total_images": total_images,
        "images_with_alt": images_with_alt,
        "missing_alt": missing_alt,
        "decorative_empty_alt": empty_alt,
        "alt_coverage_percentage": percentage,
        "status": status
    }
