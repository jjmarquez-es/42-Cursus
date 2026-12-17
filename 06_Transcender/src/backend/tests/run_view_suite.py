#!/usr/bin/env python3
"""Exercise upload/view using disposable PostgreSQL data and storage.

Run from the host with Python 3; Docker and a running backend are required.
Only reads real Vault configuration during setup. File keys, JWT signing key,
ClamAV and outbound notifications are replaced inside the test process.
Uses real routes, authentication, PostgreSQL, MIME inspection and Fernet.
Does not start the application, edit production files, or test Nginx/HTTPS,
real login/2FA, the live antivirus, or simultaneous requests.
The temporary database is dropped in finally. SIGKILL/power loss can leave it
behind; its exact generated name is printed before creation.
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
        Path(tempfile.gettempdir()) / f"informe_view_{uuid4().hex}.txt"
    )
    bootstrap = (
        "import json,sys; p=json.load(sys.stdin); "
        "sys.argv=['run_view_suite.py','--inside']; "
        "exec(compile(p['code'],'run_view_suite.py','exec'),"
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
    from urllib.parse import quote

    import fitz
    from cryptography.fernet import Fernet
    from fastapi import APIRouter, FastAPI
    from fastapi.testclient import TestClient
    import magic
    from PIL import Image
    from sqlalchemy import create_engine, text
    from sqlalchemy.engine import URL
    from sqlmodel import Session

    from infra.security.vault import vault
    from services.core.config import settings

    logging.basicConfig(level=logging.CRITICAL)
    if not vault.load_secrets():
        raise RuntimeError("No se pudo leer la configuración de Vault.")
    # This process has its own in-memory secret dictionary; never write to Vault.
    vault.secrets["auth"] = {"JWT_SECRET_KEY": uuid4().hex + uuid4().hex}

    from domain.user import UserRole
    from infra.auth.jwt_token import jwt_token_service
    from infra.security.antivirus import antivirus, ScanResult, ScanStatus
    from infra.security.encryption import encryption_service
    from repository.database import get_session
    from repository.db_models import DocumentModel, UserModel
    from services.core.routes import documents_router
    from services.notifications.notification import NotificationService

    name = "iomoon_view_test_" + uuid4().hex
    if not re.fullmatch(r"iomoon_view_test_[0-9a-f]{32}", name) or name == settings.DB_NAME:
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

        with tempfile.TemporaryDirectory(prefix="iomoon_view_") as root, ExitStack() as stack:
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
            # No real Vault client remains reachable by upload/view during the tests.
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
                    tokens[label] = jwt_token_service.create_access_token(str(user.user_id))
                session.commit()

            def test_session():
                with Session(engine) as session:
                    yield session

            app = FastAPI()
            selected = APIRouter()
            selected.routes = [route for route in documents_router.routes if
                               (route.path == "/documents/upload" and "POST" in route.methods) or
                               (route.path == "/documents/{file_id}/view" and "GET" in route.methods)]
            assert len(selected.routes) == 2, "Faltan las rutas reales de upload/view."
            app.include_router(selected, prefix="/api")
            app.dependency_overrides[get_session] = test_session
            client = stack.enter_context(TestClient(app, raise_server_exceptions=False))

            def auth(role):
                return {} if role is None else {"Authorization": "Bearer " + tokens.get(role, role)}

            def snapshot():
                return {str(path.relative_to(storage)): hashlib.sha256(path.read_bytes()).hexdigest()
                        for path in storage.rglob("*") if path.is_file()}

            def request(identifier, role="OWNER", expected=200, params=None):
                before = snapshot()
                response = client.get(f"/api/documents/{identifier}/view",
                                      headers=auth(role), params=params)
                assert response.status_code == expected, (
                    f"Esperado {expected}; recibido {response.status_code}; "
                    f"respuesta de {len(response.content)} bytes"
                )
                assert snapshot() == before, "view modificó o creó archivos."
                if expected != 200:
                    assert response.headers.get("content-type", "").startswith("application/json")
                    assert str(storage) not in response.text, "La respuesta revela rutas internas."
                return response

            suite = unittest.TestSuite()

            def add(label, callback):
                suite.addTest(unittest.FunctionTestCase(callback, description=label))

            # Generate genuine files. MIME detection and encryption are not mocked.
            with fitz.open() as pdf:
                page = pdf.new_page(width=120, height=120)
                page.insert_text((10, 30), "View test")
                fixtures = [("pdf", "application/pdf", pdf.tobytes())]
            with Image.new("RGB", (40, 40), color=(30, 120, 200)) as image:
                for extension, mime, image_format in (("jpg", "image/jpeg", "JPEG"),
                                                       ("png", "image/png", "PNG")):
                    with io.BytesIO() as buffer:
                        image.save(buffer, format=image_format)
                        fixtures.append((extension, mime, buffer.getvalue()))

            for extension, mime, original in fixtures:
                assert magic.from_buffer(original, mime=True) == mime
                filename = f"Prueba gestión.{extension}"
                response = client.post("/api/documents/upload", headers=auth("OWNER"),
                                       files={"file": (filename, original, mime)})
                assert response.status_code == 200, f"Falló la subida de {extension}: HTTP {response.status_code}"
                identifier = response.json()["file_id"]
                with Session(engine) as session:
                    stored = session.get(DocumentModel, UUID(identifier))
                    physical = Path(stored.storage_path)
                    assert stored.hash_sha256 == hashlib.sha256(original).hexdigest()
                    assert stored.mime_type == mime
                    assert physical.read_bytes() != original
                    assert Fernet(key).decrypt(physical.read_bytes()) == original
                assert not list(Path(settings.TEMP_DIR).iterdir()), "Quedaron temporales de subida."
                print(f"Subida {extension.upper()}: MIME real, hash y cifrado verificados.", flush=True)

                def check_content(role="OWNER", params=None, disposition="inline",
                                  identifier=identifier, original=original, mime=mime, filename=filename):
                    response = request(identifier, role, params=params)
                    assert response.content == original, "El contenido no coincide byte a byte."
                    assert response.headers["content-type"] == mime
                    assert response.headers["content-length"] == str(len(original))
                    assert response.headers["cache-control"] == "no-store"
                    assert response.headers["x-content-type-options"] == "nosniff"
                    header = response.headers["content-disposition"]
                    assert header.startswith(disposition + ";")
                    assert "filename*=UTF-8''" + quote(filename, safe="") in header

                for role in ("OWNER", "ADMIN", "MANAGER", "READER"):
                    add(f"{extension}: {role} lee contenido exacto y cabeceras", lambda role=role,
                        check=check_content: check(role=role))
                add(f"{extension}: download=false", lambda check=check_content:
                    check(params={"download": "false"}))
                add(f"{extension}: download=true", lambda check=check_content:
                    check(params={"download": "true"}, disposition="attachment"))
                for role, expected in (("OTHER", 403), (None, 401), ("invalid-token", 401),
                                       ("INACTIVE", 401)):
                    add(f"{extension}: sesión {role} devuelve {expected}",
                        lambda role=role, expected=expected, identifier=identifier:
                        request(identifier, role, expected))

                def invalid_boolean(identifier=identifier):
                    response = request(identifier, expected=422, params={"download": "abc"})
                    assert any(error["loc"] == ["query", "download"]
                               for error in response.json()["detail"])
                add(f"{extension}: download inválido devuelve 422", invalid_boolean)

                def missing_file(physical=physical, identifier=identifier):
                    encrypted = physical.read_bytes()
                    physical.unlink()
                    try:
                        request(identifier, expected=404)
                    finally:
                        physical.write_bytes(encrypted)
                add(f"{extension}: archivo físico ausente devuelve 404", missing_file)

                def corrupt_file(physical=physical, identifier=identifier):
                    encrypted = physical.read_bytes()
                    physical.write_bytes(b"corrupt encrypted file")
                    try:
                        request(identifier, expected=503)
                    finally:
                        physical.write_bytes(encrypted)
                add(f"{extension}: cifrado corrupto devuelve 503", corrupt_file)

                def unavailable_key(identifier=identifier):
                    with patch.object(encryption_service, "get_encryption_key",
                                      side_effect=RuntimeError("simulated key unavailability")):
                        request(identifier, expected=503)
                    fake_vault.secrets.kv.v2.read_secret_version.assert_not_called()
                    fake_vault.secrets.kv.v2.create_or_update_secret.assert_not_called()
                add(f"{extension}: clave inaccesible no crea claves y devuelve 503", unavailable_key)

                def denied_before_decrypt(identifier=identifier):
                    with patch.object(encryption_service, "decrypt_file_data") as decrypt:
                        request(identifier, "OTHER", 403)
                        decrypt.assert_not_called()
                add(f"{extension}: acceso ajeno rechazado antes de descifrar", denied_before_decrypt)

            add("UUID inexistente devuelve 404", lambda: request(uuid4(), expected=404))

            def invalid_uuid():
                response = request("abc", expected=422)
                assert any(error["loc"] == ["path", "file_id"] for error in response.json()["detail"])
            add("UUID mal formado devuelve 422", invalid_uuid)

            result = unittest.TextTestRunner(stream=sys.stdout, verbosity=2).run(suite)
            fake_vault.secrets.kv.v2.create_or_update_secret.assert_not_called()
            print("Fuera de esta batería: HTTPS/Nginx, login/2FA, ClamAV real y concurrencia.")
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
        "Pruebas aisladas de upload/view para PDF, JPEG y PNG. "
        "Crea y elimina una base PostgreSQL temporal; requiere CREATEDB."))
    parser.add_argument("--container", default="IO_moon_backend")
    parser.add_argument("--report", help="Ruta nueva del informe (por defecto /tmp/informe_view_*.txt)")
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
