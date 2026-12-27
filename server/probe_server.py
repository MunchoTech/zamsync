"""Tiny probe server for logger/probe.py. Standard library only.

  python server/probe_server.py --port 8080

Endpoints:
  GET  /ping             204, no body (latency)
  POST /upload           reads the body, replies {"bytes": n} (upload speed)
  GET  /blob?size=N      N random bytes, at most 1 MB (download speed)

Run it somewhere the phones can reach: a small cloud VM or a university server.
Where it sits is a research decision (see RESEARCH.md): a server in Lusaka,
Johannesburg or Europe gives different latencies. Put HTTPS in front of it
(for example Caddy) before collecting real data, so middleboxes on the mobile
network cannot cache or alter the probes.
"""

from __future__ import annotations

import argparse
import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

MAX_BLOB = 1_000_000
BLOB = os.urandom(MAX_BLOB)


class Handler(BaseHTTPRequestHandler):
    server_version = "ZamSyncProbe/0.1"

    def log_message(self, fmt, *args):  # quieter logs: one line per request
        print(f"{self.client_address[0]} {self.command} {self.path} {args[1] if len(args) > 1 else ''}")

    def _send(self, code: int, body: bytes = b"", ctype: str = "application/octet-stream"):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        if body:
            self.wfile.write(body)

    def do_GET(self):
        url = urlparse(self.path)
        if url.path == "/ping":
            self._send(204)
        elif url.path == "/blob":
            try:
                size = int(parse_qs(url.query).get("size", ["0"])[0])
            except ValueError:
                size = 0
            self._send(200, BLOB[: max(0, min(size, MAX_BLOB))])
        else:
            self._send(404)

    def do_POST(self):
        if urlparse(self.path).path != "/upload":
            self._send(404)
            return
        n = int(self.headers.get("Content-Length", "0") or 0)
        remaining = n
        while remaining > 0:
            chunk = self.rfile.read(min(65536, remaining))
            if not chunk:
                break
            remaining -= len(chunk)
        self._send(200, json.dumps({"bytes": n - remaining}).encode(), "application/json")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="0.0.0.0")
    ap.add_argument("--port", type=int, default=8080)
    args = ap.parse_args()
    print(f"Probe server on http://{args.host}:{args.port}")
    ThreadingHTTPServer((args.host, args.port), Handler).serve_forever()


if __name__ == "__main__":
    main()
