import argparse
import json
import os
import subprocess
import tempfile
import time
import zipfile
from pathlib import Path


APP_VERSION = "2.9.0"
EXPECTED_PYMUPDF = "1.24.11"


def run_command(command, cwd, environment, timeout=360):
    return subprocess.run(
        [str(item) for item in command],
        cwd=str(cwd),
        env=environment,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
    )


def python_version(python_executable):
    completed = run_command(
        [
            python_executable,
            "-c",
            "import json,platform,struct; print(json.dumps("
            "{'version':platform.python_version(),'bits':struct.calcsize('P')*8}))",
        ],
        Path.cwd(),
        dict(os.environ, PYTHONUTF8="1", PYTHONIOENCODING="utf-8"),
        timeout=30,
    )
    if completed.returncode:
        raise RuntimeError("Could not inspect legacy Python:\n" + completed.stdout)
    return json.loads(completed.stdout)


def test_runtime(release_zip, python_executable):
    base_runtime = python_version(python_executable)
    version_pair = tuple(int(part) for part in base_runtime["version"].split(".")[:2])
    if version_pair not in ((3, 8), (3, 9)) or base_runtime.get("bits") != 64:
        raise RuntimeError("Expected 64-bit Python 3.8 or 3.9: {0}".format(base_runtime))

    with tempfile.TemporaryDirectory(prefix="Figurechange 2.9.0 legacy test ") as temporary_name:
        temporary = Path(temporary_name)
        with zipfile.ZipFile(release_zip) as archive:
            archive.extractall(temporary)
        package = temporary / "Figurechange"
        installer = package / "Install_Figurechange.cmd"
        setup = package / "runtime" / "figurechange_setup.py"

        environment = os.environ.copy()
        environment.update(
            {
                "FIGURECHANGE_NO_PAUSE": "1",
                "FIGURECHANGE_PYTHON": str(python_executable),
                "PYTHONUTF8": "1",
                "PYTHONIOENCODING": "utf-8",
                "PIP_INDEX_URL": "https://no-such-host.figurechange.invalid/simple",
                "PIP_EXTRA_INDEX_URL": "https://also-invalid.figurechange.invalid/simple",
                "PIP_DEFAULT_TIMEOUT": "1",
            }
        )
        started = time.monotonic()
        installed = run_command(
            ["cmd.exe", "/d", "/c", "call", installer],
            temporary,
            environment,
            timeout=360,
        )
        install_seconds = round(time.monotonic() - started, 2)
        if installed.returncode:
            raise RuntimeError(
                "Legacy release installation failed for Python {0}:\n{1}".format(
                    base_runtime["version"], installed.stdout
                )
            )
        lowered = installed.stdout.lower()
        network_markers = [
            marker
            for marker in ("retrying", "getaddrinfo", "/simple/pymupdf", "no matching distribution")
            if marker in lowered
        ]
        if network_markers:
            raise RuntimeError("Legacy installation attempted network access: {0}".format(network_markers))

        app_python = package / ".figurechange-venv" / "Scripts" / "python.exe"
        verified = run_command(
            [app_python, setup, "verify", "--root", package, "--json"],
            temporary,
            environment,
            timeout=60,
        )
        if verified.returncode:
            raise RuntimeError("Legacy release verification failed:\n" + verified.stdout)
        runtime = json.loads(verified.stdout)
        if runtime.get("pymupdf") != EXPECTED_PYMUPDF or runtime.get("version") != APP_VERSION:
            raise AssertionError("Legacy release selected an unexpected runtime: {0}".format(runtime))

        regression = run_command(
            [
                app_python,
                package / "tests" / "run_legacy_python_runtime_tests.py",
                "--root",
                package,
            ],
            temporary,
            environment,
            timeout=300,
        )
        if regression.returncode:
            raise RuntimeError("Legacy runtime regression failed:\n" + regression.stdout)
        regression_payload = json.loads(regression.stdout)

        return {
            "python": runtime.get("python"),
            "pymupdf": runtime.get("pymupdf"),
            "installSeconds": install_seconds,
            "offline": not network_markers,
            "pdfSmokeTest": runtime.get("pdfSmokeTest"),
            "pageCount": regression_payload.get("pageCount"),
            "liveText": regression_payload.get("liveText"),
            "gradient": regression_payload.get("gradient"),
        }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("release_zip", type=Path)
    parser.add_argument("--python38", type=Path, required=True)
    parser.add_argument("--python39", type=Path, required=True)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    try:
        result = {
            "ok": True,
            "version": APP_VERSION,
            "zip": str(args.release_zip.resolve()),
            "runtimes": [
                test_runtime(args.release_zip.resolve(), args.python38.resolve()),
                test_runtime(args.release_zip.resolve(), args.python39.resolve()),
            ],
        }
    except Exception as error:
        result = {"ok": False, "error": str(error)}
        status = 1
    else:
        status = 0
    rendered = json.dumps(result, ensure_ascii=False, indent=2)
    print(rendered)
    if args.output:
        args.output.write_text(rendered + "\n", encoding="utf-8", newline="\n")
    return status


if __name__ == "__main__":
    raise SystemExit(main())
