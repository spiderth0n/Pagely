"""Local preview server (base path '/') used by the CLI and the MCP server."""

from __future__ import annotations

import threading
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

from pagely.builder import BuildResult, build_site
from pagely.config import SiteConfig

PREVIEW_DIR = ".pagely-preview"


class _Quiet(SimpleHTTPRequestHandler):
    def log_message(self, format: str, *args: object) -> None:  # noqa: A002
        return


def build_preview(config: SiteConfig, port: int) -> BuildResult:
    """Build a copy of the site that is served from the root of http://127.0.0.1:port."""
    cfg = config.with_url(f"http://127.0.0.1:{port}").with_output(PREVIEW_DIR)
    return build_site(cfg)


def start_server(config: SiteConfig, port: int = 8000) -> tuple[ThreadingHTTPServer, BuildResult]:
    """Start a background preview server. Falls back to a free port if 'port' is busy."""
    out = config.root / PREVIEW_DIR
    handler = partial(_Quiet, directory=str(out))
    out.mkdir(parents=True, exist_ok=True)
    try:
        server = ThreadingHTTPServer(("127.0.0.1", port), handler)
    except OSError:
        server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    actual = server.server_address[1]
    result = build_preview(config, actual)
    # the build recreates the folder, so point the handler at it again
    server.RequestHandlerClass = partial(_Quiet, directory=str(result.output))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, result
