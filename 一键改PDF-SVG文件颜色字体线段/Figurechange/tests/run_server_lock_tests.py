from __future__ import annotations

import argparse
import hashlib
import json
import os
import signal
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path


APP_VERSION = "2.9.0"
LOCK_NAME = ".figurechange-server.lock"


def free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def hostile_proxy_environment() -> dict[str, str]:
    environment = os.environ.copy()
    environment["HTTP_PROXY"] = "http://127.0.0.1:9"
    environment["HTTPS_PROXY"] = "http://127.0.0.1:9"
    environment["NO_PROXY"] = ""
    environment["no_proxy"] = ""
    return environment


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


def server_command(root: Path, runtime_root: Path, port: int) -> list[str]:
    return [
        sys.executable,
        str(root / "figure_palette_mapper_server.py"),
        "--root",
        str(runtime_root),
        "--port",
        str(port),
        "--no-browser",
    ]


def start_server(root: Path, runtime_root: Path, port: int) -> subprocess.Popen[str]:
    creation_flags = subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP if os.name == "nt" else 0
    return subprocess.Popen(
        server_command(root, runtime_root, port),
        cwd=root,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
        creationflags=creation_flags,
        start_new_session=os.name != "nt",
    )


def health_on_port(port: int) -> dict[str, object] | None:
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/health", timeout=0.4) as response:
            payload = json.loads(response.read().decode("utf-8"))
        if payload.get("version") == APP_VERSION:
            return payload
    except (OSError, ValueError, urllib.error.URLError):
        pass
    return None


def wait_for_health(
    start_port: int,
    processes: list[subprocess.Popen[str]],
    lock_path: Path,
) -> tuple[int, dict[str, object]]:
    for _attempt in range(120):
        for process in processes:
            if process.poll() not in (None, 0):
                stdout, stderr = process.communicate(timeout=2)
                raise RuntimeError(
                    f"Server process {process.pid} failed with {process.returncode}\n{stdout}\n{stderr}"
                )
        try:
            lock_payload = json.loads(lock_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            lock_payload = {}
        for port in range(start_port, min(65535, start_port + 19) + 1):
            payload = health_on_port(port)
            if (
                payload
                and payload.get("serverPid") == lock_payload.get("pid")
                and payload.get("instanceId") == lock_payload.get("instanceId")
            ):
                return port, payload
        time.sleep(0.05)
    raise RuntimeError("Timed out waiting for the Figurechange health endpoint")


def output_without_traceback(process: subprocess.Popen[str]) -> tuple[str, str]:
    stdout, stderr = process.communicate(timeout=5)
    if "Traceback" in stdout or "Traceback" in stderr:
        raise AssertionError(f"Unexpected startup traceback\n{stdout}\n{stderr}")
    return stdout, stderr


def run(root: Path) -> dict[str, object]:
    editor_source = root / "figure_palette_mapper.html"
    with tempfile.TemporaryDirectory(prefix="figurechange-server-lock-") as temporary:
        runtime_root = Path(temporary)
        shutil.copy2(editor_source, runtime_root / editor_source.name)
        editor_hash = hashlib.sha256((runtime_root / editor_source.name).read_bytes()).hexdigest()
        lock_path = runtime_root / LOCK_NAME

        stale_payload = {
            "pid": os.getpid(),
            "port": 1,
            "version": APP_VERSION,
            "editorSha256": editor_hash,
            "instanceId": "stale-pid-reuse-fixture",
            "started": 1,
        }
        lock_path.write_text(json.dumps(stale_payload), encoding="utf-8")
        stale_port = free_port()
        stale_server = start_server(root, runtime_root, stale_port)
        try:
            _port, stale_health = wait_for_health(stale_port, [stale_server], lock_path)
            recovered_lock = json.loads(lock_path.read_text(encoding="utf-8"))
            if stale_health.get("serverPid") != recovered_lock.get("pid"):
                raise AssertionError(f"Stale lock recovery selected the wrong process: {stale_health}")
            if recovered_lock.get("instanceId") == stale_payload["instanceId"]:
                raise AssertionError("The stale instance ID was not replaced")
        finally:
            stop_process_tree(stale_server)
            output_without_traceback(stale_server)
            lock_path.unlink(missing_ok=True)

        lock_path.write_text("{invalid-json", encoding="utf-8")
        malformed_port = free_port()
        malformed_server = start_server(root, runtime_root, malformed_port)
        try:
            _port, malformed_health = wait_for_health(malformed_port, [malformed_server], lock_path)
            malformed_lock = json.loads(lock_path.read_text(encoding="utf-8"))
            if malformed_health.get("serverPid") != malformed_lock.get("pid"):
                raise AssertionError("Malformed lock recovery did not start a valid server")
        finally:
            stop_process_tree(malformed_server)
            output_without_traceback(malformed_server)
            lock_path.unlink(missing_ok=True)

        race_port = free_port()
        first = start_server(root, runtime_root, race_port)
        second = start_server(root, runtime_root, race_port)
        race_processes = [first, second]
        try:
            _port, race_health = wait_for_health(race_port, race_processes, lock_path)
            deadline = time.monotonic() + 8
            while time.monotonic() < deadline and sum(process.poll() is None for process in race_processes) > 1:
                time.sleep(0.05)
            running = [process for process in race_processes if process.poll() is None]
            exited = [process for process in race_processes if process.poll() is not None]
            if len(running) != 1 or len(exited) != 1:
                raise AssertionError(
                    f"Simultaneous launch did not converge to one server: "
                    f"{[(process.pid, process.poll()) for process in race_processes]}"
                )
            if exited[0].returncode != 0:
                stdout, stderr = exited[0].communicate(timeout=2)
                raise AssertionError(f"Duplicate launcher failed\n{stdout}\n{stderr}")
            output_without_traceback(exited[0])

            duplicate = subprocess.run(
                server_command(root, runtime_root, free_port()),
                cwd=root,
                env=hostile_proxy_environment(),
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=15,
            )
            if duplicate.returncode != 0 or "Traceback" in duplicate.stdout or "Traceback" in duplicate.stderr:
                raise AssertionError(
                    f"Healthy instance reuse failed with {duplicate.returncode}\n"
                    f"{duplicate.stdout}\n{duplicate.stderr}"
                )
            lock_payload = json.loads(lock_path.read_text(encoding="utf-8"))
            if (
                race_health.get("serverPid") != lock_payload.get("pid")
                or race_health.get("instanceId") != lock_payload.get("instanceId")
            ):
                raise AssertionError("Server lock identity does not match the health endpoint")
        finally:
            for process in race_processes:
                stop_process_tree(process)
            lock_path.unlink(missing_ok=True)

    return {
        "version": APP_VERSION,
        "staleLivePidRecovered": True,
        "malformedLockRecovered": True,
        "simultaneousLaunches": 2,
        "runningInstancesAfterRace": 1,
        "duplicateLaunchStatus": duplicate.returncode,
        "duplicateReuseWithBrokenProxy": duplicate.returncode == 0,
        "healthPidAndInstanceMatched": True,
        "tracebacks": 0,
    }


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    try:
        result = run(args.root.resolve())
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
