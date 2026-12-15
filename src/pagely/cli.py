"""Command line interface: pagely init | new | list | build | serve | mcp."""

from __future__ import annotations

import argparse
import sys
import time
from datetime import date
from importlib import resources
from pathlib import Path

from pagely import __version__
from pagely.builder import build_site
from pagely.config import load_config
from pagely.content import create_post, load_entries
from pagely.preview import start_server


def _scaffold(name: str) -> str:
    return resources.files("pagely").joinpath("scaffold", name).read_text(encoding="utf-8")


def cmd_init(args: argparse.Namespace) -> int:
    root = Path(args.folder)
    if (root / "pagely.toml").exists():
        print(f"{root / 'pagely.toml'} already exists; nothing written.", file=sys.stderr)
        return 1
    (root / "content" / "posts").mkdir(parents=True, exist_ok=True)
    (root / "content" / "pages").mkdir(parents=True, exist_ok=True)
    (root / ".github" / "workflows").mkdir(parents=True, exist_ok=True)
    (root / "pagely.toml").write_text(_scaffold("pagely.toml"), encoding="utf-8")
    (root / "content" / "posts" / f"{date.today().isoformat()}-hello-world.md").write_text(
        _scaffold("hello.md"), encoding="utf-8")
    (root / "content" / "pages" / "about.md").write_text(_scaffold("about.md"), encoding="utf-8")
    (root / ".github" / "workflows" / "pages.yml").write_text(_scaffold("pages.yml"), encoding="utf-8")
    gitignore = root / ".gitignore"
    if not gitignore.exists():
        gitignore.write_text("dist/\n.pagely-preview/\n", encoding="utf-8")
    print(f"Created a new Pagely site in {root.resolve()}")
    print("Next: edit pagely.toml (set url), push to GitHub, enable Pages with source 'GitHub Actions'.")
    return 0


def cmd_new(args: argparse.Namespace) -> int:
    cfg = load_config(args.site)
    path = create_post(cfg, args.title, tags=args.tags or [], draft=args.draft)
    print(path)
    return 0


def cmd_list(args: argparse.Namespace) -> int:
    cfg = load_config(args.site)
    posts, _ = load_entries(cfg, include_drafts=args.drafts)
    for p in posts:
        flag = " [draft]" if p.draft else ""
        tags = f"  #{' #'.join(p.tags)}" if p.tags else ""
        print(f"{p.date or '----------'}  {p.title}{flag}{tags}")
    print(f"{len(posts)} post(s)")
    return 0


def cmd_build(args: argparse.Namespace) -> int:
    cfg = load_config(args.site, url=args.url)
    if args.out:
        cfg = cfg.with_output(args.out)
    result = build_site(cfg)
    print(f"Built {result.posts} post(s), {result.pages} page(s), {result.tags} tag(s) "
          f"-> {result.output} ({len(result.files)} files)")
    return 0


def cmd_serve(args: argparse.Namespace) -> int:
    cfg = load_config(args.site)
    server, result = start_server(cfg, args.port)
    port = server.server_address[1]
    print(f"Serving {result.posts} post(s) at http://127.0.0.1:{port}/  (Ctrl+C to stop)")
    try:
        while True:
            time.sleep(3600)
    except KeyboardInterrupt:
        server.shutdown()
    return 0


def cmd_mcp(args: argparse.Namespace) -> int:
    from pagely.mcp_server import serve

    serve(args.site)
    return 0


def make_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="pagely", description="Markdown to an installable GitHub Pages site.")
    parser.add_argument("--version", action="version", version=f"pagely {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    def site_arg(p: argparse.ArgumentParser) -> None:
        p.add_argument("--site", default=".", help="Site folder (default: current directory).")

    p = sub.add_parser("init", help="Scaffold a new site.")
    p.add_argument("folder", nargs="?", default=".")
    p.set_defaults(func=cmd_init)

    p = sub.add_parser("new", help="Create a post.")
    p.add_argument("title")
    p.add_argument("--tags", nargs="*")
    p.add_argument("--draft", action="store_true")
    site_arg(p)
    p.set_defaults(func=cmd_new)

    p = sub.add_parser("list", help="List posts.")
    p.add_argument("--drafts", action="store_true")
    site_arg(p)
    p.set_defaults(func=cmd_list)

    p = sub.add_parser("build", help="Build the site.")
    p.add_argument("--url", help="Public URL override (e.g. https://user.github.io/repo).")
    p.add_argument("--out", help="Output folder name inside the site (default: dist).")
    site_arg(p)
    p.set_defaults(func=cmd_build)

    p = sub.add_parser("serve", help="Preview locally.")
    p.add_argument("--port", type=int, default=8000)
    site_arg(p)
    p.set_defaults(func=cmd_serve)

    p = sub.add_parser("mcp", help="Run the MCP server on stdio.")
    site_arg(p)
    p.set_defaults(func=cmd_mcp)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = make_parser().parse_args(argv)
    try:
        return int(args.func(args))
    except (ValueError, OSError) as exc:
        print(f"pagely: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
