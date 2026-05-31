from django.db import models


class CoverValidation(models.Model):
    STATUS_PASS = "PASS"
    STATUS_REVIEW = "REVIEW NEEDED"

    STATUS_CHOICES = [
        (STATUS_PASS, "Pass"),
        (STATUS_REVIEW, "Review Needed"),
    ]

    isbn = models.CharField(max_length=32)
    file_name = models.CharField(max_length=260)
    status = models.CharField(max_length=24, choices=STATUS_CHOICES)
    confidence = models.FloatField(default=0)
    issue_type = models.CharField(max_length=120, blank=True)
    severity = models.CharField(max_length=40, blank=True)
    correction_instructions = models.TextField(blank=True)
    annotations_url = models.CharField(max_length=500, blank=True)
    metadata = models.JSONField(default=dict, blank=True)
    airtable_record_id = models.CharField(max_length=120, blank=True)
    email_preview = models.TextField(blank=True)
    revision = models.PositiveIntegerField(default=1)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.isbn} - {self.status} ({self.confidence:.0%})"
