#!/usr/bin/env python3
"""Serve docs/ locally the way GitHub Pages does, for previewing edits.

- .shtml is served as text/html (Python's default sends it as a download).
- Caching is disabled so edits show on a normal refresh.
- Missing paths get docs/404.html, like GitHub Pages.

Usage: tools/serve.py [port]   (default 8766, localhost only)
"""

import http.server
import sys
from functools import partial
from pathlib import Path

DOCS = Path(__file__).resolve().parent.parent / "docs"


class Handler(http.server.SimpleHTTPRequestHandler):
    extensions_map = {
        **http.server.SimpleHTTPRequestHandler.extensions_map,
        ".shtml": "text/html",
        ".html": "text/html",
    }

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def send_error(self, code, message=None, explain=None):
        page = DOCS / "404.html"
        if code == 404 and page.exists():
            body = page.read_bytes()
            self.send_response(404)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(body)
            return
        super().send_error(code, message, explain)


def main():
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8766
    server = http.server.ThreadingHTTPServer(
        ("127.0.0.1", port), partial(Handler, directory=str(DOCS))
    )
    print(f"Serving {DOCS} at http://127.0.0.1:{port}/")
    server.serve_forever()


if __name__ == "__main__":
    main()
