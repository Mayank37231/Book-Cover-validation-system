import io
import json
import struct
import zlib

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase

from covers.models import CoverValidation
from support.management.commands.seed_demo import AUTHORS


class CoverValidationTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        from django.core.management import call_command

        call_command("seed_demo", verbosity=0)

    def test_passes_clean_cover_with_text_above_award_zone(self):
        upload = SimpleUploadedFile(
            "9788119123029_text.png",
            _png_with_boxes(_clean_cover_boxes()),
            content_type="image/png",
        )

        response = self.client.post("/api/covers/validate", {"cover": upload})

        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(payload["status"], "PASS")
        self.assertGreaterEqual(payload["confidence"], 0.9)
        self.assertEqual(payload["issueType"], "")
        self.assertIn("Aarav Mehta", payload["emailPreview"])
        self.assertEqual(CoverValidation.objects.count(), 1)

    def test_flags_text_crossing_bottom_award_zone(self):
        upload = SimpleUploadedFile(
            "9788119123029_text.png",
            _png_with_boxes(_clean_cover_boxes() + [(500, 2280, 980, 2320)]),
            content_type="image/png",
        )

        response = self.client.post("/api/covers/validate", {"cover": upload})

        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(payload["status"], "REVIEW NEEDED")
        self.assertEqual(payload["issueType"], "award_badge_overlap")
        self.assertEqual(payload["severity"], "critical")
        self.assertIn("bottom 9mm", payload["correctionInstructions"])
        self.assertIn("[x] Overlapping text detected", payload["emailPreview"])
        self.assertTrue(payload["annotationsUrl"].endswith("_annotation.svg"))

    def test_results_endpoint_returns_validation_history(self):
        upload = SimpleUploadedFile(
            "9788119123012_text.png",
            _png_with_boxes(_clean_cover_boxes()),
            content_type="image/png",
        )
        self.client.post("/api/covers/validate", {"cover": upload})

        response = self.client.get("/api/covers/results")

        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(len(payload["results"]), 1)
        self.assertEqual(payload["results"][0]["isbn"], "9788119123012")


def _clean_cover_boxes():
    return [
        (360, 420, 1140, 500),
        (520, 760, 980, 820),
        (620, 2050, 880, 2105),
        (660, 2180, 840, 2220),
    ]


def _png_with_boxes(boxes, width=1500, height=2400):
    rows = []
    for y in range(height):
        row = bytearray()
        for x in range(width):
            value = 255
            for x1, y1, x2, y2 in boxes:
                if x1 <= x < x2 and y1 <= y < y2:
                    value = 20
                    break
            row.extend((value, value, value))
        rows.append(b"\x00" + bytes(row))
    raw = b"".join(rows)
    return (
        b"\x89PNG\r\n\x1a\n"
        + _chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
        + _chunk(b"IDAT", zlib.compress(raw, 6))
        + _chunk(b"IEND", b"")
    )


def _chunk(kind, data):
    crc = zlib.crc32(kind + data) & 0xFFFFFFFF
    return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", crc)
