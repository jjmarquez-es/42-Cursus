#!/usr/bin/env python3
"""Run import regression tests inside the existing backend container.

From the host: python3 /absolute/path/to/this/file.py
Requires a running backend container and a PostgreSQL role with CREATEDB.
Creates a unique disposable database, uses the project's SQL schema and real
import HTTP route, JWT dependencies, parsers, validators and repositories.
Only the database dependency and outbound email are replaced. No application
startup, production inserts, Vault writes, downloads or SMTP delivery occur.
The database is dropped in finally; disconnecting the host command does not
guarantee an immediate stop inside Docker. SIGKILL/power loss can leave the
printed temporary database behind. Never falls back to the application DB.

The HTTP client runs in-process: this does not test Nginx, HTTPS, real login/2FA,
simultaneous imports, or whether existing production tables match init_schema.sql.
"""

import argparse
import csv
import io
import json
from pathlib import Path
import re
import subprocess
import sys
import time
import unittest
from uuid import uuid4
import xml.etree.ElementTree as ET


def encode_rows(entity, fmt, rows):
    """Serialize test fixtures using the actual documented input shapes."""
    if fmt == "json":
        return json.dumps({entity: rows}, ensure_ascii=False).encode("utf-8")
    if fmt == "csv":
        buffer = io.StringIO(newline="")
        fields = list(dict.fromkeys(key for row in rows for key in row))
        writer = csv.DictWriter(buffer, fieldnames=fields)
        writer.writeheader()
        for row in rows:
            writer.writerow({
                key: json.dumps(value, ensure_ascii=False)
                if isinstance(value, (list, dict)) else "" if value is None else value
                for key, value in row.items()
            })
        return buffer.getvalue().encode("utf-8")
    root = ET.Element(entity)
    for row in rows:
        item = ET.SubElement(root, "invoice" if entity == "invoices" else "delivery_note")
        for key, value in row.items():
            ET.SubElement(item, key).text = (
                json.dumps(value, ensure_ascii=False)
                if isinstance(value, (list, dict)) else "" if value is None else str(value)
            )
    return ET.tostring(root, encoding="utf-8", xml_declaration=True)


def host_main(args):
    script = Path(__file__).resolve()
    schema_file = script.parents[2] / "deployment/db/init_schema.sql"
    schema = schema_file.read_text(encoding="utf-8")
    # The prefix creates an unrelated LiteLLM database using a psql metacommand.
    # Only the application schema is sent to the isolated test database.
    schema = schema[schema.index("CREATE EXTENSION IF NOT EXISTS pgcrypto;"):]
    if re.search(r"\b(?:CREATE|DROP|ALTER)\s+DATABASE\b|\\gexec", schema, re.I):
        raise RuntimeError("El esquema contiene operaciones de base de datos no permitidas.")
    report = Path(args.report).resolve() if args.report else (
        Path("/tmp") / f"informe_importacion_{time.strftime('%Y%m%d_%H%M%S')}_{uuid4().hex[:6]}.txt"
    )
    payload = json.dumps({"code": script.read_text(encoding="utf-8"), "schema": schema})
    bootstrap = (
        "import json,sys; p=json.load(sys.stdin); "
        "sys.argv=['run_import_suite.py','--inside']; "
        "exec(compile(p['code'],'run_import_suite.py','exec'),"
        "{'__name__':'__main__','SCHEMA_SQL':p['schema']})"
    )
    command = [
        "docker", "exec", "-i", "-w", "/app", "-e", "PYTHONDONTWRITEBYTECODE=1",
        "-e", "PYTHONUNBUFFERED=1", args.container, "python", "-c", bootstrap,
    ]
    print("Ejecutando la batería en una base temporal independiente.", flush=True)
    print(f"Informe: {report}", flush=True)
    with report.open("x", encoding="utf-8") as output:
        process = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                   stderr=subprocess.STDOUT, text=True)
        try:
            process.stdin.write(payload)
            process.stdin.close()
            for line in process.stdout:
                print(line, end="", flush=True)
                output.write(line)
                output.flush()
            status = process.wait()
        except KeyboardInterrupt:
            # docker exec may outlive its local client. Do not kill PostgreSQL or
            # terminate containers: the inside process must finish its finally.
            print("\nInterrumpida la visualización. La ejecución dentro del contenedor puede continuar.")
            print("Consulta el nombre de la base temporal en el informe antes de intervenir.")
            return 130
    print(f"\nInforme guardado en: {report}")
    return status


def inside_main():
    import logging
    from datetime import date
    from decimal import Decimal
    from unittest.mock import AsyncMock, patch

    import jwt
    from cryptography.fernet import Fernet
    from fastapi import APIRouter, FastAPI
    from fastapi.testclient import TestClient
    from sqlalchemy import create_engine, func, select, text
    from sqlalchemy.engine import URL
    from sqlalchemy.exc import SQLAlchemyError
    from sqlmodel import Session

    from infra.security.vault import vault
    from infra.security.encryption import encryption_service
    from services.core.config import settings

    logging.basicConfig(level=logging.CRITICAL)
    if not vault.load_secrets():
        raise RuntimeError("No se pudieron leer los secretos necesarios de Vault.")

    # Signing key is changed ONLY in this Python process; nothing is written to Vault.
    vault.secrets["auth"] = dict(vault.secrets.get("auth", {}))
    vault.secrets["auth"]["JWT_SECRET_KEY"] = uuid4().hex + uuid4().hex

    from repository.database import get_session
    from repository.db_models import CompanyModel, DeliveryNoteModel, InvoiceLineModel, InvoiceModel, UserModel
    from domain.enums import CompanyType
    from domain.user import UserRole
    from infra.auth.jwt_token import jwt_token_service
    from infra.documents.import_parsers import import_parsers, MAX_IMPORT_RECORDS
    print("Cargando la ruta real de importación...", flush=True)
    from services.core.routes import documents_router
    import services.documents.import_data.import_data as import_module
    from services.documents.import_data.import_data import ImportService
    from services.notifications.notification import NotificationService

    database_name = "iomoon_import_test_" + uuid4().hex
    if not re.fullmatch(r"iomoon_import_test_[0-9a-f]{32}", database_name):
        raise RuntimeError("Nombre temporal no válido.")
    if database_name == settings.DB_NAME:
        raise RuntimeError("La base temporal no puede ser la base del proyecto.")
    admin_url = URL.create("postgresql+psycopg2", username=settings.DB_USER,
                          password=settings.DB_PASSWORD, host=settings.DB_HOST,
                          port=int(settings.DB_PORT), database="postgres")
    admin_engine = create_engine(admin_url, isolation_level="AUTOCOMMIT")
    engine = None
    created = False
    result = None
    cleanup_ok = True
    try:
        print(f"Base temporal: {database_name}", flush=True)
        with admin_engine.connect() as connection:
            connection.execute(text(f'CREATE DATABASE "{database_name}"'))
        created = True
        engine = create_engine(admin_url.set(database=database_name), pool_pre_ping=True)
        print("Creando las tablas exclusivamente en la base temporal...", flush=True)
        with engine.begin() as connection:
            connection.exec_driver_sql(SCHEMA_SQL)

        # All fixtures are generated independently of the manual sample files.
        key = Fernet.generate_key()
        company_ids = {}
        tokens = {}
        with Session(engine) as session:
            for cif, company_type in (("B12345678", CompanyType.SUPPLIER),
                                      ("B87654321", CompanyType.OWN),
                                      ("B11223344", CompanyType.SUPPLIER)):
                company = CompanyModel(cif=cif, type=company_type,
                    business_name=Fernet(key).encrypt(b"Empresa ficticia de pruebas").decode())
                session.add(company)
                session.flush()
                company_ids[cif] = company.company_id
            for role in UserRole:
                user = UserModel(email=f"{role.value.lower()}@example.com",
                    full_name="Usuario de pruebas", hashed_password="not-used-for-login",
                    role=role, is_active=True)
                session.add(user)
                session.flush()
                tokens[role.value] = jwt_token_service.create_access_token(str(user.user_id))
            inactive = UserModel(email="inactive@example.com", full_name="Usuario inactivo",
                                 hashed_password="not-used-for-login", role=UserRole.ADMIN,
                                 is_active=False)
            session.add(inactive)
            session.flush()
            tokens["INACTIVE"] = jwt_token_service.create_access_token(str(inactive.user_id))
            tokens["ABSENT"] = jwt_token_service.create_access_token(str(uuid4()))
            session.commit()

        def test_session():
            with Session(engine) as session:
                yield session

        app = FastAPI()
        selected = APIRouter()
        selected.routes = [route for route in documents_router.routes
                           if route.path == "/documents/import" and "POST" in route.methods]
        assert len(selected.routes) == 1, "No se encontró la ruta real de importación."
        app.include_router(selected, prefix="/api")
        app.dependency_overrides[get_session] = test_session

        def counts():
            with Session(engine) as session:
                return tuple(session.execute(select(func.count()).select_from(model)).scalar_one()
                             for model in (InvoiceModel, InvoiceLineModel, DeliveryNoteModel))

        def fixture(entity, count=2):
            tag = uuid4().hex[:12]
            rows = []
            for index in range(count):
                if entity == "invoices":
                    row = dict(invoice_number=f"AUTO-{tag}-{index}",
                        description="Revisión, gestión y envío", invoice_date="2026-11-30",
                        operation_date="2026-11-29" if index == 0 else None,
                        expiration_date="2026-12-30" if index == 0 else None,
                        emitter_cif="B12345678", receiver_cif="B87654321",
                        invoice_base_amount="200.00", vat_percentage="21.00",
                        vat_amount="42.00", total="242.00",
                        purchase_order_reference="PED-001" if index == 0 else None,
                        delivery_note_references=["ALB-EXT-001", "ALB-EXT-002"] if index == 0 else [],
                        lines=[dict(description="Servicio, revisión y gestión", quantity="2.0000",
                                    unit_price="100.00", discount_amount=None, total="200.00")])
                else:
                    row = dict(delivery_reference_number=f"AUTO-{tag}-{index}",
                        delivery_date="2026-11-30", supplier_cif="B12345678",
                        receiver_cif="B87654321", delivery_base_amount="200.00",
                        vat_percentage="21.00", vat_amount="42.00", total="242.00")
                rows.append(row)
            return rows

        suite = unittest.TestSuite()
        def add(name, function):
            suite.addTest(unittest.FunctionTestCase(function, description=name))

        with patch.object(NotificationService, "notify_document_change_async",
                          new=AsyncMock(return_value=True)) as notification:
            with TestClient(app, raise_server_exceptions=False) as client:
                def request(entity, fmt, content, role="ADMIN", expected=201,
                            error_code=None, error_field=None, error_row=None, params=None):
                    before = counts()
                    notification.reset_mock()
                    headers = {} if role is None else {"Authorization": "Bearer " + tokens.get(role, role)}
                    response = client.post("/api/documents/import",
                        params=params if params is not None else {"format": fmt, "entity_type": entity},
                        files={"file": ("prueba." + fmt, content, "application/octet-stream")},
                        headers=headers)
                    assert response.status_code == expected, (
                        f"Esperado HTTP {expected}; recibido {response.status_code}: {response.text[:1500]}")
                    if expected >= 400:
                        assert counts() == before, "Un lote rechazado modificó facturas, líneas o albaranes."
                        assert notification.await_count == 0, "Se notificó un lote rechazado."
                    if error_code:
                        errors = response.json()["detail"]["errors"]
                        assert any((error_row is None or item["row"] == error_row) and
                            any(error["code"] == error_code and
                                (error_field is None or error["field"] == error_field)
                                for error in item["errors"]) for item in errors), response.text
                    return response

                def check_saved(entity, rows, response):
                    body = response.json()
                    ids_field = "invoice_ids" if entity == "invoices" else "delivery_note_ids"
                    assert body["status"] == "completed" and body["entity_type"] == entity
                    assert body["imported"] == body["total_records"] == len(rows)
                    assert body["document_id"] is None and len(body[ids_field]) == len(rows)
                    assert len(set(body[ids_field])) == len(rows)
                    with Session(engine) as session:
                        for row, identifier in zip(rows, body[ids_field]):
                            from uuid import UUID
                            record = session.get(InvoiceModel if entity == "invoices" else DeliveryNoteModel,
                                                 UUID(identifier))
                            assert record is not None and record.document_id is None
                            issuer = "emitter_cif" if entity == "invoices" else "supplier_cif"
                            issuer_id = record.emitter_id if entity == "invoices" else record.supplier_id
                            assert issuer_id == company_ids[row[issuer].strip().upper()]
                            assert record.receiver_id == company_ids[row["receiver_cif"].strip().upper()]
                            for field in ("vat_percentage", "vat_amount", "total"):
                                assert getattr(record, field) == Decimal(row[field])
                            if entity == "invoices":
                                assert record.invoice_number == row["invoice_number"].strip()
                                assert record.invoice_date == date.fromisoformat(row["invoice_date"])
                                assert record.invoice_base_amount == Decimal(row["invoice_base_amount"])
                                assert record.description == (row.get("description") or None)
                                for field in ("operation_date", "expiration_date"):
                                    value = row.get(field)
                                    expected = date.fromisoformat(value) if value and value.strip() else None
                                    assert getattr(record, field) == expected
                                assert record.purchase_order_reference == (row.get("purchase_order_reference") or None)
                                assert record.delivery_note_references == row.get("delivery_note_references", [])
                                assert len(record.lines) == len(row.get("lines", []))
                                for position, (line, original) in enumerate(zip(record.lines, row.get("lines", [])), 1):
                                    assert line.line_number == position and line.description == original["description"]
                                    for field in ("quantity", "unit_price", "total"):
                                        assert getattr(line, field) == Decimal(original[field])
                                    discount = original.get("discount_amount")
                                    assert line.discount_amount == (Decimal(discount) if discount is not None else None)
                            else:
                                assert record.delivery_reference_number == row["delivery_reference_number"].strip()
                                assert record.delivery_date == date.fromisoformat(row["delivery_date"])
                                assert record.delivery_base_amount == Decimal(row["delivery_base_amount"])

                for entity in ("invoices", "delivery_notes"):
                    for fmt in ("json", "csv", "xml"):
                        def success(entity=entity, fmt=fmt):
                            rows = fixture(entity)
                            response = request(entity, fmt, encode_rows(entity, fmt, rows))
                            check_saved(entity, rows, response)
                            assert notification.await_count == 1
                        add(f"{entity}/{fmt}: lote válido, IDs, campos y líneas persistidos", success)

                        issuer_field = "emitter_cif" if entity == "invoices" else "supplier_cif"
                        for company_field in (issuer_field, "receiver_cif"):
                            def missing_company(entity=entity, fmt=fmt, company_field=company_field):
                                rows = fixture(entity)
                                cif = "B" + uuid4().hex[:8].upper()
                                # Reuse the same new company across both rows.
                                for row in rows:
                                    row[company_field] = cif

                                with Session(engine) as session:
                                    assert session.execute(
                                        select(CompanyModel).where(CompanyModel.cif == cif)
                                    ).scalar_one_or_none() is None

                                response = request(entity, fmt, encode_rows(entity, fmt, rows))

                                with Session(engine) as session:
                                    company = session.execute(
                                        select(CompanyModel).where(CompanyModel.cif == cif)
                                    ).scalar_one()
                                    expected_type = (
                                        CompanyType.OWN if company_field == "receiver_cif"
                                        else CompanyType.SUPPLIER
                                    )
                                    assert company.type == expected_type
                                    assert company.business_name != cif
                                    assert encryption_service.decrypt_data(company.business_name) == cif
                                    company_ids[cif] = company.company_id

                                check_saved(entity, rows, response)
                                assert notification.await_count == 1

                            add(f"{entity}/{fmt}: crea y reutiliza empresa ausente en {company_field}",
                                missing_company)

                        mutations = [
                            ("total negativo", "total", "-1", "greater_than_equal"),
                            ("IVA mayor de 100", "vat_percentage", "101", "less_than_equal"),
                            ("importe no numérico", "total", "abc", "decimal_parsing"),
                            ("importe infinito", "total", "Infinity", "finite_number"),
                            ("demasiados decimales", "total", "242.123", "decimal_max_places"),
                            ("campo desconocido", "campo_inventado", "x", "extra_forbidden"),
                        ]
                        for label, field, value, code in mutations:
                            def invalid(entity=entity, fmt=fmt, field=field, value=value, code=code):
                                rows = fixture(entity)
                                rows[1][field] = value
                                request(entity, fmt, encode_rows(entity, fmt, rows), expected=422,
                                    error_code=code, error_field=field, error_row=3 if fmt == "csv" else 2)
                            add(f"{entity}/{fmt}: {label}; lote íntegro rechazado", invalid)

                        def duplicate(entity=entity, fmt=fmt):
                            rows = fixture(entity)
                            field = "invoice_number" if entity == "invoices" else "delivery_reference_number"
                            rows[1][field] = rows[0][field]
                            request(entity, fmt, encode_rows(entity, fmt, rows), expected=422,
                                error_code="duplicate_in_file", error_field=field,
                                error_row=3 if fmt == "csv" else 2)
                        add(f"{entity}/{fmt}: duplicado interno sin inserciones", duplicate)

                        def duplicate_db(entity=entity, fmt=fmt):
                            existing = fixture(entity, 1)
                            request(entity, fmt, encode_rows(entity, fmt, existing))
                            rows = fixture(entity, 1) + existing
                            request(entity, fmt, encode_rows(entity, fmt, rows), expected=422,
                                error_code="duplicate_in_database", error_row=3 if fmt == "csv" else 2)
                        add(f"{entity}/{fmt}: duplicado en BD rechaza también la fila nueva", duplicate_db)

                        def required(entity=entity, fmt=fmt):
                            rows = fixture(entity)
                            del rows[1]["receiver_cif"]
                            # A missing CSV cell is present but empty; missing columns
                            # must be removed from every row to exercise 'missing'.
                            if fmt == "csv":
                                del rows[0]["receiver_cif"]
                            request(entity, fmt, encode_rows(entity, fmt, rows), expected=422,
                                    error_code="missing", error_field="receiver_cif")
                        add(f"{entity}/{fmt}: campo obligatorio ausente", required)

                        def invalid_date(entity=entity, fmt=fmt):
                            rows = fixture(entity)
                            field = "invoice_date" if entity == "invoices" else "delivery_date"
                            rows[1][field] = "2026-02-30"
                            response = request(entity, fmt, encode_rows(entity, fmt, rows), expected=422)
                            assert any(error["field"] == field for item in response.json()["detail"]["errors"]
                                       for error in item["errors"])
                        add(f"{entity}/{fmt}: fecha imposible", invalid_date)

                        def record_limit(entity=entity, fmt=fmt):
                            content = encode_rows(entity, fmt, [{"x": "1"}] * (MAX_IMPORT_RECORDS + 1))
                            request(entity, fmt, content, expected=413)
                        add(f"{entity}/{fmt}: 10.001 registros rechazados antes de validar", record_limit)

                        def exact_record_limit(entity=entity, fmt=fmt):
                            content = encode_rows(entity, fmt, [{"x": "1"}] * MAX_IMPORT_RECORDS)
                            records = import_parsers.parse_structured_content(content, fmt, entity)
                            assert len(records) == MAX_IMPORT_RECORDS
                        add(f"{entity}/{fmt}: lector acepta exactamente 10.000 registros", exact_record_limit)

                    def bulk(entity=entity):
                        rows = fixture(entity, 100)
                        response = request(entity, "json", encode_rows(entity, "json", rows))
                        check_saved(entity, rows, response)
                    add(f"{entity}: lote real de 100 registros", bulk)

                    def late_failure(entity=entity, failure="database"):
                        rows = fixture(entity)
                        original = ImportService._persist_record
                        calls = []
                        def persist(session, record, issuer_id, receiver_id):
                            if calls:
                                if failure == "unique":
                                    field = "invoice_number" if entity == "invoices" else "delivery_reference_number"
                                    record = record.model_copy(update={field: rows[0][field]})
                                    return original(session, record, issuer_id, receiver_id)
                                if failure == "unexpected":
                                    raise RuntimeError("Fallo deliberado de prueba")
                                raise SQLAlchemyError("Fallo deliberado de prueba")
                            identifier = original(session, record, issuer_id, receiver_id)
                            model = InvoiceModel if entity == "invoices" else DeliveryNoteModel
                            assert session.get(model, identifier) is not None
                            calls.append(identifier)
                            return identifier
                        with patch.object(ImportService, "_persist_record", side_effect=persist):
                            request(entity, "json", encode_rows(entity, "json", rows),
                                    expected=409 if failure == "unique" else 500)
                        assert len(calls) == 1, "No se llegó a guardar la primera fila antes del fallo."
                    for kind in ("database", "unexpected", "unique"):
                        add(f"{entity}: rollback real tras primer flush y fallo {kind}",
                            lambda entity=entity, kind=kind: late_failure(entity, kind))

                for role, expected in ((None, 401), ("invalid-token", 401), ("USER", 403),
                        ("DOCUMENT_READER", 403), ("INACTIVE", 401), ("ABSENT", 401),
                        ("ADMIN", 201), ("DOCUMENT_MANAGER", 201)):
                    def permission(role=role, expected=expected):
                        rows = fixture("invoices")
                        request("invoices", "json", encode_rows("invoices", "json", rows),
                                role=role, expected=expected)
                    add(f"Autorización real JWT: {role or 'sin token'} → {expected}", permission)

                def expired_token():
                    token = jwt.encode({"sub": str(uuid4()), "iat": 1, "exp": 2},
                                       settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM)
                    request("invoices", "json", encode_rows("invoices", "json", fixture("invoices")),
                            role=token, expected=401)
                add("JWT caducado rechazado", expired_token)

                for params in ({"format": "yaml", "entity_type": "invoices"},
                               {"format": "json", "entity_type": "users"},
                               {"entity_type": "invoices"}, {"format": "json"}):
                    add(f"Parámetros de ruta no válidos: {params}",
                        lambda params=params: request("invoices", "json", b"{}", params=params, expected=422))

                def missing_file():
                    before = counts()
                    response = client.post("/api/documents/import",
                        params={"format": "json", "entity_type": "invoices"},
                        headers={"Authorization": "Bearer " + tokens["ADMIN"]})
                    assert response.status_code == 422 and counts() == before
                add("Archivo obligatorio ausente", missing_file)

                malformed = [
                    ("archivo vacío", "json", b"", 400),
                    ("JSON truncado", "json", b'{"invoices":[', 400),
                    ("JSON raíz array", "json", b"[]", 400),
                    ("JSON entidad incorrecta", "json", b'{"delivery_notes":[]}', 400),
                    ("JSON raíz con campos extra", "json", b'{"invoices":[],"extra":1}', 400),
                    ("JSON claves repetidas", "json", b'{"invoices":[],"invoices":[]}', 400),
                    ("JSON NaN", "json", b'{"invoices":[{"total":NaN}]}', 400),
                    ("JSON sin registros", "json", b'{"invoices":[]}', 400),
                    ("JSON registro no objeto", "json", b'{"invoices":[1]}', 422),
                    ("JSON UTF-8 inválido", "json", b"\xff", 400),
                    ("JSON campo reservado", "json", b'{"invoices":[{"__parse_error__":"x"}]}', 422),
                    ("CSV sin datos", "csv", b"invoice_number,total\n", 400),
                    ("CSV cabecera repetida", "csv", b"total,total\n1,2\n", 400),
                    ("CSV cabecera vacía", "csv", b",total\n1,2\n", 400),
                    ("CSV comillas sin cerrar", "csv", b'invoice_number\n"abc', 400),
                    ("CSV número de columnas incorrecto", "csv", b"invoice_number,total\nabc\n", 422),
                    ("CSV UTF-8 inválido", "csv", b"\xff", 400),
                    ("XML truncado", "xml", b"<invoices><invoice>", 400),
                    ("XML raíz incorrecta", "xml", b"<delivery_notes/>", 400),
                    ("XML vacío", "xml", b"<invoices/>", 400),
                    ("XML atributos de raíz", "xml", b'<invoices extra="1"/>', 400),
                    ("XML elemento incorrecto", "xml", b"<invoices><other/></invoices>", 422),
                    ("XML anidación no admitida", "xml", b"<invoices><invoice><lines><line/></lines></invoice></invoices>", 422),
                    ("XML campos duplicados", "xml", b"<invoices><invoice><total>1</total><total>2</total></invoice></invoices>", 422),
                    ("XML entidades externas bloqueadas", "xml", b'<!DOCTYPE invoices [<!ENTITY x SYSTEM "file:///etc/passwd">]><invoices><invoice><description>&x;</description></invoice></invoices>', 400),
                ]
                for label, fmt, content, expected in malformed:
                    add(label, lambda fmt=fmt, content=content, expected=expected:
                        request("invoices", fmt, content, expected=expected))

                def exact_size():
                    rows = fixture("invoices")
                    data = encode_rows("invoices", "json", rows)
                    data += b" " * (import_module.MAX_IMPORT_SIZE - len(data))
                    response = request("invoices", "json", data)
                    check_saved("invoices", rows, response)
                add("Archivo válido de exactamente 10 MiB", exact_size)
                add("Archivo de 10 MiB + 1 byte rechazado", lambda:
                    request("invoices", "json", b" " * (import_module.MAX_IMPORT_SIZE + 1), expected=413))

                for fmt in ("csv", "json"):
                    def bom(fmt=fmt):
                        rows = fixture("invoices")
                        response = request("invoices", fmt, b"\xef\xbb\xbf" + encode_rows("invoices", fmt, rows))
                        check_saved("invoices", rows, response)
                    add(f"UTF-8 BOM admitido en {fmt}", bom)

                for fmt in ("csv", "xml"):
                    def blank_dates(fmt=fmt):
                        rows = fixture("invoices")
                        rows[1]["operation_date"] = "  "
                        rows[1]["expiration_date"] = "  "
                        response = request("invoices", fmt, encode_rows("invoices", fmt, rows))
                        check_saved("invoices", rows, response)
                    add(f"Fechas opcionales vacías con espacios: {fmt}", blank_dates)

                for fmt in ("csv", "xml"):
                    def invalid_collection(fmt=fmt):
                        rows = fixture("invoices")
                        rows[1]["lines"] = "no es JSON"
                        request("invoices", fmt, encode_rows("invoices", fmt, rows), expected=422,
                                error_field="lines", error_code="value_error")
                    add(f"Colección JSON inválida en campo lines: {fmt}", invalid_collection)

                def normalize_cifs():
                    rows = fixture("invoices")
                    rows[0]["emitter_cif"] = " b12345678 "
                    rows[0]["receiver_cif"] = " b87654321 "
                    response = request("invoices", "json", encode_rows("invoices", "json", rows))
                    check_saved("invoices", rows, response)
                add("Normalización de CIF: espacios y minúsculas", normalize_cifs)

                for entity in ("invoices", "delivery_notes"):
                    def blank_reference(entity=entity):
                        rows = fixture(entity)
                        field = "invoice_number" if entity == "invoices" else "delivery_reference_number"
                        rows[1][field] = "   "
                        response = request(entity, "json", encode_rows(entity, "json", rows), expected=422)
                        assert any(error["field"] == field for item in response.json()["detail"]["errors"]
                                   for error in item["errors"])
                    add(f"{entity}: referencia en blanco rechaza el lote", blank_reference)

                    def same_reference_other_issuer(entity=entity):
                        rows = fixture(entity)
                        field = "invoice_number" if entity == "invoices" else "delivery_reference_number"
                        issuer = "emitter_cif" if entity == "invoices" else "supplier_cif"
                        rows[1][field] = rows[0][field]
                        rows[1][issuer] = "B11223344"
                        response = request(entity, "json", encode_rows(entity, "json", rows))
                        check_saved(entity, rows, response)
                    add(f"{entity}: misma referencia con otro emisor es válida", same_reference_other_issuer)

                def invalid_line():
                    rows = fixture("invoices")
                    rows[1]["lines"][0]["quantity"] = "0"
                    request("invoices", "json", encode_rows("invoices", "json", rows), expected=422,
                            error_code="greater_than", error_field="lines.0.quantity", error_row=2)
                add("Línea con cantidad cero: error localizado y rechazo del lote", invalid_line)

                def multiple_errors():
                    rows = fixture("invoices")
                    rows[0]["total"] = "-1"
                    rows[1]["vat_percentage"] = "101"
                    response = request("invoices", "json", encode_rows("invoices", "json", rows), expected=422)
                    detail = response.json()["detail"]
                    assert detail["total_errors"] == 2
                    assert {item["row"] for item in detail["errors"]} == {1, 2}
                add("Errores acumulados de distintas filas y contador correcto", multiple_errors)

                def multiline_csv():
                    rows = fixture("invoices")
                    rows[0]["description"] = "Gestión, envío\ny revisión"
                    response = request("invoices", "csv", encode_rows("invoices", "csv", rows))
                    check_saved("invoices", rows, response)
                    rows = fixture("invoices")
                    rows[0]["description"] = "Gestión, envío\ny revisión"
                    rows[1]["total"] = "-1"
                    request("invoices", "csv", encode_rows("invoices", "csv", rows), expected=422,
                            error_code="greater_than_equal", error_field="total", error_row=4)
                add("CSV con comas y saltos de línea: datos y número de línea física", multiline_csv)

                def notification_false():
                    rows = fixture("invoices")
                    notification.return_value = False
                    try:
                        response = request("invoices", "json", encode_rows("invoices", "json", rows))
                        check_saved("invoices", rows, response)
                    finally:
                        notification.return_value = True
                add("Correo devuelve False: importación confirmada sigue siendo correcta", notification_false)

                def notification_raises():
                    rows = fixture("invoices")
                    notification.side_effect = RuntimeError("Fallo deliberado de correo")
                    try:
                        response = request("invoices", "json", encode_rows("invoices", "json", rows))
                        check_saved("invoices", rows, response)
                    finally:
                        notification.side_effect = None
                add("Correo lanza excepción tras commit: no debe devolver error de importación", notification_raises)

                def configuration():
                    assert import_module.MAX_IMPORT_SIZE == 10 * 1024 * 1024
                    assert MAX_IMPORT_RECORDS == 10_000
                add("Límites previstos: 10 MiB y 10.000 registros", configuration)

                print(f"\nEjecutando {suite.countTestCases()} pruebas. No se enviarán correos.\n", flush=True)
                result = unittest.TextTestRunner(stream=sys.stdout, verbosity=2).run(suite)
                print("\nCobertura: ruta HTTP real en proceso, JWT/roles, lector, validación y PostgreSQL.")
                print("Fuera de esta batería: Nginx/HTTPS, login/2FA y concurrencia real.")
                print("El límite exacto de 10.000 se verifica en el lector; el lote persistido es de 100.")
    finally:
        if engine is not None:
            engine.dispose()
        if created:
            try:
                with admin_engine.connect() as connection:
                    connection.execute(text(f'DROP DATABASE "{database_name}" WITH (FORCE)'))
                print(f"\nBase temporal eliminada: {database_name}", flush=True)
            except Exception:
                cleanup_ok = False
                print(f"\nERROR: no se pudo eliminar la base temporal {database_name}.", flush=True)
                print("No se ha intentado eliminar ninguna otra base.", flush=True)
        admin_engine.dispose()
    return 0 if cleanup_ok and result is not None and result.wasSuccessful() else 1


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=(
        "Batería de importación aislada: crea y elimina una base PostgreSQL temporal. "
        "No modifica los datos del proyecto ni envía correos. Requiere CREATEDB."))
    parser.add_argument("--container", default="IO_moon_backend", help="Contenedor backend existente")
    parser.add_argument("--report", help="Ruta nueva del informe; por defecto /tmp/informe_importacion_*.txt")
    parser.add_argument("--inside", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    try:
        sys.exit(inside_main() if args.inside else host_main(args))
    except Exception as error:
        # Avoid exposing connection URLs, passwords or JWTs in setup tracebacks.
        print(f"\nNo se pudo completar la batería ({type(error).__name__}).", file=sys.stderr)
        if isinstance(error, ModuleNotFoundError):
            print(f"Dependencia no disponible: {error.name}", file=sys.stderr)
        print("Comprueba Docker, Vault y que el usuario PostgreSQL pueda crear bases temporales.", file=sys.stderr)
        sys.exit(2)
