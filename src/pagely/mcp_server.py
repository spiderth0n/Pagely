"""MCP server (stdio, newline-delimited JSON-RPC) exposing Pagely's core actions."""

from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import date
from http.server import ThreadingHTTPServer
from pathlib import Path
from typing import Any, TextIO

from pagely import __version__
from pagely.builder import build_site
from pagely.config import load_config
from pagely.content import create_post, load_entries
from pagely.preview import build_preview, start_server

PROTOCOL_VERSION = "2024-11-05"

TOOLS: list[dict[str, Any]] = [
    {
        "name": "create_post",
        "description": "Create a new Markdown blog post (with front matter) in the site's content/posts folder.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "title": {"type": "string", "description": "Post title."},
                "body": {"type": "string", "description": "Markdown body of the post."},
                "tags": {"type": "array", "items": {"type": "string"}, "description": "Tags."},
                "summary": {"type": "string", "description": "Optional short summary."},
                "draft": {"type": "boolean", "description": "Drafts are not published.", "default": False},
                "date": {"type": "string", "description": "ISO date (YYYY-MM-DD); defaults to today."},
            },
            "required": ["title"],
        },
    },
    {
        "name": "list_posts",
        "description": "List posts (newest first) with title, date, tags and path, optionally filtered by tag.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tag": {"type": "string", "description": "Only posts with this tag."},
                "include_drafts": {"type": "boolean", "default": False},
            },
        },
    },
    {
        "name": "build_site",
        "description": "Build the site (HTML, RSS, sitemap, PWA manifest and service worker) into the output folder.",
        "inputSchema": {
            "type": "object",
            "properties": {"url": {"type": "string", "description": "Public site URL override."}},
        },
    },
    {
        "name": "preview_url",
        "description": "Build a local preview, serve it on 127.0.0.1 and return its URL plus the published GitHub Pages URL.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "port": {"type": "integer", "description": "Preferred local port (default 8000).", "default": 8000},
                "start": {"type": "boolean", "description": "Start the preview server.", "default": True},
            },
        },
    },
]


class ToolError(Exception):
    pass


class PagelyMCP:
    def __init__(self, site_dir: str | Path = "."):
        self.site_dir = Path(site_dir).resolve()
        self._server: ThreadingHTTPServer | None = None
        self._preview_port: int | None = None

    # -- tools -----------------------------------------------------------
    def _config(self, url: str | None = None):
        return load_config(self.site_dir, url=url)

    def tool_create_post(self, args: dict[str, Any]) -> dict[str, Any]:
        title = args.get("title")
        if not isinstance(title, str) or not title.strip():
            raise ToolError("'title' is required")
        when = None
        if args.get("date"):
            try:
                when = date.fromisoformat(str(args["date"]))
            except ValueError as exc:
                raise ToolError("'date' must be YYYY-MM-DD") from exc
        tags = args.get("tags") or []
        if isinstance(tags, str):
            tags = [t for t in tags.split(",")]
        cfg = self._config()
        path = create_post(
            cfg, title, str(args.get("body") or ""), list(tags),
            draft=bool(args.get("draft", False)), summary=str(args.get("summary") or ""), when=when,
        )
        return {"created": str(path.relative_to(cfg.root)), "draft": bool(args.get("draft", False))}

    def tool_list_posts(self, args: dict[str, Any]) -> dict[str, Any]:
        cfg = self._config()
        posts, _ = load_entries(cfg, include_drafts=bool(args.get("include_drafts", False)))
        tag = str(args.get("tag") or "").strip().lower()
        rows = [
            {
                "title": p.title,
                "date": p.date.isoformat() if p.date else None,
                "tags": p.tags,
                "draft": p.draft,
                "path": cfg.base_path + p.path,
                "file": str(p.source.relative_to(cfg.root)),
            }
            for p in posts
            if not tag or tag in p.tags
        ]
        return {"count": len(rows), "posts": rows}

    def tool_build_site(self, args: dict[str, Any]) -> dict[str, Any]:
        cfg = self._config(url=args.get("url"))
        result = build_site(cfg)
        return {**result.as_dict(), "url": cfg.url}

    def tool_preview_url(self, args: dict[str, Any]) -> dict[str, Any]:
        cfg = self._config()
        published = cfg.url
        if not args.get("start", True):
            return {"local_url": None, "published_url": published}
        if self._server is None:
            self._server, result = start_server(cfg, int(args.get("port") or 8000))
            self._preview_port = self._server.server_address[1]
        else:
            assert self._preview_port is not None
            result = build_preview(cfg, self._preview_port)
        return {
            "local_url": f"http://127.0.0.1:{self._preview_port}/",
            "published_url": published,
            "posts": result.posts,
            "pages": result.pages,
        }

    def call_tool(self, name: str, args: dict[str, Any]) -> dict[str, Any]:
        handler = getattr(self, f"tool_{name}", None)
        if handler is None or name not in {t["name"] for t in TOOLS}:
            raise KeyError(name)
        return handler(args or {})

    def close(self) -> None:
        if self._server is not None:
            self._server.shutdown()
            self._server.server_close()
            self._server = None

    # -- JSON-RPC --------------------------------------------------------
    def handle(self, msg: dict[str, Any]) -> dict[str, Any] | None:
        method = msg.get("method")
        mid = msg.get("id")
        if method is None:  # a response or junk: ignore
            return None
        is_request = "id" in msg

        def ok(result: Any) -> dict[str, Any]:
            return {"jsonrpc": "2.0", "id": mid, "result": result}

        def err(code: int, message: str) -> dict[str, Any]:
            return {"jsonrpc": "2.0", "id": mid, "error": {"code": code, "message": message}}

        if method == "initialize":
            return ok({
                "protocolVersion": PROTOCOL_VERSION,
                "capabilities": {"tools": {"listChanged": False}},
                "serverInfo": {"name": "pagely", "version": __version__},
            })
        if method == "ping":
            return ok({}) if is_request else None
        if method == "tools/list":
            return ok({"tools": TOOLS})
        if method == "tools/call":
            params = msg.get("params") or {}
            try:
                payload = self.call_tool(str(params.get("name")), params.get("arguments") or {})
            except KeyError:
                return err(-32602, f"Unknown tool: {params.get('name')}")
            except ToolError as exc:
                return ok({"content": [{"type": "text", "text": str(exc)}], "isError": True})
            except Exception as exc:  # noqa: BLE001 - report any tool failure to the client
                return ok({"content": [{"type": "text", "text": f"{type(exc).__name__}: {exc}"}], "isError": True})
            return ok({
                "content": [{"type": "text", "text": json.dumps(payload, indent=2)}],
                "isError": False,
            })
        if not is_request:  # notifications such as notifications/initialized
            return None
        return err(-32601, f"Method not found: {method}")


def serve(site_dir: str | Path = ".", stdin: TextIO | None = None, stdout: TextIO | None = None) -> None:
    stdin = stdin or sys.stdin
    stdout = stdout or sys.stdout
    mcp = PagelyMCP(site_dir)
    try:
        for line in stdin:
            line = line.strip()
            if not line:
                continue
            try:
                msg = json.loads(line)
            except json.JSONDecodeError:
                resp: dict[str, Any] | None = {
                    "jsonrpc": "2.0", "id": None,
                    "error": {"code": -32700, "message": "Parse error"},
                }
            else:
                resp = mcp.handle(msg) if isinstance(msg, dict) else None
            if resp is not None:
                stdout.write(json.dumps(resp) + "\n")
                stdout.flush()
    finally:
        mcp.close()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="pagely-mcp", description="Pagely MCP server (stdio).")
    parser.add_argument("--site", default=os.environ.get("PAGELY_SITE", "."), help="Site folder.")
    args = parser.parse_args(argv)
    serve(args.site)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
