import math
import os
import re
from dataclasses import dataclass
from pathlib import Path

from django.conf import settings

from .png_reader import PngReadError, read_png


FRONT_WIDTH_IN = 5
FRONT_HEIGHT_IN = 8
SAFE_MARGIN_MM = 3
BADGE_ZONE_MM = 9
MM_PER_INCH = 25.4


@dataclass
class Issue:
    issue_type: str
    severity: str
    confidence: float
    message: str
    instruction: str
    bbox: tuple | None = None


def validate_cover_file(path, file_name=None):
    file_name = file_name or os.path.basename(path)
    isbn = extract_isbn(file_name)
    extension = Path(file_name).suffix.lower()

    if extension == ".png":
        return _validate_png(path, file_name, isbn)
    if extension == ".pdf":
        return _validate_pdf(path, file_name, isbn)

    issue = Issue(
        "unsupported_format",
        "high",
        0.99,
        "Unsupported file format.",
        "Upload the front cover as a PNG or PDF named ISBN_text.extension.",
    )
    return _payload(file_name, isbn, None, [issue], 0.99)


def extract_isbn(file_name):
    match = re.match(r"([0-9Xx-]{10,20})_text\.(png|pdf)$", file_name)
    return match.group(1) if match else Path(file_name).stem.split("_")[0]


def _validate_png(path, file_name, isbn):
    try:
        image = read_png(path)
    except (OSError, PngReadError) as exc:
        issue = Issue(
            "image_read_error",
            "high",
            0.98,
            str(exc),
            "Re-export the cover as a standard non-interlaced PNG or submit the source PDF.",
        )
        return _payload(file_name, isbn, None, [issue], 0.98)

    width = image["width"]
    height = image["height"]
    dark_mask = [[pixel < 135 for pixel in row] for row in image["grayscale"]]
    components = _connected_components(dark_mask, width, height)
    rules = _rules(width, height)
    issues = []

    issues.extend(_badge_overlap_issues(components, rules, width, height))
    issues.extend(_safe_margin_issues(components, rules, width, height))
    issues.extend(_quality_issues(image, width, height))
    issues.extend(_alignment_issues(components, width, height))

    annotation_url = ""
    if issues:
        annotation_url = _write_svg_annotation(file_name, width, height, rules, issues)

    confidence = _result_confidence(issues)
    return _payload(file_name, isbn, annotation_url, issues, confidence, image_meta={"width": width, "height": height})


def _validate_pdf(path, file_name, isbn):
    with open(path, "rb") as handle:
        head = handle.read(2048)
        handle.seek(0, os.SEEK_END)
        size = handle.tell()

    issues = []
    if not head.startswith(b"%PDF"):
        issues.append(
            Issue(
                "pdf_read_error",
                "high",
                0.98,
                "The uploaded PDF header could not be read.",
                "Export a standards-compliant PDF or upload a PNG proof.",
            )
        )
    if size < 30_000:
        issues.append(
            Issue(
                "low_resolution",
                "medium",
                0.74,
                "PDF file size is unusually small for a print cover proof.",
                "Re-export the cover at print quality before resubmission.",
            )
        )

    confidence = 0.74 if issues else 0.88
    return _payload(file_name, isbn, "", issues, confidence, image_meta={"fileSize": size, "pdfMode": "metadata"})


def _rules(width, height):
    margin_x = round(width * (SAFE_MARGIN_MM / (FRONT_WIDTH_IN * MM_PER_INCH)))
    margin_y = round(height * (SAFE_MARGIN_MM / (FRONT_HEIGHT_IN * MM_PER_INCH)))
    badge_top = round(height * (1 - (BADGE_ZONE_MM / (FRONT_HEIGHT_IN * MM_PER_INCH))))
    return {
        "safe": (margin_x, margin_y, width - margin_x, badge_top),
        "badge": (0, badge_top, width, height),
        "marginX": margin_x,
        "marginY": margin_y,
        "badgeTop": badge_top,
    }


def _connected_components(mask, width, height):
    seen = [[False] * width for _ in range(height)]
    components = []
    for y in range(height):
        for x in range(width):
            if seen[y][x] or not mask[y][x]:
                continue
            stack = [(x, y)]
            seen[y][x] = True
            min_x = max_x = x
            min_y = max_y = y
            pixels = 0
            while stack:
                px, py = stack.pop()
                pixels += 1
                min_x, max_x = min(min_x, px), max(max_x, px)
                min_y, max_y = min(min_y, py), max(max_y, py)
                for nx, ny in ((px + 1, py), (px - 1, py), (px, py + 1), (px, py - 1)):
                    if 0 <= nx < width and 0 <= ny < height and not seen[ny][nx] and mask[ny][nx]:
                        seen[ny][nx] = True
                        stack.append((nx, ny))
            if pixels >= 3:
                components.append(
                    {
                        "bbox": (min_x, min_y, max_x + 1, max_y + 1),
                        "pixels": pixels,
                        "width": max_x - min_x + 1,
                        "height": max_y - min_y + 1,
                    }
                )
    return components


def _badge_overlap_issues(components, rules, width, height):
    badge = rules["badge"]
    offenders = []
    for component in components:
        bbox = component["bbox"]
        if not _intersects(bbox, badge):
            continue
        if _is_expected_badge_like(component, width, height):
            continue
        if _looks_like_text_component(component, width, height) or bbox[1] < badge[1]:
            offenders.append(component)

    if not offenders:
        return []

    merged = _merge([item["bbox"] for item in offenders])
    confidence = min(0.98, 0.84 + (len(offenders) * 0.015))
    return [
        Issue(
            "award_badge_overlap",
            "critical",
            confidence,
            "Text-like content intersects the bottom 9mm Emily Dickinson Award placement zone.",
            "Move the author name, subtitle, or decorative text above the bottom 9mm reserved award zone and keep it inside the 3mm safe margins.",
            merged,
        )
    ]


def _safe_margin_issues(components, rules, width, height):
    margin_x = rules["marginX"]
    margin_y = rules["marginY"]
    badge_top = rules["badgeTop"]
    offenders = []
    for component in components:
        if not _looks_like_text_component(component, width, height):
            continue
        x1, y1, x2, y2 = component["bbox"]
        if x1 < margin_x or x2 > width - margin_x or y1 < margin_y or y2 > badge_top:
            offenders.append(component)
    if not offenders:
        return []
    return [
        Issue(
            "safe_margin_violation",
            "medium",
            0.82,
            "Text-like elements sit outside the safe area.",
            "Keep all author name and cover text at least 3mm from trim edges and above the bottom award zone.",
            _merge([item["bbox"] for item in offenders]),
        )
    ]


def _quality_issues(image, width, height):
    issues = []
    min_width = 1500
    min_height = 2400
    if width < min_width or height < min_height:
        confidence = 0.9 if width < 1000 or height < 1600 else 0.78
        issues.append(
            Issue(
                "low_resolution",
                "medium",
                confidence,
                f"Image is {width}x{height}px; print-ready 5x8 covers should be at least {min_width}x{min_height}px.",
                "Export the front cover at 300 DPI, minimum 1500x2400px for a 5x8 inch trim.",
            )
        )

    sample_step = max(1, math.floor(min(width, height) / 250))
    transitions = 0
    samples = 0
    rows = image["grayscale"]
    for y in range(1, height, sample_step):
        for x in range(1, width, sample_step):
            delta = abs(rows[y][x] - rows[y - 1][x]) + abs(rows[y][x] - rows[y][x - 1])
            transitions += 1 if delta > 70 else 0
            samples += 1
    if samples and transitions / samples < 0.002:
        issues.append(
            Issue(
                "possible_blur_or_blank_cover",
                "low",
                0.7,
                "Very low edge detail was detected.",
                "Check the exported cover visually for blur, pixelation, or missing artwork.",
            )
        )
    return issues


def _alignment_issues(components, width, height):
    textish = [item for item in components if _looks_like_text_component(item, width, height)]
    lower_text = [item for item in textish if item["bbox"][1] > height * 0.58]
    if len(lower_text) < 4:
        return []
    left_edges = [item["bbox"][0] for item in lower_text]
    if max(left_edges) - min(left_edges) > width * 0.12:
        return [
            Issue(
                "back_cover_alignment_review",
                "low",
                0.64,
                "Lower cover text blocks have inconsistent left alignment.",
                "Review the back-cover or lower-cover text block and align paragraphs to a common left edge.",
                _merge([item["bbox"] for item in lower_text]),
            )
        ]
    return []


def _looks_like_text_component(component, width, height):
    box_w = component["width"]
    box_h = component["height"]
    if box_h < max(4, height * 0.004) or box_h > height * 0.18:
        return False
    if box_w > width * 0.7 and box_h > height * 0.08:
        return False
    area = box_w * box_h
    density = component["pixels"] / area if area else 0
    return 0.04 <= density <= 0.92


def _is_expected_badge_like(component, width, height):
    box_w = component["width"]
    box_h = component["height"]
    x1, _, x2, _ = component["bbox"]
    centered = abs(((x1 + x2) / 2) - (width / 2)) < width * 0.25
    return centered and box_w > width * 0.18 and box_h > height * 0.018


def _intersects(a, b):
    return a[0] < b[2] and a[2] > b[0] and a[1] < b[3] and a[3] > b[1]


def _merge(boxes):
    return (
        min(box[0] for box in boxes),
        min(box[1] for box in boxes),
        max(box[2] for box in boxes),
        max(box[3] for box in boxes),
    )


def _result_confidence(issues):
    if not issues:
        return 0.96
    critical = [issue for issue in issues if issue.severity == "critical"]
    if critical:
        return max(issue.confidence for issue in critical)
    return min(issue.confidence for issue in issues)


def _payload(file_name, isbn, annotation_url, issues, confidence, image_meta=None):
    status = "REVIEW NEEDED" if issues or confidence < 0.8 else "PASS"
    primary = issues[0] if issues else None
    return {
        "isbn": isbn,
        "file_name": file_name,
        "status": status,
        "confidence": round(confidence, 3),
        "issue_type": primary.issue_type if primary else "",
        "severity": primary.severity if primary else "",
        "correction_instructions": "\n".join(issue.instruction for issue in issues),
        "annotations_url": annotation_url or "",
        "issues": [issue.__dict__ for issue in issues],
        "metadata": {
            "image": image_meta or {},
            "rules": {
                "frontCover": "5x8 inches",
                "safeMargins": "3mm each side",
                "awardZone": "bottom 9mm",
            },
        },
    }


def _write_svg_annotation(file_name, width, height, rules, issues):
    media_root = Path(settings.MEDIA_ROOT)
    annotation_dir = media_root / "annotations"
    annotation_dir.mkdir(parents=True, exist_ok=True)
    output_name = f"{Path(file_name).stem}_annotation.svg"
    output_path = annotation_dir / output_name
    rects = [
        f'<rect x="0" y="{rules["badgeTop"]}" width="{width}" height="{height - rules["badgeTop"]}" fill="#ff6b6b" opacity="0.18" stroke="#ff6b6b" stroke-width="4"/>',
        f'<rect x="{rules["marginX"]}" y="{rules["marginY"]}" width="{width - (2 * rules["marginX"])}" height="{rules["badgeTop"] - rules["marginY"]}" fill="none" stroke="#36d399" stroke-width="4"/>',
    ]
    for issue in issues:
        if issue.bbox:
            x1, y1, x2, y2 = issue.bbox
            rects.append(
                f'<rect x="{x1}" y="{y1}" width="{x2 - x1}" height="{y2 - y1}" fill="none" stroke="#f6c85f" stroke-width="6"/>'
            )
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}">'
        f'<rect width="{width}" height="{height}" fill="#101216"/>'
        + "".join(rects)
        + "</svg>"
    )
    output_path.write_text(svg, encoding="utf-8")
    return f"{settings.MEDIA_URL}annotations/{output_name}"
