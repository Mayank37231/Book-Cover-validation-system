from pathlib import Path

from django.core.files.storage import default_storage
from django.http import JsonResponse
from django.shortcuts import render
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_GET, require_POST

from .models import CoverValidation
from .services.integrations import build_airtable_payload, build_author_email
from .services.validator import validate_cover_file


def cover_page(request):
    return render(request, "covers.html")


@csrf_exempt
@require_POST
def validate_cover_api(request):
    upload = request.FILES.get("cover")
    if not upload:
        return JsonResponse({"error": "Upload a PDF or PNG cover file."}, status=400)

    safe_name = Path(upload.name).name
    stored_path = default_storage.save(f"cover_uploads/{safe_name}", upload)
    absolute_path = default_storage.path(stored_path)
    result = validate_cover_file(absolute_path, safe_name)

    validation = CoverValidation.objects.create(
        isbn=result["isbn"],
        file_name=safe_name,
        status=result["status"],
        confidence=result["confidence"],
        issue_type=result["issue_type"],
        severity=result["severity"],
        correction_instructions=result["correction_instructions"],
        annotations_url=result["annotations_url"],
        metadata={"issues": result["issues"], **result["metadata"]},
        revision=_next_revision(result["isbn"]),
    )
    validation.airtable_record_id = f"demo-{validation.id:05d}"
    validation.email_preview = build_author_email(validation)
    validation.save(update_fields=["airtable_record_id", "email_preview"])

    payload = _validation_payload(validation)
    payload["airtable"] = build_airtable_payload(validation)
    payload["emailPreview"] = validation.email_preview
    return JsonResponse(payload)


@require_GET
def cover_results_api(request):
    records = CoverValidation.objects.all()[:100]
    return JsonResponse({"results": [_validation_payload(record) for record in records]})


def _next_revision(isbn):
    latest = CoverValidation.objects.filter(isbn=isbn).order_by("-revision").first()
    return (latest.revision + 1) if latest else 1


def _validation_payload(validation):
    return {
        "id": validation.id,
        "isbn": validation.isbn,
        "fileName": validation.file_name,
        "status": validation.status,
        "confidence": validation.confidence,
        "issueType": validation.issue_type,
        "severity": validation.severity,
        "correctionInstructions": validation.correction_instructions,
        "annotationsUrl": validation.annotations_url,
        "revision": validation.revision,
        "createdAt": validation.created_at.isoformat(),
        "metadata": validation.metadata,
    }
