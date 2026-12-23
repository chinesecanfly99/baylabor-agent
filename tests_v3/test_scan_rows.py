"""Geometry and conservative OCR decisions, independent of any benchmark answers."""
from __future__ import annotations

import unittest
from unittest.mock import patch

from PIL import Image

from baylabor.scan_rows import _consensus, normalize, reconstruct


def grid(rows, scale=1):
    words = []
    for line, row in enumerate(rows):
        for index, text in enumerate(row):
            if text is None:
                continue
            words.append({"t": text, "x": (40 + 180 * index) * scale, "y": (35 + 56 * line) * scale,
                          "w": len(text) * 9 * scale, "h": 18 * scale})
    # Simulate an OCR engine returning columns out of order.
    return list(reversed(words))


class ScanRowsTest(unittest.TestCase):
    def test_missing_cell_does_not_shift_next_column_or_next_row(self):
        sample = [
            ["Row", "File", "Period", "Reference", "Amount"],
            ["101", "L27", "2024一11", "X5128", "452·71"],
            ["102", "K82", None, "Y9912", "662·17"],
            ["103", "M81", "2024一09", "X7129", "222·12"],
        ]
        for scale in (1, 2):
            result = reconstruct(grid(sample, scale))["rows"]
            self.assertEqual([r["number"] for r in result], ["101", "102", "103"])
            self.assertEqual(result[1]["review_columns"], [3])
            self.assertIsNone(result[1]["cells"][2]["value"])
            self.assertEqual(result[1]["cells"][3]["value"], "Y9912")
            self.assertEqual(result[2]["cells"][2]["value"], "2024-09")
            self.assertEqual(result[0]["cells"][4]["value"], "452.71")
            self.assertIn("452·71", result[0]["raw_line"])

    def test_does_not_impute_missing_amount(self):
        result = reconstruct(grid([["Row", "Currency", "Amount"], ["17", "SGD", None]]))
        self.assertIsNone(result["rows"][0]["cells"][2]["value"])
        self.assertEqual(result["rows"][0]["review_columns"], [3])

    def test_non_unique_rows_and_multiple_headers_fail_closed(self):
        for rows in ([], [["A", "B", "C"], ["1", "Q9", "100"]],
                     [["No", "ID", "State"], ["23", "A1", "OK"], ["23", "A2", "OK"]],
                     [["No", "ID", "State"], ["Row", "Item", "State"], ["1", "F3", "OK"]]):
            with self.subTest(rows=rows), self.assertRaises(ValueError):
                reconstruct(grid(rows))

    def test_unresolved_label_preserves_raw_reading(self):
        result = reconstruct(grid([["Row", "Key", "Action"], ["5", "K09", "VER工FIED"]]))
        cell = result["rows"][0]["cells"][2]
        self.assertTrue(cell["bbox"])
        self.assertEqual(cell["raw"], "VER工FIED")
        self.assertEqual(cell["source"], "review")
        self.assertIsNone(cell["value"])

    def test_corroboration_requires_multiple_readings_and_no_competitor(self):
        self.assertIsNone(_consensus("BL工ND", ["BLIND", "BL工ND"]))
        self.assertIsNone(_consensus("BL工ND", ["BLIND", "BLIND", "BLAND"]))
        self.assertIsNone(_consensus("BL工ND", ["GRAND", "GRAND"]))
        self.assertEqual(_consensus("BL工ND", ["BLIND", "BLIND"]), "BLIND")

    def test_retry_cannot_overwrite_numeric_evidence(self):
        words = grid([["Row", "Key", "Action"], ["7", "X35", "VER工FIED / 688·23"]])
        # Split the label from the amount as separate OCR word boxes.
        combined = next(w for w in words if "/" in w["t"])
        combined.update(t="VER工FIED", w=75)
        words.extend([dict(combined, t="/", x=490, w=8), dict(combined, t="688·23", x=513, w=52)])
        rereads = [dict(t="VERIFIED", x=10, y=12+110*i, w=70, h=18) for i in range(2)]
        with patch("baylabor.scan_rows._words", return_value=rereads):
            result = reconstruct(words, Image.new("L", (690, 150), 255))
        cell = result["rows"][0]["cells"][2]
        self.assertEqual(cell["value"], "VERIFIED / 688.23")
        self.assertEqual(cell["source"], "repeat_ocr")
        self.assertEqual(cell["raw"], "VER工FIED / 688·23")

    def test_typography_normalization_never_invents_digits(self):
        self.assertEqual(normalize("４２ · ５０"), "42.50")
        self.assertEqual(normalize("O1·9I"), "O1·9I")
        self.assertEqual(normalize("工"), "工")
