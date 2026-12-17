#!/usr/bin/env python3
"""Isolated upload regression: genuine PostgreSQL, MIME and Fernet.
Reads only database connection configuration from Vault during setup; replaces
Vault, antivirus and notifications during tests. Never starts the application.
Creates a uniquely named database and temporary storage, removed in finally.
SIGKILL/power loss may leave the printed temporary database behind.
Does not validate HTTPS, login/2FA, live ClamAV or external message delivery.
"""

import argparse
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest
from uuid import UUID, uuid4


def host_main(args):
    script = Path(__file__).resolve()
    schema = (script.parents[2] / "deployment/db/init_schema.sql").read_text()
    schema = schema[schema.index("CREATE EXTENSION IF NOT EXISTS pgcrypto;"):]
    if re.search(r"\b(?:CREATE|DROP|ALTER)\s+DATABASE\b|\\gexec", schema, re.I):
        raise RuntimeError("El esquema contiene operaciones de base de datos no permitidas.")
    report = Path(args.report).resolve() if args.report else (
        Path(tempfile.gettempdir()) / f"informe_upload_{uuid4().hex}.txt"
    )
    bootstrap = (
        "import json,sys; p=json.load(sys.stdin); "
        "sys.argv=['run_upload_suite.py','--inside']; "
        "exec(compile(p['code'],'run_upload_suite.py','exec'),"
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
                print("La ejecución dentro del contenedor puede continuar. Consulta el informe.")
                return 130


def inside_main():
    from contextlib import ExitStack
    import hashlib
    import io
    import logging
    from unittest.mock import AsyncMock, Mock, patch

    import fitz
    from cryptography.fernet import Fernet
    from fastapi import APIRouter, FastAPI
    from fastapi.testclient import TestClient
    import magic
    from PIL import Image
    from sqlalchemy import create_engine, text
    from sqlalchemy.engine import URL
    from sqlmodel import Session, select

    from infra.security.vault import vault
    from services.core.config import settings

    logging.basicConfig(level=logging.CRITICAL)
    vault.secrets = {"database": vault._read_required_secret("IO_moon/database")}
    # This process has its own in-memory secret dictionary; never write to Vault.
    vault.secrets["auth"] = {"JWT_SECRET_KEY": uuid4().hex + uuid4().hex}

    from domain.user import UserRole
    from domain.enums import ProcessStatus
    from infra.auth.jwt_token import jwt_token_service
    from infra.security.antivirus import antivirus, ScanResult, ScanStatus
    from infra.security.encryption import encryption_service
    from repository.database import get_session
    from repository.db_models import DocumentModel, UserModel
    from services.core.routes import documents_router
    from services.notifications.notification import NotificationService

    application_database = settings.DB_NAME
    name = "iomoon_upload_test_" + uuid4().hex
    def guard_database():
        if not re.fullmatch(r"iomoon_upload_test_[0-9a-f]{32}", name) or name == application_database:
            raise RuntimeError("Nombre de base temporal no válido.")
    guard_database()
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
            guard_database()
            if connection.exec_driver_sql("SELECT current_database()").scalar_one() != name:
                raise RuntimeError("La conexión no apunta a la base temporal.")
            connection.exec_driver_sql(SCHEMA_SQL)

        with tempfile.TemporaryDirectory(prefix="iomoon_upload_") as root, ExitStack() as stack:
            storage = Path(root)
            for setting, directory in (("TEMP_DIR", "temp"), ("SECURE_DIR", "secure"),
                                       ("QUARANTINE_DIR", "quarantine")):
                path = storage / directory
                path.mkdir()
                stack.enter_context(patch.object(settings, setting, str(path)))
            key = Fernet.generate_key()
            # Current encryption reads the application key from the process-local
            # secret cache, rather than requesting an organization key from Vault.
            # Replace it only in this test process; never encrypt fixtures with
            # the installation's real key or write a secret back to Vault.
            stack.enter_context(patch.dict(vault.secrets, {
                "encryption": {"APP_ENCRYPTION_KEY": key.decode("ascii")},
            }))
            # No real Vault client remains reachable by upload during the tests.
            fake_vault = Mock()
            fake_vault.secrets.kv.v2.read_secret_version.side_effect = AssertionError(
                "La prueba debe usar exclusivamente su clave temporal en memoria."
            )
            fake_vault.secrets.kv.v2.create_or_update_secret.side_effect = AssertionError(
                "La prueba no debe crear ni sustituir claves."
            )
            stack.enter_context(patch.object(vault, "client", fake_vault))
            stack.enter_context(patch.object(antivirus, "scan_stream", return_value=ScanResult(
                status=ScanStatus.CLEAN)))
            stack.enter_context(patch.object(NotificationService, "notify_document_change_async",
                                            new=AsyncMock(return_value=True)))
            stack.enter_context(patch.object(NotificationService, "notify_document_upload_telegram",
                                            new=AsyncMock(return_value=True)))

            tokens = {}
            users = {}
            with Session(engine) as session:
                for label, role, active in [
                    ("ADMIN", UserRole.ADMIN, True),
                    ("MANAGER", UserRole.DOCUMENT_MANAGER, True),
                    ("READER", UserRole.DOCUMENT_READER, True),
                    ("OWNER", UserRole.USER, True),
                    ("OTHER", UserRole.USER, True),
                    ("INACTIVE", UserRole.USER, False),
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
                               route.path == "/documents/upload" and "POST" in route.methods]
            assert len(selected.routes) == 1, "Falta la ruta real de upload."
            app.include_router(selected, prefix="/api")
            app.dependency_overrides[get_session] = test_session
            client = stack.enter_context(TestClient(app, raise_server_exceptions=False))

            def auth(role):
                return {} if role is None else {"Authorization": "Bearer " + tokens.get(role, role)}

            def snapshot():
                return {str(path.relative_to(storage)): hashlib.sha256(path.read_bytes()).hexdigest()
                        for path in storage.rglob("*") if path.is_file()}

            import asyncio
            import builtins
            from concurrent.futures import ThreadPoolExecutor
            from threading import Barrier
            from starlette.datastructures import Headers, UploadFile
            from services.documents.upload.upload import DocumentUploadService
            from repository.repositories.document import DocumentRepository
            import services.documents.upload.upload as upload_module

            suite = unittest.TestSuite()
            def add(label, callback):
                suite.addTest(unittest.FunctionTestCase(callback, description=label))

            def pdf_bytes():
                with fitz.open() as pdf:
                    page = pdf.new_page()
                    page.insert_text((20, 30), uuid4().hex)
                    return pdf.tobytes()

            def state():
                with Session(engine) as session:
                    rows = session.exec(select(DocumentModel)).all()
                    records = {(str(row.document_id), str(row.owner_id), row.filename,
                                row.storage_path, row.hash_sha256, row.size_bytes, row.mime_type)
                               for row in rows}
                return records, snapshot()

            def verify(content, identifier, owner="OWNER"):
                with Session(engine) as session:
                    row = session.get(DocumentModel, UUID(identifier))
                    assert row is not None
                    assert row.owner_id == users[owner]
                    assert row.hash_sha256 == hashlib.sha256(content).hexdigest()
                    assert row.size_bytes == len(content)
                    assert row.mime_type == magic.from_buffer(content, mime=True)
                    assert row.status == ProcessStatus.PENDING
                    encrypted = Path(row.storage_path).read_bytes()
                    assert encrypted != content
                    assert Fernet(key).decrypt(encrypted) == content
                assert not list(Path(settings.TEMP_DIR).iterdir())
                assert not list(Path(settings.QUARANTINE_DIR).iterdir())

            def post(content, role="OWNER", mime="application/pdf", expected=200):
                response = client.post("/api/documents/upload", headers=auth(role),
                                       files={"file": ("synthetic.pdf", content, mime)})
                assert response.status_code == expected, (
                    f"Expected HTTP {expected}, got {response.status_code}: {response.text[:200]}")
                if expected == 200:
                    assert response.json()["status"] == "success"
                    verify(content, response.json()["file_id"], role)
                return response

            def unchanged(callback):
                before = state()
                try:
                    return callback()
                finally:
                    assert state() == before, "Rejected/failed upload changed database or files"

            def direct(content, declared, expected):
                file = UploadFile(io.BytesIO(content), size=declared, filename="synthetic.pdf",
                                  headers=Headers({"content-type": "application/pdf"}))
                with Session(engine) as session:
                    actor = session.get(UserModel, users["OWNER"])
                    from fastapi import HTTPException
                    try:
                        result = asyncio.run(DocumentUploadService.execute(session, actor, file))
                    except HTTPException as error:
                        assert error.status_code == expected
                    else:
                        assert expected == 200
                        verify(content, result["file_id"])
                    finally:
                        file.file.close()

            def image_upload(fmt, mime):
                with Image.new("RGB", (40, 40), color=(30, 120, 200)) as image:
                    with io.BytesIO() as buffer:
                        image.save(buffer, format=fmt)
                        post(buffer.getvalue(), mime=mime)
            add("genuine PNG", lambda: image_upload("PNG", "image/png"))
            add("genuine JPEG", lambda: image_upload("JPEG", "image/jpeg"))
            for role in ("OWNER", "ADMIN", "MANAGER"):
                add(f"real route accepts {role}", lambda role=role: post(pdf_bytes(), role))
            for role, code in ((None, 401), ("invalid-token", 401), ("INACTIVE", 401), ("READER", 403)):
                add(f"route rejects {role} without side effects", lambda role=role, code=code:
                    unchanged(lambda: post(pdf_bytes(), role, expected=code)))
            add("missing multipart file", lambda: unchanged(lambda:
                assert_status(client.post("/api/documents/upload", headers=auth("OWNER")), 422)))
            def assert_status(response, code):
                assert response.status_code == code
            for label, content, mime, code in (
                ("empty", b"", "application/pdf", 415),
                ("declared forbidden", b"text", "application/x-forbidden", 400),
                ("disguised binary", b"\x00\x01\x02" * 100, "application/pdf", 415),
            ):
                add(label, lambda content=content, mime=mime, code=code:
                    unchanged(lambda: post(content, mime=mime, expected=code)))

            def sizes():
                cap = settings.MAX_FILE_SIZE
                content = pdf_bytes()
                exact = content + b"\n" * (cap - len(content))
                assert len(exact) == cap
                direct(exact, cap, 200)
                for declared in (None, 0, cap):
                    unchanged(lambda: direct(exact + b"\n", declared, 413))
                unchanged(lambda: direct(pdf_bytes(), cap + 1, 413))
                direct(pdf_bytes(), None, 200)
                direct(pdf_bytes(), 0, 200)
            add("declared/actual sizes, exact limit and missing/false size", sizes)

            def duplicates():
                content = pdf_bytes()
                first = post(content).json()["file_id"]
                again = unchanged(lambda: post(content)).json()["file_id"]
                assert first == again
                unchanged(lambda: post(content, "OTHER", expected=409))
            add("same-owner idempotency and cross-owner conflict", duplicates)

            def concurrent(other=False):
                content = pdf_bytes()
                barrier = Barrier(2)
                original = DocumentRepository.get_by_hash
                def synchronized(session, digest):
                    found = original(session, digest)
                    barrier.wait(timeout=15)
                    return found
                def worker(role):
                    # Independent ASGI portals keep synchronous upload work concurrent.
                    with TestClient(app, raise_server_exceptions=False) as local_client:
                        return local_client.post("/api/documents/upload", headers=auth(role),
                            files={"file": ("race.pdf", content, "application/pdf")})
                before_records, before_files = state()
                with patch.object(DocumentRepository, "get_by_hash", side_effect=synchronized):
                    with ThreadPoolExecutor(max_workers=2) as pool:
                        futures = [pool.submit(worker, role)
                            for role in ("OWNER", "OTHER" if other else "OWNER")]
                        responses = [future.result(timeout=30) for future in futures]
                assert sorted(r.status_code for r in responses) == [200, 409]
                winner = next(r for r in responses if r.status_code == 200)
                records, files = state()
                assert len(records - before_records) == 1
                assert len(files.keys() - before_files.keys()) == 1
                with Session(engine) as session:
                    row = session.get(DocumentModel, UUID(winner.json()["file_id"]))
                    owner = "OWNER" if row.owner_id == users["OWNER"] else "OTHER"
                verify(content, winner.json()["file_id"], owner)
            add("simultaneous same-owner content", concurrent)
            add("simultaneous cross-owner content", lambda: concurrent(True))

            def fault(kind):
                content = pdf_bytes()
                real_open = builtins.open
                def fail_write(path, mode="r", *args, **kwargs):
                    if mode == "wb" and Path(path).parent == Path(settings.SECURE_DIR):
                        with real_open(path, mode) as output:
                            output.write(b"partial")
                        raise OSError("synthetic disk failure")
                    return real_open(path, mode, *args, **kwargs)
                real_create = DocumentRepository.create
                def fail_after_flush(*args, **kwargs):
                    real_create(*args, **kwargs)
                    raise RuntimeError("synthetic failure after real flush")
                if kind == "encrypt":
                    context = patch.object(encryption_service, "encrypt_file_data", side_effect=RuntimeError("synthetic"))
                elif kind == "write":
                    context = patch.object(upload_module, "open", side_effect=fail_write, create=True)
                elif kind == "flush":
                    context = patch.object(DocumentRepository, "create", side_effect=fail_after_flush)
                else:
                    context = patch.object(Session, "commit", side_effect=RuntimeError("synthetic commit failure"))
                with context:
                    unchanged(lambda: post(content, expected=500))
                # A subsequent request must still be able to persist this content.
                post(content)
            for kind in ("encrypt", "write", "flush", "commit"):
                add(f"{kind} failure rolls back and cleans files", lambda kind=kind: fault(kind))

            def notification_failure(method):
                content = pdf_bytes()
                before_records, before_files = state()
                with patch.object(NotificationService, method, new=AsyncMock(side_effect=RuntimeError("synthetic notification failure"))):
                    response = client.post("/api/documents/upload", headers=auth("OWNER"),
                        files={"file": ("notification.pdf", content, "application/pdf")})
                # Check durable state even if the HTTP contract fails.
                records, files = state()
                added = records - before_records
                assert len(added) == 1
                assert len(files.keys() - before_files.keys()) == 1
                verify(content, next(iter(added))[0])
                assert response.status_code == 200, (
                    f"Confirmed upload returned HTTP {response.status_code} after {method} failure")
            for method in ("notify_document_change_async", "notify_document_upload_telegram"):
                add(f"{method} failure preserves confirmed upload and success response",
                    lambda method=method: notification_failure(method))

            result = unittest.TextTestRunner(stream=sys.stdout, verbosity=2).run(suite)
            assert fake_vault.mock_calls == [], "Unexpected Vault access"
            print("Fuera de esta batería: HTTPS/Nginx, login/2FA, ClamAV y notificaciones reales.")
    finally:
        if engine is not None:
            engine.dispose()
        if created:
            try:
                guard_database()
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
        "Pruebas aisladas de subida, fallos y concurrencia. "
        "Crea y elimina una base PostgreSQL temporal; requiere CREATEDB."))
    parser.add_argument("--container", default="IO_moon_backend")
    parser.add_argument("--report", help="Ruta nueva del informe (por defecto /tmp/informe_upload_*.txt)")
    parser.add_argument("--inside", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    try:
        sys.exit(inside_main() if args.inside else host_main(args))
    except Exception as error:
        print(f"No se pudo completar la batería ({type(error).__name__}).", file=sys.stderr)
        if isinstance(error, ModuleNotFoundError):
            print(f"Dependencia no disponible: {error.name}", file=sys.stderr)
        print("Comprueba Docker, Vault y el permiso CREATEDB de PostgreSQL.", file=sys.stderr)
        sys.exit(2)
