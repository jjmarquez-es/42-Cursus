#!/usr/bin/env python3
"""Test document deletion against disposable PostgreSQL data and storage.

Host requirements: Python 3, Docker, an existing backend container and CREATEDB.
Reads Vault configuration once; never writes secrets. Uses genuine encrypted
PDF/JPEG/PNG fixtures, real authentication, routes, CASCADE and PostgreSQL locks.
The actual retry function is loaded from main.py without importing or starting
the application. Its 60-second waits are simulated, and all sessions point to
the generated temporary database. No live worker, application data or files are
used. Does not test HTTPS, actual backend restarts, login/2FA or notifications.
SIGKILL/power loss can leave temporary resources; their names are printed.
"""

import argparse
import ast
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest
from uuid import uuid4


def host_main(args):
    script = Path(__file__).resolve()
    schema = (script.parents[2] / "deployment/db/init_schema.sql").read_text()
    schema = schema[schema.index("CREATE EXTENSION IF NOT EXISTS pgcrypto;"):]
    if re.search(r"\b(?:CREATE|DROP|ALTER)\s+DATABASE\b|\\gexec", schema, re.I):
        raise RuntimeError("El esquema contiene operaciones de base de datos no permitidas.")
    report = Path(args.report).resolve() if args.report else (
        Path(tempfile.gettempdir()) / f"informe_delete_{uuid4().hex}.txt"
    )
    bootstrap = (
        "import json,sys; p=json.load(sys.stdin); "
        "sys.argv=['run_delete_suite.py','--inside']; "
        "exec(compile(p['code'],'run_delete_suite.py','exec'),"
        "{'__name__':'__main__','SCHEMA_SQL':p['schema']})"
    )
    command = ["docker", "exec", "-i", "-w", "/app", "-e",
               "PYTHONDONTWRITEBYTECODE=1", "-e", "PYTHONUNBUFFERED=1",
               args.container, "python", "-c", bootstrap]
    print(f"Informe: {report}", flush=True)
    with report.open("x", encoding="utf-8") as output:
        with subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                              stderr=subprocess.STDOUT, text=True) as process:
            try:
                process.stdin.write(json.dumps({"code": script.read_text(), "schema": schema}))
                process.stdin.close()
                for line in process.stdout:
                    print(line, end="", flush=True)
                    output.write(line)
                    output.flush()
                return process.wait()
            except KeyboardInterrupt:
                print("La ejecución en el contenedor puede continuar. Consulta el informe.")
                return 130


def inside_main():
    from concurrent.futures import ThreadPoolExecutor
    from contextlib import ExitStack
    from datetime import date
    import hashlib
    import io
    import logging
    from threading import Barrier, Event, Lock
    from unittest.mock import Mock, patch

    import pymupdf
    from cryptography.fernet import Fernet
    from fastapi import APIRouter, FastAPI
    from fastapi.testclient import TestClient
    from PIL import Image
    from sqlalchemy import create_engine, text
    from sqlalchemy.engine import URL
    from sqlalchemy.exc import SQLAlchemyError
    from sqlmodel import Session, select

    from infra.security.vault import vault
    from services.core.config import settings
    from services.notifications.notification import NotificationService
    
    logging.basicConfig(level=logging.CRITICAL)
    
    if not vault.load_secrets():
        raise RuntimeError("No se pudo leer la configuración de Vault.")
    vault.secrets["auth"] = {"JWT_SECRET_KEY": uuid4().hex + uuid4().hex}

    from domain.user import UserRole
    from infra.auth.jwt_token import jwt_token_service
    from repository.database import get_session
    from repository.db_models import (
        CompanyModel, DeliveryNoteModel, DocumentDeletionModel, DocumentModel,
        InvoiceLineModel, InvoiceModel, UserModel,
    )
    from repository.repositories.document import DocumentRepository
    from services.core.routes import documents_router
    from services.documents.managment import DocumentDeleteService

    assert DocumentDeleteService.MAX_CLEANUP_ATTEMPTS == 5, "El límite debe ser 5."
    name = "iomoon_delete_test_" + uuid4().hex
    if not re.fullmatch(r"iomoon_delete_test_[0-9a-f]{32}", name) or name == settings.DB_NAME:
        raise RuntimeError("Nombre de base temporal no válido.")
    admin_url = URL.create("postgresql+psycopg2", username=settings.DB_USER,
                          password=settings.DB_PASSWORD, host=settings.DB_HOST,
                          port=int(settings.DB_PORT), database="postgres")
    admin_engine = create_engine(admin_url, isolation_level="AUTOCOMMIT")
    engine, created, result, cleanup_ok = None, False, None, True
    print(f"Base temporal: {name}", flush=True)
    try:
        with admin_engine.connect() as connection:
            connection.execute(text(f'CREATE DATABASE "{name}"'))
        created = True
        engine = create_engine(admin_url.set(database=name), pool_pre_ping=True)
        with engine.begin() as connection:
            connection.exec_driver_sql(SCHEMA_SQL)

        with tempfile.TemporaryDirectory(prefix="iomoon_delete_") as root, ExitStack() as stack:
            print(f"Almacenamiento temporal: {root}", flush=True)
            storage = Path(root)
            secure = storage / "secure"
            secure.mkdir()
            stack.enter_context(patch.object(NotificationService, "notify_document_change", return_value=True))
            stack.enter_context(patch.object(settings, "SECURE_DIR", str(secure)))
            # Deletion must not need Vault. Prevent accidental network calls.
            fake_vault = Mock()
            fake_vault.secrets.kv.v2.read_secret_version.side_effect = AssertionError("Vault no es necesario para borrar.")
            stack.enter_context(patch.object(vault, "client", fake_vault))
            cipher = Fernet(Fernet.generate_key())
            tokens, users = {}, {}
            with Session(engine) as session:
                for label, role, active in [
                    ("ADMIN", UserRole.ADMIN, True), ("MANAGER", UserRole.DOCUMENT_MANAGER, True),
                    ("READER", UserRole.DOCUMENT_READER, True), ("OWNER", UserRole.USER, True),
                    ("OTHER", UserRole.USER, True), ("INACTIVE", UserRole.ADMIN, False),
                ]:
                    user = UserModel(email=f"{label.lower()}@example.com", full_name=label,
                                     hashed_password="unused", role=role, is_active=active)
                    session.add(user)
                    session.flush()
                    users[label] = user.user_id
                    tokens[label] = jwt_token_service.create_access_token(str(user.user_id))
                session.commit()

            def test_session():
                with Session(engine) as session:
                    yield session

            app = FastAPI()
            selected = APIRouter()
            selected.routes = [route for route in documents_router.routes if
                               route.path == "/documents/{file_id}" and "DELETE" in route.methods]
            assert len(selected.routes) == 1, "No se encontró el endpoint real de borrado."
            app.include_router(selected, prefix="/api")
            app.dependency_overrides[get_session] = test_session
            client = stack.enter_context(TestClient(app, raise_server_exceptions=False))

            # Execute only the actual worker function; never import main/app/lifespan.
            main_source = Path("/app/main.py").read_text()
            worker_node = next(node for node in ast.parse(main_source).body
                               if isinstance(node, ast.FunctionDef) and node.name == "retry_document_deletions")
            worker_globals = dict(Event=Event, create_session=lambda: Session(engine), select=select,
                                  DocumentDeletionModel=DocumentDeletionModel,
                                  DocumentDeleteService=DocumentDeleteService,
                                  logger=logging.getLogger("delete_suite.worker"))
            exec(compile(ast.Module(body=[worker_node], type_ignores=[]), "main.py", "exec"), worker_globals)

            def run_worker(cycles=1, after_cycle=None):
                class VirtualStop:
                    completed = 0

                    def is_set(self):
                        return self.completed >= cycles

                    def wait(self, seconds):
                        assert seconds == 60, "El intervalo debe ser de 60 segundos."
                        self.completed += 1
                        if after_cycle is not None:
                            after_cycle(self.completed)
                        return self.is_set()

                stop = VirtualStop()
                worker_globals["retry_document_deletions"](stop)
                assert stop.completed == cycles

            def document(extension="pdf", linked=None):
                identifier = uuid4()
                mime = {"pdf": "application/pdf", "jpg": "image/jpeg", "png": "image/png"}[extension]
                if extension == "pdf":
                    with pymupdf.open() as pdf:
                        page = pdf.new_page()
                        page.insert_text((20, 40), str(identifier))
                        original = pdf.tobytes()
                else:
                    with Image.frombytes("RGB", (4, 4), identifier.bytes * 3) as image, io.BytesIO() as buffer:
                        image.save(buffer, format="JPEG" if extension == "jpg" else "PNG")
                        original = buffer.getvalue()
                encrypted = cipher.encrypt(original)
                path = secure / f"{identifier}.{extension}"
                path.write_bytes(encrypted)
                fixture = dict(id=identifier, path=path, encrypted=encrypted, linked=linked)
                with Session(engine) as session:
                    session.add(DocumentModel(document_id=identifier, owner_id=users["OWNER"],
                        filename=path.name, storage_path=str(path), mime_type=mime,
                        size_bytes=len(original), hash_sha256=hashlib.sha256(original).hexdigest()))
                    session.flush()
                    if linked:
                        company_ids = []
                        for _ in range(2):
                            company = CompanyModel(cif="T" + uuid4().hex[:12], business_name="Empresa ficticia")
                            session.add(company)
                            session.flush()
                            company_ids.append(company.company_id)
                        fixture["companies"] = company_ids
                        amounts = dict(vat_percentage=21, vat_amount=21, total=121)
                        if linked == "invoice":
                            invoice = InvoiceModel(document_id=identifier, emitter_id=company_ids[0],
                                receiver_id=company_ids[1], invoice_number=uuid4().hex,
                                invoice_date=date.today(), invoice_base_amount=100, **amounts)
                            session.add(invoice)
                            session.flush()
                            line = InvoiceLineModel(invoice_id=invoice.invoice_id, line_number=1,
                                description="Línea ficticia", quantity=1, unit_price=100, total=100)
                            session.add(line)
                            session.flush()
                            fixture.update(record=invoice.invoice_id, line=line.line_id)
                        else:
                            note = DeliveryNoteModel(document_id=identifier, supplier_id=company_ids[0],
                                receiver_id=company_ids[1], delivery_reference_number=uuid4().hex,
                                delivery_date=date.today(), delivery_base_amount=100, **amounts)
                            session.add(note)
                            session.flush()
                            fixture["record"] = note.delivery_id
                    session.commit()
                return fixture

            def pending_state(identifier):
                with Session(engine) as session:
                    row = session.get(DocumentDeletionModel, identifier)
                    return None if row is None else row.attempts

            def exists(model, identifier):
                with Session(engine) as session:
                    return session.get(model, identifier) is not None

            def request(identifier, expected=204, role="ADMIN"):
                headers = {} if role is None else {"Authorization": "Bearer " + tokens.get(role, role)}
                response = client.delete(f"/api/documents/{identifier}", headers=headers)
                assert response.status_code == expected, f"Esperado {expected}; recibido {response.status_code}: {response.text[:200]}"
                if expected in (202, 204):
                    assert response.content == b""
                    assert response.headers["cache-control"] == "no-store"
                else:
                    assert str(storage) not in response.text
                return response

            def fail_on_disk(fixture):
                fixture["path"].unlink()
                fixture["path"].mkdir()  # A real, reproducible IsADirectoryError; no chmod/root assumptions.

            def clean_fixture(fixture):
                assert not exists(DocumentModel, fixture["id"])
                assert pending_state(fixture["id"]) is None
                assert not fixture["path"].exists()

            class DeleteTests(unittest.TestCase):
                def setUp(self):
                    # Reset only the disposable database and directory between cases.
                    with engine.begin() as connection:
                        connection.execute(text("TRUNCATE document_deletions, documents, companies CASCADE"))
                    for child in storage.iterdir():
                        if child.is_file() or child.is_symlink():
                            child.unlink()
                    for child in secure.iterdir():
                        if child.is_dir() and not child.is_symlink():
                            child.rmdir()
                        else:
                            child.unlink()

                def test_unauthenticated_and_invalid_token(self):
                    fixture = document()
                    for role in (None, "invalid-token", "INACTIVE"):
                        request(fixture["id"], 401, role)
                    assert exists(DocumentModel, fixture["id"])
                    assert fixture["path"].read_bytes() == fixture["encrypted"]
                    assert pending_state(fixture["id"]) is None

                def test_invalid_and_missing_uuid(self):
                    response = request("abc", 422)
                    assert any(error["loc"] == ["path", "file_id"] for error in response.json()["detail"])
                    request(uuid4(), 404)

                def test_document_lock_returns_409(self):
                    fixture = document()
                    with Session(engine) as locker:
                        DocumentRepository.get_by_id_for_update(locker, fixture["id"])
                        request(fixture["id"], 409)
                    assert exists(DocumentModel, fixture["id"])
                    assert pending_state(fixture["id"]) is None
                    assert fixture["path"].read_bytes() == fixture["encrypted"]

                def test_invoice_lock_rolls_back_cascade(self):
                    fixture = document(linked="invoice")
                    with Session(engine) as locker:
                        locker.exec(select(InvoiceModel).where(InvoiceModel.invoice_id == fixture["record"]).with_for_update()).first()
                        request(fixture["id"], 409)
                    assert exists(DocumentModel, fixture["id"])
                    assert exists(InvoiceModel, fixture["record"])
                    assert exists(InvoiceLineModel, fixture["line"])
                    assert pending_state(fixture["id"]) is None

                def test_initial_commit_failure_preserves_everything(self):
                    fixture = document(linked="invoice")
                    with patch.object(Session, "commit", side_effect=SQLAlchemyError("simulated commit failure")):
                        request(fixture["id"], 500)
                    assert exists(DocumentModel, fixture["id"])
                    assert exists(InvoiceModel, fixture["record"])
                    assert exists(InvoiceLineModel, fixture["line"])
                    assert pending_state(fixture["id"]) is None
                    assert fixture["path"].read_bytes() == fixture["encrypted"]

                def test_reservation_commit_failure_does_not_consume_attempt(self):
                    self.check_commit_failure(2, 0, True)

                def test_final_commit_failure_is_recoverable(self):
                    self.check_commit_failure(3, 1, False)

                def check_commit_failure(self, fail_at, expected_attempts, file_exists):
                    fixture = document()
                    real_commit, calls = Session.commit, 0

                    def commit(session):
                        nonlocal calls
                        calls += 1
                        if calls == fail_at:
                            raise SQLAlchemyError("simulated commit failure")
                        return real_commit(session)

                    with patch.object(Session, "commit", new=commit):
                        request(fixture["id"], 202)
                    assert not exists(DocumentModel, fixture["id"])
                    assert pending_state(fixture["id"]) == expected_attempts
                    assert fixture["path"].exists() == file_exists
                    run_worker()
                    clean_fixture(fixture)

                def test_pending_lock_consumes_no_attempt(self):
                    fixture = document()
                    fail_on_disk(fixture)
                    request(fixture["id"], 202)
                    with Session(engine) as locker:
                        locker.exec(select(DocumentDeletionModel).where(
                            DocumentDeletionModel.document_id == fixture["id"]).with_for_update()).first()
                        with Session(engine) as session:
                            assert not DocumentDeleteService.cleanup_file(session, fixture["id"])
                    assert pending_state(fixture["id"]) == 1

                def test_worker_stops_at_five_and_does_not_reset(self):
                    fixture = document()
                    fail_on_disk(fixture)
                    request(fixture["id"], 202)
                    observed = []
                    run_worker(7, lambda _: observed.append(pending_state(fixture["id"])))
                    assert observed == [2, 3, 4, 5, 5, 5, 5], observed
                    # A new worker and a new connection still see exhaustion.
                    fresh_engine = create_engine(admin_url.set(database=name))
                    try:
                        with fresh_engine.connect() as connection:
                            assert connection.execute(text("SELECT attempts FROM document_deletions WHERE document_id = :id"),
                                                      {"id": fixture["id"]}).scalar_one() == 5
                    finally:
                        fresh_engine.dispose()
                    with patch.object(DocumentDeleteService, "cleanup_file", wraps=DocumentDeleteService.cleanup_file) as cleanup:
                        run_worker(2)
                        cleanup.assert_not_called()
                    with patch.object(DocumentDeleteService, "_secure_path") as access:
                        request(fixture["id"], 202)
                        access.assert_not_called()
                    assert pending_state(fixture["id"]) == 5

                def test_manual_reset_allows_recovery(self):
                    fixture = document()
                    fail_on_disk(fixture)
                    request(fixture["id"], 202)
                    run_worker(4)
                    assert pending_state(fixture["id"]) == 5
                    fixture["path"].rmdir()
                    fixture["path"].write_bytes(fixture["encrypted"])
                    run_worker()
                    assert fixture["path"].is_file(), "Un pendiente agotado se reintentó sin autorización."
                    with Session(engine) as session:
                        pending = session.get(DocumentDeletionModel, fixture["id"])
                        pending.attempts = 0
                        session.add(pending)
                        session.commit()
                    run_worker()
                    clean_fixture(fixture)

                def test_worker_recovers_after_transient_disk_failure(self):
                    fixture = document()
                    fail_on_disk(fixture)
                    request(fixture["id"], 202)
                    fixture["path"].rmdir()
                    fixture["path"].write_bytes(fixture["encrypted"])
                    run_worker()
                    clean_fixture(fixture)

                def test_paths_outside_secure_storage_are_not_deleted(self):
                    fixture = document()
                    outside = storage / "must-survive.bin"
                    outside.write_bytes(b"outside secure storage")
                    with Session(engine) as session:
                        record = session.get(DocumentModel, fixture["id"])
                        record.storage_path = str(outside)
                        session.add(record)
                        session.commit()
                    request(fixture["id"], 500)
                    assert exists(DocumentModel, fixture["id"])
                    assert pending_state(fixture["id"]) is None
                    assert outside.read_bytes() == b"outside secure storage"

                def test_concurrent_cleanup_cannot_exceed_five_attempts(self):
                    fixture = document()
                    fail_on_disk(fixture)
                    request(fixture["id"], 202)
                    real_path, attempts, guard = DocumentDeleteService._secure_path, [], Lock()

                    def track(path):
                        with guard:
                            attempts.append(path)
                        return real_path(path)

                    with patch.object(DocumentDeleteService, "_secure_path", side_effect=track):
                        for _ in range(4):
                            barrier = Barrier(8)

                            def cleanup(_):
                                barrier.wait(timeout=10)
                                with Session(engine) as session:
                                    return DocumentDeleteService.cleanup_file(session, fixture["id"])

                            with ThreadPoolExecutor(max_workers=8) as pool:
                                results = list(pool.map(cleanup, range(8)))
                            assert results == [False] * 8
                            assert 1 <= pending_state(fixture["id"]) <= 5
                    assert pending_state(fixture["id"]) == 5
                    assert len(attempts) == 4, "Se ejecutaron más intentos físicos de los reservados."

            # Independent cases for every format, role and kind of linked data.
            for extension in ("pdf", "jpg", "png"):
                for role in ("ADMIN", "MANAGER"):
                    def normal(self, extension=extension, role=role):
                        fixture = document(extension)
                        request(fixture["id"], role=role)
                        clean_fixture(fixture)
                        request(fixture["id"], 404, role)
                    setattr(DeleteTests, f"test_{extension}_{role}_delete_and_repeat", normal)

                for role in ("OWNER", "OTHER", "READER"):
                    def forbidden(self, extension=extension, role=role):
                        fixture = document(extension)
                        request(fixture["id"], 403, role)
                        assert exists(DocumentModel, fixture["id"])
                        assert pending_state(fixture["id"]) is None
                        assert fixture["path"].read_bytes() == fixture["encrypted"]
                    setattr(DeleteTests, f"test_{extension}_{role}_forbidden", forbidden)

                for linked in ("invoice", "delivery"):
                    def cascade(self, extension=extension, linked=linked):
                        fixture = document(extension, linked)
                        control = document(extension, linked)
                        request(fixture["id"])
                        clean_fixture(fixture)
                        model = InvoiceModel if linked == "invoice" else DeliveryNoteModel
                        assert not exists(model, fixture["record"])
                        if linked == "invoice":
                            assert not exists(InvoiceLineModel, fixture["line"])
                            assert exists(InvoiceLineModel, control["line"])
                        for company in fixture["companies"]:
                            assert exists(CompanyModel, company)
                        assert exists(DocumentModel, control["id"])
                        assert exists(model, control["record"])
                        assert control["path"].read_bytes() == control["encrypted"]
                    setattr(DeleteTests, f"test_{extension}_cascade_{linked}", cascade)

                def missing(self, extension=extension):
                    fixture = document(extension)
                    fixture["path"].unlink()
                    request(fixture["id"])
                    clean_fixture(fixture)
                setattr(DeleteTests, f"test_{extension}_missing_physical_file", missing)

                def limit(self, extension=extension):
                    fixture = document(extension, "invoice")
                    fail_on_disk(fixture)
                    for attempt in range(1, 6):
                        request(fixture["id"], 202)
                        assert pending_state(fixture["id"]) == attempt
                    assert not exists(DocumentModel, fixture["id"])
                    assert not exists(InvoiceModel, fixture["record"])
                    assert not exists(InvoiceLineModel, fixture["line"])
                    for company in fixture["companies"]:
                        assert exists(CompanyModel, company)
                    with patch.object(DocumentDeleteService, "_secure_path") as access:
                        request(fixture["id"], 202)
                        access.assert_not_called()
                    assert pending_state(fixture["id"]) == 5
                setattr(DeleteTests, f"test_{extension}_five_failed_DELETE_attempts", limit)

            suite = unittest.defaultTestLoader.loadTestsFromTestCase(DeleteTests)
            print(f"Pruebas preparadas: {suite.countTestCases()}", flush=True)
            result = unittest.TextTestRunner(stream=sys.stdout, verbosity=2).run(suite)
            assert fake_vault.mock_calls == [], "El borrado accedió a Vault."
            print("Worker real con reloj simulado; sesiones y archivos exclusivamente temporales.")
            print("Fuera de esta batería: HTTPS, reinicio real del backend, login/2FA y avisos.")
    finally:
        if engine is not None:
            engine.dispose()
        if created:
            try:
                with admin_engine.connect() as connection:
                    connection.execute(text(f'DROP DATABASE "{name}" WITH (FORCE)'))
                print(f"Base temporal eliminada: {name}", flush=True)
            except Exception:
                cleanup_ok = False
                print(f"ERROR: no se pudo eliminar la base temporal {name}.", flush=True)
        admin_engine.dispose()
    return 0 if cleanup_ok and result is not None and result.wasSuccessful() else 1


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=(
        "Pruebas aisladas de DELETE, CASCADE y cinco intentos de limpieza. "
        "Crea y elimina una base PostgreSQL temporal; requiere CREATEDB."))
    parser.add_argument("--container", default="IO_moon_backend")
    parser.add_argument("--report", help="Ruta nueva del informe (por defecto /tmp/informe_delete_*.txt)")
    parser.add_argument("--inside", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    try:
        sys.exit(inside_main() if args.inside else host_main(args))
    except Exception as error:
        print(f"No se pudo completar la batería ({type(error).__name__}).", file=sys.stderr)
        if isinstance(error, ModuleNotFoundError):
            print(f"Dependencia no disponible: {error.name}", file=sys.stderr)
        if isinstance(error, NameError):
            print(f"Nombre no definido: {error.name}; comprueba los imports del proyecto.", file=sys.stderr)
        print("Comprueba Docker, Vault y el permiso CREATEDB de PostgreSQL.", file=sys.stderr)
        sys.exit(2)
