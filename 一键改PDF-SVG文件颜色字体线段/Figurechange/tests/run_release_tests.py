from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def run_checked(command: list[str], cwd: Path, env: dict[str, str], label: str) -> subprocess.CompletedProcess[str]:
    completed = subprocess.run(
        command,
        cwd=cwd,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=360,
    )
    if completed.returncode:
        raise RuntimeError(f"{label} failed with {completed.returncode}\n{completed.stdout}")
    return completed


def validate_manifest(package: Path) -> dict[str, object]:
    manifest = package / "validation" / "manifest_sha256.txt"
    checked = 0
    for line in manifest.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        expected, relative = line.split("  ", 1)
        target = package / Path(relative)
        if not target.is_file():
            raise AssertionError(f"Manifest target is missing: {relative}")
        actual = sha256_file(target)
        if actual != expected:
            raise AssertionError(f"Manifest hash mismatch: {relative}")
        checked += 1
    package_files = {
        path.relative_to(package).as_posix()
        for path in package.rglob("*")
        if path.is_file() and path != manifest
    }
    manifest_files = {
        line.split("  ", 1)[1]
        for line in manifest.read_text(encoding="utf-8").splitlines()
        if line.strip()
    }
    if package_files != manifest_files:
        missing = sorted(package_files - manifest_files)
        stale = sorted(manifest_files - package_files)
        raise AssertionError(f"Manifest inventory mismatch: unlisted={missing}, stale={stale}")
    return {"entries": checked, "sha256": sha256_file(manifest)}


def inspect_zip(release_zip: Path) -> dict[str, object]:
    with zipfile.ZipFile(release_zip) as archive:
        corrupt = archive.testzip()
        if corrupt:
            raise AssertionError(f"Corrupt ZIP member: {corrupt}")
        names = archive.namelist()
        if not names or any(not name.startswith("Figurechange/") for name in names):
            raise AssertionError("Release ZIP must contain one Figurechange top-level folder")
        forbidden = [
            name
            for name in names
            if "/.figurechange-venv/" in name
            or "/__pycache__/" in name
            or name.endswith(".pyc")
            or name.endswith("figurechange_control.log")
            or name.endswith("figurechange_install.log")
            or name.endswith("figurechange_start.log")
        ]
        if forbidden:
            raise AssertionError(f"Release ZIP contains local runtime artifacts: {forbidden}")
        retired_silent_entries = [
            name
            for name in names
            if name.endswith("Start_Figurechange_Silent.vbs")
            or name.endswith("Stop_Figurechange_Silent.vbs")
            or name.endswith("静默启动Figurechange.vbs")
            or name.endswith("静默关闭Figurechange.vbs")
            or "/Figurechange.app/" in name
            or "/Stop Figurechange.app/" in name
            or name.endswith("run_silent_launcher_tests.py")
        ]
        if retired_silent_entries:
            raise AssertionError(f"Release ZIP contains retired silent launchers: {retired_silent_entries}")
        wheel_names = {
            name.rsplit("/", 1)[-1]
            for name in names
            if "/offline_wheels/" in name and name.endswith(".whl")
        }
        expected_wheels = {
            "pymupdf-1.24.11-cp38-abi3-win_amd64.whl",
            "pymupdf-1.24.11-cp38-abi3-macosx_11_0_arm64.whl",
            "pymupdf-1.27.2.3-cp310-abi3-win_amd64.whl",
            "pymupdf-1.27.2.3-cp310-abi3-macosx_11_0_arm64.whl",
        }
        if wheel_names != expected_wheels:
            raise AssertionError(
                f"Release ZIP wheel inventory mismatch: found={sorted(wheel_names)}"
            )
        command_modes = {
            name: (archive.getinfo(name).external_attr >> 16) & 0o777
            for name in names
            if name.endswith(".command") or "/Contents/MacOS/" in name
        }
        if not command_modes or any(mode != 0o755 for mode in command_modes.values()):
            raise AssertionError(f"macOS launcher mode mismatch: {command_modes}")
        return {
            "members": len(names),
            "wheelCount": len(wheel_names),
            "macOSIntelIncluded": False,
            "macOSModes": command_modes,
        }


def run(release_zip: Path) -> dict[str, object]:
    release_zip = release_zip.resolve()
    zip_inspection = inspect_zip(release_zip)
    checksum_path = release_zip.with_suffix(release_zip.suffix + ".sha256")
    expected_zip_hash = checksum_path.read_text(encoding="ascii").split()[0]
    actual_zip_hash = sha256_file(release_zip)
    if actual_zip_hash != expected_zip_hash:
        raise AssertionError("Release ZIP sidecar SHA-256 mismatch")

    with tempfile.TemporaryDirectory(prefix="Figurechange 2.9.0 测试 ") as temporary:
        extraction = Path(temporary)
        with zipfile.ZipFile(release_zip) as archive:
            archive.extractall(extraction)
        package = extraction / "Figurechange"
        manifest = validate_manifest(package)

        env = os.environ.copy()
        env["FIGURECHANGE_NO_PAUSE"] = "1"
        env["FIGURECHANGE_PYTHON"] = sys.executable
        env["PYTHONUTF8"] = "1"
        env["PYTHONIOENCODING"] = "utf-8"
        if os.name == "nt":
            installer = package / "Install_Figurechange.cmd"
            install_command = ["cmd.exe", "/d", "/c", "call", str(installer)]
            venv_python = package / ".figurechange-venv" / "Scripts" / "python.exe"
        else:
            installer = package / "Install_Figurechange_macOS.command"
            install_command = ["/bin/sh", str(installer), "--from-launcher"]
            venv_python = package / ".figurechange-venv" / "bin" / "python3"

        installed = run_checked(install_command, package, env, "Release offline installation")
        if "OFFLINE_INSTALL_FAILED" in installed.stdout or "https://" in installed.stdout:
            raise AssertionError("Release installation unexpectedly attempted an online dependency path")
        if not venv_python.is_file():
            raise AssertionError("Release installer did not create the private Python environment")

        verified = run_checked(
            [
                str(venv_python),
                str(package / "runtime" / "figurechange_setup.py"),
                "verify",
                "--root",
                str(package),
                "--json",
            ],
            package,
            env,
            "Extracted runtime verification",
        )
        runtime = json.loads(verified.stdout)
        if runtime.get("pymupdf") != "1.27.2.3" or runtime.get("pdfSmokeTest") is not True:
            raise AssertionError(f"Unexpected extracted runtime: {runtime}")

        regression = run_checked(
            [str(venv_python), str(package / "tests" / "run_figurechange_tests.py")],
            package,
            env,
            "Extracted package regression",
        )
        regression_payload = json.loads(regression.stdout)
        if regression_payload.get("ok") is not True:
            raise AssertionError(f"Extracted package regression did not pass: {regression_payload}")

        matrix = run_checked(
            [str(venv_python), str(package / "tests" / "run_wheel_matrix_tests.py")],
            package,
            env,
            "Extracted wheel compatibility matrix",
        )
        matrix_payload = json.loads(matrix.stdout)
        if (
            matrix_payload.get("ok") is not True
            or matrix_payload.get("checksPassed") != 14
            or matrix_payload.get("freeThreadedChecksPassed") != 4
        ):
            raise AssertionError(f"Extracted compatibility matrix did not pass: {matrix_payload}")

        launcher = run_checked(
            [str(venv_python), str(package / "tests" / "run_launcher_tests.py")],
            package,
            env,
            "Extracted launcher test",
        )
        launcher_payload = json.loads(launcher.stdout)
        if launcher_payload.get("ok") is not True or launcher_payload.get("version") != "2.9.0":
            raise AssertionError(f"Extracted launcher test did not pass: {launcher_payload}")

        return {
            "zip": str(release_zip),
            "zipBytes": release_zip.stat().st_size,
            "zipSha256": actual_zip_hash,
            "zipInspection": zip_inspection,
            "manifest": manifest,
            "installSelectedPython": "Selected Python:" in installed.stdout,
            "runtime": runtime,
            "regressionVersion": regression_payload.get("version"),
            "regressionJavaScript": regression_payload.get("javascriptSyntax"),
            "regressionGradientEngine": regression_payload.get("pdf", {}).get("gradientEngine"),
            "standardAbiChecks": matrix_payload.get("checksPassed"),
            "freeThreadedAbiRejections": matrix_payload.get("freeThreadedChecksPassed"),
            "extractedLauncher": launcher_payload.get("launcher"),
            "extractedLauncherVersion": launcher_payload.get("version"),
            "extractedLauncherWorkerCount": launcher_payload.get("pymupdfWorkerCount"),
        }


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")
    parser = argparse.ArgumentParser()
    parser.add_argument("release_zip", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    try:
        result = run(args.release_zip)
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
