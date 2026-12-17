"""Generate export buffers and write document ZIP packages in memory."""

import csv
import io
import json
import re
import zipfile
from pathlib import PurePath
from types import TracebackType
from typing import Any, Self

import pandas as pd

from services.core.config import settings


class DocumentExporters:
    """Generate export buffers without retaining data between operations."""

    def build_json_export(self, rows: list[dict[str, Any]]) -> io.BytesIO:
        """Generate a UTF-8 JSON buffer positioned at its beginning."""

        buffer = io.BytesIO(json.dumps(rows, indent=2, ensure_ascii=False).encode("utf-8"))
        buffer.seek(0)
        return buffer

    def build_csv_export(self, rows: list[dict[str, Any]]) -> io.BytesIO:
        """Generate a UTF-8 CSV buffer positioned at its beginning."""

        csv_content = self.build_csv_content(rows)
        buffer = io.BytesIO(csv_content.encode("utf-8"))
        buffer.seek(0)
        return buffer

    
    def build_excel_export(self, rows: list[dict[str, Any]], sheet_name: str = "Invoices") -> io.BytesIO:
        """Generate an Excel buffer with numeric invoice amounts."""

        buffer		= io.BytesIO()

        columns = [
            "Invoice_ID",
            "Document_ID",
            "Document_Filename",
            "Document_Number",
            "Description",
            "Issue_Date",
            "Operation_Date",
            "Expiration_Date",
            "Emitter_ID",
            "Emitter_CIF",
            "Emitter_Business_Name",
            "Receiver_ID",
            "Tax_Base",
            "VAT_Percentage",
            "VAT",
            "Total",
            "Purchase_Order_Reference",
            "Delivery_Note_References",
            "Lines",
            "Created_At",
            "Updated_At",
            "Hash_SHA256",
        ]

        if sheet_name == "DeliveryNotes":
            columns = [
                "Delivery_Note_ID",
                "Document_ID",
                "Document_Filename",
                "Document_Number",
                "Delivery_Date",
                "Supplier_ID",
                "Supplier_CIF",
                "Supplier_Business_Name",
                "Receiver_ID",
                "Tax_Base",
                "VAT_Percentage",
                "VAT",
                "Total",
                "Created_At",
                "Updated_At",
                "Hash_SHA256",
            ]
        
        # Convert collections before building the worksheet.
        tabular_rows = self._prepare_tabular_rows(rows)
        dataframe = pd.DataFrame(tabular_rows, columns=columns)

        numeric_columns = {"Tax_Base","VAT_Percentage","VAT","Total",}

        for column in numeric_columns:
            if column in dataframe.columns:
                dataframe[column] = pd.to_numeric(dataframe[column],errors="raise",)

        with pd.ExcelWriter(buffer, engine="openpyxl") as writer:
            dataframe.to_excel(writer, index=False, sheet_name=sheet_name)

            worksheet = writer.sheets[sheet_name]

            for column_index, column in enumerate(dataframe.columns, start=1):
                if column in numeric_columns:
                    for row_index in range(2, worksheet.max_row + 1):
                        worksheet.cell(row=row_index,column=column_index,).number_format = "#,##0.00"

        buffer.seek(0)
        return buffer

    def build_csv_content(self, rows: list[dict[str, Any]]) -> str:
        """Build CSV content, returning an empty string when no rows exist."""

        csv_content = io.StringIO()
        # Use the same representation in CSV files and ZIP indexes.
        tabular_rows = self._prepare_tabular_rows(rows)
        
        if tabular_rows:
            writer = csv.DictWriter(csv_content, fieldnames=tabular_rows[0].keys())
            writer.writeheader()
            writer.writerows(tabular_rows)
        
        return csv_content.getvalue()

    @staticmethod
    def _prepare_tabular_rows(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Encode nested collections without modifying the original rows."""

        return [ { field: json.dumps(value, ensure_ascii=False) if isinstance(value, (list, tuple, dict)) else value
                for field, value in row.items() }
            for row in rows ]



class ZipExportWriter:
    """Write one export ZIP while keeping its buffer available after closing."""

    def __init__(self, rows: list[dict[str, Any]]) -> None:
        """Create an independent archive and retain its export index rows."""
        self.buffer		= io.BytesIO()
        self._rows		= rows
        self._zip_file	= zipfile.ZipFile(self.buffer, "w", zipfile.ZIP_DEFLATED)

    def __enter__(self) -> Self:
        """Write the export index and close the archive if initialization fails."""
        try:
            csv_content = document_exporters.build_csv_content(self._rows)

            self._zip_file.writestr(settings.EXPORT_INDEX_FILENAME, csv_content.encode("utf-8"))
        except BaseException:
            self._zip_file.close()
            raise

        return self

    def add_document(self, document_id: str, filename: str, content: bytes) -> None:
        """Write a document immediately using its ID and sanitized filename."""

        safe_filename       = self._sanitize_filename(filename)
        archive_filename    = f"{document_id}_{safe_filename}"

        self._zip_file.writestr(archive_filename, content)

    @staticmethod
    def _sanitize_filename(filename: str) -> str:
        """Remove unsafe path components and characters from a filename."""

        filename = PurePath(filename).name
        filename = re.sub(r"[^\w.\-]", "_", filename)
        return filename or "document"

    def __exit__(
        self,
        exc_type:	type[BaseException] | None,
        exc_value:	BaseException | None,
        traceback:	TracebackType | None,
    ) -> None:
        """Finalize the archive without suppressing errors or closing its buffer."""

        self._zip_file.close()
        self.buffer.seek(0)

# Global instance
document_exporters = DocumentExporters()
