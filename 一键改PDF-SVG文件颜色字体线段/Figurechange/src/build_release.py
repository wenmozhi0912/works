from __future__ import annotations

import argparse
import hashlib
import json
import os
import stat
import time
import zipfile
from pathlib import Path


EXCLUDED_DIRS = {".git", ".figurechange-venv", "__pycache__"}
EXCLUDED_NAMES = {
    ".DS_Store",
    ".figurechange-server.lock",
    ".figurechange-setup.lock",
    "figurechange_control.log",
    "figurechange_install.log",
    "figurechange_start.log",
}
MANIFEST_RELATIVE = Path("validation") / "manifest_sha256.txt"


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def include_file(root: Path, path: Path) -> bool:
    relative = path.relative_to(root)
    if any(part in EXCLUDED_DIRS or part.startswith(".figurechange-venv.previous-") for part in relative.parts):
        return False
    if path.name in EXCLUDED_NAMES or path.suffix == ".pyc":
        return False
    return path.is_file()


def package_files(root: Path) -> list[Path]:
    return sorted(
        (path for path in root.rglob("*") if include_file(root, path)),
        key=lambda path: path.relative_to(root).as_posix().casefold(),
    )


def verify_line_endings(root: Path, files: list[Path]) -> None:
    for path in files:
        data = path.read_bytes()
        if path.suffix.lower() == ".cmd":
            if any(byte > 127 for byte in data):
                raise RuntimeError(f"{path.name} contains non-ASCII command text")
            if data.count(b"\n") != data.count(b"\r\n"):
                raise RuntimeError(f"{path.name} must use Windows CRLF line endings")
        is_macos_app_executable = (
            "Contents" in path.parts
            and "MacOS" in path.parts
            and any(part.endswith(".app") for part in path.parts)
        )
        if path.suffix.lower() == ".command" or is_macos_app_executable:
            if any(byte > 127 for byte in data):
                raise RuntimeError(f"{path.name} contains non-ASCII shell text")
            if b"\r" in data or not data.startswith(b"#!/bin/sh\n"):
                raise RuntimeError(f"{path.name} must use portable Unix LF shell syntax")


def write_manifest(root: Path) -> Path:
    manifest = root / MANIFEST_RELATIVE
    manifest.parent.mkdir(parents=True, exist_ok=True)
    files = [path for path in package_files(root) if path != manifest]
    lines = [
        f"{sha256_file(path)}  {path.relative_to(root).as_posix()}"
        for path in files
    ]
    manifest.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    return manifest


def zip_info(path: Path, arcname: str) -> zipfile.ZipInfo:
    timestamp = time.localtime(path.stat().st_mtime)[:6]
    info = zipfile.ZipInfo(arcname, timestamp)
    info.create_system = 3
    is_macos_app_executable = "/Contents/MacOS/" in arcname
    permission = 0o755 if path.suffix.lower() == ".command" or is_macos_app_executable else 0o644
    info.external_attr = (stat.S_IFREG | permission) << 16
    info.compress_type = zipfile.ZIP_STORED if path.suffix.lower() == ".whl" else zipfile.ZIP_DEFLATED
    return info


def build_release(root: Path, output: Path) -> dict[str, object]:
    root = root.resolve()
    version = (root / "VERSION.txt").read_text(encoding="utf-8-sig").strip()
    if version != "2.9.0":
        raise RuntimeError(f"Expected Figurechange 2.9.0, found {version}")

    write_manifest(root)
    files = package_files(root)
    verify_line_endings(root, files)

    output = output.resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    temporary = output.with_suffix(output.suffix + ".tmp")
    if temporary.exists():
        temporary.unlink()
    with zipfile.ZipFile(temporary, "w", allowZip64=True, compresslevel=9) as archive:
        for path in files:
            relative = path.relative_to(root).as_posix()
            arcname = f"Figurechange/{relative}"
            archive.writestr(zip_info(path, arcname), path.read_bytes())
    os.replace(temporary, output)

    with zipfile.ZipFile(output) as archive:
        corrupt = archive.testzip()
        if corrupt:
            raise RuntimeError(f"Release ZIP contains a corrupt member: {corrupt}")
        command_modes = {
            name: (archive.getinfo(name).external_attr >> 16) & 0o777
            for name in archive.namelist()
            if name.endswith(".command") or "/Contents/MacOS/" in name
        }
    if not command_modes or any(mode != 0o755 for mode in command_modes.values()):
        raise RuntimeError(f"macOS launcher permissions were not preserved: {command_modes}")

    digest = sha256_file(output)
    checksum_path = output.with_suffix(output.suffix + ".sha256")
    checksum_path.write_text(f"{digest}  {output.name}\n", encoding="ascii", newline="\n")
    return {
        "version": version,
        "output": str(output),
        "bytes": output.stat().st_size,
        "sha256": digest,
        "files": len(files),
        "macOSLaunchers": command_modes,
        "checksum": str(checksum_path),
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    default_root = Path(__file__).resolve().parents[1]
    parser.add_argument("--root", type=Path, default=default_root)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()

    root = args.root.resolve()
    version = (root / "VERSION.txt").read_text(encoding="utf-8-sig").strip()
    output = args.output or root.parent / f"Figurechange_{version}_Windows_AppleSilicon.zip"
    result = build_release(root, output)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
