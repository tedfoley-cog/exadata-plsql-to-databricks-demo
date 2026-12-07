"""Workbench server: serves the built UI + published data, stores decisions, and runs the harness on request."""
from __future__ import annotations

import io
import json
import mimetypes
import threading
import time
from contextlib import redirect_stderr, redirect_stdout
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlparse

from .config import Settings, load_settings
from .repositories.decisions import DecisionRepository, ValidationError, validate


class RunState:
    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.state: dict[str, Any] = {"status": "idle", "startedAt": None, "finishedAt": None, "exitCode": None, "log": ""}

    def snapshot(self) -> dict[str, Any]:
        with self.lock:
            return dict(self.state)


def _run_harness(run: RunState, command: str) -> None:
    from .__main__ import main

    buf = io.StringIO()
    code = 1
    try:
        with redirect_stdout(buf), redirect_stderr(buf):
            code = main([command])
    except Exception as exc:  # surfaced in the UI log
        buf.write(f"\nERROR: {exc!r}\n")
    with run.lock:
        run.state.update(status="finished", finishedAt=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), exitCode=code,
                         log="\n".join(line for line in buf.getvalue().splitlines() if " WARN " not in line)[-8000:])


def make_handler(settings: Settings, dist: Path, repo: DecisionRepository, run: RunState):
    def flagged_assets() -> set[str]:
        inv_path = settings.workbench_data_dir / "inventory.json"
        if not inv_path.exists():
            return set()
        inv = json.loads(inv_path.read_text(encoding="utf-8"))
        return {item["key"] for item in inv.get("reviewQueue", [])}

    class Handler(BaseHTTPRequestHandler):
        timeout = 15

        def end_headers(self) -> None:
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("Content-Security-Policy", "frame-ancestors 'none'")
            super().end_headers()

        server_version = "KCVWorkbench/1.0"

        def log_message(self, fmt: str, *args: Any) -> None:  # quiet
            pass

        def _json(self, obj: Any, status: int = 200) -> None:
            body = json.dumps(obj, default=str).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _body(self) -> dict[str, Any]:
            length = int(self.headers.get("Content-Length") or 0)
            if not 0 <= length <= 64_000:
                raise ValidationError({"body": "Request too large."})
            try:
                data = json.loads(self.rfile.read(length) or b"{}")
            except json.JSONDecodeError as exc:
                raise ValidationError({"body": "Invalid JSON."}) from exc
            if not isinstance(data, dict):
                raise ValidationError({"body": "Expected a JSON object."})
            return data

        def _file(self, path: Path) -> None:
            body = path.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", mimetypes.guess_type(path.name)[0] or "application/octet-stream")
            self.send_header("Cache-Control", "no-store" if path.suffix in (".json", ".html") else "max-age=3600")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self) -> None:  # noqa: N802
            path = unquote(urlparse(self.path).path)
            if path == "/api/decisions":
                return self._json(repo.list())
            if path == "/api/run":
                return self._json(run.snapshot())
            if path == "/api/health":
                return self._json({"ok": True})
            if path.startswith("/data/"):
                target = (settings.workbench_data_dir / path.removeprefix("/data/")).resolve()
                if target.is_relative_to(settings.workbench_data_dir.resolve()) and target.is_file():
                    return self._file(target)
                return self._json({"error": "not found"}, 404)
            target = (dist / path.lstrip("/")).resolve()
            if path != "/" and target.is_relative_to(dist.resolve()) and target.is_file():
                return self._file(target)
            index = dist / "index.html"
            if index.exists():
                return self._file(index)
            return self._json({"error": "UI not built; run `make workbench`"}, 503)

        def _cross_origin(self) -> bool:
            origin = self.headers.get("Origin")
            if origin and urlparse(origin).netloc != self.headers.get("Host"):
                self._json({"error": "Cross-origin requests are not allowed."}, HTTPStatus.FORBIDDEN)
                return True
            return False

        def do_POST(self) -> None:  # noqa: N802
            if self._cross_origin():
                return
            if not (self.headers.get("Content-Type") or "").startswith("application/json"):
                return self._json({"error": "Content-Type must be application/json."}, HTTPStatus.UNSUPPORTED_MEDIA_TYPE)
            path = urlparse(self.path).path
            try:
                if path == "/api/decisions":
                    decision = validate(self._body(), settings.run_date, flagged_assets())
                    return self._json(repo.upsert(decision), 201)
                if path == "/api/run":
                    command = self._body().get("command", "all")
                    if command not in ("all", "reconcile", "inventory"):
                        raise ValidationError({"command": "Unsupported command."})
                    with run.lock:
                        if run.state["status"] == "running":
                            return self._json({"error": "A run is already in progress."}, HTTPStatus.CONFLICT)
                        run.state.update(status="running", command=command, startedAt=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                                         finishedAt=None, exitCode=None, log="")
                    threading.Thread(target=_run_harness, args=(run, command), daemon=True).start()
                    return self._json(run.snapshot(), 202)
            except ValidationError as exc:
                return self._json({"errors": exc.errors}, 422)
            return self._json({"error": "not found"}, 404)

        def do_DELETE(self) -> None:  # noqa: N802
            if self._cross_origin():
                return
            path = unquote(urlparse(self.path).path)
            if path.startswith("/api/decisions/"):
                ok = repo.delete(path.removeprefix("/api/decisions/"))
                return self._json({"deleted": ok}, 200 if ok else 404)
            return self._json({"error": "not found"}, 404)

    return Handler


def serve(host: str, port: int) -> None:
    settings = load_settings()
    dist = settings.repo_root / "workbench" / "dist"
    repo = DecisionRepository(settings.reports_dir / "decisions.json")
    httpd = ThreadingHTTPServer((host, port), make_handler(settings, dist, repo, RunState()))
    print(f"Migration workbench on http://{host}:{port}  (data: {settings.workbench_data_dir})", flush=True)
    httpd.serve_forever()
