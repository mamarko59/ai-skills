#!/usr/bin/env python3
import argparse
import json
import os
import re
import sys
from datetime import datetime
from pathlib import Path
from tempfile import NamedTemporaryFile
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

try:
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font
except ImportError:
    Workbook = None

MAX_CELL_LENGTH = 32767
ILLEGAL_EXCEL_CHARS = re.compile(r"[\x00-\x08\x0B\x0C\x0E-\x1F]")
ROOT_KEYS = {"schema_version", "metadata", "requests", "clarifications"}
METADATA_KEYS = {"as_of", "timezone"}
REQUEST_REQUIRED = {"id", "created_at", "text"}
REQUEST_KEYS = REQUEST_REQUIRED | {"status"}
CLARIFICATION_REQUIRED = {"id", "request_id", "created_at", "text"}
CLARIFICATION_KEYS = CLARIFICATION_REQUIRED


class ExportError(ValueError):
    pass


def require_object(value, where):
    if not isinstance(value, dict):
        raise ExportError(f"{where}: expected object")


def exact_keys(value, required, allowed, where):
    missing = sorted(required - set(value))
    extra = sorted(set(value) - allowed)
    if missing:
        raise ExportError(f"{where}: missing keys: {', '.join(missing)}")
    if extra:
        raise ExportError(f"{where}: unknown keys: {', '.join(extra)}")


def require_string(value, where, nonempty=False):
    if not isinstance(value, str):
        raise ExportError(f"{where}: expected string")
    if nonempty and value == "":
        raise ExportError(f"{where}: must not be empty")
    if len(value) > MAX_CELL_LENGTH:
        raise ExportError(f"{where}: exceeds XLSX cell limit of {MAX_CELL_LENGTH} characters")
    if ILLEGAL_EXCEL_CHARS.search(value):
        raise ExportError(f"{where}: contains a control character forbidden in XLSX")


def require_datetime(value, where):
    require_string(value, where, nonempty=True)
    normalized = value[:-1] + "+00:00" if value.endswith("Z") else value
    try:
        parsed = datetime.fromisoformat(normalized)
    except ValueError as exc:
        raise ExportError(f"{where}: invalid ISO 8601 date-time") from exc
    if parsed.tzinfo is None:
        raise ExportError(f"{where}: timezone offset is required")


def validate(data):
    require_object(data, "root")
    exact_keys(data, ROOT_KEYS, ROOT_KEYS, "root")
    if data["schema_version"] != "1.0":
        raise ExportError("schema_version: expected '1.0'")

    metadata = data["metadata"]
    require_object(metadata, "metadata")
    exact_keys(metadata, METADATA_KEYS, METADATA_KEYS, "metadata")
    require_datetime(metadata["as_of"], "metadata.as_of")
    require_string(metadata["timezone"], "metadata.timezone", nonempty=True)
    try:
        ZoneInfo(metadata["timezone"])
    except (ZoneInfoNotFoundError, ValueError) as exc:
        raise ExportError("metadata.timezone: unknown IANA timezone") from exc

    if not isinstance(data["requests"], list):
        raise ExportError("requests: expected array")
    if not isinstance(data["clarifications"], list):
        raise ExportError("clarifications: expected array")

    request_ids = set()
    for index, item in enumerate(data["requests"]):
        where = f"requests[{index}]"
        require_object(item, where)
        exact_keys(item, REQUEST_REQUIRED, REQUEST_KEYS, where)
        require_string(item["id"], f"{where}.id", nonempty=True)
        require_datetime(item["created_at"], f"{where}.created_at")
        require_string(item["text"], f"{where}.text")
        if "status" in item:
            require_string(item["status"], f"{where}.status")
        if item["id"] in request_ids:
            raise ExportError(f"{where}.id: duplicate request ID {item['id']!r}")
        request_ids.add(item["id"])

    clarification_ids = set()
    for index, item in enumerate(data["clarifications"]):
        where = f"clarifications[{index}]"
        require_object(item, where)
        exact_keys(item, CLARIFICATION_REQUIRED, CLARIFICATION_KEYS, where)
        require_string(item["id"], f"{where}.id", nonempty=True)
        require_string(item["request_id"], f"{where}.request_id", nonempty=True)
        require_datetime(item["created_at"], f"{where}.created_at")
        require_string(item["text"], f"{where}.text")
        if item["id"] in clarification_ids:
            raise ExportError(f"{where}.id: duplicate clarification ID {item['id']!r}")
        clarification_ids.add(item["id"])
        if item["request_id"] not in request_ids:
            raise ExportError(f"{where}.request_id: orphan clarification for {item['request_id']!r}")


def set_text(cell, value):
    cell.value = value
    cell.data_type = "s"
    cell.alignment = Alignment(vertical="top", wrap_text=True)


def populate_sheet(ws, headers, rows):
    ws.append(headers)
    for cell in ws[1]:
        cell.font = Font(bold=True)
        cell.alignment = Alignment(vertical="top")
    for row in rows:
        ws.append([None] * len(headers))
        row_number = ws.max_row
        for column, value in enumerate(row, start=1):
            set_text(ws.cell(row=row_number, column=column), value)
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = f"A1:{ws.cell(row=ws.max_row, column=len(headers)).coordinate}"
    for column, header in enumerate(headers, start=1):
        values = [header] + [str(row[column - 1]) for row in rows]
        visible_width = max(len(line) for value in values for line in value.splitlines() or [""])
        ws.column_dimensions[ws.cell(row=1, column=column).column_letter].width = min(max(visible_width + 2, 12), 80)


def build_workbook(data):
    if Workbook is None:
        raise ExportError("openpyxl is required; install it outside this script")
    wb = Workbook()
    wb.remove(wb.active)
    fixed_time = datetime(2000, 1, 1)
    wb.properties.created = fixed_time
    wb.properties.modified = fixed_time

    requests = [
        [item["id"], item["created_at"], item["text"], item.get("status", "")]
        for item in data["requests"]
    ]
    clarifications = [
        [item["id"], item["request_id"], item["created_at"], item["text"]]
        for item in data["clarifications"]
    ]
    populate_sheet(wb.create_sheet("Запросы"), ["ID", "Создан", "Текст", "Статус"], requests)
    populate_sheet(wb.create_sheet("Уточнения"), ["ID", "ID запроса", "Создано", "Текст"], clarifications)

    metadata_rows = [
        ["schema_version", data["schema_version"]],
        ["as_of", data["metadata"]["as_of"]],
        ["timezone", data["metadata"]["timezone"]],
        ["request_count", str(len(requests))],
        ["clarification_count", str(len(clarifications))],
        ["orphan_clarification_count", "0"]
    ]
    populate_sheet(wb.create_sheet("Метаданные"), ["Поле", "Значение"], metadata_rows)
    return wb


def export_json(input_path, output_path, overwrite=False):
    input_path = Path(input_path)
    output_path = Path(output_path)
    if output_path.exists() and not overwrite:
        raise ExportError(f"output already exists: {output_path}")
    if not output_path.parent.exists():
        raise ExportError(f"output directory does not exist: {output_path.parent}")
    try:
        with input_path.open("r", encoding="utf-8") as source:
            data = json.load(source)
    except (OSError, json.JSONDecodeError) as exc:
        raise ExportError(f"cannot read input JSON: {exc}") from exc
    validate(data)
    workbook = build_workbook(data)
    temporary_name = None
    try:
        with NamedTemporaryFile(prefix=output_path.name + ".", suffix=".tmp", dir=output_path.parent, delete=False) as temporary:
            temporary_name = temporary.name
        workbook.save(temporary_name)
        if output_path.exists() and not overwrite:
            raise ExportError(f"output already exists: {output_path}")
        os.replace(temporary_name, output_path)
        temporary_name = None
    finally:
        workbook.close()
        if temporary_name and os.path.exists(temporary_name):
            os.unlink(temporary_name)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Export bot requests JSON to XLSX")
    parser.add_argument("input_json")
    parser.add_argument("output_xlsx")
    parser.add_argument("--overwrite", action="store_true")
    args = parser.parse_args(argv)
    try:
        export_json(args.input_json, args.output_xlsx, args.overwrite)
    except (ExportError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
