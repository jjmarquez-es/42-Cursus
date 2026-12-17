"""Coordinate invoice and delivery note exports with their associated documents."""

import logging
from datetime import date
from typing import Any

from fastapi import HTTPException, status
from fastapi.responses import StreamingResponse
from sqlmodel import Session

from services.core.config import settings

from repository.db_models import DocumentModel
from repository.repositories.invoice import InvoiceRepository
from repository.repositories.delivery_note import DeliveryNoteRepository

from infra.documents.document_exporters import document_exporters, ZipExportWriter
from infra.security.encryption import encryption_service


logger = logging.getLogger(__name__)


class DocumentExportService:
    """Build document exports using the requested entity, format, and filters."""

    ALLOWED_FORMATS 	= {"csv", "excel", "json", "zip", "preview"}
    ALLOWED_ENTITIES 	= {"invoices", "delivery_notes"} 

    @staticmethod
    async def execute(
        session:		Session,
        export_format:	str,
        start_date:		date | None = None,
        end_date:		date | None = None,
        cif:			str | None = None,
        entity_type:    str = "invoices",
    ) -> StreamingResponse | dict[str, list[dict[str, Any]]]:
        """Generate an export or return its rows as a preview."""

        try:
            DocumentExportService._validate_export_request(export_format, start_date, end_date, entity_type)

            if entity_type == "invoices":
                (rows, documents) = DocumentExportService._build_export_rows(session, start_date, end_date, cif)
            else:
                (rows, documents) = DocumentExportService._build_delivery_note_export_rows(session, start_date, end_date, cif)

            if export_format == "preview":
                return {"data": rows}
            if export_format == "json":
                return DocumentExportService._export_json(rows)
            if export_format == "csv":
                return DocumentExportService._export_csv(rows)
            if export_format == "excel":
                return DocumentExportService._export_excel(rows, entity_type)
            if export_format == "zip":
                return DocumentExportService._export_zip(rows, documents)

            raise HTTPException(status.HTTP_400_BAD_REQUEST, "Unsupported export format.")
        except HTTPException:
            raise
        except Exception:
            logger.exception(f"Could not export documents. entity_type={entity_type} export_format={export_format}")
            raise

    @staticmethod
    def _validate_export_request(export_format:	str, start_date: date | None, end_date:	date | None, entity_type: str) -> None:
        """Validate the requested export format and date range."""

        if export_format not in DocumentExportService.ALLOWED_FORMATS:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "Unsupported export format.")
        if entity_type not in DocumentExportService.ALLOWED_ENTITIES:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "Unsupported entity type.")
        if start_date and end_date and start_date > end_date:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "Start date cannot be later than end date.")

    @staticmethod
    def _build_export_rows(session:	Session, start_date: date | None = None, end_date: date | None = None, cif:	str | None = None) -> tuple[list[dict[str, Any]], list[DocumentModel]]:
        """Retrieve invoices and build export rows with their associated documents."""

        results = InvoiceRepository.get_invoices_complete(session, start_date, end_date, cif)

        exportable_rows: list[dict[str, Any]] = []
        associated_documents: list[DocumentModel] = []

        for invoice, emitter, document in results:
            decrypted_business_name = encryption_service.decrypt_data(emitter.business_name)

            lines = [
                {
                    "Line_Number":      line.line_number,
                    "Description":      line.description,
                    "Quantity":         str(line.quantity),
                    "Unit_Price":       str(line.unit_price),
                    "Discount_Amount":  str(line.discount_amount) if line.discount_amount is not None else None,
                    "Total":            str(line.total),
                }
                for line in invoice.lines
            ]

            exportable_rows.append({
                "Invoice_ID":               str(invoice.invoice_id),
                "Document_ID":              str(document.document_id) if document is not None else None,
                "Document_Filename":        document.filename if document is not None else None,
                "Document_Number":          invoice.invoice_number,
                "Description":              invoice.description,
                "Issue_Date":               invoice.invoice_date.isoformat(),
                "Operation_Date":           invoice.operation_date.isoformat() if invoice.operation_date is not None else None,
                "Expiration_Date":          invoice.expiration_date.isoformat() if invoice.expiration_date is not None else None,
                "Emitter_ID":               str(invoice.emitter_id),
                "Emitter_CIF":              emitter.cif,
                "Emitter_Business_Name":    decrypted_business_name,
                "Receiver_ID":              str(invoice.receiver_id),
                "Tax_Base":                 str(invoice.invoice_base_amount),
                "VAT_Percentage":           str(invoice.vat_percentage),
                "VAT":                      str(invoice.vat_amount),
                "Total":                    str(invoice.total),
                "Purchase_Order_Reference": invoice.purchase_order_reference,
                "Delivery_Note_References": list(invoice.delivery_note_references),
                "Lines":                    lines,
                "Created_At":               invoice.created_at.isoformat(),
                "Updated_At":               invoice.updated_at.isoformat(),
                "Hash_SHA256":              document.hash_sha256 if document is not None else None,
            })

            # Never pass None to the ZIP document writer.
            if document is not None:
                associated_documents.append(document)
        return (exportable_rows, associated_documents)


    @staticmethod
    def _build_delivery_note_export_rows(session: Session, start_date: date | None = None, end_date: date | None = None,cif:  str | None = None) -> tuple[list[dict[str, Any]], list[DocumentModel]]:
        """Build delivery note rows and collect their available document records."""

        results = DeliveryNoteRepository.get_delivery_notes_complete(session, start_date, end_date, cif)

        exportable_rows: 		list[dict[str, Any]] = []
        associated_documents: 	list[DocumentModel] = []

        for delivery_note, supplier, document in results:
            decrypted_business_name = encryption_service.decrypt_data(supplier.business_name)

            exportable_rows.append({
                "Delivery_Note_ID":         str(delivery_note.delivery_id),
                "Document_ID":              str(document.document_id) if document is not None else None,
                "Document_Filename":        document.filename if document is not None else None,
                "Document_Number":          delivery_note.delivery_reference_number,
                "Delivery_Date":            delivery_note.delivery_date.isoformat(),
                "Supplier_ID":              str(delivery_note.supplier_id),
                "Supplier_CIF":             supplier.cif,
                "Supplier_Business_Name":   decrypted_business_name,
                "Receiver_ID":              str(delivery_note.receiver_id),
                "Tax_Base":                 str(delivery_note.delivery_base_amount),
                "VAT_Percentage":           str(delivery_note.vat_percentage),
                "VAT":                      str(delivery_note.vat_amount),
                "Total":                    str(delivery_note.total),
                "Created_At":               delivery_note.created_at.isoformat(),
                "Updated_At":               delivery_note.updated_at.isoformat(),
                "Hash_SHA256":              document.hash_sha256 if document is not None else None,
            })

            if document is not None:
                associated_documents.append(document)
        return (exportable_rows, associated_documents)

    @staticmethod
    def _export_json(rows: list[dict[str, Any]]) -> StreamingResponse:
        """Return a JSON download containing the export rows."""

        buffer = document_exporters.build_json_export(rows)

        return StreamingResponse(buffer,
            media_type	= "application/json",
            headers		= {"Content-Disposition": "attachment; filename=export_io_moon.json"})

    @staticmethod
    def _export_csv(rows: list[dict[str, Any]]) -> StreamingResponse:
        """Return a UTF-8 CSV download containing the export rows."""

        buffer = document_exporters.build_csv_export(rows)

        return StreamingResponse(buffer,
            media_type	= "text/csv",
            headers		= {"Content-Disposition": "attachment; filename=export_io_moon.csv"})

    @staticmethod
    def _export_excel(rows: list[dict[str, Any]], entity_type: str = "invoices") -> StreamingResponse:
        """Return an Excel download with the existing invoice worksheet."""

        sheet_name 	= "Invoices" if entity_type == "invoices" else "DeliveryNotes"
        buffer      = document_exporters.build_excel_export(rows, sheet_name=sheet_name)

        return StreamingResponse(buffer,
            media_type  = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers     = {"Content-Disposition": f"attachment; filename={settings.EXPORT_EXCEL_FILENAME}"})

    @staticmethod
    def _export_zip(rows: list[dict[str, Any]], documents: list[DocumentModel]) -> StreamingResponse:
        """Return a ZIP index and include each document that can be processed."""

        with ZipExportWriter(rows) as archive:
            # Process documents individually without accumulating their binaries.
            for document in documents:
                try:
                    with open(document.storage_path, "rb") as encrypted_file:
                        encrypted_bytes = encrypted_file.read()

                    document_bytes = encryption_service.decrypt_file_data(encrypted_bytes)
                    archive.add_document(str(document.document_id), document.filename, document_bytes)
                except Exception:
                    logger.exception(f"Could not include document in export ZIP. document_id={document.document_id}")

        return StreamingResponse(archive.buffer,
            media_type	= "application/zip",
            headers		= {"Content-Disposition": f"attachment; filename={settings.EXPORT_ZIP_FILENAME}"})
