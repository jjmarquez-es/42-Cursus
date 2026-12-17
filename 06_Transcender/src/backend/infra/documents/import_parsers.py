"""Parse CSV, JSON, and XML files into records for subsequent validation."""

import csv
import io
import json
from decimal import Decimal
from typing import Any, Never
from xml.etree.ElementTree import Element, ParseError

from defusedxml import ElementTree
from defusedxml.common import DefusedXmlException

from services.core.config import settings


RawRecord = tuple[int, dict[str, Any]]

# Preserve the current import-time configuration and function defaults.
MAX_IMPORT_RECORDS = settings.MAX_IMPORT_RECORDS

PARSE_ERROR_KEY = settings.PARSE_ERROR_KEY

XML_RECORD_TAGS = {
    "invoices":			"invoice",
    "delivery_notes":	"delivery_note",
}


class ImportRecordLimitExceeded(ValueError):
    """Indicate that an import exceeds the maximum record count."""


class ImportParsers:
    """Parse structured imports without keeping state between operations."""

    def parse_structured_content(
        self,
        content:	bytes,
        file_format: str,
        entity_type: str,
        *,
        max_records: int = MAX_IMPORT_RECORDS,
    ) -> list[RawRecord]:
        """Select the requested parser without performing database operations."""

        self._validate_entity_type(entity_type)
        self._validate_limit(max_records)

        if not content:
            raise ValueError("The uploaded file is empty.")

        if file_format == "csv":
            return self.parse_csv(content, max_records=max_records)

        if file_format == "json":
            return self.parse_json(content, entity_type, max_records=max_records)

        if file_format == "xml":
            return self.parse_xml(content, entity_type, max_records=max_records)

        raise ValueError(f"Unsupported import format: {file_format}")

    def parse_csv(
        self,
        content: bytes,
        *,
        max_records: int = MAX_IMPORT_RECORDS,
    ) -> list[RawRecord]:
        """Parse comma-separated CSV using each record's starting line as its position."""

        self._validate_limit(max_records)
        decoded = self._decode_utf8(content, "CSV")
        records: list[RawRecord] = []

        reader = csv.reader(io.StringIO(decoded, newline=""), strict=True)

        try:
            headers = next(reader, None)

            if not headers:
                raise ValueError("CSV file has no header.")

            if any(not header.strip() for header in headers):
                raise ValueError("CSV contains empty column names.")

            if len(headers) != len(set(headers)):
                raise ValueError("CSV contains duplicated column names.")

            if PARSE_ERROR_KEY in headers:
                raise ValueError(f"'{PARSE_ERROR_KEY}' is a reserved field name.")

            while True:
                # A CSV record can span multiple physical lines.
                start_line = reader.line_num + 1
                values = next(reader, None)

                if values is None:
                    break

                # Ignore physical blank lines.
                if not values:
                    continue

                # Check width before considering a record empty.
                if len(values) != len(headers):
                    record = self._build_parse_error(
                        f"Expected {len(headers)} columns; received {len(values)}."
                    )
                elif not any(value.strip() for value in values):
                    continue
                else:
                    record = dict(zip(headers, values))

                self._append_record(records, start_line, record, max_records)

        except csv.Error as error:
            raise ValueError(f"Invalid CSV syntax near line {reader.line_num}: {error}") from error

        return records

    def parse_json(
        self,
        content:	bytes,
        entity_type: str,
        *,
        max_records: int = MAX_IMPORT_RECORDS,
    ) -> list[RawRecord]:
        """Parse a JSON object containing only the requested entity array."""

        self._validate_entity_type(entity_type)
        self._validate_limit(max_records)
        decoded = self._decode_utf8(content, "JSON")

        try:
            data = json.loads(
                decoded,
                parse_float			= Decimal,
                parse_constant		= self._reject_json_constant,
                object_pairs_hook	= self._unique_json_object,
            )
        except json.JSONDecodeError as error:
            raise ValueError(
                f"Invalid JSON syntax at line {error.lineno}, column {error.colno}."
            ) from error
        except RecursionError as error:
            raise ValueError("JSON nesting is too deep.") from error

        if not isinstance(data, dict):
            raise ValueError("JSON root must be an object.")

        # Reject unrelated root fields rather than silently ignoring them.
        if set(data) != {entity_type}:
            raise ValueError(f"JSON root must contain only '{entity_type}'.")

        items = data[entity_type]

        if not isinstance(items, list):
            raise ValueError(f"JSON must contain an array named '{entity_type}'.")

        if len(items) > max_records:
            raise ImportRecordLimitExceeded(
                f"Maximum number of import records exceeded ({max_records})."
            )

        records: list[RawRecord] = []

        for index, item in enumerate(items, start=1):
            if not isinstance(item, dict):
                record = self._build_parse_error("Record must be a JSON object.")
            elif PARSE_ERROR_KEY in item:
                record = self._build_parse_error(
                    f"'{PARSE_ERROR_KEY}' is a reserved field name."
                )
            else:
                record = item

            self._append_record(records, index, record, max_records)

        return records

    def parse_xml(
        self,
        content:	bytes,
        entity_type: str,
        *,
        max_records: int = MAX_IMPORT_RECORDS,
    ) -> list[RawRecord]:
        """Parse flat XML records using the document's declared encoding."""

        self._validate_entity_type(entity_type)
        self._validate_limit(max_records)

        try:
            root = ElementTree.fromstring(
                content,
                forbid_dtd		= True,
                forbid_entities	= True,
                forbid_external	= True,
            )
        except (ParseError, DefusedXmlException, LookupError) as error:
            raise ValueError("Invalid or unsafe XML document.") from error

        if root.tag != entity_type:
            raise ValueError(f"XML root element must be '{entity_type}'.")

        if root.attrib:
            raise ValueError("XML root attributes are not supported.")

        if self._has_text(root.text):
            raise ValueError("Unexpected text outside XML records.")

        records: list[RawRecord] = []
        expected_tag = XML_RECORD_TAGS[entity_type]

        for index, element in enumerate(root, start=1):
            record = self._parse_xml_record(element, expected_tag)
            self._append_record(records, index, record, max_records)

        return records

    @staticmethod
    def _decode_utf8(content: bytes, file_format: str) -> str:
        """Decode UTF-8 content with or without a byte order mark."""

        try:
            return content.decode("utf-8-sig")
        except UnicodeDecodeError as error:
            raise ValueError(f"{file_format} must use UTF-8 encoding.") from error

    @staticmethod
    def _validate_entity_type(entity_type: str) -> None:
        """Reject entity types without a supported import structure."""

        if entity_type not in XML_RECORD_TAGS:
            raise ValueError(f"Unsupported entity type: {entity_type}")

    @staticmethod
    def _validate_limit(max_records: int) -> None:
        """Require a positive maximum record count."""

        if max_records < 1:
            raise ValueError("max_records must be greater than zero.")

    @staticmethod
    def _append_record(
        records:	list[RawRecord],
        position:	int,
        data:		dict[str, Any],
        max_records: int,
    ) -> None:
        """Append a positioned record without exceeding the configured limit."""

        if len(records) >= max_records:
            raise ImportRecordLimitExceeded(
                f"Maximum number of import records exceeded ({max_records})."
            )

        records.append((position, data))

    @staticmethod
    def _build_parse_error(message: str) -> dict[str, Any]:
        """Build a record carrying a parsing error for subsequent validation."""

        return {PARSE_ERROR_KEY: message}

    @staticmethod
    def _unique_json_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        """Build a JSON object while rejecting duplicated keys."""

        result: dict[str, Any] = {}

        for key, value in pairs:
            if key in result:
                raise ValueError(f"Duplicated JSON key: {key}.")

            result[key] = value

        return result

    @staticmethod
    def _reject_json_constant(value: str) -> Never:
        """Reject nonstandard JSON numeric constants."""

        raise ValueError(f"Invalid JSON numeric constant: {value}.")

    @staticmethod
    def _has_text(value: str | None) -> bool:
        """Check whether an XML text value contains non-whitespace characters."""

        return bool(value and value.strip())

    @staticmethod
    def _parse_xml_record(element: Element, expected_tag: str) -> dict[str, Any]:
        """Parse one flat XML record or return its structural error."""

        if element.tag != expected_tag:
            return ImportParsers._build_parse_error(f"Expected element '{expected_tag}'.")

        if element.attrib:
            return ImportParsers._build_parse_error("XML record attributes are not supported.")

        if ImportParsers._has_text(element.text) or ImportParsers._has_text(element.tail):
            return ImportParsers._build_parse_error("Unexpected text outside XML fields.")

        record: dict[str, Any] = {}

        for child in element:
            if child.tag == PARSE_ERROR_KEY:
                return ImportParsers._build_parse_error(
                    f"'{PARSE_ERROR_KEY}' is a reserved field name."
                )

            if child.attrib:
                return ImportParsers._build_parse_error(f"XML attributes are not supported: {child.tag}.")

            if len(child):
                return ImportParsers._build_parse_error("Nested XML elements are not supported.")

            if child.tag in record:
                return ImportParsers._build_parse_error(f"Duplicated XML field: {child.tag}.")

            if ImportParsers._has_text(child.tail):
                return ImportParsers._build_parse_error("Unexpected text between XML fields.")

            record[child.tag] = child.text or ""

        return record

### GLOBAL
import_parsers = ImportParsers()
