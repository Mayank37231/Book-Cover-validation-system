from django.db import migrations, models


class Migration(migrations.Migration):
    initial = True

    dependencies = []

    operations = [
        migrations.CreateModel(
            name="CoverValidation",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("isbn", models.CharField(max_length=32)),
                ("file_name", models.CharField(max_length=260)),
                ("status", models.CharField(choices=[("PASS", "Pass"), ("REVIEW NEEDED", "Review Needed")], max_length=24)),
                ("confidence", models.FloatField(default=0)),
                ("issue_type", models.CharField(blank=True, max_length=120)),
                ("severity", models.CharField(blank=True, max_length=40)),
                ("correction_instructions", models.TextField(blank=True)),
                ("annotations_url", models.CharField(blank=True, max_length=500)),
                ("metadata", models.JSONField(blank=True, default=dict)),
                ("airtable_record_id", models.CharField(blank=True, max_length=120)),
                ("email_preview", models.TextField(blank=True)),
                ("revision", models.PositiveIntegerField(default=1)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
            ],
            options={"ordering": ["-created_at"]},
        ),
    ]
