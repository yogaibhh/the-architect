"""Serve a built app on this computer only."""

from __future__ import annotations

import threading
from collections.abc import Iterator
from contextlib import contextmanager
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path


class _Handler(SimpleHTTPRequestHandler):
    # Windows can map these to something else, and then the browser refuses to run them.
    extensions_map = SimpleHTTPRequestHandler.extensions_map | {
        ".html": "text/html; charset=utf-8",
        ".js": "text/javascript; charset=utf-8",
        ".mjs": "text/javascript; charset=utf-8",
        ".css": "text/css; charset=utf-8",
        ".svg": "image/svg+xml",
        ".json": "application/json",
        ".webmanifest": "application/manifest+json",
        ".woff2": "font/woff2",
        ".wasm": "application/wasm",
    }

    def translate_path(self, path: str) -> str:
        """Unknown addresses get the start page, because the app does its own routing."""
        found = Path(super().translate_path(path))
        is_page = not Path(path.partition("?")[0]).suffix
        return str(found if found.is_file() or not is_page else Path(self.directory, "index.html"))

    def end_headers(self) -> None:
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def log_message(self, *_args) -> None:
        pass


class LocalServer(ThreadingHTTPServer):
    daemon_threads = True
    # Python lets only 5 connections wait. Several browsers at once need more, or some of their
    # files are refused and the page opens half finished.
    request_queue_size = 128


@contextmanager
def serve(folder: Path) -> Iterator[str]:
    server = LocalServer(("127.0.0.1", 0), partial(_Handler, directory=str(folder)))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        yield f"http://127.0.0.1:{server.server_address[1]}/"
    finally:
        server.shutdown()
        server.server_close()
