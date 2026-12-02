"""Local report server limited to the selected run directory."""

from __future__ import annotations

from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path


def make_server(run_dir: Path, port: int) -> ThreadingHTTPServer:
    if not (run_dir / "index.html").is_file():
        raise FileNotFoundError("Generate the report before serving it")
    handler = partial(SimpleHTTPRequestHandler, directory=str(run_dir.resolve()))
    return ThreadingHTTPServer(("127.0.0.1", port), handler)


def serve(run_dir: Path, port: int) -> None:
    with make_server(run_dir, port) as server:
        print(f"Local report: http://127.0.0.1:{server.server_port}/index.html")
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            print("Local report stopped.")
