from django.utils import timezone

from support.models import Author


def build_airtable_payload(validation):
    return {
        "Book ID": validation.isbn,
        "Detection timestamp": validation.created_at.isoformat() if validation.created_at else timezone.now().isoformat(),
        "Issue type": validation.issue_type or "None",
        "Severity": validation.severity or "None",
        "Status": validation.status,
        "Confidence score": f"{validation.confidence:.0%}",
        "Visual annotations URL": validation.annotations_url,
        "Correction instructions": validation.correction_instructions,
        "Revision": validation.revision,
    }


def build_author_email(validation):
    author = _find_author_by_isbn(validation.isbn)
    greeting = f"Hi {author.name}," if author else "Hi there,"
    title = author.book_title if author else "your book"
    if validation.status == "PASS":
        body = [
            greeting,
            "",
            f"Good news: the cover submitted for {title} passed the automated BookLeaf cover validation.",
            f"Status: PASS",
            f"Confidence score: {validation.confidence:.0%}",
            "",
            "No layout corrections are needed at this stage. Our team will continue with the next review step.",
            "",
            "Support: publishing@bookleafpub.com",
        ]
    else:
        markers = _issue_markers(validation)
        body = [
            greeting,
            "",
            f"We reviewed the cover submitted for {title} and it needs a quick correction before approval.",
            "Status: REVIEW NEEDED",
            f"Confidence score: {validation.confidence:.0%}",
            "",
            *markers,
            "",
            "Correction steps:",
            validation.correction_instructions or "Please review the highlighted safe-area guidance and resubmit a corrected cover.",
            "",
            "Expected resubmission timeline: within 48 hours so the publishing schedule can stay on track.",
            "Support: publishing@bookleafpub.com",
        ]
    return "\n".join(body)


def _find_author_by_isbn(isbn):
    compact = isbn.replace("-", "")
    for author in Author.objects.exclude(isbn=""):
        if author.isbn == isbn or author.isbn.replace("-", "") == compact:
            return author
    return None


def _issue_markers(validation):
    issue = validation.issue_type
    if issue == "award_badge_overlap":
        return ["[x] Overlapping text detected in the Emily Dickinson Award badge area"]
    if issue == "low_resolution":
        return ["[x] Low resolution"]
    if issue == "safe_margin_violation":
        return ["[x] Text is too close to the trim/safe-margin boundary"]
    if issue:
        return [f"[x] {issue.replace('_', ' ').title()}"]
    return ["[x] Potential layout issue detected"]
