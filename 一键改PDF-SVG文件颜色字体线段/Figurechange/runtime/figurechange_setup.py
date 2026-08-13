#!/usr/bin/env python3
"""Create and validate Figurechange's private Python environment."""

from __future__ import print_function

import argparse
import contextlib
import hashlib
import json
import os
import platform
import shutil
import struct
import subprocess
import sys
import sysconfig
import time
from pathlib import Path


APP_VERSION = "2.9.0"
PYMUPDF_LEGACY_VERSION = "1.24.11"
PYMUPDF_MODERN_VERSION = "1.27.2.3"
MIN_PYTHON = (3, 8)
MAX_PYTHON = (3, 14)
VENV_NAME = ".figurechange-venv"
WHEEL_DIR_NAME = "offline_wheels"
SETUP_LOCK_NAME = ".figurechange-setup.lock"
SERVER_LOCK_NAME = ".figurechange-server.lock"
MIN_FREE_DISK_BYTES = 256 * 1024 * 1024
MAX_WINDOWS_ROOT_LENGTH = 180

WHEEL_RECORDS = {
    PYMUPDF_LEGACY_VERSION: {
        "windows-x86_64": (
            "pymupdf-1.24.11-cp38-abi3-win_amd64.whl",
            "745ce77532702d6ddeeecb47306d3669629aa5ff82708318cd652881f493b0ba",
        ),
        "macos-arm64": (
            "pymupdf-1.24.11-cp38-abi3-macosx_11_0_arm64.whl",
            "20c8eb65b855a33411246d6697a3f3166727fe2d8585753cf0db648730104be6",
        ),
    },
    PYMUPDF_MODERN_VERSION: {
        "windows-x86_64": (
            "pymupdf-1.27.2.3-cp310-abi3-win_amd64.whl",
            "d20f68ef15195e073071dbc4ae7455257c7889af7584e39df490c0a92728526e",
        ),
        "macos-arm64": (
            "pymupdf-1.27.2.3-cp310-abi3-macosx_11_0_arm64.whl",
            "660d93cb6da5bbddf11d3982ae27745dd3a9902d9f24cdb69adab83962294b5a",
        ),
    },
}

CORE_FILES = (
    "VERSION.txt",
    "requirements.txt",
    "figure_palette_mapper.html",
    "figure_palette_mapper_server.py",
    "runtime/figurechange_setup.py",
    "runtime/figurechange_control.py",
)

EXIT_CODES = {
    "PYTHON_UNSUPPORTED": 10,
    "PACKAGE_INCOMPLETE": 11,
    "PACKAGE_VERSION_MISMATCH": 12,
    "PACKAGE_NOT_WRITABLE": 13,
    "PLATFORM_UNSUPPORTED": 14,
    "PACKAGE_PATH_UNSUPPORTED": 15,
    "PACKAGE_STORAGE_INSUFFICIENT": 16,
    "OFFLINE_WHEEL_MISSING": 20,
    "OFFLINE_WHEEL_HASH_MISMATCH": 21,
    "VENV_CREATE_FAILED": 30,
    "PIP_BOOTSTRAP_FAILED": 31,
    "OFFLINE_INSTALL_FAILED": 32,
    "RUNTIME_VERIFY_FAILED": 33,
    "ENVIRONMENT_REPAIR_FAILED": 34,
    "SETUP_ALREADY_RUNNING": 35,
    "APP_RUNNING": 36,
    "UNEXPECTED_SETUP_ERROR": 99,
}


class SetupFailure(RuntimeError):
    def __init__(self, code, message, detail=""):
        RuntimeError.__init__(self, message)
        self.code = code
        self.message = message
        self.detail = detail

    @property
    def exit_code(self):
        return EXIT_CODES.get(self.code, EXIT_CODES["UNEXPECTED_SETUP_ERROR"])


class SetupLogger:
    def __init__(self, log_path=None):
        self.log_path = log_path
        self._handle = None
        if log_path is not None:
            try:
                self._handle = open(str(log_path), "a", encoding="utf-8")
            except OSError:
                self._handle = None

    def close(self):
        if self._handle is not None:
            self._handle.close()
            self._handle = None

    def line(self, level, message):
        stamp = time.strftime("%Y-%m-%d %H:%M:%S")
        rendered = "[{0}] [{1}] {2}".format(stamp, level, message)
        try:
            print(rendered, flush=True)
        except UnicodeEncodeError:
            encoding = getattr(sys.stdout, "encoding", None) or "utf-8"
            safe = rendered.encode(encoding, errors="backslashreplace").decode(encoding)
            print(safe, flush=True)
        if self._handle is not None:
            self._handle.write(rendered + "\n")
            self._handle.flush()

    def info(self, message):
        self.line("INFO", message)

    def warning(self, message):
        self.line("WARNING", message)

    def error(self, code, message):
        self.line("ERROR", "{0}: {1}".format(code, message))

    def command_output(self, output):
        if not output:
            return
        for line in output.rstrip().splitlines():
            self.line("TOOL", line)


def config_flag_enabled(value):
    return value not in (None, False, 0, "0", "")


def expected_pymupdf_version(python_version=None):
    version = tuple(python_version or sys.version_info[:2])
    if version < (3, 10):
        return PYMUPDF_LEGACY_VERSION
    return PYMUPDF_MODERN_VERSION


def supported_python_problem(require_setup_modules=True):
    version = sys.version_info[:2]
    if platform.python_implementation() != "CPython":
        return "Only standard GIL-enabled 64-bit CPython is supported."
    if version < MIN_PYTHON or version > MAX_PYTHON:
        return "Python {0}.{1} is outside the supported 3.8-3.14 range.".format(*version)
    if struct.calcsize("P") * 8 != 64:
        return "A 64-bit Python installation is required."
    gil_disabled = sysconfig.get_config_var("Py_GIL_DISABLED")
    abi_flags = str(getattr(sys, "abiflags", "") or "")
    soabi = str(sysconfig.get_config_var("SOABI") or "")
    if (
        config_flag_enabled(gil_disabled)
        or "t" in abi_flags
        or "cpython-{0}{1}t".format(*version) in soabi
        or "cp{0}{1}t".format(*version) in soabi
    ):
        return (
            "Free-threaded Python builds are not supported. "
            "Install the standard GIL-enabled CPython 3.8-3.14 build."
        )
    if config_flag_enabled(sysconfig.get_config_var("Py_DEBUG")) or "d" in abi_flags:
        return "Python debug builds are not supported. Install a standard release build."
    if platform.system() not in ("Windows", "Darwin"):
        return "Figurechange 2.9.0 supports Windows and macOS."
    if require_setup_modules:
        try:
            __import__("venv")
            __import__("ensurepip")
        except ImportError as error:
            return "This Python installation lacks venv or ensurepip: {0}".format(error)
    return ""


def process_is_running(pid):
    try:
        pid = int(pid)
    except (TypeError, ValueError):
        return False
    if pid <= 0:
        return False
    if os.name == "nt":
        try:
            import ctypes

            process_query_limited_information = 0x1000
            handle = ctypes.windll.kernel32.OpenProcess(
                process_query_limited_information, False, pid
            )
            if not handle:
                return False
            ctypes.windll.kernel32.CloseHandle(handle)
            return True
        except (AttributeError, OSError):
            return False
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OSError:
        return False
    return True


def read_process_lock(path):
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError):
        return {}
    return payload if isinstance(payload, dict) else {}


def active_process_lock(path):
    if not path.is_file():
        return {}
    payload = read_process_lock(path)
    if process_is_running(payload.get("pid")):
        return payload
    try:
        path.unlink()
    except OSError:
        pass
    return {}


@contextlib.contextmanager
def setup_lock(root, logger):
    lock_path = root / SETUP_LOCK_NAME
    descriptor = None
    for _attempt in range(2):
        try:
            descriptor = os.open(
                str(lock_path),
                os.O_CREAT | os.O_EXCL | os.O_WRONLY,
                0o600,
            )
            break
        except FileExistsError:
            payload = active_process_lock(lock_path)
            if payload:
                raise SetupFailure(
                    "SETUP_ALREADY_RUNNING",
                    "Another Figurechange setup is already running.",
                    "Process ID: {0}".format(payload.get("pid", "unknown")),
                )
        except OSError as error:
            raise SetupFailure(
                "PACKAGE_NOT_WRITABLE",
                "Figurechange cannot create its setup lock in this folder.",
                str(error),
            )
    if descriptor is None:
        raise SetupFailure(
            "SETUP_ALREADY_RUNNING",
            "Another Figurechange setup is already running.",
        )

    payload = {
        "pid": os.getpid(),
        "started": time.time(),
        "version": APP_VERSION,
        "python": os.path.abspath(sys.executable),
    }
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, ensure_ascii=True)
            handle.write("\n")
        logger.info("Acquired the Figurechange setup lock.")
        yield
    finally:
        current = read_process_lock(lock_path)
        if current.get("pid") == os.getpid():
            try:
                lock_path.unlink()
            except OSError:
                pass


def current_platform_key():
    system = platform.system()
    machine = platform.machine().lower()
    if system == "Windows" and machine in ("amd64", "x86_64"):
        return "windows-x86_64"
    if system == "Darwin" and machine in ("arm64", "aarch64"):
        return "macos-arm64"
    if system == "Darwin" and machine in ("x86_64", "amd64"):
        raise SetupFailure(
            "PLATFORM_UNSUPPORTED",
            "macOS Intel is not supported. Use an Apple Silicon Mac.",
        )
    raise SetupFailure(
        "PLATFORM_UNSUPPORTED",
        "No bundled PyMuPDF wheel matches {0} {1}.".format(system, platform.machine()),
    )


def sha256_file(path):
    digest = hashlib.sha256()
    with open(str(path), "rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def ensure_package_root(root, check_writable, check_wheels):
    root = root.resolve()
    missing = [relative for relative in CORE_FILES if not (root / relative).is_file()]
    if missing:
        raise SetupFailure(
            "PACKAGE_INCOMPLETE",
            "The Figurechange folder is incomplete. Extract the entire ZIP before running it.",
            "Missing: {0}".format(", ".join(missing)),
        )

    version = (root / "VERSION.txt").read_text(encoding="utf-8-sig").strip()
    if version != APP_VERSION:
        raise SetupFailure(
            "PACKAGE_VERSION_MISMATCH",
            "VERSION.txt says {0}, but this installer expects {1}.".format(version, APP_VERSION),
        )

    if check_writable:
        if os.name == "nt" and len(str(root)) > MAX_WINDOWS_ROOT_LENGTH:
            raise SetupFailure(
                "PACKAGE_PATH_UNSUPPORTED",
                "The Figurechange folder path is too long for reliable Windows installation.",
                "Move the Figurechange folder closer to the drive root; current length is {0}.".format(
                    len(str(root))
                ),
            )
        try:
            free_bytes = shutil.disk_usage(str(root)).free
        except OSError:
            free_bytes = None
        if free_bytes is not None and free_bytes < MIN_FREE_DISK_BYTES:
            raise SetupFailure(
                "PACKAGE_STORAGE_INSUFFICIENT",
                "At least 256 MB of free disk space is required for the private runtime.",
                "Available bytes: {0}".format(free_bytes),
            )
        marker = root / ".figurechange-write-test-{0}.tmp".format(os.getpid())
        try:
            marker.write_text("write-test", encoding="ascii")
            marker.unlink()
        except OSError as error:
            try:
                marker.unlink()
            except OSError:
                pass
            raise SetupFailure(
                "PACKAGE_NOT_WRITABLE",
                "Figurechange cannot create its local environment in this folder.",
                str(error),
            )

    if check_wheels:
        verify_wheel_bundle(root)
    return root


def verify_wheel_bundle(root):
    wheel_dir = root / WHEEL_DIR_NAME
    if not wheel_dir.is_dir():
        raise SetupFailure(
            "OFFLINE_WHEEL_MISSING",
            "The offline_wheels folder is missing. Extract the complete release ZIP.",
        )
    for platform_records in WHEEL_RECORDS.values():
        for filename, expected_hash in platform_records.values():
            wheel = wheel_dir / filename
            if not wheel.is_file():
                raise SetupFailure(
                    "OFFLINE_WHEEL_MISSING",
                    "A required offline wheel is missing: {0}".format(filename),
                )
            actual_hash = sha256_file(wheel)
            if actual_hash.lower() != expected_hash.lower():
                raise SetupFailure(
                    "OFFLINE_WHEEL_HASH_MISMATCH",
                    "The offline wheel failed its SHA-256 check: {0}".format(filename),
                    "Expected {0}; got {1}".format(expected_hash, actual_hash),
                )
    current_key = current_platform_key()
    expected_version = expected_pymupdf_version()
    return wheel_dir / WHEEL_RECORDS[expected_version][current_key][0]


def venv_python(venv_dir):
    if os.name == "nt":
        return venv_dir / "Scripts" / "python.exe"
    python3 = venv_dir / "bin" / "python3"
    return python3 if python3.is_file() else venv_dir / "bin" / "python"


def utf8_subprocess_environment():
    environment = os.environ.copy()
    environment["PYTHONUTF8"] = "1"
    environment["PYTHONIOENCODING"] = "utf-8"
    return environment


def run_command(command, logger, failure_code, failure_message):
    logger.info("Running: {0}".format(subprocess.list2cmdline([str(item) for item in command])))
    try:
        completed = subprocess.run(
            [str(item) for item in command],
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=utf8_subprocess_environment(),
            check=False,
        )
    except OSError as error:
        raise SetupFailure(failure_code, failure_message, str(error))
    logger.command_output(completed.stdout)
    if completed.returncode != 0:
        raise SetupFailure(
            failure_code,
            failure_message,
            "Command exited with status {0}.".format(completed.returncode),
        )
    return completed.stdout


def runtime_check_script():
    return (
        "import json,platform,struct,sys,sysconfig,pymupdf;"
        "d=pymupdf.open();"
        "d.new_page(width=20,height=20);"
        "b=d.tobytes();"
        "d.close();"
        "r=pymupdf.open(stream=b,filetype='pdf');"
        "ok=(r.page_count==1);"
        "r.close();"
        "print(json.dumps({'python':platform.python_version(),"
        "'implementation':platform.python_implementation(),"
        "'bits':struct.calcsize('P')*8,"
        "'gilDisabled':sysconfig.get_config_var('Py_GIL_DISABLED') not in (None,False,0,'0',''),"
        "'pyDebug':sysconfig.get_config_var('Py_DEBUG') not in (None,False,0,'0',''),"
        "'abiFlags':getattr(sys,'abiflags',''),"
        "'soabi':sysconfig.get_config_var('SOABI') or '',"
        "'pymupdf':pymupdf.__version__,"
        "'pdfSmokeTest':ok}))"
    )


def verify_python_environment(python_executable, logger=None):
    command = [str(python_executable), "-c", runtime_check_script()]
    try:
        completed = subprocess.run(
            command,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=utf8_subprocess_environment(),
            check=False,
        )
    except OSError as error:
        return False, {"error": str(error)}
    if completed.returncode != 0:
        detail = (completed.stderr or completed.stdout).strip()
        return False, {"error": detail or "Runtime check failed."}
    try:
        payload = json.loads(completed.stdout.strip().splitlines()[-1])
    except (ValueError, IndexError) as error:
        return False, {"error": "Invalid runtime check output: {0}".format(error)}
    try:
        payload_python = tuple(int(part) for part in payload["python"].split(".")[:2])
    except (KeyError, TypeError, ValueError):
        payload_python = (0, 0)
    expected_version = expected_pymupdf_version(payload_python)
    valid = (
        payload.get("implementation") == "CPython"
        and MIN_PYTHON <= payload_python <= MAX_PYTHON
        and payload.get("bits") == 64
        and payload.get("gilDisabled") is False
        and payload.get("pyDebug") is False
        and "t" not in str(payload.get("abiFlags") or "")
        and payload.get("pymupdf") == expected_version
        and payload.get("pdfSmokeTest") is True
    )
    if logger is not None and not valid:
        logger.warning("Existing environment validation failed: {0}".format(json.dumps(payload)))
    return valid, payload


def safe_remove_tree(path):
    if path.exists():
        shutil.rmtree(str(path))


def install_environment(root, logger):
    problem = supported_python_problem(require_setup_modules=True)
    if problem:
        raise SetupFailure("PYTHON_UNSUPPORTED", problem)

    root = ensure_package_root(root, check_writable=True, check_wheels=True)
    venv_dir = root / VENV_NAME
    python_executable = venv_python(venv_dir)

    if python_executable.is_file():
        valid, payload = verify_python_environment(python_executable, logger=logger)
        if valid:
            logger.info(
                "Existing Figurechange environment is ready: Python {0}, PyMuPDF {1}.".format(
                    payload["python"], payload["pymupdf"]
                )
            )
            return payload

    backup_dir = None
    if venv_dir.exists():
        running = active_process_lock(root / SERVER_LOCK_NAME)
        if running:
            raise SetupFailure(
                "APP_RUNNING",
                "Close Figurechange before repairing its private Python environment.",
                "Server process ID: {0}".format(running.get("pid", "unknown")),
            )
        backup_dir = root / "{0}.previous-{1}".format(VENV_NAME, time.strftime("%Y%m%d-%H%M%S"))
        try:
            venv_dir.rename(backup_dir)
            logger.info("Moved the old local environment to {0}.".format(backup_dir.name))
        except OSError as error:
            raise SetupFailure(
                "ENVIRONMENT_REPAIR_FAILED",
                "The existing Figurechange environment could not be prepared for repair.",
                str(error),
            )

    try:
        logger.info(
            "Creating {0} with {1} {2}.".format(
                VENV_NAME, platform.python_implementation(), platform.python_version()
            )
        )
        try:
            import venv

            venv.EnvBuilder(with_pip=True, clear=False).create(str(venv_dir))
        except Exception as error:
            raise SetupFailure(
                "VENV_CREATE_FAILED",
                "The local Figurechange Python environment could not be created.",
                str(error),
            )

        python_executable = venv_python(venv_dir)
        if not python_executable.is_file():
            raise SetupFailure(
                "VENV_CREATE_FAILED",
                "The virtual environment was created without a Python executable.",
            )

        pip_check = subprocess.run(
            [str(python_executable), "-m", "pip", "--version"],
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=utf8_subprocess_environment(),
            check=False,
        )
        if pip_check.returncode != 0:
            logger.warning("pip is missing inside the new environment; running offline ensurepip.")
            run_command(
                [str(python_executable), "-m", "ensurepip", "--upgrade"],
                logger,
                "PIP_BOOTSTRAP_FAILED",
                "pip could not be bootstrapped with Python's offline ensurepip module.",
            )

        install_command = [
            str(python_executable),
            "-m",
            "pip",
            "install",
            "--disable-pip-version-check",
            "--no-input",
            "--no-index",
            "--no-cache-dir",
            "--only-binary=:all:",
            "--require-hashes",
            "--find-links",
            str(root / WHEEL_DIR_NAME),
            "-r",
            str(root / "requirements.txt"),
        ]
        run_command(
            install_command,
            logger,
            "OFFLINE_INSTALL_FAILED",
            "PyMuPDF could not be installed from the bundled offline wheel.",
        )

        valid, payload = verify_python_environment(python_executable, logger=logger)
        if not valid:
            raise SetupFailure(
                "RUNTIME_VERIFY_FAILED",
                "The new environment failed the PyMuPDF PDF smoke test.",
                json.dumps(payload, ensure_ascii=False),
            )

        if backup_dir is not None:
            safe_remove_tree(backup_dir)
        logger.info(
            "Figurechange PDF runtime is ready: Python {0}, PyMuPDF {1}.".format(
                payload["python"], payload["pymupdf"]
            )
        )
        return payload
    except Exception:
        try:
            safe_remove_tree(venv_dir)
            if backup_dir is not None and backup_dir.exists():
                backup_dir.rename(venv_dir)
                logger.warning("The previous local environment was restored.")
        except OSError as restore_error:
            logger.error("ENVIRONMENT_REPAIR_FAILED", str(restore_error))
        raise


def verify_current(root):
    problem = supported_python_problem(require_setup_modules=False)
    if problem:
        raise SetupFailure("PYTHON_UNSUPPORTED", problem)
    if root is not None:
        ensure_package_root(root, check_writable=False, check_wheels=False)
    try:
        import pymupdf
    except ImportError as error:
        raise SetupFailure(
            "RUNTIME_VERIFY_FAILED",
            "PyMuPDF is not installed in the selected Figurechange environment.",
            str(error),
        )
    required_version = expected_pymupdf_version()
    if getattr(pymupdf, "__version__", "") != required_version:
        raise SetupFailure(
            "RUNTIME_VERIFY_FAILED",
            "PyMuPDF {0} is required; found {1}.".format(
                required_version, getattr(pymupdf, "__version__", "unknown")
            ),
        )
    try:
        document = pymupdf.open()
        document.new_page(width=20, height=20)
        payload = document.tobytes()
        document.close()
        reopened = pymupdf.open(stream=payload, filetype="pdf")
        page_count = reopened.page_count
        reopened.close()
    except Exception as error:
        raise SetupFailure(
            "RUNTIME_VERIFY_FAILED",
            "PyMuPDF failed the local PDF smoke test.",
            str(error),
        )
    if page_count != 1:
        raise SetupFailure("RUNTIME_VERIFY_FAILED", "The local PDF smoke test returned an invalid PDF.")
    return {
        "version": APP_VERSION,
        "python": platform.python_version(),
        "implementation": platform.python_implementation(),
        "bits": struct.calcsize("P") * 8,
        "gilDisabled": config_flag_enabled(sysconfig.get_config_var("Py_GIL_DISABLED")),
        "pyDebug": config_flag_enabled(sysconfig.get_config_var("Py_DEBUG")),
        "abiFlags": str(getattr(sys, "abiflags", "") or ""),
        "soabi": str(sysconfig.get_config_var("SOABI") or ""),
        "pymupdf": pymupdf.__version__,
        "platform": platform.platform(),
        "pdfSmokeTest": True,
    }


def command_probe():
    problem = supported_python_problem(require_setup_modules=True)
    if problem:
        return EXIT_CODES["PYTHON_UNSUPPORTED"]
    print(os.path.abspath(sys.executable))
    return 0


def command_install(root):
    root = Path(root).resolve()
    logger = SetupLogger(root / "figurechange_install.log")
    logger.info("=" * 68)
    logger.info("Figurechange {0} offline runtime setup started.".format(APP_VERSION))
    logger.info("Package folder: {0}".format(root))
    logger.info(
        "Base interpreter: {0} ({1} {2}, {3}-bit).".format(
            sys.executable,
            platform.python_implementation(),
            platform.python_version(),
            struct.calcsize("P") * 8,
        )
    )
    try:
        with setup_lock(root, logger):
            payload = install_environment(root, logger)
        logger.info("SETUP_COMPLETE: {0}".format(json.dumps(payload, ensure_ascii=False)))
        return 0
    except SetupFailure as error:
        logger.error(error.code, error.message)
        if error.detail:
            logger.error(error.code, error.detail)
        return error.exit_code
    except Exception as error:
        logger.error("UNEXPECTED_SETUP_ERROR", repr(error))
        return EXIT_CODES["UNEXPECTED_SETUP_ERROR"]
    finally:
        logger.close()


def command_verify(root, json_output):
    try:
        payload = verify_current(Path(root).resolve() if root else None)
    except SetupFailure as error:
        print("{0}: {1}".format(error.code, error.message), file=sys.stderr)
        if error.detail:
            print(error.detail, file=sys.stderr)
        return error.exit_code
    if json_output:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print(
            "Figurechange {0} runtime OK: Python {1}, PyMuPDF {2}.".format(
                payload["version"], payload["python"], payload["pymupdf"]
            )
        )
    return 0


def build_parser():
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command")
    subparsers.required = True

    subparsers.add_parser("probe", help="Print sys.executable only when this Python is supported.")

    install_parser = subparsers.add_parser("install", help="Create the private offline runtime.")
    install_parser.add_argument("--root", required=True)

    verify_parser = subparsers.add_parser("verify", help="Verify the current runtime.")
    verify_parser.add_argument("--root")
    verify_parser.add_argument("--json", action="store_true")
    return parser


def main(argv=None):
    args = build_parser().parse_args(argv)
    if args.command == "probe":
        return command_probe()
    if args.command == "install":
        return command_install(args.root)
    if args.command == "verify":
        return command_verify(args.root, args.json)
    return EXIT_CODES["UNEXPECTED_SETUP_ERROR"]


if __name__ == "__main__":
    raise SystemExit(main())
