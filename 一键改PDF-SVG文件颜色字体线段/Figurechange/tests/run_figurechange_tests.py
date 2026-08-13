from __future__ import annotations

import argparse
import base64
import concurrent.futures
import hashlib
import http.client
import importlib.util
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path
from unittest import mock

import pymupdf as fitz


def utf8_environment() -> dict[str, str]:
    environment = os.environ.copy()
    environment["PYTHONUTF8"] = "1"
    environment["PYTHONIOENCODING"] = "utf-8"
    return environment


def hostile_proxy_environment() -> dict[str, str]:
    environment = utf8_environment()
    environment["HTTP_PROXY"] = "http://127.0.0.1:9"
    environment["HTTPS_PROXY"] = "http://127.0.0.1:9"
    environment["NO_PROXY"] = ""
    environment["no_proxy"] = ""
    return environment


def assert_equal(actual: object, expected: object, label: str) -> None:
    if actual != expected:
        raise AssertionError(f"{label}: expected {expected!r}, got {actual!r}")


def free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def request(
    base: str,
    path: str,
    *,
    method: str = "GET",
    body: bytes | None = None,
    headers: dict[str, str] | None = None,
) -> tuple[int, bytes, object]:
    req = urllib.request.Request(base + path, data=body, method=method, headers=headers or {})
    try:
        with urllib.request.urlopen(req, timeout=30) as response:
            return response.status, response.read(), response.headers
    except urllib.error.HTTPError as error:
        return error.code, error.read(), error.headers


def make_pdf(page_count: int) -> bytes:
    document = fitz.open()
    try:
        for index in range(page_count):
            page = document.new_page(width=240, height=160)
            page.draw_rect(fitz.Rect(20, 20, 220, 140), color=(0.2, 0.4, 0.6), fill=(0.9, 0.95, 1.0))
            page.insert_text((32, 82), f"Figurechange page {index + 1}", fontsize=15)
        return document.tobytes()
    finally:
        document.close()


def make_segmented_gradient_pdf() -> bytes:
    document = fitz.open()
    try:
        page = document.new_page(width=240, height=160)
        start = (1.0, 1.0, 1.0)
        end = (0.03, 0.32, 0.61)
        profile = []
        for index in range(100):
            amount = index / 99
            color = tuple(start[channel] + (end[channel] - start[channel]) * amount for channel in range(3))
            profile.append(color)
            y0 = 20 + index * 0.68
            page.draw_rect(fitz.Rect(20, y0, 33, y0 + 0.684), color=None, fill=color)
        page.draw_rect(fitz.Rect(60, 20, 80, 37), color=None, fill=profile[0])
        for row in range(4):
            for column in range(4):
                x0 = 40 + column * 20
                y0 = 20 + row * 17
                page.draw_rect(
                    fitz.Rect(x0, y0, x0 + 20, y0 + 17),
                    color=None,
                    fill=profile[(row * 4 + column) * 6],
                )
        page.draw_rect(fitz.Rect(40, 96, 60, 106), color=None, fill=profile[0])
        page.draw_rect(fitz.Rect(60, 96, 80, 106), color=None, fill=profile[55])
        for index in range(32):
            color = (0.85, 0.2, 0.2) if index % 2 == 0 else (0.2, 0.55, 0.35)
            x0 = 70 + index * 3
            page.draw_rect(fitz.Rect(x0, 118, x0 + 3, 126), color=None, fill=color)
        return document.tobytes()
    finally:
        document.close()


def check_board(path: Path, expected_target_circles: int, minimum_source_circles: int) -> dict[str, object]:
    namespace = {"svg": "http://www.w3.org/2000/svg"}
    root = ET.parse(path).getroot()
    circles = root.findall(".//svg:circle", namespace)
    target_count = sum(circle.get("r") == "14" for circle in circles)
    target_gradient_count = sum(circle.get("r") == "13" for circle in circles)
    source_count = sum(circle.get("r") == "12" for circle in circles)
    stroked = sum(bool(circle.get("stroke") and circle.get("stroke") != "none") for circle in circles)
    page_labels = [
        node.text or ""
        for node in root.findall(".//svg:text", namespace)
        if (node.text or "").startswith("B1  SOURCE COLORS")
    ]
    assert_equal(target_count, expected_target_circles, f"{path.name} target circles")
    assert_equal(target_gradient_count, 20, f"{path.name} target gradient circles")
    if source_count < minimum_source_circles:
        raise AssertionError(f"{path.name} source circles: expected at least {minimum_source_circles}, got {source_count}")
    assert_equal(stroked, 0, f"{path.name} stroked circles")
    return {
        "width": root.get("width"),
        "height": root.get("height"),
        "sourceCircles": source_count,
        "targetCircles": target_count,
        "targetGradientCircles": target_gradient_count,
        "sourcePages": len(page_labels),
    }


def check_cmd_launcher(path: Path, required_text: tuple[str, ...]) -> dict[str, object]:
    data = path.read_bytes()
    if any(byte > 127 for byte in data):
        raise AssertionError(f"{path.name} must contain ASCII commands only")
    if data.count(b"\n") != data.count(b"\r\n"):
        raise AssertionError(f"{path.name} must use Windows CRLF line endings")
    text = data.decode("ascii")
    for marker in required_text:
        if marker not in text:
            raise AssertionError(f"{path.name} is missing launcher marker: {marker}")
    return {
        "bytes": len(data),
        "asciiOnly": True,
        "crlfOnly": True,
    }


def check_shell_launcher(path: Path, required_text: tuple[str, ...]) -> dict[str, object]:
    data = path.read_bytes()
    if any(byte > 127 for byte in data):
        raise AssertionError(f"{path.name} must contain ASCII commands only")
    if b"\r" in data:
        raise AssertionError(f"{path.name} must use Unix LF line endings")
    text = data.decode("ascii")
    if not text.startswith("#!/bin/sh\n"):
        raise AssertionError(f"{path.name} must use the portable /bin/sh launcher")
    for marker in required_text:
        if marker not in text:
            raise AssertionError(f"{path.name} is missing launcher marker: {marker}")
    syntax = "not-installed"
    shell = shutil.which("sh")
    if not shell and os.name == "nt":
        shell = next(
            (
                str(candidate)
                for candidate in (
                    Path(os.environ.get("PROGRAMFILES", "C:/Program Files")) / "Git/bin/sh.exe",
                    Path(os.environ.get("PROGRAMFILES", "C:/Program Files")) / "Git/usr/bin/sh.exe",
                )
                if candidate.is_file()
            ),
            None,
        )
    if shell:
        completed = subprocess.run([shell, "-n", str(path)], capture_output=True, text=True)
        if completed.returncode:
            raise AssertionError(completed.stderr.strip() or f"{path.name} shell syntax failed")
        syntax = "passed"
    return {
        "bytes": len(data),
        "asciiOnly": True,
        "lfOnly": True,
        "shellSyntax": syntax,
    }


def check_gradient_fixture(path: Path) -> dict[str, object]:
    root = ET.parse(path).getroot()
    namespace = {"svg": "http://www.w3.org/2000/svg"}
    linear = root.findall(".//svg:linearGradient", namespace)
    radial = root.findall(".//svg:radialGradient", namespace)
    stops = root.findall(".//svg:stop", namespace)
    alias = next((item for item in linear if item.get("id") == "aliasGradient"), None)
    href = alias.get("{http://www.w3.org/1999/xlink}href") if alias is not None else None
    assert_equal(len(linear), 2, "gradient fixture linear gradients")
    assert_equal(len(radial), 1, "gradient fixture radial gradients")
    assert_equal(len(stops), 5, "gradient fixture stops")
    assert_equal(href, "#baseGradient", "gradient fixture inherited href")
    return {
        "linear": len(linear),
        "radial": len(radial),
        "stops": len(stops),
        "inheritedHref": href,
    }


def check_text_fixture(path: Path) -> dict[str, object]:
    root = ET.parse(path).getroot()
    namespace = {"svg": "http://www.w3.org/2000/svg"}
    texts = root.findall(".//svg:text", namespace)
    tspans = root.findall(".//svg:tspan", namespace)
    families = sorted({node.get("font-family") for node in texts if node.get("font-family")})
    assert_equal(len(texts), 4, "text fixture text objects")
    assert_equal(len(tspans), 1, "text fixture tspan objects")
    positioned_characters = len((tspans[0].get("x") or "").replace(",", " ").split())
    assert_equal(positioned_characters, 13, "text fixture positioned characters")
    if "Arial" not in families or "Times New Roman" not in families:
        raise AssertionError("Text fixture is missing expected font families")
    return {"text": len(texts), "tspan": len(tspans), "positionedCharacters": positioned_characters, "families": families}


def check_stroke_fixture(path: Path) -> dict[str, object]:
    root = ET.parse(path).getroot()
    namespace = {"svg": "http://www.w3.org/2000/svg"}
    elements = root.findall(".//*[@data-figurechange-line-group]")
    groups = sorted({element.get("data-figurechange-line-group") for element in elements})
    widths = sorted({element.get("stroke-width") for element in elements})
    assert_equal(len(elements), 5, "stroke fixture editable objects")
    assert_equal(groups, ["L101", "L102", "L201", "L202"], "stroke fixture line groups")
    if "2" not in widths or "4" not in widths:
        raise AssertionError("Stroke fixture is missing expected line widths")
    return {"elements": len(elements), "groups": groups, "widths": widths}


def check_font_alias_fixture(path: Path) -> dict[str, object]:
    root = ET.parse(path).getroot()
    namespace = {"svg": "http://www.w3.org/2000/svg"}
    texts = root.findall(".//svg:text", namespace)
    families = [element.get("font-family") for element in texts]
    assert_equal(len(texts), 3, "font-alias fixture live text objects")
    assert_equal(
        families,
        ["ABCDEF+ArialMT", "Arial-BoldItalicMT", "NotArialMTCustom"],
        "font-alias fixture source families",
    )
    return {"text": len(texts), "families": families, "liveText": True}


def check_font_alias_normalization(root: Path) -> dict[str, object]:
    module_name = "figurechange_font_alias_test"
    spec = importlib.util.spec_from_file_location(module_name, root / "figure_palette_mapper_server.py")
    if spec is None or spec.loader is None:
        raise RuntimeError("Could not load the Figurechange server for font-alias testing")
    module = importlib.util.module_from_spec(spec)
    sys.modules[module_name] = module
    try:
        spec.loader.exec_module(module)
        assert_equal(module.pdf_font_alias("ArialMT"), ("Arial", None, None), "ArialMT alias")
        assert_equal(
            module.pdf_font_alias("ABCDEF+Arial-BoldItalicMT"),
            ("Arial", "700", "italic"),
            "subset Arial bold italic alias",
        )
        assert_equal(
            module.pdf_font_alias("TimesNewRomanPSMT"),
            ("Times New Roman", None, None),
            "Times New Roman PostScript alias",
        )
        assert_equal(module.pdf_font_alias("NotArialMTCustom"), None, "unknown font alias")
        sample = (
            '<svg xmlns="http://www.w3.org/2000/svg">'
            '<text font-family="ABCDEF+ArialMT">Regular</text>'
            '<text font-family="Arial-BoldItalicMT">Bold italic</text>'
            '<text font-family="NotArialMTCustom">Custom</text>'
            "</svg>"
        )
        normalized, count = module.canonicalize_pdf_font_aliases(sample)
        assert_equal(count, 2, "canonicalized font-family count")
        if 'font-family="Arial, Helvetica, sans-serif"' not in normalized:
            raise AssertionError("ArialMT was not canonicalized to Arial")
        if 'data-figurechange-pdf-font-family="ABCDEF+ArialMT"' not in normalized:
            raise AssertionError("ArialMT source metadata was not preserved")
        if 'font-weight="700"' not in normalized or 'font-style="italic"' not in normalized:
            raise AssertionError("Arial PostScript style descriptors were not separated")
        if 'font-family="NotArialMTCustom"' not in normalized:
            raise AssertionError("Unknown font names were modified")
        return {
            "aliases": ["ArialMT", "Arial-BoldItalicMT", "TimesNewRomanPSMT"],
            "canonicalized": count,
            "unknownPreserved": True,
        }
    finally:
        sys.modules.pop(module_name, None)


def check_color_group_fixtures(svg_path: Path, project_path: Path) -> dict[str, object]:
    namespace = {"svg": "http://www.w3.org/2000/svg"}
    svg_root = ET.parse(svg_path).getroot()
    svg_groups = sorted(
        {node.get("data-figurechange-fill-group") for node in svg_root.findall(".//svg:rect", namespace)} - {None}
    )
    assert_equal(svg_groups, ["C001", "C002"], "color-group SVG fixture identities")

    project = json.loads(project_path.read_text(encoding="utf-8"))
    assert_equal(project.get("schema"), "figurechange-project", "project fixture schema")
    assert_equal(project.get("schemaVersion"), 1, "project fixture schema version")
    project_root = ET.fromstring(project["svg"])
    project_groups = sorted(
        {node.get("data-figurechange-fill-group") for node in project_root.findall(".//svg:rect", namespace)} - {None}
    )
    project_colors = sorted({node.get("fill") for node in project_root.findall(".//svg:rect", namespace)} - {None})
    assert_equal(project_groups, ["C101", "C102"], "project fixture color-group identities")
    assert_equal(project_colors, ["#45AB9F"], "project fixture shared display color")
    return {
        "svgGroups": svg_groups,
        "projectGroups": project_groups,
        "sharedProjectColor": project_colors[0],
        "schemaVersion": project["schemaVersion"],
    }


def check_runtime_bundle(root: Path) -> dict[str, object]:
    setup_script = root / "runtime" / "figurechange_setup.py"
    control_script = root / "runtime" / "figurechange_control.py"
    requirements = (root / "requirements.txt").read_text(encoding="ascii")
    setup_text = setup_script.read_text(encoding="utf-8")
    for marker in (
        'APP_VERSION = "2.9.0"',
        'PYMUPDF_LEGACY_VERSION = "1.24.11"',
        'PYMUPDF_MODERN_VERSION = "1.27.2.3"',
        "MIN_PYTHON = (3, 8)",
        "MAX_PYTHON = (3, 14)",
        "Py_GIL_DISABLED",
        "Py_DEBUG",
        "SETUP_LOCK_NAME",
        "MIN_FREE_DISK_BYTES",
        '"--no-index"',
        '"--require-hashes"',
        "ensurepip",
        "OFFLINE_WHEEL_HASH_MISMATCH",
        "PACKAGE_INCOMPLETE",
    ):
        if marker not in setup_text:
            raise AssertionError(f"Runtime setup is missing marker: {marker}")
    for requirement in (
        'PyMuPDF==1.24.11 ; python_version < "3.10"',
        'PyMuPDF==1.27.2.3 ; python_version >= "3.10"',
    ):
        if requirement not in requirements:
            raise AssertionError(f"requirements.txt is missing tiered dependency: {requirement}")
    control_text = control_script.read_text(encoding="utf-8")
    for marker in ('APP_VERSION = "2.9.0"', "/api/shutdown", "health_for_lock", "terminate_verified_process"):
        if marker not in control_text:
            raise AssertionError(f"Background service control is missing marker: {marker}")

    expected_wheels = {
        "pymupdf-1.24.11-cp38-abi3-win_amd64.whl": (
            "745ce77532702d6ddeeecb47306d3669629aa5ff82708318cd652881f493b0ba",
            "1.24.11", ">=3.8", "cp38-abi3-",
        ),
        "pymupdf-1.24.11-cp38-abi3-macosx_11_0_arm64.whl": (
            "20c8eb65b855a33411246d6697a3f3166727fe2d8585753cf0db648730104be6",
            "1.24.11", ">=3.8", "cp38-abi3-",
        ),
        "pymupdf-1.27.2.3-cp310-abi3-win_amd64.whl": (
            "d20f68ef15195e073071dbc4ae7455257c7889af7584e39df490c0a92728526e",
            "1.27.2.3", ">=3.10", "cp310-abi3-",
        ),
        "pymupdf-1.27.2.3-cp310-abi3-macosx_11_0_arm64.whl": (
            "660d93cb6da5bbddf11d3982ae27745dd3a9902d9f24cdb69adab83962294b5a",
            "1.27.2.3", ">=3.10", "cp310-abi3-",
        ),
    }
    wheel_results: dict[str, object] = {}
    for filename, (expected_hash, expected_version, expected_python, expected_tag) in expected_wheels.items():
        path = root / "offline_wheels" / filename
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        assert_equal(digest, expected_hash, f"{filename} SHA-256")
        with zipfile.ZipFile(path) as wheel:
            bad_member = wheel.testzip()
            if bad_member:
                raise AssertionError(f"{filename} has a corrupt member: {bad_member}")
            metadata_name = next(name for name in wheel.namelist() if name.endswith(".dist-info/METADATA"))
            wheel_name = next(name for name in wheel.namelist() if name.endswith(".dist-info/WHEEL"))
            metadata = wheel.read(metadata_name).decode("utf-8")
            wheel_metadata = wheel.read(wheel_name).decode("utf-8")
        if (
            f"Version: {expected_version}" not in metadata
            or f"Requires-Python: {expected_python}" not in metadata
        ):
            raise AssertionError(f"{filename} has unexpected package metadata")
        if f"Tag: {expected_tag}" not in wheel_metadata:
            raise AssertionError(f"{filename} is not a CPython stable-ABI wheel")
        wheel_results[filename] = {"bytes": path.stat().st_size, "sha256": digest}

    probe = subprocess.run(
        [sys.executable, str(setup_script), "probe"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=utf8_environment(),
    )
    if probe.returncode:
        raise AssertionError(probe.stderr.strip() or "The current test Python failed the runtime probe")
    assert_equal(Path(probe.stdout.strip()).resolve(), Path(sys.executable).resolve(), "runtime probe executable")

    verify = subprocess.run(
        [sys.executable, str(setup_script), "verify", "--root", str(root), "--json"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=utf8_environment(),
    )
    if verify.returncode:
        raise AssertionError(verify.stderr.strip() or "The Figurechange runtime verification failed")
    runtime = json.loads(verify.stdout)
    expected_runtime_version = "1.24.11" if sys.version_info[:2] < (3, 10) else "1.27.2.3"
    assert_equal(runtime.get("pymupdf"), expected_runtime_version, "runtime PyMuPDF version")
    assert_equal(runtime.get("pdfSmokeTest"), True, "runtime PDF smoke test")
    assert_equal(runtime.get("gilDisabled"), False, "runtime GIL mode")
    assert_equal(runtime.get("pyDebug"), False, "runtime debug mode")

    spec = importlib.util.spec_from_file_location("figurechange_setup_test", setup_script)
    if spec is None or spec.loader is None:
        raise AssertionError("Could not load the runtime setup module for ABI tests")
    setup_module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(setup_module)
    original_get_config_var = setup_module.sysconfig.get_config_var

    def abi_problem(overrides: dict[str, object], abi_flags: str = "") -> str:
        def get_config_var(name: str) -> object:
            return overrides[name] if name in overrides else original_get_config_var(name)

        with (
            mock.patch.object(setup_module.sysconfig, "get_config_var", side_effect=get_config_var),
            mock.patch.object(setup_module.sys, "abiflags", abi_flags, create=True),
        ):
            return setup_module.supported_python_problem(require_setup_modules=False)

    standard_problem = abi_problem({"Py_GIL_DISABLED": 0, "Py_DEBUG": 0})
    free_threaded_problem = abi_problem({"Py_GIL_DISABLED": 1, "Py_DEBUG": 0})
    free_threaded_flag_problem = abi_problem({"Py_GIL_DISABLED": 0, "Py_DEBUG": 0}, "t")
    free_threaded_soabi_problem = abi_problem(
        {
            "Py_GIL_DISABLED": 0,
            "Py_DEBUG": 0,
            "SOABI": "cp{0}{1}t-test".format(*sys.version_info[:2]),
        }
    )
    debug_problem = abi_problem({"Py_GIL_DISABLED": 0, "Py_DEBUG": 1})
    assert_equal(standard_problem, "", "standard CPython ABI")
    if any(
        "Free-threaded" not in problem
        for problem in (free_threaded_problem, free_threaded_flag_problem, free_threaded_soabi_problem)
    ):
        raise AssertionError("Free-threaded Python ABI was not rejected")
    if "debug" not in debug_problem.lower():
        raise AssertionError("Debug Python ABI was not rejected")
    with (
        mock.patch.object(setup_module.platform, "system", return_value="Darwin"),
        mock.patch.object(setup_module.platform, "machine", return_value="arm64"),
    ):
        assert_equal(setup_module.current_platform_key(), "macos-arm64", "Apple Silicon platform")
    with (
        mock.patch.object(setup_module.platform, "system", return_value="Darwin"),
        mock.patch.object(setup_module.platform, "machine", return_value="x86_64"),
    ):
        try:
            setup_module.current_platform_key()
        except setup_module.SetupFailure as error:
            assert_equal(error.code, "PLATFORM_UNSUPPORTED", "macOS Intel rejection")
        else:
            raise AssertionError("macOS Intel was not rejected")

    setup_lock = root / ".figurechange-setup.lock"
    setup_lock.write_text(
        json.dumps({"pid": os.getpid(), "started": time.time(), "version": "2.9.0"}) + "\n",
        encoding="utf-8",
    )
    try:
        locked_setup = subprocess.run(
            [sys.executable, str(setup_script), "install", "--root", str(root)],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=utf8_environment(),
        )
    finally:
        setup_lock.unlink(missing_ok=True)
    assert_equal(locked_setup.returncode, 35, "concurrent setup exit status")
    if "SETUP_ALREADY_RUNNING" not in locked_setup.stdout:
        raise AssertionError("Concurrent setup did not emit SETUP_ALREADY_RUNNING")

    with tempfile.TemporaryDirectory(prefix="figurechange-incomplete-") as temporary:
        incomplete = Path(temporary)
        (incomplete / "runtime").mkdir()
        shutil.copy2(setup_script, incomplete / "runtime" / setup_script.name)
        (incomplete / "VERSION.txt").write_text("2.9.0\n", encoding="ascii")
        incomplete_result = subprocess.run(
            [
                sys.executable,
                str(incomplete / "runtime" / setup_script.name),
                "install",
                "--root",
                str(incomplete),
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=utf8_environment(),
        )
        assert_equal(incomplete_result.returncode, 11, "incomplete package exit status")
        if "PACKAGE_INCOMPLETE" not in incomplete_result.stdout:
            raise AssertionError("Incomplete package did not emit the PACKAGE_INCOMPLETE classification")

    if not (root / "THIRD_PARTY_NOTICES.txt").is_file():
        raise AssertionError("Third-party notices are missing")
    if not (root / "licenses" / "AGPL-3.0.txt").is_file():
        raise AssertionError("The bundled PyMuPDF license text is missing")
    return {
        "runtime": runtime,
        "wheels": wheel_results,
        "incompletePackageStatus": incomplete_result.returncode,
        "concurrentSetupStatus": locked_setup.returncode,
        "abiGuards": {
            "standard": "accepted",
            "freeThreaded": "rejected",
            "debug": "rejected",
        },
        "platforms": {
            "windowsX64": "supported",
            "macOSAppleSilicon": "supported",
            "macOSIntel": "rejected",
        },
        "backgroundControl": control_script.name,
    }


def check_nonblocking_request_logging(root: Path) -> str:
    module_name = "figurechange_nonblocking_log_test"
    spec = importlib.util.spec_from_file_location(
        module_name,
        root / "figure_palette_mapper_server.py",
    )
    if spec is None or spec.loader is None:
        raise RuntimeError("Could not load the Figurechange server for request-log testing")
    module = importlib.util.module_from_spec(spec)
    sys.modules[module_name] = module
    spec.loader.exec_module(module)

    class BlockingStderr:
        encoding = "utf-8"

        def __init__(self):
            self.entered = threading.Event()
            self.release = threading.Event()

        def write(self, text: str) -> int:
            self.entered.set()
            self.release.wait(5)
            return len(text)

        def flush(self) -> None:
            return None

    handler = lambda *args, **kwargs: module.PaletteMapperHandler(  # noqa: E731
        *args,
        directory=str(root),
        **kwargs,
    )
    server = module.LocalThreadingHTTPServer(("127.0.0.1", 0), handler)
    server_thread = threading.Thread(target=server.serve_forever, daemon=True)
    blocker = BlockingStderr()
    original_stderr = sys.stderr
    status = None
    connection = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=1)
    try:
        sys.stderr = blocker
        server_thread.start()
        connection.request(
            "GET",
            "/api/health",
            headers={
                "Host": f"127.0.0.1:{server.server_port}",
                "Connection": "close",
            },
        )
        status = connection.getresponse().status
    except (OSError, http.client.HTTPException):
        status = None
    finally:
        sys.stderr = original_stderr
        blocker.release.set()
        connection.close()
        server.shutdown()
        server.server_close()
        server_thread.join(timeout=2)
        sys.modules.pop(module_name, None)
    if status != 200:
        raise AssertionError(
            "The health endpoint was blocked while synchronous stderr logging was unavailable"
        )
    if blocker.entered.is_set():
        raise AssertionError("The HTTP handler still writes access logs synchronously")
    return "passed"


def run(root: Path) -> dict[str, object]:
    server_script = root / "figure_palette_mapper_server.py"
    editor = root / "figure_palette_mapper.html"
    if not server_script.is_file() or not editor.is_file():
        raise RuntimeError(f"Figurechange package is incomplete: {root}")

    html_bytes = editor.read_bytes()
    html_text = html_bytes.decode("utf-8-sig")
    if len(html_bytes) > 250_000:
        raise AssertionError("Editor HTML still contains a large embedded sample")
    for required in (
        "X-Figurechange-Token",
        "pdfPageStates",
        "sourceBoardLayout",
        'id="zoomStage"',
        "contenteditable",
        "external-svg-resource",
        "sourceGradients",
        "sourcePaintServers",
        "materializeGradient",
        "replaceGradientWithPalette",
        'id="gradientScope"',
        "X-PDF-Vectorized-Gradients",
        "X-PDF-Vectorized-Segmented-Gradients",
        "X-PDF-Linked-Gradient-Elements",
        "figurechangeGradientRole",
        "figurechangeGradientLinkGroup",
        'id="pdfImportDialog"',
        "embedded-fonts",
        "system-fonts",
        "X-PDF-Text-Elements",
        "FIGURECHANGE_VERSION",
        "discoverPdfService",
        "pdfServiceHealth",
        "chromiumAvailable",
        "PDF_SERVICE_PORT_END",
        'id="fontFamily"',
        'id="fontSize"',
        'id="fontBold"',
        'id="fontItalic"',
        'id="textMove"',
        'id="textScope"',
        'id="fontReset"',
        'value="same-font"',
        "originalTextStyles",
        "originalTextGeometry",
        "commitTextStyle",
        "fontSizeGeometryChanges",
        "FONT_FAMILY_ALIASES",
        '["arialmt", "Arial"]',
        "bindFigureInteractions",
        "beginTextDrag",
        "pointerPointInParent",
        "translatedTextTransform",
        'kind: "attribute"',
        'removeAttribute("data-figurechange-text-selected")',
        'id="strokeMode"',
        'id="strokeWidth"',
        'id="strokeWidthDown"',
        'id="strokeWidthUp"',
        'id="strokeScope"',
        'id="strokeReset"',
        "originalStrokeStyles",
        "effectiveStrokeWidth",
        "ensureStrokeGroupIdentities",
        "commitStrokeWidth",
        "resetStrokeWidths",
        "selectStrokeFromFigure",
        "data-figurechange-line-group",
        'removeAttribute("data-figurechange-stroke-selected")',
        'id="layoutMode"',
        'id="objectInput"',
        'id="objectOverlay"',
        'data-figurechange-object',
        'data-figurechange-canvas',
        "ensureCompositionRoot",
        'current.getAttribute("width") || formatSvgNumber',
        "remapSvgIds",
        "beginObjectPointer",
        "beginObjectHandle",
        "objectStateChanges",
        "duplicateSelectedObjects",
        "deleteSelectedObjects",
        "reorderSelectedObjects",
        "alignSelectedObjects",
        "distributeSelectedObjects",
        "fitCanvasToArtwork",
        "addSvgFileAsObject",
        "addPdfFileAsObject",
        'kind: "remove"',
        'kind: "order"',
        'removeAttribute("data-figurechange-object-selected")',
        'removeAttribute("data-figurechange-root")',
        "sourceColorGroups",
        'id="colorScope"',
        'value="same-color"',
        "data-figurechange-fill-group",
        "data-figurechange-stroke-group",
        "data-figurechange-stop-group",
        "ensureColorGroupIdentities",
        "remapColorGroupIds",
        "colorOccurrencesForScope",
        "figurechange-project",
        ".fcproj",
        'removeAttribute("data-figurechange-color-highlight")',
    ):
        if required not in html_text:
            raise AssertionError(f"Missing frontend feature marker: {required}")
    if "pdfPageSvgs" in html_text:
        raise AssertionError("Obsolete serialized PDF page cache is still present")
    if 'const FIGURECHANGE_VERSION = "2.9.0"' not in html_text:
        raise AssertionError("Editor version was not updated to 2.9.0")
    if 'for (const host of ["localhost", "127.0.0.1"])' not in html_text:
        raise AssertionError("File-mode service discovery does not prefer localhost")
    if 'removeAttribute("data-figurechange-fill-group")' in html_text:
        raise AssertionError("SVG export strips persistent color-group identities")
    if 'removeAttribute("data-figurechange-line-group")' in html_text:
        raise AssertionError("SVG export strips persistent line-group identities")

    launchers = {
        "start": check_cmd_launcher(
            root / "Start_Figurechange.cmd",
            (
                ".figurechange-venv",
                "verify --root",
                "Install_Figurechange.cmd",
                "figure_palette_mapper_server.py",
                "--log-file",
                "figurechange_start.log",
            ),
        ),
        "dependencies": check_cmd_launcher(
            root / "Install_Figurechange.cmd",
            (
                "call :try_py 3.14",
                "call :try_py 3.10",
                "call :try_py 3.8",
                "call :try_registry 3.14",
                "py -%~1",
                "probe",
                "CANDIDATE_PY",
                'if not exist "%PROBED_PY%" exit /b 0',
                "install --root",
                "%ProgramFiles%\\Python314\\python.exe",
                "%UserProfile%\\miniforge3\\python.exe",
                "PYTHON_NOT_FOUND_OR_UNSUPPORTED",
            ),
        ),
        "chineseStartAlias": check_cmd_launcher(
            root / "启动Figurechange.cmd",
            ("Start_Figurechange.cmd",),
        ),
        "chineseDependenciesAlias": check_cmd_launcher(
            root / "安装PDF支持依赖.cmd",
            ("Install_Figurechange.cmd",),
        ),
        "macStart": check_shell_launcher(
            root / "Start_Figurechange_macOS.command",
            (
                ".figurechange-venv",
                "verify --root",
                "Install_Figurechange_macOS.command",
                "figure_palette_mapper_server.py",
                "--log-file",
                "figurechange_start.log",
                "uname -m",
                "Apple Silicon",
            ),
        ),
        "macDependencies": check_shell_launcher(
            root / "Install_Figurechange_macOS.command",
            (
                "python3.14",
                "python3.10",
                "python3.8",
                "/Library/Frameworks/Python.framework/Versions/3.14/bin/python3.14",
                "/Library/Frameworks/Python.framework/Versions/3.8/bin/python3.8",
                "$HOME/miniforge3/bin/python",
                "probe",
                "install --root",
                "PYTHON_NOT_FOUND_OR_UNSUPPORTED",
                "uname -m",
                "Apple Silicon",
            ),
        ),
        "macChineseStartAlias": check_shell_launcher(
            root / "启动Figurechange_macOS.command",
            ("Start_Figurechange_macOS.command",),
        ),
        "macChineseDependenciesAlias": check_shell_launcher(
            root / "安装PDF支持依赖_macOS.command",
            ("Install_Figurechange_macOS.command",),
        ),
    }
    retired_silent_entries = (
        root / "Start_Figurechange_Silent.vbs",
        root / "Stop_Figurechange_Silent.vbs",
        root / "静默启动Figurechange.vbs",
        root / "静默关闭Figurechange.vbs",
        root / "Figurechange.app",
        root / "Stop Figurechange.app",
    )
    present_retired_entries = [str(path.relative_to(root)) for path in retired_silent_entries if path.exists()]
    if present_retired_entries:
        raise AssertionError(f"Retired silent launchers are still present: {present_retired_entries}")

    server_text = server_script.read_text(encoding="utf-8")
    if 'APP_VERSION = "2.9.0"' not in server_text:
        raise AssertionError("PDF service version was not updated to 2.9.0")
    for worker_marker in (
        "ThreadPoolExecutor(max_workers=1",
        "run_pymupdf_task",
        "PYMUPDF_QUEUE_SLOTS",
        "pymupdfWorkerCount",
        "BROWSER_EXPORT_SEMAPHORE",
    ):
        if worker_marker not in server_text:
            raise AssertionError(f"Missing conversion isolation marker: {worker_marker}")
    for lock_marker in (
        "SERVER_INSTANCE_ID",
        "SERVER_LOCK_REUSE_WAIT_SECONDS",
        "serverPid",
        "instanceId",
        "remove_server_lock_if_matches",
        "ExistingServerError",
        'BROWSER_HOST = "localhost"',
        "local_health_payload",
        "http.client.HTTPConnection",
        "open_chromium_without_proxy",
        "--proxy-server=direct://",
        "figurechange-local-browser-",
    ):
        if lock_marker not in server_text:
            raise AssertionError(f"Missing server lock safety marker: {lock_marker}")
    if "<-loopback>" in server_text:
        raise AssertionError("Chromium fallback disables the implicit loopback proxy bypass")
    if "CONVERSION_SEMAPHORE" in server_text:
        raise AssertionError("The obsolete multi-worker PyMuPDF semaphore is still present")
    if "FIGURECHANGE_CHROMIUM" not in server_text:
        raise AssertionError("Custom Chromium executable discovery is missing")
    for background_marker in (
        'parsed.path == "/api/shutdown"',
        "self.server.shutdown",
        "configure_output_log",
        "TeeOutput",
        "REQUEST_LOG_QUEUE",
        "request_log_worker",
        "def log_message",
        '"--log-file"',
    ):
        if background_marker not in server_text:
            raise AssertionError(f"Missing background service marker: {background_marker}")
    if re.search(r"^\s*import fitz\b", server_text, re.M):
        raise AssertionError("PDF service still has the unsafe third-party fitz import fallback")
    if "text_as_path=True" in server_text:
        raise AssertionError("PDF import still converts text to outlines")
    if "get_svg_image(text_as_path=False)" not in server_text:
        raise AssertionError("PDF import is not explicitly preserving live text")
    for font_alias_marker in (
        "PDF_FONT_ALIASES",
        '"arialmt": ("Arial", None, None)',
        "pdf_font_alias",
        "canonicalize_pdf_font_aliases",
    ):
        if font_alias_marker not in server_text:
            raise AssertionError(f"Missing PDF font-alias marker: {font_alias_marker}")
    for mac_browser_path in (
        "Google Chrome.app/Contents/MacOS/Google Chrome",
        "Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
        "Chromium.app/Contents/MacOS/Chromium",
    ):
        if mac_browser_path not in server_text:
            raise AssertionError(f"Missing macOS browser path: {mac_browser_path}")
    for cors_marker in (
        'Access-Control-Allow-Origin", "null"',
        'Access-Control-Allow-Private-Network", "true"',
        'if origin == "null"',
        'socket.SO_EXCLUSIVEADDRUSE',
        'allow_reuse_address = os.name != "nt"',
    ):
        if cors_marker not in server_text:
            raise AssertionError(f"Missing local-file service discovery marker: {cors_marker}")
    nonblocking_request_logging = check_nonblocking_request_logging(root)

    node_result = "not-installed"
    drag_transform_result = "not-installed"
    composition_geometry_result = "not-installed"
    font_alias_js_result = "not-installed"
    node = shutil.which("node")
    if node:
        script_match = re.search(r"<script>([\s\S]*)</script>", html_text)
        if not script_match:
            raise AssertionError("Editor script was not found")
        with tempfile.TemporaryDirectory(prefix="figurechange-js-") as temp_dir:
            script_path = Path(temp_dir) / "editor.js"
            script_path.write_text(script_match.group(1), encoding="utf-8")
            completed = subprocess.run([node, "--check", str(script_path)], capture_output=True, text=True)
            if completed.returncode:
                raise AssertionError(completed.stderr.strip() or "JavaScript syntax check failed")
            format_start = html_text.index("function formatSvgNumber(")
            format_end = html_text.index("function attributeChange(", format_start)
            translate_start = html_text.index("function translatedTextTransform(")
            translate_end = html_text.index("function releaseTextPointer(", translate_start)
            drag_test = html_text[format_start:format_end] + html_text[translate_start:translate_end] + r'''
const dragCases = [
  [translatedTextTransform(null, 10, 5), "translate(10 5)"],
  [translatedTextTransform("matrix(0 -1 1 0 0 792)", 10, 5), "translate(10 5) matrix(0 -1 1 0 0 792)"],
  [translatedTextTransform("translate(10 5) matrix(0 -1 1 0 0 792)", -2.5, 3), "translate(7.5 8) matrix(0 -1 1 0 0 792)"],
  [translatedTextTransform("translate(10,5)", 1, -2), "translate(11 3)"],
];
for (const [actual, expected] of dragCases) {
  if (actual !== expected) throw new Error(`drag transform: expected ${expected}, got ${actual}`);
}
'''
            drag_completed = subprocess.run([node, "-e", drag_test], capture_output=True, text=True)
            if drag_completed.returncode:
                raise AssertionError(drag_completed.stderr.strip() or "Text drag transform test failed")
            object_start = html_text.index("function objectNumber(")
            object_end = html_text.index("function colorStats(", object_start)
            composition_test = html_text[format_start:format_end] + html_text[object_start:object_end] + r'''
const state = { x: 100, y: 50, width: 40, height: 20, scaleX: 2, scaleY: 0.5, rotation: 0 };
const transform = objectTransform(state);
if (transform !== "translate(100 50) rotate(0) scale(2 0.5) translate(-20 -10)") {
  throw new Error(`object transform mismatch: ${transform}`);
}
const bounds = objectBounds(null, state);
const rounded = [bounds.minX, bounds.maxX, bounds.minY, bounds.maxY].map(value => Math.round(value * 1000) / 1000);
if (JSON.stringify(rounded) !== JSON.stringify([60, 140, 45, 55])) {
  throw new Error(`object bounds mismatch: ${JSON.stringify(rounded)}`);
}
const rotated = objectBounds(null, { ...state, rotation: 90 });
const rotatedRounded = [rotated.minX, rotated.maxX, rotated.minY, rotated.maxY].map(value => Math.round(value * 1000) / 1000);
if (JSON.stringify(rotatedRounded) !== JSON.stringify([95, 105, 10, 90])) {
  throw new Error(`rotated bounds mismatch: ${JSON.stringify(rotatedRounded)}`);
}
if (escapeRegExp("a.b[c]") !== "a\\.b\\[c\\]") throw new Error("ID escape helper mismatch");
'''
            composition_completed = subprocess.run([node, "-e", composition_test], capture_output=True, text=True)
            if composition_completed.returncode:
                raise AssertionError(composition_completed.stderr.strip() or "Composition geometry test failed")
            font_alias_start = html_text.index("const FONT_FAMILY_ALIASES")
            font_alias_end = html_text.index("function rememberOriginalTextStyle(", font_alias_start)
            font_alias_test = html_text[font_alias_start:font_alias_end] + r'''
const aliases = [
  ["ArialMT", "Arial"],
  ["ABCDEF+Arial-BoldItalicMT", "Arial"],
  ["TimesNewRomanPSMT", "Times New Roman"],
  ["Helvetica-Bold", "Helvetica"],
  ["NotArialMTCustom", "NotArialMTCustom"],
];
for (const [input, expected] of aliases) {
  const actual = normalizeFontFamily(input);
  if (actual !== expected) throw new Error(`font alias ${input}: expected ${expected}, got ${actual}`);
}
'''
            font_alias_completed = subprocess.run([node, "-e", font_alias_test], capture_output=True, text=True)
            if font_alias_completed.returncode:
                raise AssertionError(font_alias_completed.stderr.strip() or "Font alias JavaScript test failed")
        node_result = "passed"
        drag_transform_result = "passed"
        composition_geometry_result = "passed"
        font_alias_js_result = "passed"

    discovery_test = subprocess.run(
        [
            sys.executable,
            str(root / "tests" / "run_windows_python_discovery_tests.py"),
            "--root",
            str(root),
        ],
        cwd=root,
        env=utf8_environment(),
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=60,
    )
    if discovery_test.returncode:
        raise AssertionError(f"Windows Python discovery regression failed\n{discovery_test.stdout}")
    discovery_test_payload = json.loads(discovery_test.stdout)
    if (
        discovery_test_payload.get("ok") is not True
        or discovery_test_payload.get("diagnosticOnly", {}).get("attemptedInvalidCommand") is not False
    ):
        raise AssertionError(f"Unexpected Python discovery regression output: {discovery_test_payload}")

    lock_test = subprocess.run(
        [
            sys.executable,
            str(root / "tests" / "run_server_lock_tests.py"),
            "--root",
            str(root),
        ],
        cwd=root,
        env=utf8_environment(),
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=90,
    )
    if lock_test.returncode:
        raise AssertionError(f"Server lock regression failed\n{lock_test.stdout}")
    lock_test_payload = json.loads(lock_test.stdout)
    if lock_test_payload.get("ok") is not True or lock_test_payload.get("tracebacks") != 0:
        raise AssertionError(f"Unexpected server lock regression output: {lock_test_payload}")

    port = free_port()
    creation_flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
    server_output = tempfile.TemporaryFile(mode="w+t", encoding="utf-8", errors="replace")
    process = subprocess.Popen(
        [sys.executable, str(server_script), "--port", str(port), "--no-browser", "--root", str(root)],
        cwd=root,
        env=utf8_environment(),
        stdout=server_output,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        creationflags=creation_flags,
    )
    base = f"http://127.0.0.1:{port}"
    try:
        health: dict[str, object] | None = None
        for _attempt in range(80):
            if process.poll() is not None:
                process.wait(timeout=2)
                server_output.flush()
                server_output.seek(0)
                raise RuntimeError(f"Server exited early\n{server_output.read()}")
            try:
                status, payload, _headers = request(base, "/api/health")
                if status == 200:
                    health = json.loads(payload)
                    break
            except OSError:
                pass
            time.sleep(0.05)
        if not health:
            raise RuntimeError("Server health check timed out")

        assert_equal(health.get("service"), "figure-palette-mapper-pdf-v2", "service marker")
        assert_equal(health.get("version"), "2.9.0", "Figurechange version")
        assert_equal(health.get("pymupdfWorkerCount"), 1, "PyMuPDF worker count")
        server_lock_payload = json.loads((root / ".figurechange-server.lock").read_text(encoding="utf-8"))
        assert_equal(health.get("serverPid"), server_lock_payload.get("pid"), "health server process identity")
        assert_equal(health.get("instanceId"), server_lock_payload.get("instanceId"), "health server instance")
        if len(str(health.get("instanceId") or "")) < 16:
            raise AssertionError("Server instance identity is missing or too short")
        if not isinstance(health.get("chromiumAvailable"), bool):
            raise AssertionError("Chromium startup preflight is missing from health output")
        token = str(health.get("token") or "")
        if len(token) < 24:
            raise AssertionError("Session token is missing or too short")
        token_headers = {"X-Figurechange-Token": token}

        alternate_port = free_port()
        second_server = subprocess.run(
            [
                sys.executable,
                str(server_script),
                "--port",
                str(alternate_port),
                "--no-browser",
                "--root",
                str(root),
            ],
            cwd=root,
            env=hostile_proxy_environment(),
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=15,
        )
        assert_equal(second_server.returncode, 0, "server-lock instance reuse")
        if "Palette mapper:" in second_server.stdout:
            raise AssertionError("A second Figurechange server started despite the active server lock")

        file_health_status, _file_health_payload, file_health_headers = request(
            base,
            "/api/health",
            headers={"Origin": "null"},
        )
        file_preflight_status, _file_preflight_payload, file_preflight_headers = request(
            base,
            "/api/pdf/open",
            method="OPTIONS",
            headers={
                "Origin": "null",
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": "content-type,x-figurechange-token",
            },
        )
        assert_equal(file_health_status, 200, "file-origin health check")
        assert_equal(file_health_headers.get("Access-Control-Allow-Origin"), "null", "file-origin CORS")
        assert_equal(file_preflight_status, 204, "file-origin preflight")
        assert_equal(file_preflight_headers.get("Access-Control-Allow-Origin"), "null", "preflight CORS")
        assert_equal(file_preflight_headers.get("Access-Control-Allow-Private-Network"), "true", "private network CORS")

        simple_svg = b'<svg xmlns="http://www.w3.org/2000/svg" width="20" height="20"><rect width="20" height="20" fill="#C83E7D"/></svg>'
        no_token = request(
            base,
            "/api/svg-to-pdf",
            method="POST",
            body=simple_svg,
            headers={"Content-Type": "image/svg+xml"},
        )[0]
        no_token_shutdown = request(
            base,
            "/api/shutdown",
            method="POST",
            body=b"{}",
            headers={"Content-Type": "application/json"},
        )[0]
        bad_origin = request(
            base,
            "/api/svg-to-pdf",
            method="POST",
            body=simple_svg,
            headers={**token_headers, "Content-Type": "image/svg+xml", "Origin": "https://attacker.example"},
        )[0]
        wrong_type = request(
            base,
            "/api/svg-to-pdf",
            method="POST",
            body=simple_svg,
            headers={**token_headers, "Content-Type": "text/plain"},
        )[0]
        valid_status, valid_pdf, _valid_headers = request(
            base,
            "/api/svg-to-pdf",
            method="POST",
            body=simple_svg,
            headers={**token_headers, "Content-Type": "image/svg+xml", "Origin": base},
        )
        assert_equal(no_token, 403, "missing token")
        assert_equal(no_token_shutdown, 403, "missing shutdown token")
        assert_equal(bad_origin, 403, "foreign origin")
        assert_equal(wrong_type, 415, "wrong content type")
        assert_equal(valid_status, 200, "valid SVG conversion")
        if not valid_pdf.startswith(b"%PDF-"):
            raise AssertionError("SVG conversion did not return a PDF")

        file_origin_pdf = make_pdf(1)
        file_origin_open_status = request(
            base,
            "/api/pdf/open?filename=file-origin.pdf",
            method="POST",
            body=file_origin_pdf,
            headers={**token_headers, "Content-Type": "application/pdf", "Origin": "null"},
        )[0]
        assert_equal(file_origin_open_status, 200, "file-origin PDF open")

        gradient_svg = (root / "tests" / "fixtures" / "gradient_fixture.svg").read_bytes()
        gradient_status, gradient_pdf, gradient_headers = request(
            base,
            "/api/svg-to-pdf",
            method="POST",
            body=gradient_svg,
            headers={**token_headers, "Content-Type": "image/svg+xml", "Origin": base},
        )
        assert_equal(gradient_status, 200, "gradient SVG conversion")
        assert_equal(gradient_headers.get("X-Figurechange-PDF-Engine"), "chromium-gradient", "gradient PDF engine")
        gradient_document = fitz.open(stream=gradient_pdf, filetype="pdf")
        try:
            gradient_page = gradient_document[0]
            gradient_images = len(gradient_page.get_images(full=True))
            gradient_rect = tuple(round(value, 3) for value in gradient_page.rect)
            gradient_pixmap = gradient_page.get_pixmap(matrix=fitz.Matrix(0.5, 0.5), alpha=False)
            gradient_is_nonblank = any(value < 245 for value in gradient_pixmap.samples)
        finally:
            gradient_document.close()
        assert_equal(gradient_images, 0, "gradient PDF raster images")
        if not gradient_is_nonblank:
            raise AssertionError("Gradient PDF rendered blank")

        gradient_open_status, gradient_open_payload, _gradient_open_headers = request(
            base,
            "/api/pdf/open?filename=gradient-roundtrip.pdf",
            method="POST",
            body=gradient_pdf,
            headers={**token_headers, "Content-Type": "application/pdf"},
        )
        assert_equal(gradient_open_status, 200, "open gradient PDF")
        gradient_open = json.loads(gradient_open_payload)
        shading_status, shading_svg, shading_headers = request(
            base,
            f"/api/pdf/page?id={urllib.parse.quote(gradient_open['documentId'])}&page=1",
            headers=token_headers,
        )
        assert_equal(shading_status, 200, "gradient PDF page import")
        vectorized_gradients = int(shading_headers.get("X-PDF-Vectorized-Gradients") or 0)
        vectorized_masks = int(shading_headers.get("X-PDF-Vectorized-Gradient-Masks") or 0)
        remaining_shading_images = int(shading_headers.get("X-PDF-Embedded-Images") or 0)
        if vectorized_gradients < 1:
            raise AssertionError("PDF shading was not restored as an editable vector gradient")
        assert_equal(remaining_shading_images, 0, "gradient PDF remaining embedded images")
        if b"<linearGradient" not in shading_svg or b"data-figurechange-pdf-gradient=\"true\"" not in shading_svg:
            raise AssertionError("Imported gradient PDF is missing restored vector gradient markup")
        shading_root = ET.fromstring(shading_svg.decode("utf-8"))
        if not (shading_root.get("width") or "").endswith("pt") or not (shading_root.get("height") or "").endswith("pt"):
            raise AssertionError("Imported PDF SVG did not preserve page dimensions in points")

        segmented_pdf = make_segmented_gradient_pdf()
        segmented_open_status, segmented_open_payload, _segmented_open_headers = request(
            base,
            "/api/pdf/open?filename=segmented-colorbar.pdf",
            method="POST",
            body=segmented_pdf,
            headers={**token_headers, "Content-Type": "application/pdf"},
        )
        assert_equal(segmented_open_status, 200, "open segmented colorbar PDF")
        segmented_open = json.loads(segmented_open_payload)
        segmented_status, segmented_svg, segmented_headers = request(
            base,
            f"/api/pdf/page?id={urllib.parse.quote(segmented_open['documentId'])}&page=1",
            headers=token_headers,
        )
        assert_equal(segmented_status, 200, "segmented colorbar PDF page import")
        segmented_count = int(segmented_headers.get("X-PDF-Vectorized-Segmented-Gradients") or 0)
        linked_gradient_elements = int(segmented_headers.get("X-PDF-Linked-Gradient-Elements") or 0)
        assert_equal(segmented_count, 1, "segmented vector colorbar restoration")
        assert_equal(linked_gradient_elements, 16, "segmented colorbar linked matrix elements")
        if segmented_svg.count(b'data-figurechange-pdf-segmented-gradient="true"') != 1:
            raise AssertionError("Segmented PDF colorbar was not replaced by one editable gradient")
        if segmented_svg.count(b'data-figurechange-gradient-source="segmented-vector"') != 1:
            raise AssertionError("Segmented PDF gradient definition is missing source metadata")
        if segmented_svg.count(b'data-figurechange-gradient-offset=') != 16:
            raise AssertionError("Segmented PDF matrix did not retain exact gradient offsets")
        if b'data-figurechange-gradient-linked-count="16"' not in segmented_svg:
            raise AssertionError("Segmented PDF gradient definition is missing linked element metadata")
        if segmented_svg.count(b'fill="#d93333"') < 16 or segmented_svg.count(b'fill="#338c59"') < 16:
            raise AssertionError("Categorical vector strips were incorrectly merged as a gradient")

        connection = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
        connection.putrequest("GET", "/api/health", skip_host=True)
        connection.putheader("Host", "attacker.example")
        connection.endheaders()
        spoofed_host_status = connection.getresponse().status
        connection.close()
        assert_equal(spoofed_host_status, 421, "spoofed Host header")

        external_svg = b'<svg xmlns="http://www.w3.org/2000/svg" width="20" height="20"><image href="file:///C:/secret.png" width="20" height="20"/></svg>'
        external_status = request(
            base,
            "/api/svg-to-pdf",
            method="POST",
            body=external_svg,
            headers={**token_headers, "Content-Type": "image/svg+xml"},
        )[0]
        assert_equal(external_status, 422, "external SVG resource")

        pixel = base64.b64encode(
            b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x06\x00\x00\x00\x1f\x15\xc4\x89"
            b"\x00\x00\x00\rIDAT\x08\xd7c\xf8\xcf\xc0\xf0\x1f\x00\x05\x00\x01\xff\x89\x99=\x1d\x00\x00\x00\x00IEND\xaeB`\x82"
        ).decode("ascii")
        embedded_svg = f'<svg xmlns="http://www.w3.org/2000/svg" width="20" height="20"><image href="data:image/png;base64,{pixel}" width="20" height="20"/></svg>'.encode()
        embedded_status = request(
            base,
            "/api/svg-to-pdf",
            method="POST",
            body=embedded_svg,
            headers={**token_headers, "Content-Type": "image/svg+xml"},
        )[0]
        assert_equal(embedded_status, 200, "embedded SVG image")

        document_ids: list[str] = []
        for index in range(4):
            status, payload, _headers = request(
                base,
                f"/api/pdf/open?filename=cap-{index + 1}.pdf",
                method="POST",
                body=valid_pdf,
                headers={**token_headers, "Content-Type": "application/pdf"},
            )
            assert_equal(status, 200, f"open PDF {index + 1}")
            document_ids.append(json.loads(payload)["documentId"])
        retained_statuses = [
            request(base, f"/api/pdf/page?id={urllib.parse.quote(document_id)}&page=1", headers=token_headers)[0]
            for document_id in document_ids
        ]
        assert_equal(retained_statuses, [404, 200, 200, 200], "three-document LRU cap")

        multipage_pdf = make_pdf(2)
        status, payload, _headers = request(
            base,
            "/api/pdf/open?filename=two-pages.pdf",
            method="POST",
            body=multipage_pdf,
            headers={**token_headers, "Content-Type": "application/pdf"},
        )
        assert_equal(status, 200, "open multipage PDF")
        multipage = json.loads(payload)
        assert_equal(multipage["pageCount"], 2, "multipage count")
        page_sizes: dict[str, list[int]] = {}
        live_text_counts: dict[str, list[int]] = {}
        for import_mode in ("embedded-fonts", "system-fonts"):
            page_sizes[import_mode] = []
            live_text_counts[import_mode] = []
            for page_number in (1, 2):
                page_status, page_svg, page_headers = request(
                    base,
                    f"/api/pdf/page?id={urllib.parse.quote(multipage['documentId'])}&page={page_number}&mode={import_mode}",
                    headers=token_headers,
                )
                assert_equal(page_status, 200, f"{import_mode} multipage page {page_number}")
                assert_equal(page_headers.get("X-PDF-Import-Mode"), import_mode, f"{import_mode} response mode")
                assert_equal(page_headers.get("X-PDF-Live-Text"), "true", f"{import_mode} live-text marker")
                if b"<svg" not in page_svg or b"<text" not in page_svg or b"<tspan" not in page_svg:
                    raise AssertionError(f"{import_mode} PDF page {page_number} did not preserve live SVG text")
                text_count = int(page_headers.get("X-PDF-Text-Elements") or 0)
                if text_count < 1:
                    raise AssertionError(f"{import_mode} PDF page {page_number} reported no live text")
                if import_mode == "system-fonts":
                    if b"data-figurechange-pdf-font-family=" not in page_svg:
                        raise AssertionError("System-font mode did not preserve original font metadata")
                    if int(page_headers.get("X-PDF-Normalized-Fonts") or 0) < 1:
                        raise AssertionError("System-font mode did not normalize any font families")
                page_sizes[import_mode].append(len(page_svg))
                live_text_counts[import_mode].append(text_count)

        concurrent_path = (
            f"/api/pdf/page?id={urllib.parse.quote(multipage['documentId'])}"
            "&page=1&mode=system-fonts"
        )
        with concurrent.futures.ThreadPoolExecutor(max_workers=6) as executor:
            concurrent_statuses = list(
                executor.map(
                    lambda _index: request(base, concurrent_path, headers=token_headers)[0],
                    range(6),
                )
            )
        if not any(status == 200 for status in concurrent_statuses):
            raise AssertionError(f"Concurrent PDF conversion returned no successful request: {concurrent_statuses}")
        if any(status not in {200, 429} for status in concurrent_statuses):
            raise AssertionError(f"Concurrent PDF conversion returned an unsafe status: {concurrent_statuses}")
        concurrency_health_status, concurrency_health_payload, _headers = request(base, "/api/health")
        assert_equal(concurrency_health_status, 200, "post-concurrency health check")
        concurrency_health = json.loads(concurrency_health_payload)
        assert_equal(concurrency_health.get("pymupdfPeakConcurrency"), 1, "PyMuPDF peak concurrency")

        invalid_mode_status = request(
            base,
            f"/api/pdf/page?id={urllib.parse.quote(multipage['documentId'])}&page=1&mode=outlines",
            headers=token_headers,
        )[0]
        assert_equal(invalid_mode_status, 400, "invalid PDF import mode")

        invalid_pdf_status = request(
            base,
            "/api/pdf/open?filename=invalid.pdf",
            method="POST",
            body=b"not a pdf",
            headers={**token_headers, "Content-Type": "application/pdf"},
        )[0]
        assert_equal(invalid_pdf_status, 422, "invalid PDF")

        editor_status = request(base, f"/figure_palette_mapper.html?token={urllib.parse.quote(token)}")[0]
        hidden_file_status = request(base, "/README_figurechange.txt")[0]
        assert_equal(editor_status, 200, "editor HTTP status")
        assert_equal(hidden_file_status, 404, "non-editor file isolation")

        roundtrip = fitz.open(stream=valid_pdf, filetype="pdf")
        try:
            roundtrip_pages = roundtrip.page_count
            roundtrip_rect = tuple(round(value, 3) for value in roundtrip[0].rect)
        finally:
            roundtrip.close()

        return {
            "version": health.get("version"),
            "htmlBytes": len(html_bytes),
            "javascriptSyntax": node_result,
            "textDragTransform": drag_transform_result,
            "compositionGeometry": composition_geometry_result,
            "fontAliasJavaScript": font_alias_js_result,
            "nonblockingRequestLogging": nonblocking_request_logging,
            "serverLock": lock_test_payload,
            "pythonDiscovery": discovery_test_payload,
            "security": {
                "missingToken": no_token,
                "missingShutdownToken": no_token_shutdown,
                "foreignOrigin": bad_origin,
                "spoofedHost": spoofed_host_status,
                "wrongType": wrong_type,
                "externalResource": external_status,
                "fileOriginHealth": file_health_status,
                "fileOriginPreflight": file_preflight_status,
                "fileOriginPdfOpen": file_origin_open_status,
                "serverLockReuse": second_server.returncode,
                "serverLockReuseWithBrokenProxy": second_server.returncode,
            },
            "pdf": {
                "retainedStatuses": retained_statuses,
                "multipageSvgBytes": page_sizes,
                "liveTextCounts": live_text_counts,
                "concurrentStatuses": concurrent_statuses,
                "pymupdfPeakConcurrency": concurrency_health.get("pymupdfPeakConcurrency"),
                "invalidImportMode": invalid_mode_status,
                "roundtripPages": roundtrip_pages,
                "roundtripRect": roundtrip_rect,
                "gradientEngine": gradient_headers.get("X-Figurechange-PDF-Engine"),
                "gradientImages": gradient_images,
                "gradientRect": gradient_rect,
                "vectorizedGradients": vectorized_gradients,
                "vectorizedGradientMasks": vectorized_masks,
                "vectorizedSegmentedGradients": segmented_count,
                "linkedGradientElements": linked_gradient_elements,
                "remainingShadingImages": remaining_shading_images,
            },
            "boards": {
                "figure": check_board(root / "outputs" / "fig2z_AI_palette_board.svg", 100, 1),
                "template": check_board(root / "outputs" / "AI_palette_board_template.svg", 100, 0),
            },
            "launchers": launchers,
            "runtimeBundle": check_runtime_bundle(root),
            "gradientFixture": check_gradient_fixture(root / "tests" / "fixtures" / "gradient_fixture.svg"),
            "textFixture": check_text_fixture(root / "tests" / "fixtures" / "text_fixture.svg"),
            "strokeFixture": check_stroke_fixture(root / "tests" / "fixtures" / "stroke_fixture.svg"),
            "fontAliasFixture": check_font_alias_fixture(root / "tests" / "fixtures" / "font_alias_fixture.svg"),
            "fontAliases": check_font_alias_normalization(root),
            "colorGroupFixtures": check_color_group_fixtures(
                root / "tests" / "fixtures" / "color_group_fixture.svg",
                root / "tests" / "fixtures" / "color_group_fixture.fcproj",
            ),
        }
    finally:
        if process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=4)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=2)
        server_output.close()
        (root / ".figurechange-server.lock").unlink(missing_ok=True)


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    try:
        result = run(root)
    except Exception as error:
        rendered = json.dumps({"ok": False, "error": str(error)}, ensure_ascii=False, indent=2)
        print(rendered)
        if args.output:
            args.output.write_text(rendered + "\n", encoding="utf-8", newline="\n")
        return 1
    rendered = json.dumps({"ok": True, **result}, ensure_ascii=False, indent=2)
    print(rendered)
    if args.output:
        args.output.write_text(rendered + "\n", encoding="utf-8", newline="\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
