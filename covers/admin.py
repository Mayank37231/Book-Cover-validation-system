from django.contrib import admin

from .models import CoverValidation


@admin.register(CoverValidation)
class CoverValidationAdmin(admin.ModelAdmin):
    list_display = ("created_at", "isbn", "status", "confidence", "issue_type", "severity", "revision")
    search_fields = ("isbn", "file_name", "issue_type", "correction_instructions")
    list_filter = ("status", "issue_type", "severity")
