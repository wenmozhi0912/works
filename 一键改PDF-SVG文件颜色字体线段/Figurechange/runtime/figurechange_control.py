#!/usr/bin/env python3
"""Control a background Figurechange service without a console window."""

from __future__ import annotations

import argparse
import http.client
import json
import os
import signal
import sys
import time
from pathlib import Path


APP_VERSION = "2.9.0"
SERVER_MARKER = "figure-palette-mapper-pdf-v2"
SERVER_LOCK_NAME = ".figurechange-server.lock"


def read_json(path: Path) -> dict[str, object]:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError):
        return {}
    return payload if isinstance(payload, dict) else {}


def lock_identity(payload: dict[str, object]) -> tuple[object, ...]:
    return (
        payload.get("pid"),
        payload.get("port"),
        payload.get("version"),
        payload.get("editorSha256"),
        payload.get("instanceId"),
        payload.get("started"),
    )


def remove_lock_if_matches(path: Path, expected: dict[str, object]) -> None:
    current = read_json(path)
    if current and lock_identity(current) != lock_identity(expected):
        return
    try:
        path.unlink()
    except OSError:
        pass


def health_for_lock(payload: dict[str, object]) -> tuple[str, dict[str, object]] | None:
    try:
        port = int(payload.get("port", 0))
        pid = int(payload.get("pid", 0))
    except (TypeError, ValueError):
        return None
    instance_id = str(payload.get("instanceId") or "")
    if not (1 <= port <= 65535) or pid <= 0 or not instance_id:
        return None
    base = f"http://127.0.0.1:{port}"
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=1.5)
    try:
        connection.request(
            "GET",
            "/api/health",
            headers={"Host": f"127.0.0.1:{port}", "Connection": "close"},
        )
        response = connection.getresponse()
        if response.status != 200:
            return None
        health = json.loads(response.read().decode("utf-8"))
    except (OSError, ValueError, http.client.HTTPException):
        return None
    finally:
        connection.close()
    if (
        health.get("service") != SERVER_MARKER
        or health.get("serverPid") != pid
        or health.get("instanceId") != instance_id
    ):
        return None
    return base, health


def terminate_verified_process(pid: int) -> None:
    if os.name == "nt":
        import ctypes

        process_terminate = 0x0001
        handle = ctypes.windll.kernel32.OpenProcess(process_terminate, False, pid)
        if not handle:
            raise OSError(f"Could not open Figurechange process {pid} for termination")
        try:
            if not ctypes.windll.kernel32.TerminateProcess(handle, 0):
                raise OSError(f"Could not terminate Figurechange process {pid}")
        finally:
            ctypes.windll.kernel32.CloseHandle(handle)
        return
    os.kill(pid, signal.SIGTERM)


def stop_service(root: Path) -> dict[str, object]:
    lock_path = root / SERVER_LOCK_NAME
    lock = read_json(lock_path)
    if not lock:
        remove_lock_if_matches(lock_path, lock)
        return {"ok": True, "status": "already-stopped"}

    matched = health_for_lock(lock)
    if matched is None:
        remove_lock_if_matches(lock_path, lock)
        return {"ok": True, "status": "stale-lock-removed"}

    base, health = matched
    graceful = False
    connection = http.client.HTTPConnection("127.0.0.1", int(lock["port"]), timeout=3)
    try:
        connection.request(
            "POST",
            "/api/shutdown",
            body=b"{}",
            headers={
                "Host": f"127.0.0.1:{int(lock['port'])}",
                "Connection": "close",
                "Content-Type": "application/json",
                "Content-Length": "2",
                "X-Figurechange-Token": str(health.get("token") or ""),
            },
        )
        graceful = connection.getresponse().status == 200
    except (OSError, http.client.HTTPException):
        pass
    finally:
        connection.close()

    pid = int(lock["pid"])
    if not graceful:
        terminate_verified_process(pid)

    deadline = time.monotonic() + 6
    while time.monotonic() < deadline:
        if not lock_path.exists() or health_for_lock(lock) is None:
            remove_lock_if_matches(lock_path, lock)
            return {
                "ok": True,
                "status": "stopped",
                "graceful": graceful,
                "pid": pid,
            }
        time.sleep(0.1)
    raise RuntimeError("Figurechange did not stop within 6 seconds")


def configure_log(path: Path | None) -> None:
    if path is None:
        return
    path = path.expanduser().resolve()
    path.parent.mkdir(parents=True, exist_ok=True)
    handle = open(path, "a", encoding="utf-8", buffering=1)
    sys.stdout = handle
    sys.stderr = handle


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("stop",))
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--log-file", type=Path)
    args = parser.parse_args()
    configure_log(args.log_file)
    try:
        result = stop_service(args.root.resolve())
    except Exception as error:
        print(
            json.dumps(
                {"ok": False, "version": APP_VERSION, "error": str(error)},
                ensure_ascii=False,
            ),
            flush=True,
        )
        return 1
    print(json.dumps({"version": APP_VERSION, **result}, ensure_ascii=False), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
