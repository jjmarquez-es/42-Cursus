#!/usr/bin/env python3
"""Project checks and sample preparation. Standard library only; never starts or resets the app."""

import argparse
import csv
from datetime import datetime, timezone
import hashlib
import json
import io
from pathlib import Path
import ssl
import shutil
import subprocess
import sys
import tempfile
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import build_opener, HTTPSHandler, HTTPRedirectHandler, Request
from uuid import uuid4


ROOT = Path(__file__).resolve().parents[3]
SUITES = Path(__file__).resolve().parent


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def smoke(args, output):
    """Anonymous GET requests only. No login, writes, email or provider calls."""
    base = args.base_url.rstrip("/")
    url = urlsplit(base)
    if url.scheme != "https" or not url.netloc or url.username or url.password or url.query or url.fragment or url.path:
        raise ValueError("Usa un origen HTTPS sin credenciales, ruta ni parámetros.")
    context = ssl.create_default_context(cafile=args.ca)
    if args.insecure:
        context.check_hostname = False
        context.verify_mode = ssl.CERT_NONE
        print("TLS sin validar: esta ejecución NO acredita la confianza del certificado.")
    opener = build_opener(NoRedirect(), HTTPSHandler(context=context))
    # HTML content checks are smoke checks, never a substitute for UI review.
    cases = [
        ("WEB-01", "/", 200, "html"),
        ("LEGAL-01", "/privacy.html", 200, "privacy"),
        ("LEGAL-02", "/terms.html", 200, "terms"),
        ("API-01", "/api/docs", 200, "swagger"),
        ("HEALTH-01", "/api/healthy_system/live", 200, "alive"),
        ("AUTH-01", "/api/documents", 401, "json"),
        ("AUTH-02", "/api/invoices", 401, "json"),
        ("AUTH-03", "/api/notes", 401, "json"),
        ("AUTH-04", "/api/users/admin", 401, "json"),
        ("AUTH-05", "/api/healthy_system/ready", 401, "json"),
        ("PUBLIC-01", "/api/public/invoices", 401, "json"),
    ]
    results = []
    for case_id, path, expected, check in cases:
        start = time.monotonic()
        try:
            try:
                response = opener.open(Request(base + path, headers={"Accept": "*/*"}), timeout=10)
            except HTTPError as error:
                response = error
            with response:
                status = response.code
                content_type = response.headers.get("Content-Type", "").lower()
                body = response.read(1024 * 1024).decode("utf-8", errors="replace")
            valid = status == expected
            if check in ("alive", "json"):
                payload = json.loads(body)
                valid &= "application/json" in content_type and isinstance(payload, dict)
                valid &= payload.get("status") == "alive" if check == "alive" else "detail" in payload
            else:
                valid &= "text/html" in content_type and check in body.lower()
            detail = f"HTTP {status}; contenido {'correcto' if valid else 'inesperado'}"
        except (URLError, OSError, ValueError) as error:
            valid = False
            detail = f"No se completó la petición ({type(error).__name__})"
        results.append({"id": case_id, "path": path, "passed": bool(valid),
                        "detail": detail, "seconds": round(time.monotonic() - start, 3)})
        print(f"{'PASS' if valid else 'FAIL'} {case_id} {path}: {detail}", flush=True)
    return {"mode": "smoke", "base_url": base, "tls_verified": not args.insecure,
            "results": results, "passed": all(row["passed"] for row in results)}


def regression(args, output):
    """Run existing isolated suites sequentially and retain their actual status."""
    results = []
    for name in args.suites:
        if name == "antivirus":
            command = ["docker", "run", "--rm", "--network", "none", "--read-only",
                       "--tmpfs", "/tmp", "-v", f"{ROOT / 'src/backend'}:/app:ro",
                       "-w", "/app", "--entrypoint", "python", args.image,
                       "-B", "tests/run_antivirus_suite.py"]
        else:
            command = [sys.executable, str(SUITES / f"run_{name}_suite.py"),
                       "--container", args.container, "--report", str(output / f"{name}-suite.txt")]
        print(f"Ejecutando {name}…", flush=True)
        start = time.monotonic()
        try:
            with (output / f"{name}-launcher.txt").open("x") as report:
                # Do not impose a timeout: docker exec may survive its host process.
                status = subprocess.run(command, stdout=report, stderr=subprocess.STDOUT).returncode
        except OSError as error:
            status = 127
            print(f"No se pudo iniciar {name} ({type(error).__name__}).")
        passed = status == 0
        results.append({"id": name, "passed": passed, "exit_code": status,
                        "seconds": round(time.monotonic() - start, 3)})
        print(f"{'PASS' if passed else 'FAIL'} {name}; informe en {output}", flush=True)
    return {"mode": "regression", "results": results,
            "passed": all(row["passed"] for row in results)}


def prepare(args, output):
    """Generate synthetic document/import fixtures without accessing Docker or DB."""
    from run_import_suite import encode_rows

    prefix = "IOMOON-" + uuid4().hex[:10].upper()
    today = datetime.now(timezone.utc).date().isoformat()
    files = {}
    for entity, field in (("invoices", "invoice_number"), ("delivery_notes", "delivery_reference_number")):
        template = json.loads((ROOT / f"docs/examples/imports/basic/{entity}.json").read_text())
        for fmt in ("json", "csv", "xml"):
            rows = json.loads(json.dumps(template[entity]))
            for index, row in enumerate(rows, 1):
                row[field] = f"{prefix}-{entity}-{fmt}-{index:02}"
                row["receiver_cif"] = args.receiver_cif
                row["emitter_cif" if entity == "invoices" else "supplier_cif"] = args.emitter_cif
                row["invoice_date" if entity == "invoices" else "delivery_date"] = today
                if entity == "invoices":
                    row["operation_date"] = None
                    row["expiration_date"] = None
            files[f"{entity}.{fmt}"] = encode_rows(entity, fmt, rows)
            if fmt == "json":
                for row in rows:
                    row[field] += "-INVALID"
                rows[1]["total"] = "NO-ES-UN-IMPORTE"
                files[f"{entity}_lote_invalido.json"] = encode_rows(entity, fmt, rows)
    # Simple text PDF with a correct xref; use the image fixture for real OCR demos.
    text = ["FACTURA / INVOICE", prefix, f"Emisor CIF: {args.emitter_cif}",
            f"Receptor CIF: {args.receiver_cif}", f"Fecha: {today}",
            "Servicio de prueba: 100.00 EUR", "IVA 21%: 21.00 EUR", "TOTAL: 121.00 EUR"]
    # Encode PDF string literals safely; CLI arguments must not break PDF syntax.
    escaped = [line.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)") for line in text]
    stream = ("BT /F1 16 Tf 50 780 Td " + " 0 -28 Td ".join(f"({line}) Tj" for line in escaped) + " ET").encode("latin-1", errors="replace")
    objects = [b"<< /Type /Catalog /Pages 2 0 R >>",
               b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
               b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>",
               b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
               f"<< /Length {len(stream)} >>\nstream\n".encode() + stream + b"\nendstream"]
    pdf = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for index, obj in enumerate(objects, 1):
        offsets.append(len(pdf))
        pdf.extend(f"{index} 0 obj\n".encode() + obj + b"\nendobj\n")
    xref = len(pdf)
    pdf.extend(b"xref\n0 6\n0000000000 65535 f \n")
    pdf.extend(b"".join(f"{offset:010} 00000 n \n".encode() for offset in offsets[1:]))
    pdf.extend(f"trailer\n<< /Size 6 /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode())
    files["factura.pdf"] = bytes(pdf)
    files["vacio.pdf"] = b""
    files["texto_disfrazado.pdf"] = b"Esto es texto, no un PDF."
    files["json_roto.json"] = b'{"invoices": ['
    # Oversized for the default 5 MiB upload cap; adjust manually if configured differently.
    files["demasiado_grande.pdf"] = bytes(pdf) + b"\n" * (6 * 1024 * 1024)
    manifest = []
    for name, content in files.items():
        (output / name).write_bytes(content)
        manifest.append({"file": name, "bytes": len(content), "sha256": hashlib.sha256(content).hexdigest()})
    if args.images:
        renderer = shutil.which("pdftoppm")
        if renderer is None:
            raise ValueError("La opción --images requiere pdftoppm (Poppler).")
        for fmt, extension in (("png", "png"), ("jpeg", "jpg")):
            subprocess.run([renderer, "-singlefile", "-scale-to", "1600", f"-{fmt}",
                            str(output / "factura.pdf"), str(output / "factura")],
                           check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            path = output / f"factura.{extension}"
            content = path.read_bytes()
            manifest.append({"file": path.name, "bytes": len(content), "sha256": hashlib.sha256(content).hexdigest()})
    # Create an editable result register from the guide's stable case IDs.
    import re
    guide = (ROOT / "docs/testing/manual-checks.md").read_text()
    register = io.StringIO(newline="")
    writer = csv.writer(register)
    writer.writerow(["caso", "estado", "resultado_observado", "evidencia", "responsable", "fecha", "commit"])
    for case_id in dict.fromkeys(re.findall(r"^\| ([A-Z]+-\d+) \|", guide, re.M)):
        writer.writerow([case_id, "PENDIENTE", "", "", "", "", ""])
    (output / "registro.csv").write_text(register.getvalue())
    return {"mode": "prepare", "prefix": prefix, "emitter_cif": args.emitter_cif,
            "receiver_cif": args.receiver_cif, "files": manifest,
            "note": "Synthetic samples only; no upload or import was performed. Missing companies can be created by the import workflow."}


def main():
    parser = argparse.ArgumentParser(description="IO_moon checks and sample preparation.")
    sub = parser.add_subparsers(dest="mode", required=True)
    for name in ("prepare", "smoke", "regression"):
        part = sub.add_parser(name)
        part.add_argument("--output", type=Path, help="Directorio nuevo; por defecto se crea en /tmp.")
        if name == "prepare":
            part.add_argument("--emitter-cif", default="B12345678")
            part.add_argument("--receiver-cif", default="B87654321")
            part.add_argument("--images", action="store_true", help="Generar también PNG/JPEG para OCR; requiere pdftoppm.")
        elif name == "smoke":
            part.add_argument("--base-url", default="https://localhost")
            part.add_argument("--ca", help="Certificado CA/servidor de confianza en formato PEM.")
            part.add_argument("--insecure", action="store_true", help="Permitir certificado local sin validar; queda registrado.")
        else:
            part.add_argument("--container", default="IO_moon_backend")
            part.add_argument("--image", default="backend:IO_moon")
            part.add_argument("--suites", nargs="+", choices=("antivirus", "import", "upload", "view", "delete"),
                              default=["antivirus", "import", "upload", "view", "delete"])
    args = parser.parse_args()
    if args.output:
        output = args.output.resolve()
        output.mkdir(parents=True, exist_ok=False)
    else:
        output = Path(tempfile.mkdtemp(prefix=f"iomoon_checks_{args.mode}_"))
    print(f"Archivos e informes: {output}", flush=True)
    result = globals()[args.mode](args, output)
    result["created_at"] = datetime.now(timezone.utc).isoformat()
    (output / "result.json").write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n")
    return 0 if result.get("passed", True) else 1


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        print("Interrumpido. Una suite en Docker puede continuar: revisa su informe y base temporal.", file=sys.stderr)
        sys.exit(130)
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        print(f"No se pudo completar la operación ({type(error).__name__}).", file=sys.stderr)
        sys.exit(2)
