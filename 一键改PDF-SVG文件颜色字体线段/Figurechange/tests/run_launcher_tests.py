from __future__ import annotations

import argparse
import json
import os
import signal
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path


def free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def stop_process_tree(process: subprocess.Popen[str]) -> None:
    if process.poll() is not None:
        return
    if os.name == "nt":
        subprocess.run(
            ["taskkill.exe", "/PID", str(process.pid), "/T", "/F"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
        )
    else:
        os.killpg(process.pid, signal.SIGTERM)
    try:
        process.wait(timeout=5)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait(timeout=3)


def run(root: Path) -> dict[str, object]:
    port = free_port()
    env = os.environ.copy()
    env["FIGURECHANGE_NO_PAUSE"] = "1"
    env["FIGURECHANGE_PYTHON"] = sys.executable
    env["PYTHONUTF8"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    if os.name == "nt":
        launcher = root / "Start_Figurechange.cmd"
        command = [
            "cmd.exe",
            "/d",
            "/c",
            "call",
            str(launcher),
            "--no-browser",
            "--port",
            str(port),
        ]
        creation_flags = subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP
        start_new_session = False
    else:
        launcher = root / "Start_Figurechange_macOS.command"
        command = [
            "/bin/sh",
            str(launcher),
            "--no-browser",
            "--port",
            str(port),
        ]
        creation_flags = 0
        start_new_session = True

    process = subprocess.Popen(
        command,
        cwd=root,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
        creationflags=creation_flags,
        start_new_session=start_new_session,
    )
    result = None
    console_output = ""
    try:
        health = None
        for _attempt in range(100):
            if process.poll() is not None:
                output = process.communicate(timeout=2)[0]
                raise RuntimeError(f"Launcher exited before health check\n{output}")
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/health", timeout=2) as response:
                    if response.status == 200:
                        health = json.loads(response.read())
                        break
            except (OSError, urllib.error.URLError):
                pass
            time.sleep(0.1)
        if health is None:
            raise RuntimeError("Launcher health check timed out")
        if health.get("service") != "figure-palette-mapper-pdf-v2":
            raise AssertionError(f"Unexpected service marker: {health}")
        if health.get("version") != "2.9.0":
            raise AssertionError(f"Unexpected service version: {health}")
        if health.get("pymupdfWorkerCount") != 1:
            raise AssertionError(f"PyMuPDF worker isolation is not active: {health}")
        if not isinstance(health.get("serverPid"), int) or len(str(health.get("instanceId") or "")) < 16:
            raise AssertionError(f"Server lock identity is missing: {health}")
        result = {
            "launcher": launcher.name,
            "service": health["service"],
            "version": health["version"],
            "portAllocated": True,
            "sessionTokenPresent": len(str(health.get("token") or "")) >= 24,
            "pymupdfWorkerCount": health.get("pymupdfWorkerCount"),
            "chromiumAvailable": health.get("chromiumAvailable"),
            "serverPidPresent": True,
            "instanceIdPresent": True,
        }
    finally:
        stop_process_tree(process)
        if process.stdout is not None:
            console_output = process.stdout.read()
        (root / ".figurechange-server.lock").unlink(missing_ok=True)
    expected_url = f"Palette mapper: http://localhost:{port}/figure_palette_mapper.html?token="
    console_output_visible = (
        f"Starting Figurechange 2.9.0" in console_output
        and expected_url in console_output
    )
    log_path = root / "figurechange_start.log"
    log_text = log_path.read_text(encoding="utf-8", errors="replace") if log_path.is_file() else ""
    log_output_written = (
        "Figurechange 2.9.0 local service starting." in log_text
        and expected_url in log_text
    )
    if not console_output_visible or not log_output_written:
        raise AssertionError(
            "Visible launcher output was not mirrored correctly: "
            f"console={console_output_visible}, log={log_output_written}"
        )
    result["consoleOutputVisible"] = console_output_visible
    result["logOutputWritten"] = log_output_written
    return result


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
