"""HTTP JSON API — for lightweight agents that cannot speak MCP but can
make HTTP requests (or for remote agents on the same machine/LAN)."""

from __future__ import annotations

import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from handson import __version__, config, tools

MAX_BODY = 1_000_000


def make_handler():
    class Handler(BaseHTTPRequestHandler):
        server_version = f"handson/{__version__}"

        def _send_json(self, code: int, payload) -> None:
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _read_json(self) -> dict:
            length = int(self.headers.get("Content-Length") or 0)
            if length <= 0 or length > MAX_BODY:
                return {}
            return json.loads(self.rfile.read(length).decode("utf-8"))

        def _authorized(self, qs: dict | None = None) -> bool:
            token = config.http_token()
            if not token:
                return True
            auth = self.headers.get("Authorization", "")
            if auth == f"Bearer {token}":
                return True
            if qs and qs.get("token", [""])[0] == token:
                return True
            return False

        def _deny(self) -> None:
            self._send_json(401, {"ok": False, "error": "unauthorized"})

        def do_GET(self) -> None:  # noqa: N802
            url = urlparse(self.path)
            if url.path == "/health":
                self._send_json(200, {"ok": True, "handson": __version__})
                return
            qs = parse_qs(url.query)
            if not self._authorized(qs):
                self._deny()
                return
            if url.path == "/tools":
                self._send_json(
                    200,
                    {
                        "tools": [
                            {
                                "name": s.name,
                                "description": s.description,
                                "parameters": s.parameters,
                            }
                            for s in tools.TOOLS.values()
                        ]
                    },
                )
            elif url.path == "/call":
                qs = parse_qs(url.query)
                name = qs.get("tool", [""])[0]
                args_raw = qs.get("args", ["{}"])[0]
                try:
                    args = json.loads(args_raw)
                    result = tools.call_tool(name, args)
                    self._send_json(200, {"ok": True, "result": result})
                except Exception as exc:
                    self._send_json(400, {"ok": False, "error": str(exc)})
            else:
                self._send_json(404, {"ok": False, "error": "not found"})

        def do_POST(self) -> None:  # noqa: N802
            url = urlparse(self.path)
            if url.path == "/call" and not self._authorized():
                self._deny()
                return
            if url.path == "/call":
                try:
                    body = self._read_json()
                    result = tools.call_tool(body.get("tool", ""), body.get("arguments") or body.get("args"))
                    self._send_json(200, {"ok": True, "result": result})
                except Exception as exc:
                    self._send_json(400, {"ok": False, "error": str(exc)})
            else:
                self._send_json(404, {"ok": False, "error": "not found"})

        def log_message(self, fmt, *args) -> None:  # quieter logs
            pass

    return Handler


def create_server(host: str = "127.0.0.1", port: int = 8770) -> ThreadingHTTPServer:
    return ThreadingHTTPServer((host, port), make_handler())


def serve(host: str = "127.0.0.1", port: int = 8770) -> None:
    httpd = create_server(host, port)
    print(f"handson HTTP API listening on http://{host}:{port}")
    print("  GET  /health  GET  /tools  GET|POST  /call")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()
