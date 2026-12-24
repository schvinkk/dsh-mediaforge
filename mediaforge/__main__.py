"""Run the MediaForge local MVP with: python -m mediaforge"""
from __future__ import annotations

import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parent.parent
WEB = ROOT / "web"
HOST = os.environ.get("MEDIAFORGE_HOST", "127.0.0.1")
PORT = int(os.environ.get("MEDIAFORGE_PORT", "8765"))


class Handler(BaseHTTPRequestHandler):
    server_version = "MediaForge/0.1"

    def _send(self, status: int, body: bytes, content_type: str) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:
        path = urlparse(self.path).path
        if path == "/api/health":
            payload = json.dumps({
                "ok": True,
                "name": "DSH MediaForge",
                "version": "0.1.0",
                "stage": "mvp-foundation",
                "connectors": {"trends": 0, "ai": 0, "publishing": 0},
            }, ensure_ascii=False).encode()
            return self._send(200, payload, "application/json; charset=utf-8")

        if path in ("/", "/index.html"):
            target = WEB / "index.html"
        elif path.startswith("/"):
            target = (WEB / path.lstrip("/")).resolve()
            if WEB.resolve() not in target.parents:
                return self._send(403, b"Forbidden", "text/plain; charset=utf-8")
        else:
            return self._send(404, b"Not found", "text/plain; charset=utf-8")

        if not target.is_file():
            return self._send(404, b"Not found", "text/plain; charset=utf-8")
        content_type = "text/css; charset=utf-8" if target.suffix == ".css" else "application/javascript; charset=utf-8" if target.suffix == ".js" else "text/html; charset=utf-8"
        return self._send(200, target.read_bytes(), content_type)

    def log_message(self, fmt: str, *args: object) -> None:
        print("[mediaforge] " + fmt % args)


def main() -> None:
    print(f"DSH MediaForge MVP: http://{HOST}:{PORT}")
    print("This is the foundation build; live source and publishing connectors are not enabled yet.")
    ThreadingHTTPServer((HOST, PORT), Handler).serve_forever()


if __name__ == "__main__":
    main()
