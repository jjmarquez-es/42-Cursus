"""Validate imported records and detect duplicates within the file."""

from typing import Any

from pydantic import ValidationError

from services.documents.contracts import InvoiceImport, DeliveryNoteImport, ImportRecord, ValidatedRecord, FieldError, RecordError

from infra.documents.import_parsers import RawRecord

from services.core.config import settings


PARSE_ERROR_KEY = settings.PARSE_ERROR_KEY

IMPORT_SCHEMAS: dict[str, type[InvoiceImport] | type[DeliveryNoteImport]] = {
    "invoices":			InvoiceImport,
    "delivery_notes":	DeliveryNoteImport}


class ImportValidator:
    """Validate structured import records without performing database operations."""
    
    @staticmethod
    def validate_record(record: dict[str, Any], entity_type: str) -> ImportRecord:
        """Validate one record using the corresponding Pydantic schema."""
        schema = ImportValidator._get_schema(entity_type)
        return schema.model_validate(record)

    @staticmethod
    def validate_records(records: list[RawRecord], entity_type: str) -> tuple[list[ValidatedRecord], list[RecordError]]:
        """Collect valid records and report validation errors without stopping the batch."""

        schema = ImportValidator._get_schema(entity_type)

        valid_records: 	list[ValidatedRecord] = []
        errors: 		list[RecordError] = []

        for row_number, record in records:
            # Preserve structural errors reported by the parser.
            if PARSE_ERROR_KEY in record:
                errors.append({
                    "row": row_number,
                    "errors": [{
                        "field":	"",
                        "code":		"parse_error",
                        "message":	str(record[PARSE_ERROR_KEY]),
                    }]})
                continue

            try:
                validated_record = schema.model_validate(record)
            except ValidationError as error:
                field_errors: list[FieldError] = [
                    {
                        "field":	".".join(str(part) for part in validation_error["loc"]),
                        "code":		validation_error["type"],
                        "message":	validation_error["msg"],
                    }
                    for validation_error in error.errors(
                        include_input	= False,
                        include_context	= False,
                        include_url		= False,
                    )
                ]
                errors.append({
                    "row":		row_number,
                    "errors":	field_errors,
                })
                continue

            valid_records.append((row_number, validated_record))
        return valid_records, errors

    @staticmethod
    def validate_internal_duplicates(records: list[ValidatedRecord], entity_type: str) -> list[RecordError]:
        """Detect repeated issuer and reference pairs, retaining their first row."""

        schema = ImportValidator._get_schema(entity_type)

        first_row_by_document_key: dict[tuple[str, str], int] = {}
        errors: list[RecordError] = []

        for row_number, record in records:
            if not isinstance(record, schema):
                raise TypeError(f"Row {row_number}: expected {schema.__name__}, received {type(record).__name__}.")

            if isinstance(record, InvoiceImport):
                document_key	= (record.emitter_cif, record.invoice_number)
                reference_field	= "invoice_number"
            else:
                document_key	= (record.supplier_cif, record.delivery_reference_number)
                reference_field	= "delivery_reference_number"

            if document_key not in first_row_by_document_key:
                first_row_by_document_key[document_key] = row_number
                continue

            errors.append({
                "row": row_number,
                "errors": [{
                    "field":	reference_field,
                    "code":		"duplicate_in_file",
                    "message":	f"Duplicate document. First occurrence in row {first_row_by_document_key[document_key]}."}]})
        return errors

    @staticmethod
    def _get_schema(entity_type: str) -> type[InvoiceImport] | type[DeliveryNoteImport]:
        """Resolve the entity schema, including when the input list is empty."""

        schema = IMPORT_SCHEMAS.get(entity_type)
        if schema is None:
            raise ValueError(f"Unsupported entity type: {entity_type}")
        return schema