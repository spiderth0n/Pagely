# Pagely for Replin

`pagely-manifest.json` describes the Pagely MCP server (4 tools) in Replin's manifest format.
It is checked against the real tool list by `tests/test_pagely.py`.

```bash
replin convert examples/replin/pagely-manifest.json claude_desktop --out dist
replin convert examples/replin/pagely-manifest.json generic_mcp --out dist
replin convert examples/replin/pagely-manifest.json android_shell --out dist
replin convert examples/replin/pagely-manifest.json ios_shell --out dist
```
