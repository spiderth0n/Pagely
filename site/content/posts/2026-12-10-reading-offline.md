---
title: Reading offline on your phone
date: 2026-12-10
tags: [pwa, mobile]
---

Pagely sites ship with a service worker. The first visit saves every page, so you can keep reading on a train or a plane.

## How it works

| Piece | Job |
| --- | --- |
| `manifest.webmanifest` | Lets the browser install the site as an app |
| `sw.js` | Caches every page at install time |
| `offline.html` | Friendly fallback for pages that were never opened |

```python
# Build the site yourself
from pagely.config import load_config
from pagely.builder import build_site

build_site(load_config("site"))
```

Updating a post changes the cache version, so readers get the new text next time they are online.
