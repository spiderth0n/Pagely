
import json
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET
from datetime import date
from pathlib import Path

import pytest

from pagely import mcp_server
from pagely.builder import build_site
from pagely.config import load_config
from pagely.content import create_post, load_entries, parse_front_matter, slugify
from pagely.icons import png_icon

REPO = Path(__file__).resolve().parent.parent


@pytest.fixture()
def site(tmp_path):
    dest = tmp_path / "site"
    shutil.copytree(REPO / "site", dest)
    return dest


def test_front_matter_and_slug():
    meta, body = parse_front_matter('---\ntitle: "A: B"\ntags: [x, "y z"]\ndraft: true\n---\nHi')
    assert meta == {"title": "A: B", "tags": ["x", "y z"], "draft": True}
    assert body == "Hi"
    assert parse_front_matter("no front matter") == ({}, "no front matter")
    assert slugify("Héllo, World!") == "hello-world"
    assert slugify("!!!") == "untitled"


def test_sample_site_has_two_posts(site):
    posts, pages = load_entries(load_config(site))
    assert [p.slug for p in posts] == ["reading-offline", "welcome-to-pagely"]
    assert [p.title for p in pages] == ["About"]


def test_build_outputs(site):
    cfg = load_config(site)
    result = build_site(cfg)
    out = result.output
    assert result.posts == 2 and result.tags == 4
    for rel in ["index.html", "posts/welcome-to-pagely/index.html", "about/index.html",
                "tags/pwa/index.html", "404.html", "offline.html", "rss.xml", "sitemap.xml",
                "sw.js", "manifest.webmanifest", ".nojekyll", "assets/style.css"]:
        assert (out / rel).is_file(), rel
    index = (out / "index.html").read_text()
    assert 'href="/Pagely/posts/welcome-to-pagely/"' in index
    assert 'name="viewport"' in index
    manifest = json.loads((out / "manifest.webmanifest").read_text())
    assert manifest["start_url"] == "/Pagely/" and manifest["display"] == "standalone"
    assert any(i["sizes"] == "512x512" for i in manifest["icons"])
    sw = (out / "sw.js").read_text()
    assert "/Pagely/posts/reading-offline/" in sw and "{{" not in sw


def test_rss_is_valid_xml(site):
    out = build_site(load_config(site)).output
    root = ET.fromstring((out / "rss.xml").read_bytes())
    items = root.findall("./channel/item")
    assert len(items) == 2
    assert items[0].find("link").text == "https://spiderth0n.github.io/Pagely/posts/reading-offline/"
    ET.fromstring((out / "sitemap.xml").read_bytes())


def test_url_override_and_root_base(site):
    cfg = load_config(site, url="https://example.com")
    out = build_site(cfg).output
    assert 'href="/posts/welcome-to-pagely/"' in (out / "index.html").read_text()
    assert json.loads((out / "manifest.webmanifest").read_text())["scope"] == "/"


def test_drafts_are_excluded(site):
    cfg = load_config(site)
    create_post(cfg, "Secret", "hidden", draft=True)
    out = build_site(cfg).output
    assert not (out / "posts/secret").exists()
    assert "Secret" not in (out / "rss.xml").read_text()
    posts, _ = load_entries(cfg, include_drafts=True)
    assert any(p.slug == "secret" for p in posts)


def test_create_post_roundtrip_and_collision(site):
    cfg = load_config(site)
    p1 = create_post(cfg, 'He said "hi": a test', "Body text.", ["News", "a,b"], when=date(2026, 12, 14))
    p2 = create_post(cfg, 'He said "hi": a test', when=date(2026, 12, 14))
    assert p1 != p2 and p2.name.endswith("-2.md")
    posts, _ = load_entries(cfg)
    created = next(p for p in posts if p.source == p1)
    assert created.title == 'He said "hi": a test'
    assert created.tags == ["news", "a", "b"]
    with pytest.raises(ValueError):
        create_post(cfg, "   ")


def test_output_dir_safety(site):
    cfg = load_config(site).with_output(".")
    with pytest.raises(ValueError):
        build_site(cfg)
    with pytest.raises(ValueError):
        build_site(load_config(site).with_output("content/out"))


def test_png_icon_is_valid():
    data = png_icon(192, "#2b6cb0")
    assert data.startswith(b"\x89PNG\r\n\x1a\n") and data.endswith(b"IEND\xaeB\x60\x82")


def test_mcp_handshake_and_tools(site):
    mcp = mcp_server.PagelyMCP(site)
    init = mcp.handle({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})
    assert init["result"]["serverInfo"]["name"] == "pagely"
    assert mcp.handle({"jsonrpc": "2.0", "method": "notifications/initialized"}) is None
    tools = mcp.handle({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})["result"]["tools"]
    assert [t["name"] for t in tools] == ["create_post", "list_posts", "build_site", "preview_url"]

    def call(name, args):
        resp = mcp.handle({"jsonrpc": "2.0", "id": 3, "method": "tools/call",
                           "params": {"name": name, "arguments": args}})
        return resp["result"]

    listed = json.loads(call("list_posts", {})["content"][0]["text"])
    assert listed["count"] == 2
    assert json.loads(call("list_posts", {"tag": "pwa"})["content"][0]["text"])["count"] == 1
    created = json.loads(call("create_post", {"title": "From MCP", "tags": ["ai"]})["content"][0]["text"])
    assert created["created"].startswith("content/posts/")
    assert call("create_post", {})["isError"] is True
    built = json.loads(call("build_site", {})["content"][0]["text"])
    assert built["posts"] == 3
    assert (site / "dist" / "index.html").is_file()
    unknown = mcp.handle({"jsonrpc": "2.0", "id": 4, "method": "tools/call", "params": {"name": "nope"}})
    assert unknown["error"]["code"] == -32602
    assert mcp.handle({"jsonrpc": "2.0", "id": 5, "method": "bogus"})["error"]["code"] == -32601


def test_mcp_preview_url_serves_site(site):
    import urllib.request

    mcp = mcp_server.PagelyMCP(site)
    try:
        resp = mcp.handle({"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                           "params": {"name": "preview_url", "arguments": {"port": 0}}})
        info = json.loads(resp["result"]["content"][0]["text"])
        assert info["published_url"] == "https://spiderth0n.github.io/Pagely"
        with urllib.request.urlopen(info["local_url"], timeout=5) as r:
            assert b"Pagely Sample" in r.read()
        with urllib.request.urlopen(info["local_url"] + "manifest.webmanifest", timeout=5) as r:
            assert json.loads(r.read())["start_url"] == "/"
    finally:
        mcp.close()


def test_mcp_stdio_subprocess(site):
    msgs = [
        {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}},
        {"jsonrpc": "2.0", "method": "notifications/initialized"},
        {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
    ]
    proc = subprocess.run(
        [sys.executable, "-m", "pagely.mcp_server", "--site", str(site)],
        input="\n".join(json.dumps(m) for m in msgs) + "\n",
        capture_output=True, text=True, timeout=30, check=True,
    )
    lines = [json.loads(x) for x in proc.stdout.splitlines()]
    assert [x["id"] for x in lines] == [1, 2]
    assert len(lines[1]["result"]["tools"]) == 4


def test_replin_manifest_matches_server_tools():
    manifest = json.loads((REPO / "examples/replin/pagely-manifest.json").read_text())
    assert manifest["transport"] == "stdio"
    assert [t["name"] for t in manifest["tools"]] == [t["name"] for t in mcp_server.TOOLS]


def test_cli_init_new_list_build(tmp_path, capsys):
    from pagely.cli import main

    folder = tmp_path / "mysite"
    assert main(["init", str(folder)]) == 0
    assert main(["init", str(folder)]) == 1
    assert (folder / ".github/workflows/pages.yml").is_file()
    assert main(["new", "Another one", "--tags", "x", "--site", str(folder)]) == 0
    assert main(["list", "--site", str(folder)]) == 0
    assert "2 post(s)" in capsys.readouterr().out
    assert main(["build", "--site", str(folder), "--url", "https://u.github.io/r"]) == 0
    assert (folder / "dist" / "index.html").is_file()
