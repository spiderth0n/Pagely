"""Static site generator: Markdown content in, a responsive PWA out."""

from __future__ import annotations

import hashlib
import json
import re
import shutil
from dataclasses import dataclass, field
from datetime import UTC, datetime, time
from email.utils import format_datetime
from html import escape
from importlib import resources
from pathlib import Path
from xml.sax.saxutils import escape as xml_escape

from pagely import __version__
from pagely.config import SiteConfig
from pagely.content import Entry, load_entries, slugify
from pagely.icons import png_icon, svg_icon

PLACEHOLDER = re.compile(r"\{\{\s*(\w+)\s*\}\}")


def _theme(name: str) -> str:
    return resources.files("pagely").joinpath("theme", name).read_text(encoding="utf-8")


def render(template: str, ctx: dict[str, str]) -> str:
    return PLACEHOLDER.sub(lambda m: ctx.get(m.group(1), ""), template)


@dataclass
class BuildResult:
    output: Path
    posts: int
    pages: int
    tags: int
    files: list[str] = field(default_factory=list)

    def as_dict(self) -> dict:
        return {
            "output": str(self.output),
            "posts": self.posts,
            "pages": self.pages,
            "tags": self.tags,
            "file_count": len(self.files),
        }


class SiteBuilder:
    def __init__(self, config: SiteConfig):
        self.config = config
        self.base = config.base_path
        self.written: list[str] = []

    # -- helpers ---------------------------------------------------------
    def _url(self, path: str) -> str:
        return f"{self.base}{path}"

    def _abs(self, path: str) -> str:
        return f"{self.config.origin}{self.base}{path}"

    def _write(self, out: Path, rel: str, data: str | bytes) -> None:
        target = out / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(data, str):
            target.write_text(data, encoding="utf-8")
        else:
            target.write_bytes(data)
        self.written.append(rel)

    def _fmt_date(self, entry: Entry) -> str:
        return f"{entry.date:%b} {entry.date.day}, {entry.date.year}" if entry.date else ""

    def _tag_links(self, tags: list[str]) -> str:
        return "".join(
            f'<a class="tag" href="{self._url("/tags/" + slugify(t) + "/")}">#{escape(t)}</a>'
            for t in tags
        )

    def _card(self, e: Entry) -> str:
        meta = " · ".join(
            x for x in (self._fmt_date(e), f"{e.reading_minutes} min read") if x
        )
        summary = f"<p>{escape(e.summary)}</p>" if e.summary else ""
        return (
            f'<article class="card"><h2><a href="{self._url(e.path)}">{escape(e.title)}</a></h2>'
            f'<p class="meta">{meta}</p>{summary}'
            f'<p class="tags">{self._tag_links(e.tags)}</p></article>'
        )

    def _layout(self, title: str, description: str, path: str, content: str,
                pages: list[Entry], noindex: bool = False) -> str:
        cfg = self.config
        nav = [f'<a href="{self._url("/")}">Home</a>']
        nav += [f'<a href="{self._url(p.path)}">{escape(p.title)}</a>' for p in pages]
        nav.append(f'<a href="{self._url("/tags/")}">Tags</a>')
        full_title = cfg.title if path == "/" else f"{title} · {cfg.title}"
        ctx = {
            "lang": escape(cfg.language),
            "page_title": escape(full_title),
            "description": escape(description or cfg.description, quote=True),
            "base": self.base,
            "canonical": escape(self._abs(path)),
            "site_title": escape(cfg.title),
            "nav": "".join(nav),
            "content": content,
            "year": str(datetime.now().year),
            "theme_color": escape(cfg.theme_color),
            "author": escape(cfg.author),
            "robots": '<meta name="robots" content="noindex">' if noindex else "",
            "version": __version__,
        }
        return render(_theme("layout.html"), ctx)

    # -- build -----------------------------------------------------------
    def build(self) -> BuildResult:
        cfg = self.config
        out = cfg.output_path.resolve()
        root = cfg.root.resolve()
        if out == root or root not in out.parents:
            raise ValueError(f"refusing to write output outside the site folder: {out}")
        if out == cfg.content_path.resolve() or cfg.content_path.resolve() in out.parents:
            raise ValueError("output directory must not be inside the content directory")
        if out.exists():
            shutil.rmtree(out)
        out.mkdir(parents=True)

        posts, pages = load_entries(cfg)
        tags: dict[str, list[Entry]] = {}
        for post in posts:
            for t in post.tags:
                tags.setdefault(t, []).append(post)

        # home
        intro = f'<section class="intro"><h1>{escape(cfg.title)}</h1><p>{escape(cfg.description)}</p></section>'
        cards = "".join(self._card(p) for p in posts) or "<p>No posts yet.</p>"
        home = f'{intro}<section class="list"><h2 class="visually-hidden">Posts</h2>{cards}</section>'
        self._write(out, "index.html", self._layout(cfg.title, cfg.description, "/", home, pages))

        # posts
        for i, post in enumerate(posts):
            newer = posts[i - 1] if i > 0 else None
            older = posts[i + 1] if i + 1 < len(posts) else None
            pager = ""
            if newer or older:
                pager = '<nav class="pager" aria-label="Posts">'
                pager += (
                    f'<a rel="prev" href="{self._url(older.path)}">← {escape(older.title)}</a>'
                    if older else "<span></span>"
                )
                pager += (
                    f'<a rel="next" href="{self._url(newer.path)}">{escape(newer.title)} →</a>'
                    if newer else "<span></span>"
                )
                pager += "</nav>"
            meta = " · ".join(
                x for x in (self._fmt_date(post), f"{post.reading_minutes} min read") if x
            )
            html = (
                f'<article class="post"><header><h1>{escape(post.title)}</h1>'
                f'<p class="meta">{meta}</p><p class="tags">{self._tag_links(post.tags)}</p>'
                f'</header><div class="prose">{post.html}</div></article>{pager}'
            )
            self._write(out, f"posts/{post.slug}/index.html",
                        self._layout(post.title, post.summary, post.path, html, pages))

        # pages
        for page in pages:
            html = f'<article class="post"><header><h1>{escape(page.title)}</h1></header><div class="prose">{page.html}</div></article>'
            self._write(out, f"{page.slug}/index.html",
                        self._layout(page.title, page.summary, page.path, html, pages))

        # tags
        if tags:
            items = "".join(
                f'<li><a class="tag" href="{self._url("/tags/" + slugify(t) + "/")}">#{escape(t)}</a>'
                f' <span class="count">{len(v)}</span></li>'
                for t, v in sorted(tags.items())
            )
            body = f'<h1>Tags</h1><ul class="tag-cloud">{items}</ul>'
        else:
            body = "<h1>Tags</h1><p>No tags yet.</p>"
        self._write(out, "tags/index.html", self._layout("Tags", "", "/tags/", body, pages))
        for tag, entries in tags.items():
            body = f'<h1>#{escape(tag)}</h1><section class="list">{"".join(self._card(e) for e in entries)}</section>'
            tpath = f"/tags/{slugify(tag)}/"
            self._write(out, f"tags{tpath[5:]}index.html",
                        self._layout(f"#{tag}", "", tpath, body, pages))

        # 404 and offline fallback
        self._write(out, "404.html", self._layout(
            "Not found", "", "/404.html",
            '<h1>Page not found</h1><p>That page does not exist. <a href="' + self._url("/") + '">Go home</a>.</p>',
            pages, noindex=True))
        self._write(out, "offline.html", self._layout(
            "Offline", "", "/offline.html",
            "<h1>You are offline</h1><p>This page has not been saved for offline reading yet. "
            "Pages you have already opened are available without a connection.</p>"
            f'<p><a href="{self._url("/")}">Back to the home page</a></p>',
            pages, noindex=True))

        # feeds
        self._write(out, "rss.xml", self._rss(posts))
        self._write(out, "sitemap.xml", self._sitemap(posts, pages, tags))
        self._write(out, "robots.txt", f"User-agent: *\nAllow: /\nSitemap: {self._abs('/sitemap.xml')}\n")
        self._write(out, ".nojekyll", "")

        # assets and PWA
        self._write(out, "assets/style.css", _theme("style.css"))
        self._write(out, "assets/app.js", _theme("app.js"))
        self._write(out, "assets/icon.svg", svg_icon(cfg.theme_color))
        self._write(out, "assets/icon-192.png", png_icon(192, cfg.theme_color))
        self._write(out, "assets/icon-512.png", png_icon(512, cfg.theme_color))
        self._write(out, "manifest.webmanifest", self._manifest())

        precache = sorted(
            [self._url("/")]
            + [self._url("/" + f[: -len("index.html")]) for f in self.written if f.endswith("/index.html")]
            + [self._url("/offline.html"), self._url("/manifest.webmanifest"),
               self._url("/assets/style.css"), self._url("/assets/app.js"),
               self._url("/assets/icon.svg"), self._url("/assets/icon-192.png"),
               self._url("/assets/icon-512.png")]
        )
        precache = list(dict.fromkeys(precache))
        digest = hashlib.sha256()
        for rel in sorted(self.written):
            digest.update(rel.encode())
            digest.update((out / rel).read_bytes())
        sw = render(_theme("sw.js"), {
            "version": digest.hexdigest()[:12],
            "base": self.base,
            "precache": json.dumps(precache, indent=2),
        })
        self._write(out, "sw.js", sw)
        return BuildResult(out, len(posts), len(pages), len(tags), sorted(self.written))

    def _manifest(self) -> str:
        cfg = self.config
        scope = self._url("/")
        icons = [
            {"src": self._url("/assets/icon-192.png"), "sizes": "192x192", "type": "image/png", "purpose": "any maskable"},
            {"src": self._url("/assets/icon-512.png"), "sizes": "512x512", "type": "image/png", "purpose": "any maskable"},
            {"src": self._url("/assets/icon.svg"), "sizes": "any", "type": "image/svg+xml"},
        ]
        return json.dumps({
            "name": cfg.title,
            "short_name": cfg.title[:12],
            "description": cfg.description,
            "lang": cfg.language,
            "start_url": scope,
            "scope": scope,
            "id": scope,
            "display": "standalone",
            "orientation": "any",
            "background_color": "#ffffff",
            "theme_color": cfg.theme_color,
            "icons": icons,
        }, indent=2)

    def _rss(self, posts: list[Entry]) -> str:
        cfg = self.config
        items = []
        for p in posts[:30]:
            pub = ""
            if p.date:
                pub = "<pubDate>" + format_datetime(datetime.combine(p.date, time(12), UTC)) + "</pubDate>"
            cats = "".join(f"<category>{xml_escape(t)}</category>" for t in p.tags)
            items.append(
                f"<item><title>{xml_escape(p.title)}</title><link>{xml_escape(self._abs(p.path))}</link>"
                f'<guid isPermaLink="true">{xml_escape(self._abs(p.path))}</guid>{pub}{cats}'
                f"<description>{xml_escape(p.summary)}</description></item>"
            )
        return (
            '<?xml version="1.0" encoding="UTF-8"?>\n'
            '<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom"><channel>'
            f"<title>{xml_escape(cfg.title)}</title><link>{xml_escape(self._abs('/'))}</link>"
            f"<description>{xml_escape(cfg.description)}</description><language>{xml_escape(cfg.language)}</language>"
            f'<atom:link href="{xml_escape(self._abs("/rss.xml"))}" rel="self" type="application/rss+xml"/>'
            + "".join(items)
            + "</channel></rss>\n"
        )

    def _sitemap(self, posts: list[Entry], pages: list[Entry], tags: dict) -> str:
        urls = ["/", "/tags/"] + [p.path for p in posts] + [p.path for p in pages]
        urls += [f"/tags/{slugify(t)}/" for t in tags]
        body = "".join(f"<url><loc>{xml_escape(self._abs(u))}</loc></url>" for u in urls)
        return (
            '<?xml version="1.0" encoding="UTF-8"?>\n'
            f'<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{body}</urlset>\n'
        )


def build_site(config: SiteConfig) -> BuildResult:
    return SiteBuilder(config).build()
