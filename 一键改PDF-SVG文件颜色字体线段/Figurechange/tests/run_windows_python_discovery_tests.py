import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


APP_VERSION = "2.9.0"
SUPPORTED_VERSIONS = {(3, minor) for minor in range(8, 15)}


FIXTURE_SETUP = r'''import json
import os
import sys
from pathlib import Path


command = sys.argv[1] if len(sys.argv) > 1 else ""
if command == "probe":
    if os.environ.get("FIGURECHANGE_FIXTURE_ALLOW_PROBE") == "1":
        print(os.path.abspath(sys.executable))
        raise SystemExit(0)
    raise SystemExit(10)

if command == "install":
    root = Path(sys.argv[sys.argv.index("--root") + 1])
    (root / "fixture_install.json").write_text(
        json.dumps({"python": os.path.abspath(sys.executable)}) + "\n",
        encoding="utf-8",
    )
    raise SystemExit(0)

raise SystemExit(2)
'''


def write_ascii(path: Path, content: str, newline: str = "\r\n") -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    normalized = content.replace("\r\n", "\n").replace("\r", "\n").replace("\n", newline)
    with path.open("w", encoding="ascii", newline="") as output:
        output.write(normalized)


def run_installer(installer: Path, environment: dict[str, str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [os.environ.get("COMSPEC", "cmd.exe"), "/d", "/c", "call", str(installer)],
        cwd=installer.parent.parent,
        env=environment,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=60,
    )


def isolated_environment(fake_bin: Path, empty_home: Path) -> dict[str, str]:
    environment = os.environ.copy()
    environment.pop("FIGURECHANGE_PYTHON", None)
    system_root = Path(environment.get("SystemRoot", r"C:\Windows"))
    environment.update(
        {
            "FIGURECHANGE_NO_PAUSE": "1",
            "FIGURECHANGE_FIXTURE_ALLOW_PROBE": "0",
            "PYTHONUTF8": "1",
            "PYTHONIOENCODING": "utf-8",
            "PATH": str(fake_bin) + os.pathsep + str(system_root / "System32"),
            "PATHEXT": ".COM;.EXE;.BAT;.CMD",
            "LocalAppData": str(empty_home / "LocalAppData"),
            "ProgramFiles": str(empty_home / "ProgramFiles"),
            "UserProfile": str(empty_home / "UserProfile"),
        }
    )
    return environment


def create_fixture(source_root: Path, temporary_root: Path) -> tuple[Path, Path, Path]:
    package = temporary_root / "Figurechange package with spaces"
    package.mkdir(parents=True)
    installer = package / "Install_Figurechange.cmd"
    shutil.copy2(source_root / "Install_Figurechange.cmd", installer)
    setup = package / "runtime" / "figurechange_setup.py"
    setup.parent.mkdir()
    with setup.open("w", encoding="ascii", newline="\n") as output:
        output.write(FIXTURE_SETUP)

    fake_bin = temporary_root / "fake launcher bin"
    fake_bin.mkdir()
    write_ascii(fake_bin / "reg.cmd", "@exit /b 1\n")
    for command in (
        "python3.14",
        "python3.13",
        "python3.12",
        "python3.11",
        "python3.10",
        "python3.9",
        "python3.8",
        "python3",
        "python",
    ):
        write_ascii(fake_bin / (command + ".cmd"), "@exit /b 1\n")
    return package, installer, fake_bin


def run(source_root: Path) -> dict[str, object]:
    if os.name != "nt":
        return {"ok": True, "version": APP_VERSION, "platform": "non-Windows", "skipped": True}
    if sys.version_info[:2] not in SUPPORTED_VERSIONS:
        raise RuntimeError("The discovery regression requires a supported Python 3.8-3.14 runtime.")

    with tempfile.TemporaryDirectory(prefix="Figurechange Python discovery ") as temporary_name:
        temporary_root = Path(temporary_name)
        package, installer, fake_bin = create_fixture(source_root, temporary_root)
        empty_home = temporary_root / "empty homes"
        empty_home.mkdir()

        write_ascii(fake_bin / "py.cmd", "@echo  -3.9-64\n@exit /b 103\n")
        unsupported_environment = isolated_environment(fake_bin, empty_home)
        unsupported = run_installer(installer, unsupported_environment)
        unsupported_lower = unsupported.stdout.lower()
        if unsupported.returncode != 10:
            raise AssertionError(
                "A Python Launcher diagnostic was accepted as an executable.\n" + unsupported.stdout
            )
        if "python_not_found_or_unsupported" not in unsupported_lower:
            raise AssertionError("The unsupported-only scenario did not return a clear diagnosis.")
        if "python 3.7 and older" not in unsupported_lower:
            raise AssertionError("The unsupported-only scenario did not explain the Python 3.8 minimum.")
        if "selected python:" in unsupported_lower or "9009" in unsupported_lower:
            raise AssertionError("The -3.9-64 launcher diagnostic still reached command execution.")

        target_version = "{0}.{1}".format(*sys.version_info[:2])
        real_python = str(Path(sys.executable).resolve())
        write_ascii(
            fake_bin / "py.cmd",
            """@echo off
if /I "%~1"=="-{target}" (
  "%FIGURECHANGE_FIXTURE_REAL_PYTHON%" "%~2" "%~3"
  exit /b %ERRORLEVEL%
)
echo  -3.9-64
exit /b 103
""".format(target=target_version),
        )
        supported_environment = isolated_environment(fake_bin, empty_home)
        supported_environment["FIGURECHANGE_FIXTURE_ALLOW_PROBE"] = "1"
        supported_environment["FIGURECHANGE_FIXTURE_REAL_PYTHON"] = real_python
        supported = run_installer(installer, supported_environment)
        marker = package / "fixture_install.json"
        if supported.returncode != 0 or not marker.is_file():
            raise AssertionError("A valid Python after launcher diagnostics was not selected.\n" + supported.stdout)
        selected_line = next(
            (line.strip() for line in supported.stdout.splitlines() if line.startswith("Selected Python:")),
            "",
        )
        if real_python.lower() not in selected_line.lower():
            raise AssertionError("The selected interpreter was not the validated executable: " + selected_line)

        return {
            "ok": True,
            "version": APP_VERSION,
            "diagnosticOnly": {
                "launcherOutput": "-3.9-64",
                "installerStatus": unsupported.returncode,
                "clearUnsupportedMessage": True,
                "minimumPythonExplained": "3.8",
                "attemptedInvalidCommand": False,
            },
            "mixedInstallations": {
                "diagnosticVersionsRejected": True,
                "selectedVersion": target_version,
                "selectedPython": real_python,
                "installerStatus": supported.returncode,
                "installInvoked": marker.is_file(),
                "packagePathContainsSpaces": " " in str(package),
            },
        }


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
