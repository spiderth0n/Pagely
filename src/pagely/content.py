"""Reading Markdown posts and pages, and creating new posts."""

from __future__ import annotations

import json
import re
import unicodedata
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any

import markdown

from pagely.config import SiteConfig

FRONT = re.compile(r"\A---[ \t]*\n(.*?)\n---[ \t]*(?:\n|\Z)", re.S)
DATE_PREFIX = re.compile(r"^(\d{4}-\d{2}-\d{2})-(.+)$")
MD_EXTENSIONS = ["fenced_code", "tables", "sane_lists"]


def slugify(text: str) -> str:
    norm = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    slug = re.sub(r"[^a-z0-9]+", "-", norm.lower()).strip("-")
    return slug or "untitled"


def _unquote(value: str) -> str:
    if len(value) >= 2 and value[0] == value[-1] == '"':
        try:
            return str(json.loads(value))
        except ValueError:
            return value[1:-1]
    if len(value) >= 2 and value[0] == value[-1] == "'":
        return value[1:-1]
    return value


def _value(raw: str) -> Any:
    if raw.startswith("[") and raw.endswith("]"):
        return [_unquote(p.strip()) for p in raw[1:-1].split(",") if p.strip()]
    if raw.lower() in ("true", "false"):
        return raw.lower() == "true"
    return _unquote(raw)


def parse_front_matter(text: str) -> tuple[dict[str, Any], str]:
    """Split '---' delimited key: value front matter from the Markdown body."""
    text = text.lstrip("\ufeff")
    m = FRONT.match(text)
    if not m:
        return {}, text
    meta: dict[str, Any] = {}
    for line in m.group(1).splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or ":" not in line:
            continue
        key, _, raw = line.partition(":")
        meta[key.strip().lower()] = _value(raw.strip())
    return meta, text[m.end():]


def _tags(value: Any) -> list[str]:
    if isinstance(value, str):
        value = value.split(",")
    out: list[str] = []
    for tag in value or []:
        tag = str(tag).strip().lower()
        if tag and tag not in out:
            out.append(tag)
    return out


def _parse_date(value: Any) -> date | None:
    if not value:
        return None
    try:
        return date.fromisoformat(str(value)[:10])
    except ValueError:
        return None


def _plain_summary(body: str, limit: int = 200) -> str:
    in_fence = False
    for block in re.split(r"\n\s*\n", body.strip()):
        first = block.lstrip()
        if first.startswith("```"):
            in_fence = not in_fence or block.count("```") >= 2
            continue
        if in_fence or not first or first.startswith(("#", ">", "|", "<", "-", "*", "1.")):
            continue
        text = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", block)
        text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", text)
        text = re.sub(r"[*_`]", "", text)
        text = " ".join(text.split())
        if text:
            return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"
    return ""


@dataclass
class Entry:
    kind: str  # "post" or "page"
    title: str
    slug: str
    date: date | None
    tags: list[str]
    summary: str
    draft: bool
    order: int
    body: str
    html: str
    source: Path
    extra: dict[str, Any] = field(default_factory=dict)

    @property
    def path(self) -> str:
        """Site-relative URL path, always with leading and trailing slash."""
        return f"/posts/{self.slug}/" if self.kind == "post" else f"/{self.slug}/"

    @property
    def reading_minutes(self) -> int:
        return max(1, round(len(re.findall(r"\w+", self.body)) / 220))


def load_entry(path: Path, kind: str) -> Entry:
    meta, body = parse_front_matter(path.read_text(encoding="utf-8"))
    stem = path.stem
    m = DATE_PREFIX.match(stem)
    file_date, file_slug = (m.group(1), m.group(2)) if m else (None, stem)
    when = _parse_date(meta.get("date")) or _parse_date(file_date)
    if kind == "post" and when is None:
        when = date.fromtimestamp(path.stat().st_mtime)
    title = str(meta.get("title") or file_slug.replace("-", " ").title())
    md = markdown.Markdown(extensions=MD_EXTENSIONS)
    try:
        order = int(meta.get("order", 100))
    except (TypeError, ValueError):
        order = 100
    return Entry(
        kind=kind,
        title=title,
        slug=slugify(str(meta.get("slug") or file_slug)),
        date=when,
        tags=_tags(meta.get("tags")),
        summary=str(meta.get("summary") or _plain_summary(body)),
        draft=bool(meta.get("draft", False)),
        order=order,
        body=body,
        html=md.convert(body),
        source=path,
    )


def load_entries(config: SiteConfig, include_drafts: bool = False) -> tuple[list[Entry], list[Entry]]:
    """Return (posts newest first, pages ordered by 'order' then title)."""
    posts: list[Entry] = []
    pages: list[Entry] = []
    for sub, kind, bucket in (("posts", "post", posts), ("pages", "page", pages)):
        folder = config.content_path / sub
        if not folder.is_dir():
            continue
        for md_file in sorted(folder.glob("*.md")):
            entry = load_entry(md_file, kind)
            if include_drafts or not entry.draft:
                bucket.append(entry)
    posts.sort(key=lambda e: (e.date or date.min, e.slug), reverse=True)
    pages.sort(key=lambda e: (e.order, e.title.lower()))
    return posts, pages


def create_post(
    config: SiteConfig,
    title: str,
    body: str = "",
    tags: list[str] | tuple[str, ...] = (),
    draft: bool = False,
    summary: str = "",
    when: date | None = None,
) -> Path:
    """Write a new Markdown post into content/posts and return its path."""
    title = title.strip()
    if not title:
        raise ValueError("title must not be empty")
    when = when or date.today()
    folder = config.content_path / "posts"
    folder.mkdir(parents=True, exist_ok=True)
    base = f"{when.isoformat()}-{slugify(title)}"
    path = folder / f"{base}.md"
    n = 2
    while path.exists():
        path = folder / f"{base}-{n}.md"
        n += 1
    clean_tags = _tags([part for t in tags for part in re.split(r"[,\[\]]", str(t))])
    lines = ["---", f"title: {json.dumps(title, ensure_ascii=False)}", f"date: {when.isoformat()}"]
    if clean_tags:
        lines.append(f"tags: [{', '.join(clean_tags)}]")
    if summary.strip():
        lines.append(f"summary: {json.dumps(summary.strip(), ensure_ascii=False)}")
    if draft:
        lines.append("draft: true")
    lines += ["---", "", body.strip() or "Write something here.", ""]
    path.write_text("\n".join(lines), encoding="utf-8")
    return path
