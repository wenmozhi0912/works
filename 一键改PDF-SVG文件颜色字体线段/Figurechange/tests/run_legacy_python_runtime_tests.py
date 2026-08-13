from __future__ import annotations

import argparse
import json
import os
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

import pymupdf


APP_VERSION = "2.9.0"
EXPECTED_PYMUPDF = "1.24.11"


def free_port() -> int:
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        return int(listener.getsockname()[1])


def request(
    base: str,
    path: str,
    method: str = "GET",
    body: bytes | None = None,
    headers: dict[str, str] | None = None,
    timeout: float = 30,
) -> tuple[int, bytes, object]:
    request_object = urllib.request.Request(
        base + path,
        data=body,
        headers=headers or {},
        method=method,
    )
    try:
        with urllib.request.urlopen(request_object, timeout=timeout) as response:
            return response.status, response.read(), response.headers
    except urllib.error.HTTPError as error:
        return error.code, error.read(), error.headers


def create_pdf() -> bytes:
    document = pymupdf.open()
    for page_index in range(2):
        page = document.new_page(width=240, height=140)
        page.insert_text((24, 42), "Figurechange legacy page {0}".format(page_index + 1), fontsize=12)
        page.draw_rect(pymupdf.Rect(24, 62, 216, 118), color=(0.2, 0.5, 0.7), fill=(0.8, 0.9, 0.95))
    payload = document.tobytes()
    document.close()
    return payload


def wait_for_health(
    base: str,
    process: subprocess.Popen[str],
    server_output: object,
) -> dict[str, object]:
    deadline = time.monotonic() + 20
    while time.monotonic() < deadline:
        if process.poll() is not None:
            server_output.flush()
            server_output.seek(0)
            raise RuntimeError(
                "Legacy server exited before its health endpoint became ready.\n" + server_output.read()
            )
        try:
            status, payload, _headers = request(base, "/api/health", timeout=1)
            if status == 200:
                return json.loads(payload.decode("utf-8"))
        except OSError:
            pass
        time.sleep(0.05)
    server_output.flush()
    server_output.seek(0)
    raise RuntimeError("Legacy server health check timed out.\n" + server_output.read())


def run(root: Path) -> dict[str, object]:
    if not ((3, 8) <= sys.version_info[:2] <= (3, 9)):
        raise RuntimeError("This regression must run under Python 3.8 or 3.9.")
    if pymupdf.__version__ != EXPECTED_PYMUPDF:
        raise RuntimeError(
            "Expected PyMuPDF {0}, found {1}.".format(EXPECTED_PYMUPDF, pymupdf.__version__)
        )

    server_script = root / "figure_palette_mapper_server.py"
    control_script = root / "runtime" / "figurechange_control.py"
    setup_script = root / "runtime" / "figurechange_setup.py"
    for script in (server_script, control_script, setup_script):
        completed = subprocess.run(
            [sys.executable, "-m", "py_compile", str(script)],
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        if completed.returncode:
            raise RuntimeError("Python 3.8/3.9 compilation failed for {0}:\n{1}".format(script, completed.stdout))

    verify = subprocess.run(
        [sys.executable, str(setup_script), "verify", "--root", str(root), "--json"],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=dict(os.environ, PYTHONUTF8="1", PYTHONIOENCODING="utf-8"),
    )
    if verify.returncode:
        raise RuntimeError("Legacy runtime verification failed:\n" + verify.stdout)
    runtime = json.loads(verify.stdout)

    port = free_port()
    creation_flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
    with tempfile.TemporaryFile(mode="w+t", encoding="utf-8", errors="replace") as server_output:
        process = subprocess.Popen(
            [
                sys.executable,
                str(server_script),
                "--port",
                str(port),
                "--no-browser",
                "--root",
                str(root),
            ],
            cwd=str(root),
            env=dict(os.environ, PYTHONUTF8="1", PYTHONIOENCODING="utf-8"),
            stdout=server_output,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            creationflags=creation_flags,
        )
        base = "http://127.0.0.1:{0}".format(port)
        try:
            health = wait_for_health(base, process, server_output)
            if health.get("version") != APP_VERSION:
                raise AssertionError("Unexpected server version: {0}".format(health.get("version")))
            token = str(health.get("token") or "")
            token_headers = {"X-Figurechange-Token": token}

            pdf = create_pdf()
            open_status, open_payload, _open_headers = request(
                base,
                "/api/pdf/open?filename=legacy-two-pages.pdf",
                method="POST",
                body=pdf,
                headers=dict(token_headers, **{"Content-Type": "application/pdf"}),
            )
            if open_status != 200:
                raise AssertionError("Legacy PDF open returned {0}.".format(open_status))
            document = json.loads(open_payload.decode("utf-8"))
            if document.get("pageCount") != 2:
                raise AssertionError("Legacy multipage PDF count was not preserved.")

            page_status, page_svg, page_headers = request(
                base,
                "/api/pdf/page?id={0}&page=1&mode=system-fonts".format(
                    urllib.parse.quote(str(document["documentId"]))
                ),
                headers=token_headers,
            )
            if page_status != 200 or b"<svg" not in page_svg or b"<text" not in page_svg:
                raise AssertionError("Legacy PDF page import did not retain editable SVG text.")

            simple_svg = (
                b'<svg xmlns="http://www.w3.org/2000/svg" width="30" height="20">'
                b'<rect width="30" height="20" fill="#45AB9F"/></svg>'
            )
            export_status, exported_pdf, export_headers = request(
                base,
                "/api/svg-to-pdf",
                method="POST",
                body=simple_svg,
                headers=dict(token_headers, **{"Content-Type": "image/svg+xml"}),
            )
            if export_status != 200 or not exported_pdf.startswith(b"%PDF-"):
                raise AssertionError("Legacy SVG-to-PDF conversion failed.")

            gradient_result = {"tested": False}
            if health.get("chromiumAvailable"):
                gradient_svg = (root / "tests" / "fixtures" / "gradient_fixture.svg").read_bytes()
                gradient_status, gradient_pdf, gradient_export_headers = request(
                    base,
                    "/api/svg-to-pdf",
                    method="POST",
                    body=gradient_svg,
                    headers=dict(token_headers, **{"Content-Type": "image/svg+xml"}),
                )
                if gradient_status != 200:
                    raise AssertionError(
                        "Legacy gradient PDF export failed ({0}): {1}".format(
                            gradient_status,
                            gradient_pdf.decode("utf-8", errors="replace"),
                        )
                    )
                gradient_open_status, gradient_open_payload, _headers = request(
                    base,
                    "/api/pdf/open?filename=legacy-gradient.pdf",
                    method="POST",
                    body=gradient_pdf,
                    headers=dict(token_headers, **{"Content-Type": "application/pdf"}),
                )
                if gradient_open_status != 200:
                    raise AssertionError("Legacy gradient PDF reopen failed.")
                gradient_document = json.loads(gradient_open_payload.decode("utf-8"))
                gradient_page_status, gradient_page, gradient_headers = request(
                    base,
                    "/api/pdf/page?id={0}&page=1".format(
                        urllib.parse.quote(str(gradient_document["documentId"]))
                    ),
                    headers=token_headers,
                )
                vectorized = int(gradient_headers.get("X-PDF-Vectorized-Gradients") or 0)
                if gradient_page_status != 200 or vectorized < 1 or b"<linearGradient" not in gradient_page:
                    raise AssertionError("Legacy gradient PDF was not restored as an editable gradient.")
                gradient_result = {
                    "tested": True,
                    "exportEngine": gradient_export_headers.get("X-Figurechange-PDF-Engine"),
                    "vectorizedGradients": vectorized,
                }

            return {
                "ok": True,
                "version": APP_VERSION,
                "python": runtime.get("python"),
                "pymupdf": runtime.get("pymupdf"),
                "pdfSmokeTest": runtime.get("pdfSmokeTest"),
                "serverHealth": health.get("ok"),
                "pageCount": document.get("pageCount"),
                "liveText": str(page_headers.get("X-PDF-Live-Text") or "").lower() == "true",
                "textElements": int(page_headers.get("X-PDF-Text-Elements") or 0),
                "svgToPdfEngine": export_headers.get("X-Figurechange-PDF-Engine"),
                "gradient": gradient_result,
            }
        finally:
            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait(timeout=2)
            (root / ".figurechange-server.lock").unlink(missing_ok=True)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    try:
        result = run(args.root.resolve())
    except Exception as error:
        result = {"ok": False, "error": str(error)}
        status = 1
    else:
        status = 0
    rendered = json.dumps(result, ensure_ascii=False, indent=2)
    print(rendered)
    if args.output:
        with args.output.open("w", encoding="utf-8", newline="\n") as output:
            output.write(rendered + "\n")
    return status


if __name__ == "__main__":
    raise SystemExit(main())
