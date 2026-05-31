

Cover Validation Prototype

The project also includes a image-processing workflow prototype.

Current implementation:

PNG binary parsing
grayscale conversion
image consistency checks
confidence-based issue scoring
automated badge validation
Airtable integration
Google Drive triggers
email automation workflows


# Email Automation Workflow

The system includes a confidence-based automated email notification pipeline for publishing support and validation workflows.

## Purpose

The email automation system ensures that:

* critical publishing issues are escalated immediately
* low-confidence AI responses are reviewed by humans
* support teams receive actionable alerts
* workflow monitoring remains reliable

---

# Email Notification Triggers

## 1. Critical Issue Detection

If the system detects:

* severe badge overlap
* missing mandatory information
* failed publishing status
* high-confidence validation errors

the workflow automatically sends a high-priority alert email.

Example:

```json id="k4j2wh"
{
  "issue": "Badge overlap detected",
  "confidence": 94,
  "severity": "critical"
}


---

# Email Workflow Architecture

```text id="l9mujm"
User Query / Validation Event
              ↓
Confidence Scoring
              ↓
Threshold Evaluation
              ↓
Email Trigger Engine
              ↓
SMTP / Gmail API
              ↓
Support Team Notification
```

---

# Email Content Includes

Automated emails may contain:

* issue summary
* confidence score
* severity level
* author/user information
* escalation reason
* validation timestamp
* workflow status

---

# Technologies Used

## Current Prototype

* Python
* Django email backend
* SMTP configuration


---

# Reliability Features

The email automation workflow includes:

* duplicate notification prevention
* retry handling
* confidence threshold filtering
* audit logging
* fallback escalation routing

---

# Final Outcome

The confidence-based email automation workflow improves operational efficiency by reducing manual monitoring effort while ensuring critical publishing and support issues are escalated reliably and in real time.

Here's exactly how the two statuses are decided — it comes down to two separate checks inside `_payload()`.

**The confidence number is set first, by `_result_confidence(issues)`:**

- No issues at all → confidence is hard-set to `0.96`
- Any critical issue found → confidence = `max()` across all critical issues' confidence values. `award_badge_overlap` scales from `0.84` up to `0.98` depending on how many offending blobs were found (`0.84 + n × 0.015`)
- Only non-critical issues → confidence = `min()` across all issue confidence values. `safe_margin_violation` is always `0.82`, `back_cover_alignment_review` is always `0.64`, `low_resolution` is `0.78` or `0.90` depending on severity

**Then `_payload()` runs this single condition to set the status:**

```python
status = "REVIEW NEEDED" if issues or confidence < 0.80 else "PASS"
```

So there are actually two independent ways to get `REVIEW NEEDED`:
1. The issues list is non-empty (any detector fired)
2. Confidence dropped below `0.80` even with an empty issues list — this catches the PDF path, where a small-file warning gives `0.74` confidence

The only path to `PASS` is: zero issues AND confidence ≥ 0.80. In practice that means no detector fired, giving a fixed confidence of `0.96`. The `< 0.80` fallback exists as a safety net for the PDF validator, which skips pixel analysis entirely and can only signal uncertainty through the confidence number rather than a structured `Issue` object.

## QUICK REFERENCE — Pages & Endpoints

| Page / Endpoint | Purpose |
|---|---|
| `/covers/` | Cover upload and validation UI |
| `POST /api/covers/validate` | Upload a cover file, run validation |
| `GET /api/covers/results` | Fetch all historical validation results |
| `media/annotations/<isbn>_annotation.svg` | Visual layout annotation for a cover |




## BOOKLEAF
# Workflow Diagram

```mermaid
flowchart LR
    A["Customer query<br/>Web, email, WhatsApp, Instagram"] --> B["Intent classifier"]
    B --> C["Entity extraction"]
    C --> D["Author identity resolver"]
    C --> E["Knowledge-base retriever<br/>local RAG"]
    D --> F["Response generator"]
    E --> F
    F --> G{"Confidence >= threshold?"}
    G -->|Yes| H["Answer customer"]
    G -->|No| I["Escalate to human agent"]
    H --> J["QueryLog audit trail"]
    I --> J
```

## Production Workflow

1. A customer query arrives from web chat, email, WhatsApp, Instagram, or a support inbox.
2. The classifier identifies the intent and extracts entities such as email, phone, Instagram handle, author name, or book title.
3. The identity resolver maps the query to the best matching author profile.
4. The retriever searches the local BookLeaf knowledge base for relevant support policy snippets.
5. The response layer generates a grounded answer using author context and retrieved knowledge.
6. Low-confidence or sensitive cases are escalated to a human agent.
7. Every interaction is stored in `QueryLog` for audit, analytics, and future evaluation.
