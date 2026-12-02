#!/usr/bin/env python3
import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

try:
    from openpyxl import load_workbook
except ImportError:
    load_workbook = None

MODULE_PATH = Path(__file__).with_name("export_requests.py")
SPEC = importlib.util.spec_from_file_location("export_requests", MODULE_PATH)
EXPORT = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(EXPORT)


def sample_data():
    return {
        "schema_version": "1.0",
        "metadata": {
            "as_of": "2026-12-02T12:30:00+05:00",
            "timezone": "Asia/Yekaterinburg"
        },
        "requests": [
            {
                "id": "req-001",
                "created_at": "2026-12-01T09:15:00+05:00",
                "text": "Русский текст\nсо второй строкой",
                "status": "новый"
            },
            {
                "id": "req-002",
                "created_at": "2026-12-02T10:00:00+05:00",
                "text": "=HYPERLINK(\"https://example.invalid\",\"текст\")"
            }
        ],
        "clarifications": [
            {
                "id": "clar-001",
                "request_id": "req-001",
                "created_at": "2026-12-01T09:20:00+05:00",
                "text": "+Уточнение без преобразования"
            }
        ]
    }


@unittest.skipIf(load_workbook is None, "openpyxl is not installed")
class ExportTests(unittest.TestCase):
    def write_json(self, directory, data):
        path = Path(directory) / "input.json"
        path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        return path

    def test_round_trip_preserves_text_ids_dates_and_counts(self):
        data = sample_data()
        with tempfile.TemporaryDirectory() as directory:
            source = self.write_json(directory, data)
            output = Path(directory) / "output.xlsx"
            EXPORT.export_json(source, output)
            workbook = load_workbook(output, data_only=False)
            try:
                requests = workbook["Запросы"]
                clarifications = workbook["Уточнения"]
                metadata = workbook["Метаданные"]
                self.assertEqual(requests.max_row - 1, len(data["requests"]))
                self.assertEqual(clarifications.max_row - 1, len(data["clarifications"]))
                self.assertEqual(requests["A2"].value, data["requests"][0]["id"])
                self.assertEqual(requests["B2"].value, data["requests"][0]["created_at"])
                self.assertEqual(requests["C2"].value, data["requests"][0]["text"])
                self.assertEqual(requests["C3"].value, data["requests"][1]["text"])
                self.assertEqual(requests["C3"].data_type, "s")
                self.assertEqual(clarifications["D2"].value, data["clarifications"][0]["text"])
                values = {metadata.cell(row=row, column=1).value: metadata.cell(row=row, column=2).value for row in range(2, metadata.max_row + 1)}
                self.assertEqual(values["as_of"], data["metadata"]["as_of"])
                self.assertEqual(values["timezone"], data["metadata"]["timezone"])
                self.assertEqual(values["request_count"], "2")
                self.assertEqual(values["clarification_count"], "1")
            finally:
                workbook.close()

    def test_duplicate_request_id_is_rejected(self):
        data = sample_data()
        data["requests"].append(dict(data["requests"][0]))
        with self.assertRaisesRegex(EXPORT.ExportError, "duplicate request ID"):
            EXPORT.validate(data)

    def test_filter_covers_data_and_headers_are_frozen(self):
        data = sample_data()
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "filtered.xlsx"
            EXPORT.export_json(self.write_json(directory, data), output)
            workbook = load_workbook(output)
            try:
                self.assertEqual(workbook["Запросы"].auto_filter.ref, "A1:D3")
                self.assertEqual(workbook["Уточнения"].auto_filter.ref, "A1:D2")
                self.assertEqual(workbook["Запросы"].freeze_panes, "A2")
            finally:
                workbook.close()

    def test_existing_file_is_unchanged_without_overwrite(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "existing.xlsx"
            output.write_bytes(b"existing user content")
            with self.assertRaises(EXPORT.ExportError):
                EXPORT.export_json(self.write_json(directory, sample_data()), output)
            self.assertEqual(output.read_bytes(), b"existing user content")

    def test_duplicate_clarification_id_is_rejected(self):
        data = sample_data()
        data["clarifications"].append(dict(data["clarifications"][0]))
        with self.assertRaisesRegex(EXPORT.ExportError, "duplicate clarification ID"):
            EXPORT.validate(data)

    def test_invalid_date_and_timezone_are_rejected(self):
        for field, value in [("as_of", "not-a-date"), ("as_of", "2026-12-02T10:00:00"), ("timezone", "../private")]:
            with self.subTest(field=field, value=value):
                data = sample_data()
                data["metadata"][field] = value
                with self.assertRaises(EXPORT.ExportError):
                    EXPORT.validate(data)

    def test_control_characters_do_not_get_silently_removed(self):
        data = sample_data()
        data["requests"][0]["text"] = "first\x00last"
        with self.assertRaisesRegex(EXPORT.ExportError, "control character"):
            EXPORT.validate(data)

    def test_orphan_clarification_is_rejected(self):
        data = sample_data()
        data["clarifications"][0]["request_id"] = "missing"
        with self.assertRaisesRegex(EXPORT.ExportError, "orphan clarification"):
            EXPORT.validate(data)

    def test_oversized_text_is_rejected(self):
        data = sample_data()
        data["requests"][0]["text"] = "я" * (EXPORT.MAX_CELL_LENGTH + 1)
        with self.assertRaisesRegex(EXPORT.ExportError, "exceeds XLSX cell limit"):
            EXPORT.validate(data)

    def test_empty_arrays_create_header_only_sheets(self):
        data = sample_data()
        data["requests"] = []
        data["clarifications"] = []
        with tempfile.TemporaryDirectory() as directory:
            source = self.write_json(directory, data)
            output = Path(directory) / "empty.xlsx"
            EXPORT.export_json(source, output)
            workbook = load_workbook(output, data_only=False)
            try:
                self.assertEqual(workbook["Запросы"].max_row, 1)
                self.assertEqual(workbook["Уточнения"].max_row, 1)
                metadata = workbook["Метаданные"]
                values = {metadata.cell(row=row, column=1).value: metadata.cell(row=row, column=2).value for row in range(2, metadata.max_row + 1)}
                self.assertEqual(values["request_count"], "0")
                self.assertEqual(values["clarification_count"], "0")
            finally:
                workbook.close()


if __name__ == "__main__":
    unittest.main()
