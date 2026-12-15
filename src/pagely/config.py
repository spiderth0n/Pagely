"""Site configuration, read from pagely.toml."""

from __future__ import annotations

import os
import tomllib
from dataclasses import dataclass, replace
from pathlib import Path
from urllib.parse import urlparse

CONFIG_NAME = "pagely.toml"


@dataclass(frozen=True)
class SiteConfig:
    root: Path
    title: str = "My Pagely Site"
    description: str = "A site built with Pagely."
    author: str = ""
    url: str = "http://localhost:8000"
    language: str = "en"
    theme_color: str = "#2b6cb0"
    content_dir: str = "content"
    output_dir: str = "dist"

    @property
    def base_path(self) -> str:
        """URL path prefix, e.g. '/Pagely' for https://user.github.io/Pagely."""
        return urlparse(self.url).path.rstrip("/")

    @property
    def origin(self) -> str:
        parsed = urlparse(self.url)
        return f"{parsed.scheme}://{parsed.netloc}"

    @property
    def content_path(self) -> Path:
        return self.root / self.content_dir

    @property
    def output_path(self) -> Path:
        return self.root / self.output_dir

    def with_url(self, url: str) -> SiteConfig:
        return replace(self, url=url.rstrip("/"))

    def with_output(self, output_dir: str) -> SiteConfig:
        return replace(self, output_dir=output_dir)


def load_config(root: str | Path = ".", url: str | None = None) -> SiteConfig:
    """Load pagely.toml from root. The URL can be overridden (argument, then PAGELY_URL)."""
    root = Path(root).resolve()
    data: dict = {}
    cfg_file = root / CONFIG_NAME
    if cfg_file.is_file():
        with cfg_file.open("rb") as fh:
            data = tomllib.load(fh)
    site = data.get("site", data)
    known = {
        "title", "description", "author", "url", "language",
        "theme_color", "content_dir", "output_dir",
    }
    kwargs = {k: str(v) for k, v in site.items() if k in known}
    cfg = SiteConfig(root=root, **kwargs)
    override = url or os.environ.get("PAGELY_URL")
    if override:
        cfg = cfg.with_url(override)
    return cfg.with_url(cfg.url)
