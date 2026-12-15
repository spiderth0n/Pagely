# Pagely

**Free website, blog and portfolio generator for GitHub Pages.** Write Markdown, run one command (or let GitHub Actions do it), and get a fast, responsive, installable site with RSS, tags and offline reading on your phone.

Pagely is a small Python static site generator plus an MCP server, so AI assistants can write and publish posts too. It works on desktop and mobile: the generated site is a PWA, and [Replin](https://github.com/spiderth0n/Replin) can package the MCP server for Claude Desktop, generic MCP clients, Android and iOS.

## Features

- Markdown posts and pages with simple front matter (`title`, `date`, `tags`, `summary`, `draft`, `slug`, `order`)
- Responsive, mobile-first theme (works at 360px and on desktop), automatic dark mode
- RSS feed, sitemap, tag pages, 404 page
- PWA: `manifest.webmanifest`, service worker, offline fallback page, install button
- GitHub Actions workflow that builds and deploys to GitHub Pages
- MCP tools: `create_post`, `list_posts`, `build_site`, `preview_url`
- One runtime dependency (`markdown`)

## Quick start

```bash
git clone https://github.com/spiderth0n/Pagely && cd Pagely
make install          # creates .venv and installs Pagely with dev extras
make test             # pytest
make demo             # builds site/ into site/dist and runs an MCP handshake
make run              # preview at http://127.0.0.1:8000
```

Start your own site:

```bash
pip install git+https://github.com/spiderth0n/Pagely
pagely init my-site && cd my-site
pagely new "My first post" --tags notes
pagely serve                     # local preview
git init -b main && git add . && git commit -m "My site"
# push to GitHub, then Settings > Pages > Source: GitHub Actions
```

`pagely init` writes a `.github/workflows/pages.yml` that builds and deploys on every push to `main`. Set `url` in `pagely.toml` to your Pages address.

## Content layout

```
pagely.toml
content/
  posts/2026-12-01-welcome.md     # date from front matter or file name prefix
  pages/about.md                  # appears in the navigation, ordered by 'order'
```

```markdown
---
title: Hello
date: 2026-12-01
tags: [notes, pagely]
summary: Optional. Defaults to the first paragraph.
draft: false
---
Your **Markdown** here.
```

## Desktop and mobile usage

- **Desktop:** browse the site normally, subscribe to `/rss.xml`, or use Chrome/Edge's *Install* button (the footer also shows *Install app*).
- **Mobile:** open the site and choose *Add to Home Screen* (iOS Safari: Share, then Add to Home Screen; Android Chrome: Install app). After one visit every page is cached for offline reading.
- **Authoring from an AI client:** run the MCP server (below) and ask it to create and build posts.

## MCP server

```bash
pagely mcp --site site        # newline-delimited JSON-RPC over stdio
```

| Tool | What it does |
| --- | --- |
| `create_post` | Writes a new Markdown post (title, body, tags, summary, draft, date) |
| `list_posts` | Lists posts newest first, optionally by tag or including drafts |
| `build_site` | Builds HTML, RSS, sitemap, manifest and service worker into `dist/` |
| `preview_url` | Builds a preview, serves it on 127.0.0.1 and returns local and published URLs |

Claude Desktop config (manual):

```json
{ "mcpServers": { "pagely": { "command": "pagely", "args": ["mcp", "--site", "/path/to/site"] } } }
```

## Replin

[Replin](https://github.com/spiderth0n/Replin) packages MCP servers as plugins. A ready manifest is in `examples/replin/pagely-manifest.json`.

```bash
replin convert examples/replin/pagely-manifest.json claude_desktop --out dist
replin convert examples/replin/pagely-manifest.json generic_mcp --out dist
replin convert examples/replin/pagely-manifest.json android_shell --out dist
replin convert examples/replin/pagely-manifest.json ios_shell --out dist
# bundle the Python environment into the mobile payload
replin build examples/replin/pagely-manifest.json android_shell --project . --out dist
```

Or do a live handshake: `replin inspect "pagely mcp --site site"`. Mobile targets generate host-app starter code; a host app must include it.

## Architecture

```
content/*.md --> content.py (front matter + Markdown) --> builder.py --> dist/
                                                        |-- HTML pages (theme/layout.html, style.css)
                                                        |-- rss.xml, sitemap.xml
                                                        |-- manifest.webmanifest, sw.js (precache list), icons
mcp_server.py / cli.py --> content.py, builder.py, preview.py
.github/workflows/pages.yml --> pagely build --url <Pages URL> --> deploy-pages
```

Links honour the base path of `url` (e.g. `/Pagely` for project pages) and the service worker scope matches it.

## Enabling GitHub Pages

Settings > Pages > Build and deployment > Source: **GitHub Actions** (or `gh api -X POST repos/OWNER/REPO/pages -f build_type=workflow`). Push to `main` and the *Deploy site to GitHub Pages* workflow publishes `site/` of this repo at https://spiderth0n.github.io/Pagely/.

## License and EULA

- [LICENSE](LICENSE): MIT, for the source code.
- [EULA.md](EULA.md): for end users of packaged or hosted builds (for example plugins produced by Replin).
