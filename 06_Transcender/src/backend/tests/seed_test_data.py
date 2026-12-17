"""Generate encrypted sample documents and business records linked to an administrator."""

import hashlib
import os
import uuid
import sys
from pathlib import Path
from datetime import date, timedelta

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlmodel import text

from services.core.config import settings

from repository.database import init_db, create_session, close_db

from infra.security.encryption import encryption_service
from infra.security.vault import vault


SECURE_DIR = settings.SECURE_DIR

ADMIN_EMAIL_CANDIDATES = [
    "admin@transcender.com",
    "admin@transcender.local",
    "admin@iomoon.local",
]


def _escape_pdf_text(text_value: str) -> str:
    """Escape text for a PDF Type1 Helvetica WinAnsiEncoding string literal."""
    normalized = text_value.encode("latin-1", errors="replace").decode("latin-1")
    return normalized.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def generar_pdf_simulado(
    titulo:		str,
    numero:		str,
    fecha:		str,
    emisor:		str,
    receptor:	str,
    base:		float,
    iva:		float,
    total:		float,
    lineas:		list,
) -> bytes:
    """Generate a valid single-page PDF 1.4 document with Helvetica WinAnsiEncoding."""

    lines = [
        f"IO_MOON - {titulo}",
        "======================================================",
        f"NUMERO: {numero}",
        f"FECHA: {fecha}",
        f"EMISOR CIF: {emisor}",
        f"RECEPTOR CIF: {receptor}",
        "------------------------------------------------------",
        "LINEAS / CONCEPTOS:",
    ]
    for concepto, cant, precio, subtotal in lineas:
        lines.append(f"  - {cant}x {concepto}: {precio:.2f} EUR (Subtotal: {subtotal:.2f} EUR)")
    lines.extend([
        "------------------------------------------------------",
        f"BASE IMPONIBLE: {base:.2f} EUR",
        f"IVA (21%): {iva:.2f} EUR",
        f"TOTAL: {total:.2f} EUR",
        "======================================================",
    ])

    stream_commands = [
        "BT",
        "/F1 11 Tf",
        "50 780 Td",
        "16 TL",
    ]
    for index, line in enumerate(lines):
        escaped = _escape_pdf_text(line)
        if index == 0:
            stream_commands.append(f"({escaped}) Tj")
        else:
            stream_commands.append(f"T* ({escaped}) Tj")
    stream_commands.append("ET")
    stream_bytes = ("\n".join(stream_commands) + "\n").encode("latin-1")

    objects = [
        b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n",
        b"2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n",
        (
            b"3 0 obj\n"
            b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] "
            b"/Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>\n"
            b"endobj\n"
        ),
        (
            b"4 0 obj\n"
            b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>\n"
            b"endobj\n"
        ),
        (
            f"5 0 obj\n<< /Length {len(stream_bytes)} >>\nstream\n".encode("ascii")
            + stream_bytes
            + b"endstream\nendobj\n"
        ),
    ]

    pdf_parts = [b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n"]
    offsets = [0]
    current_offset = len(pdf_parts[0])
    for obj in objects:
        offsets.append(current_offset)
        pdf_parts.append(obj)
        current_offset += len(obj)

    xref_offset = current_offset
    xref_lines = [f"xref\n0 {len(objects) + 1}\n", "0000000000 65535 f \n"]
    for offset in offsets[1:]:
        xref_lines.append(f"{offset:010d} 00000 n \n")

    trailer = (
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\n"
        f"startxref\n{xref_offset}\n%%EOF\n"
    )
    pdf_parts.append("".join(xref_lines).encode("ascii"))
    pdf_parts.append(trailer.encode("ascii"))
    return b"".join(pdf_parts)


def _needs_file_regeneration(storage_path: str) -> bool:
    """Return True if the encrypted file is missing on disk or does not contain a valid PDF."""
    if not storage_path or not os.path.isfile(storage_path):
        return True
    try:
        encrypted = Path(storage_path).read_bytes()
        plaintext = encryption_service.decrypt_file_data(encrypted)
        return b"xref" not in plaintext or not plaintext.startswith(b"%PDF-")
    except Exception:
        return True


def _write_encrypted_pdf(
    session,
    doc_id: uuid.UUID,
    storage_path: str,
    contenido_pdf: bytes,
    created_files: list[str],
    track_for_rollback: bool = False,
) -> None:
    """Encrypt and write a valid PDF file to disk and sync size/hash in documents."""
    os.makedirs(os.path.dirname(storage_path) or SECURE_DIR, exist_ok=True)
    encrypted_content = encryption_service.encrypt_file_data(contenido_pdf)
    if track_for_rollback:
        created_files.append(storage_path)
    with open(storage_path, "wb") as document_file:
        document_file.write(encrypted_content)

    new_hash = hashlib.sha256(contenido_pdf).hexdigest()
    session.exec(
        text(
            "UPDATE documents "
            "SET size_bytes = :size_bytes, hash_sha256 = :hash_sha256, updated_at = CURRENT_TIMESTAMP "
            "WHERE document_id = :doc_id"
        ),
        params={
            "size_bytes": len(contenido_pdf),
            "hash_sha256": new_hash,
            "doc_id": doc_id,
        },
    )


def ensure_db_connection() -> None:
    """Load and validate Vault secrets before initializing the database."""

    if not vault.load_secrets():
        raise RuntimeError("Could not load mandatory Vault secrets.")

    settings.validate_after_vault()
    encryption_service.validate_key()

    init_db()


def poblar_datos_chatbot() -> None:
    """Create encrypted sample data without replacing existing business records."""

    ensure_db_connection()

    created_files: list[str] = []
    invoice_count = 0
    delivery_count = 0

    try:
        os.makedirs(SECURE_DIR, exist_ok=True)

        with create_session() as session:
            try:
                print("Looking for an active administrator...")

                admin_user_id = None

                for email in ADMIN_EMAIL_CANDIDATES:
                    statement = text(
                        "SELECT user_id FROM users "
                        "WHERE email = :email AND role = 'ADMIN' AND is_active = TRUE"
                    )
                    row = session.exec(statement, params={"email": email}).first()

                    if row is not None:
                        admin_user_id = row[0]
                        break

                if admin_user_id is None:
                    statement = text(
                        "SELECT user_id FROM users "
                        "WHERE role = 'ADMIN' AND is_active = TRUE "
                        "ORDER BY created_at, user_id LIMIT 1"
                    )
                    row = session.exec(statement).first()

                    if row is None:
                        raise RuntimeError("No active administrator was found.")

                    admin_user_id = row[0]

                empresas_def = [
                    {
                        "cif": "B87654321",
                        "nombre": "Transcender Global SL",
                        "comercial": "Transcender",
                        "tipo": "OWN",
                    },
                    {
                        "cif": "A11223344",
                        "nombre": "Cloud Hosting & Systems SA",
                        "comercial": "CloudHost",
                        "tipo": "SUPPLIER",
                    },
                    {
                        "cif": "B99887766",
                        "nombre": "Suministros Industriales Levante SL",
                        "comercial": "Suministros Levante",
                        "tipo": "SUPPLIER",
                    },
                    {
                        "cif": "A55443322",
                        "nombre": "Construcciones y Reformas Henares SA",
                        "comercial": "Construcciones Henares",
                        "tipo": "SUBCONTRACTOR",
                    },
                    {
                        "cif": "B33221100",
                        "nombre": "Logística y Distribución Ibérica SL",
                        "comercial": "Logística Ibérica",
                        "tipo": "CLIENT",
                    },
                ]

                empresas_ids = {}

                for emp in empresas_def:
                    statement = text("SELECT company_id FROM companies WHERE cif = :cif")
                    row = session.exec(statement, params={"cif": emp["cif"]}).first()

                    if row is not None:
                        empresas_ids[emp["cif"]] = row[0]
                        continue

                    company_id = uuid.uuid4()
                    encrypted_name = encryption_service.encrypt_data(emp["nombre"])

                    statement = text("""
                        INSERT INTO companies (
                            company_id, business_name, commercial_name, cif, type,
                            created_at, updated_at
                        )
                        VALUES (
                            :id, :business_name, :commercial_name, :cif, :type,
                            CURRENT_TIMESTAMP, CURRENT_TIMESTAMP
                        )
                    """)

                    session.exec(
                        statement,
                        params={
                            "id": company_id,
                            "business_name": encrypted_name,
                            "commercial_name": emp["comercial"],
                            "cif": emp["cif"],
                            "type": emp["tipo"],
                        },
                    )
                    empresas_ids[emp["cif"]] = company_id

                documentos_seed = [
                    {
                        "tipo": "FACTURA",
                        "doc_type_enum": "INVOICE",
                        "filename": "FAC_2026_001_cloud_servers.pdf",
                        "num_doc": "FAC-2026-001",
                        "emisor_cif": "A11223344",
                        "receptor_cif": "B87654321",
                        "fecha": date.today() - timedelta(days=20),
                        "base": 1250.00,
                        "iva": 262.50,
                        "total": 1512.50,
                        "lineas": [
                            ("Servidores dedicados GPU Llama3", 2, 500.00, 1000.00),
                            ("Ancho de banda 10Gbps", 1, 250.00, 250.00),
                        ],
                    },
                    {
                        "tipo": "FACTURA",
                        "doc_type_enum": "INVOICE",
                        "filename": "FAC_2026_002_suministros.pdf",
                        "num_doc": "FAC-2026-002",
                        "emisor_cif": "B99887766",
                        "receptor_cif": "B87654321",
                        "fecha": date.today() - timedelta(days=12),
                        "base": 480.00,
                        "iva": 100.80,
                        "total": 580.80,
                        "lineas": [
                            ("Pack papel reciclado A4 x50", 10, 28.00, 280.00),
                            ("Tóner láser multifunción", 2, 100.00, 200.00),
                        ],
                    },
                    {
                        "tipo": "FACTURA",
                        "doc_type_enum": "INVOICE",
                        "filename": "FAC_2026_003_servicio_cliente.pdf",
                        "num_doc": "FAC-2026-003",
                        "emisor_cif": "B87654321",
                        "receptor_cif": "B33221100",
                        "fecha": date.today() - timedelta(days=5),
                        "base": 4200.00,
                        "iva": 882.00,
                        "total": 5082.00,
                        "lineas": [
                            ("Consultoría Text-to-SQL IA", 1, 3000.00, 3000.00),
                            ("Licencia plataforma IO_moon", 1, 1200.00, 1200.00),
                        ],
                    },
                    {
                        "tipo": "ALBARAN",
                        "doc_type_enum": "DELIVERY_NOTE",
                        "filename": "ALB_2026_101_entrega_racks.pdf",
                        "num_doc": "ALB-2026-101",
                        "emisor_cif": "A11223344",
                        "receptor_cif": "B87654321",
                        "fecha": date.today() - timedelta(days=22),
                        "base": 1250.00,
                        "iva": 262.50,
                        "total": 1512.50,
                        "lineas": [
                            ("Rack Blade Server GPU L40S", 2, 500.00, 1000.00),
                            ("Kit cableado fibra óptica", 1, 250.00, 250.00),
                        ],
                    },
                    {
                        "tipo": "ALBARAN",
                        "doc_type_enum": "DELIVERY_NOTE",
                        "filename": "ALB_2026_102_obra_planta_2.pdf",
                        "num_doc": "ALB-2026-102",
                        "emisor_cif": "A55443322",
                        "receptor_cif": "B87654321",
                        "fecha": date.today() - timedelta(days=3),
                        "base": 3100.00,
                        "iva": 651.00,
                        "total": 3751.00,
                        "lineas": [
                            ("Mamparas de insonorización CPD", 4, 400.00, 1600.00),
                            ("Instalación SAI redundante 10kVA", 1, 1500.00, 1500.00),
                        ],
                    },
                ]

                print(f"Creating encrypted sample files in {SECURE_DIR}...")

                for i, item in enumerate(documentos_seed, start=1):
                    emisor_id = empresas_ids[item["emisor_cif"]]
                    receptor_id = empresas_ids[item["receptor_cif"]]

                    contenido_pdf = generar_pdf_simulado(
                        titulo		= item["tipo"],
                        numero		= item["num_doc"],
                        fecha		= str(item["fecha"]),
                        emisor		= item["emisor_cif"],
                        receptor	= item["receptor_cif"],
                        base		= item["base"],
                        iva			= item["iva"],
                        total		= item["total"],
                        lineas		= item["lineas"],
                    )

                    # Check the business reference before generating another physical file.
                    if item["tipo"] == "FACTURA":
                        statement = text(
                            "SELECT invoice_id, document_id FROM invoices "
                            "WHERE invoice_number = :num AND emitter_id = :issuer_id"
                        )
                    else:
                        statement = text(
                            "SELECT delivery_id, document_id FROM delivery_notes "
                            "WHERE delivery_reference_number = :num AND supplier_id = :issuer_id"
                        )

                    existing_record = session.exec(
                        statement,
                        params={"num": item["num_doc"], "issuer_id": emisor_id},
                    ).first()

                    if existing_record is not None:
                        existing_doc_id = existing_record[1]
                        if existing_doc_id is not None:
                            doc_row = session.exec(
                                text("SELECT storage_path FROM documents WHERE document_id = :doc_id"),
                                params={"doc_id": existing_doc_id},
                            ).first()
                            if doc_row is not None and _needs_file_regeneration(doc_row[0]):
                                _write_encrypted_pdf(
                                    session,
                                    existing_doc_id,
                                    doc_row[0],
                                    contenido_pdf,
                                    created_files,
                                )
                                print(f"   [{i}/5] Restored valid encrypted PDF for existing record: {item['num_doc']}")
                                continue
                        print(f"   [{i}/5] Skipped existing record: {item['num_doc']}")
                        continue

                    doc_id = uuid.uuid4()

                    # Deduplication uses the original content, before encryption.
                    hash_sha256 = hashlib.sha256(contenido_pdf).hexdigest()

                    statement = text(
                        "SELECT document_id, storage_path FROM documents "
                        "WHERE hash_sha256 = :hash"
                    )
                    existing_document = session.exec(
                        statement,
                        params={"hash": hash_sha256},
                    ).first()

                    if existing_document is not None:
                        doc_id = existing_document[0]
                        stored_filepath = existing_document[1]
                        stored_filename = os.path.basename(stored_filepath)
                        if _needs_file_regeneration(stored_filepath):
                            _write_encrypted_pdf(
                                session,
                                doc_id,
                                stored_filepath,
                                contenido_pdf,
                                created_files,
                            )
                    else:
                        stored_filename = f"{doc_id}_{item['filename']}"
                        secure_filepath = os.path.join(SECURE_DIR, stored_filename)

                        encrypted_content = encryption_service.encrypt_file_data(contenido_pdf)

                        # Track the path before writing so partial files can also be removed.
                        created_files.append(secure_filepath)
                        with open(secure_filepath, "wb") as document_file:
                            document_file.write(encrypted_content)

                        statement = text("""
                            INSERT INTO documents (
                                document_id, owner_id, filename, storage_path, mime_type,
                                size_bytes, hash_sha256, document_type, status,
                                received_at, updated_at
                            )
                            VALUES (
                                :document_id, :owner_id, :filename, :storage_path, :mime_type,
                                :size_bytes, :hash_sha256, :document_type, 'COMPLETED',
                                CURRENT_TIMESTAMP, CURRENT_TIMESTAMP
                            )
                        """)

                        session.exec(
                            statement,
                            params={
                                "document_id": doc_id,
                                "owner_id": admin_user_id,
                                "filename": item["filename"],
                                "storage_path": secure_filepath,
                                "mime_type": "application/pdf",
                                "size_bytes": len(contenido_pdf),
                                "hash_sha256": hash_sha256,
                                "document_type": item["doc_type_enum"],
                            },
                        )

                    if item["tipo"] == "FACTURA":
                        invoice_id = uuid.uuid4()
                        statement = text("""
                            INSERT INTO invoices (
                                invoice_id, document_id, emitter_id, receiver_id,
                                invoice_number, invoice_date, expiration_date,
                                invoice_base_amount, vat_percentage, vat_amount, total,
                                created_at, updated_at
                            )
                            VALUES (
                                :invoice_id, :doc_id, :emitter_id, :receiver_id,
                                :num, :document_date, :expiration_date,
                                :base, 21.00, :vat, :total,
                                CURRENT_TIMESTAMP, CURRENT_TIMESTAMP
                            )
                        """)

                        session.exec(
                            statement,
                            params={
                                "invoice_id": invoice_id,
                                "doc_id": doc_id,
                                "emitter_id": emisor_id,
                                "receiver_id": receptor_id,
                                "num": item["num_doc"],
                                "document_date": item["fecha"],
                                "expiration_date": item["fecha"] + timedelta(days=30),
                                "base": item["base"],
                                "vat": item["iva"],
                                "total": item["total"],
                            },
                        )

                        for line_num, (concepto, cant, precio, subtotal) in enumerate(item["lineas"], start=1):
                            session.exec(
                                text("""
                                    INSERT INTO invoice_lines (
                                        line_id, invoice_id, line_number, description,
                                        quantity, unit_price, discount_amount, total
                                    )
                                    VALUES (
                                        gen_random_uuid(), :invoice_id, :line_number, :description,
                                        :quantity, :unit_price, NULL, :total
                                    )
                                """),
                                params={
                                    "invoice_id": invoice_id,
                                    "line_number": line_num,
                                    "description": concepto,
                                    "quantity": cant,
                                    "unit_price": precio,
                                    "total": subtotal,
                                },
                            )
                        invoice_count += 1
                    else:
                        statement = text("""
                            INSERT INTO delivery_notes (
                                delivery_id, document_id, supplier_id, receiver_id,
                                delivery_reference_number, delivery_date,
                                delivery_base_amount, vat_percentage, vat_amount, total,
                                created_at, updated_at
                            )
                            VALUES (
                                gen_random_uuid(), :doc_id, :supplier_id, :receiver_id,
                                :num, :document_date,
                                :base, 21.00, :vat, :total,
                                CURRENT_TIMESTAMP, CURRENT_TIMESTAMP
                            )
                        """)

                        session.exec(
                            statement,
                            params={
                                "doc_id": doc_id,
                                "supplier_id": emisor_id,
                                "receiver_id": receptor_id,
                                "num": item["num_doc"],
                                "document_date": item["fecha"],
                                "base": item["base"],
                                "vat": item["iva"],
                                "total": item["total"],
                            },
                        )
                        delivery_count += 1

                    print(f"   [{i}/5] Created {item['num_doc']} -> {stored_filename}")

                session.commit()

            except Exception:
                session.rollback()

                for file_path in created_files:
                    try:
                        os.remove(file_path)
                    except FileNotFoundError:
                        pass
                    except OSError:
                        print(f"Warning: Could not remove generated file: {file_path}")

                raise
    finally:
        close_db()

    print(f"Seeding completed: {invoice_count} invoices and {delivery_count} delivery notes created.")


if __name__ == "__main__":
    poblar_datos_chatbot()
