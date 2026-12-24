"""A small approval page, served only to this computer. Nothing is sent to customers."""
from __future__ import annotations

import datetime
import json
from dataclasses import asdict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib.resources import files

from .core import Ask, Field, extract, reply

LIMIT = 200_000


def make_server(ask: Ask, fields: list[Field], out: str, port: int) -> ThreadingHTTPServer:
    page = files("askback").joinpath("page.html").read_bytes()

    class Handler(BaseHTTPRequestHandler):
        def answer(self, code: int, body: bytes, kind: str = "application/json") -> None:
            self.send_response(code)
            self.send_header("Content-Type", kind + "; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Security-Policy", "default-src 'self' 'unsafe-inline'; frame-ancestors 'none'")
            self.end_headers()
            self.wfile.write(body)

        def local(self) -> bool:
            """Refuse other websites that try to reach this page through the browser."""
            port = self.server.server_address[1]
            hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}
            origin = self.headers.get("Origin")
            return self.headers.get("Host") in hosts and (origin is None or origin.removeprefix("http://") in hosts)

        def do_GET(self) -> None:
            if not self.local():
                return self.answer(403, b"{}")
            if self.path != "/":
                return self.answer(404, b"{}")
            self.answer(200, page, "text/html")

        def do_POST(self) -> None:
            if not self.local() or self.headers.get("Content-Type") != "application/json":
                return self.answer(403, b"{}")
            try:
                size = int(self.headers.get("Content-Length", 0))
                if not 0 < size <= LIMIT:
                    raise ValueError("the message is too long")
                data = json.loads(self.rfile.read(size))
                if not isinstance(data, dict):
                    raise ValueError("expected an object")
                if self.path == "/read":
                    found = extract(ask, str(data.get("message", "")), fields)
                    result = {"findings": [asdict(x) for x in found], "reply": reply(found, fields)}
                elif self.path == "/approve":
                    if not str(data.get("reply", "")).strip():
                        raise ValueError("the reply is empty")
                    row = {"approved_at": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
                           "message": data.get("message"), "findings": data.get("findings"),
                           "draft": data.get("draft"), "reply": data["reply"]}
                    with open(out, "a", encoding="utf-8") as f:
                        f.write(json.dumps(row, ensure_ascii=False) + "\n")
                    result = {"saved": out}
                else:
                    return self.answer(404, b"{}")
                self.answer(200, json.dumps(result).encode())
            except (ValueError, OSError) as e:
                self.answer(400, json.dumps({"error": str(e)}).encode())

        def log_message(self, *args) -> None:
            pass

    return ThreadingHTTPServer(("127.0.0.1", port), Handler)
