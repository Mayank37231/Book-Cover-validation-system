# Automated Book Cover Validation System — `covers` App

Computer-vision cover QA module for the BookLeaf publishing automation platform. Accepts a book cover PNG or PDF, runs pixel-level layout analysis without any external ML dependency, flags violations, generates an SVG annotation overlay, builds an Airtable-ready payload, and drafts an author notification email — all in a single synchronous API call.

---

## Table of contents

- [Overview](#overview)
- [File layout](#file-layout)
- [Validation rules](#validation-rules)
- [API reference](#api-reference)
- [Data model](#data-model)
- [Services](#services)
- [File naming convention](#file-naming-convention)
- [Configuration](#configuration)
- [Django Admin](#django-admin)
- [Running locally](#running-locally)
- [Adding a new issue detector](#adding-a-new-issue-detector)

---

## Overview

```
Browser / client
    │
    │  POST /api/covers/validate  (multipart, field: "cover")
    ▼
covers/views.py  ──►  services/validator.py  ──►  services/png_reader.py
                              │
                    ┌─────────┴──────────┐
                    ▼                    ▼
          4 issue detectors      SVG annotation writer
          (badge, margin,        /media/annotations/
           quality, alignment)
                    │
                    ▼
          CoverValidation.save()
                    │
          ┌─────────┴──────────┐
          ▼                    ▼
  build_airtable_payload  build_author_email
  (integrations.py)       (integrations.py)
          │
          ▼
    JsonResponse → UI
```

---

## File layout

```
covers/
├── admin.py                   Django Admin registration
├── apps.py                    AppConfig (name = "covers")
├── models.py                  CoverValidation ORM model
├── urls.py                    URL patterns (3 routes)
├── views.py                   HTTP views + revision logic
├── tests.py                   Test stubs (extend me!)
├── migrations/
│   └── 0001_initial.py        Initial schema migration
└── services/
    ├── __init__.py
    ├── validator.py            Core analysis pipeline
    ├── png_reader.py           Zero-dependency PNG decoder
    └── integrations.py        Airtable payload + email builder
```

---

## Validation rules

All measurements are derived from the physical print spec at runtime — no hard-coded pixel values.

| Constant | Value | Description |
|---|---|---|
| `FRONT_WIDTH_IN` | 5 | Front cover width in inches |
| `FRONT_HEIGHT_IN` | 8 | Front cover height in inches |
| `SAFE_MARGIN_MM` | 3 | Minimum clearance from all trim edges |
| `BADGE_ZONE_MM` | 9 | Reserved bottom zone for the Emily Dickinson Award badge |
| Min resolution | 1500 × 2400 px | Equivalent to 300 DPI for 5 × 8 in |

### Issue types

| `issue_type` | Severity | Trigger |
|---|---|---|
| `award_badge_overlap` | critical | Text-like connected components intersect the bottom 9 mm zone |
| `safe_margin_violation` | medium | Text components extend outside the 3 mm safe area on any edge |
| `low_resolution` | medium | Image dimensions below 1500 × 2400 px (PNG) or file < 30 KB (PDF) |
| `possible_blur_or_blank_cover` | low | Edge-transition density < 0.2 % across sampled pixel pairs |
| `back_cover_alignment_review` | low | ≥ 4 lower-half text blocks have left-edge spread > 12 % of image width |
| `unsupported_format` | high | File extension is not `.png` or `.pdf` |
| `image_read_error` | high | PNG decoder raised `PngReadError` or `OSError` |
| `pdf_read_error` | high | PDF does not start with `%PDF` magic bytes |

### Confidence scoring

- No issues → `0.96`
- Any critical issue → `max(confidence)` across critical issues
- Non-critical issues only → `min(confidence)` across all issues
- Status is set to `REVIEW NEEDED` when issues exist **or** confidence < 0.80

---

## API reference

### `POST /api/covers/validate`

Upload a cover file for analysis.

**Request** — multipart form data, field name `cover`.

**Response** — `200 application/json`

```json
{
  "id": 42,
  "isbn": "9798898652364",
  "fileName": "9798898652364_text.png",
  "status": "REVIEW NEEDED",
  "confidence": 0.64,
  "issueType": "safe_margin_violation",
  "severity": "medium",
  "correctionInstructions": "Keep all author name and cover text at least 3mm from trim edges…",
  "annotationsUrl": "/media/annotations/9798898652364_text_annotation.svg",
  "revision": 2,
  "createdAt": "2026-05-30T15:07:44.467929+00:00",
  "metadata": { "image": { "width": 1200, "height": 1920 }, "rules": { … }, "issues": [ … ] },
  "airtable": { "Book ID": "9798898652364", … },
  "emailPreview": "Hi there,\n\nWe reviewed the cover…"
}
```

**Error** — `400` if no file is provided.

---

### `GET /api/covers/results`

Return the 100 most recent validation records (newest first).

**Response**

```json
{
  "results": [ { … }, { … } ]
}
```

Each item is the same shape as the `POST` response (without the `airtable` and `emailPreview` keys).

---

### `GET /covers/`

Renders `covers.html` — the Cover QA UI.

---

## Data model

`covers.models.CoverValidation`

| Field | Type | Notes |
|---|---|---|
| `isbn` | CharField(32) | Extracted from filename via regex |
| `file_name` | CharField(260) | Original uploaded filename |
| `status` | CharField | `"PASS"` or `"REVIEW NEEDED"` |
| `confidence` | FloatField | 0.0 – 1.0 |
| `issue_type` | CharField(120) | Primary issue slug (empty on PASS) |
| `severity` | CharField(40) | `critical` / `medium` / `low` / `high` |
| `correction_instructions` | TextField | `"\n"`-joined instruction strings |
| `annotations_url` | CharField(500) | Path to SVG overlay under `/media/` |
| `metadata` | JSONField | Raw issues list + rules snapshot |
| `airtable_record_id` | CharField(120) | `"demo-00001"` in demo; real ID in prod |
| `email_preview` | TextField | Pre-rendered author email body |
| `revision` | PositiveIntegerField | Auto-incremented per ISBN |
| `created_at` | DateTimeField | Auto set on create |
| `updated_at` | DateTimeField | Auto set on save |

Default ordering: `-created_at` (newest first).

---

## Services

### `services/validator.py`

Core analysis pipeline. Entry point: `validate_cover_file(path, file_name=None)`.

**PNG path** — calls `read_png()` → builds a grayscale brightness matrix → runs flood-fill connected-component analysis → applies four detection passes → writes an SVG annotation → returns a payload dict.

**PDF path** — reads file header and size only (no pixel analysis in demo mode). Flags missing `%PDF` magic or suspiciously small files.

Key internal functions:

| Function | Purpose |
|---|---|
| `extract_isbn(file_name)` | Regex + fallback ISBN extraction |
| `_rules(width, height)` | Computes pixel boundaries from physical print spec |
| `_connected_components(mask, w, h)` | 4-connected flood fill, returns bbox + pixel count per blob |
| `_looks_like_text_component(c, w, h)` | Density + aspect-ratio heuristic to identify text regions |
| `_badge_overlap_issues(…)` | Detects text intersecting the award zone |
| `_safe_margin_issues(…)` | Detects text outside the 3 mm margin rectangle |
| `_quality_issues(…)` | Checks resolution and edge-transition density |
| `_alignment_issues(…)` | Checks left-edge consistency of lower-half text blocks |
| `_write_svg_annotation(…)` | Writes a per-cover SVG overlay to `/media/annotations/` |

---

### `services/png_reader.py`

Zero-dependency PNG decoder (stdlib only — `struct`, `zlib`). Supports 8-bit non-interlaced PNGs with color types 0 (grayscale), 2 (RGB), 4 (grayscale+alpha), 6 (RGBA). Returns `{"width": int, "height": int, "grayscale": [[int, …], …]}`.

Raises `PngReadError` for:
- Non-PNG magic bytes
- Non-8-bit depth
- Interlaced files (→ use production OCR renderer)
- Indexed color (→ convert first)

---

### `services/integrations.py`

Two builder functions called after the validation record is saved:

**`build_airtable_payload(validation)`** — returns a dict matching the Airtable field schema. In demo mode the caller stores this in the JSON response; a production integration would POST it to Airtable's API and store the returned record ID.

**`build_author_email(validation)`** — looks up the author via `support.models.Author` (ISBN match with hyphen-stripping). Falls back to a generic greeting and `"your book"` if no record is found. Branches on `status`: generates a congratulatory email on PASS, or a correction-request email with `_issue_markers()` on REVIEW NEEDED.

---

## File naming convention

Files **must** be named `{ISBN}_text.{ext}` where `ext` is `png` or `pdf`.

```
9798898652364_text.png   ✓
9789373145068_text.pdf   ✓
cover.png                ✓  (ISBN extracted from stem prefix, less accurate)
my cover.png             ✗  (spaces cause issues with storage paths)
```

The regex used: `([0-9Xx-]{10,20})_text\.(png|pdf)$`

---

## Configuration

The validator reads the following Django settings:

| Setting | Used for |
|---|---|
| `MEDIA_ROOT` | Writing SVG annotation files |
| `MEDIA_URL` | Building the `annotations_url` path returned in responses |
| `DEFAULT_FILE_STORAGE` | Saving uploaded cover files under `cover_uploads/` |

Ensure `MEDIA_ROOT` is writable and `MEDIA_URL` is served in development:

```python
# settings.py
MEDIA_ROOT = BASE_DIR / "media"
MEDIA_URL  = "/media/"
```

```python
# urls.py (project-level, development only)
from django.conf import settings
from django.conf.urls.static import static

urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
```

---

## Django Admin

The `CoverValidationAdmin` class provides:

- **List view**: timestamp, ISBN, status, confidence, issue type, severity, revision
- **Search**: ISBN, file name, issue type, correction instructions (full-text)
- **Filters**: status, issue type, severity

Access at `/admin/covers/covervalidation/`.

---

## Running locally

```bash
# 1. Install dependencies (Django + any project deps)
pip install -r requirements.txt

# 2. Apply migrations
python manage.py migrate

# 3. Start the dev server
python manage.py runserver

# 4. Open the Cover QA UI
open http://127.0.0.1:8000/covers/
```

To test the API directly:

```bash
curl -X POST http://127.0.0.1:8000/api/covers/validate \
     -F "cover=@9798898652364_text.png"
```

The `Issue` dataclass fields:

| Field | Type | Description |
|---|---|---|
| `issue_type` | str | Snake-case slug, e.g. `"my_new_issue"` |
| `severity` | str | `"critical"` / `"medium"` / `"low"` / `"high"` |
| `confidence` | float | 0.0 – 1.0 |
| `message` | str | Internal description (not shown to author) |
| `instruction` | str | Correction step shown to author |
| `bbox` | tuple or None | `(x1, y1, x2, y2)` pixel coords for SVG highlight |

## QUICK REFERENCE — Pages & Endpoints

| Page / Endpoint | Purpose |
|---|---|
| `/covers/` | Cover upload and validation UI |
| `POST /api/covers/validate` | Upload a cover file, run validation |
| `GET /api/covers/results` | Fetch all historical validation results |
| `media/annotations/<isbn>_annotation.svg` | Visual layout annotation for a cover |











# BookLeaf AI Customer Support Automation POC

Submission-ready prototype for the AI Researcher / AI Innovation Engineer assignment. The selected use case is **Customer Support Automation** for BookLeaf author support.

The app handles natural-language author queries, resolves author data from SQLite, enriches answers with a local knowledge base, unifies cross-platform identities, escalates low-confidence cases, and logs every interaction.

## Features

- Chat API and premium web chat page
- Intent classification with OpenAI when available and keyword fallback when not
- SQLite author database with Django ORM
- Lightweight local RAG over seeded BookLeaf support articles
- Identity matching across email, phone, Instagram handle, name, and book title
- Query logs dashboard with filters and export-ready JSON endpoint
- Confidence threshold with automatic escalation below 80%
- Research and architecture report in [REPORT.md](REPORT.md)
- Workflow diagram in [workflow.md](workflow.md)
- Demo walkthrough in [DEMO_WALKTHROUGH.md](DEMO_WALKTHROUGH.md)
- Submission checklist in [SUBMISSION.md](SUBMISSION.md)

## Quick Start

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python manage.py migrate
python manage.py seed_demo
python manage.py runserver
```

Open:

- Chat: http://127.0.0.1:8000/
- Identity: http://127.0.0.1:8000/identity/
- Logs: http://127.0.0.1:8000/logs/
- Admin: http://127.0.0.1:8000/admin/

Optional `.env`:

```env
OPENAI_API_KEY=your_key_here
OPENAI_MODEL=gpt-4.1-mini
DJANGO_SECRET_KEY=change-me
DEBUG=True
CONFIDENCE_THRESHOLD=0.80
```

Without `OPENAI_API_KEY`, the app uses the offline fallback classifier and template responses.

## Verification

```powershell
python manage.py test
python manage.py check
```

## Deliverables

- GitHub repository: this project folder after pushing to GitHub
- Documentation/report: [REPORT.md](REPORT.md)
- Demo video or walkthrough: [DEMO_WALKTHROUGH.md](DEMO_WALKTHROUGH.md)
- Screenshots/workflow diagrams: [workflow.md](workflow.md)
- Working prototype/POC: Django app in this repository

## Demo Flow

1. Open `http://127.0.0.1:8000/`.
2. Ask `Is my book live yet?` with `sara.johnson@example.com`.
3. Ask `blue triangle banana` to demonstrate low-confidence escalation.
4. Open `http://127.0.0.1:8000/logs/` to show the audit trail.
5. Open `http://127.0.0.1:8000/identity/` and search `Sara Jonson` to show fuzzy identity linking.

## Import Your Markdown Knowledge Base

After migration, import your converted Google Drive Markdown file:

```powershell
python manage.py import_kb_md "C:\path\to\bookleaf-kb.md"
```

The importer expects category headings as `## Category` and article headings as `### Article title`. The built-in `seed_demo` command already adds a starter KB, so importing your file will expand or replace matching article titles.
