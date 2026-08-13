from __future__ import annotations

import argparse
import json
import subprocess
import sys
import tempfile
from pathlib import Path


PLATFORMS = {
    "windows-x86_64": "win_amd64",
    "macos-arm64": "macosx_11_0_arm64",
}
PYTHON_VERSIONS = (
    ("3.8", "1.24.11"),
    ("3.9", "1.24.11"),
    ("3.10", "1.27.2.3"),
    ("3.11", "1.27.2.3"),
    ("3.12", "1.27.2.3"),
    ("3.13", "1.27.2.3"),
    ("3.14", "1.27.2.3"),
)


def run(root: Path) -> dict[str, object]:
    checks: list[dict[str, object]] = []
    rejected_free_threaded: list[dict[str, object]] = []
    with tempfile.TemporaryDirectory(prefix="figurechange-wheel-matrix-") as temporary:
        destination = Path(temporary)
        for platform_name, platform_tag in PLATFORMS.items():
            for python_version, pymupdf_version in PYTHON_VERSIONS:
                command = [
                    sys.executable,
                    "-m",
                    "pip",
                    "download",
                    "--quiet",
                    "--no-index",
                    "--find-links",
                    str(root / "offline_wheels"),
                    "--only-binary=:all:",
                    "--no-deps",
                    "--platform",
                    platform_tag,
                    "--python-version",
                    python_version,
                    "--implementation",
                    "cp",
                    "--abi",
                    "abi3",
                    "--dest",
                    str(destination),
                    "PyMuPDF=={0}".format(pymupdf_version),
                ]
                completed = subprocess.run(
                    command,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                )
                check = {
                    "platform": platform_name,
                    "python": python_version,
                    "pymupdf": pymupdf_version,
                    "status": completed.returncode,
                }
                checks.append(check)
                if completed.returncode:
                    raise RuntimeError(
                        f"Wheel resolution failed for {platform_name} / Python {python_version}\n"
                        f"{completed.stdout}"
                    )
        for platform_name, platform_tag in PLATFORMS.items():
            for python_version, abi in (("3.13", "cp313t"), ("3.14", "cp314t")):
                target = destination / f"{platform_name}-{abi}"
                target.mkdir()
                command = [
                    sys.executable,
                    "-m",
                    "pip",
                    "download",
                    "--quiet",
                    "--no-index",
                    "--find-links",
                    str(root / "offline_wheels"),
                    "--only-binary=:all:",
                    "--no-deps",
                    "--platform",
                    platform_tag,
                    "--python-version",
                    python_version,
                    "--implementation",
                    "cp",
                    "--abi",
                    abi,
                    "--dest",
                    str(target),
                    "PyMuPDF==1.27.2.3",
                ]
                completed = subprocess.run(
                    command,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                )
                check = {
                    "platform": platform_name,
                    "python": python_version + "t",
                    "abi": abi,
                    "status": completed.returncode,
                }
                rejected_free_threaded.append(check)
                if completed.returncode == 0:
                    raise RuntimeError(
                        f"Free-threaded ABI unexpectedly accepted the bundled wheel: "
                        f"{platform_name} / {abi}"
                    )
    return {
        "pymupdf": {
            "python3.8-3.9": "1.24.11",
            "python3.10-3.14": "1.27.2.3",
        },
        "indexAccess": False,
        "checksPassed": len(checks),
        "checks": checks,
        "freeThreadedChecksPassed": len(rejected_free_threaded),
        "freeThreadedRejected": rejected_free_threaded,
    }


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
