# Zotero Research Skills

Search, read, and compare papers and books in your Zotero library from any agent runtime — Claude Code, Claude.ai, Codex, Cursor, Cline, Windsurf, or anything else that supports [SKILL.md](https://skills.sh/)–format skills and can run shell commands.

No MCP server. No plugin wrapper. No Zotero desktop app required. Three [skills.sh](https://skills.sh/)-compatible skills, installable with a single `npx` command, driven by [env vars](#1-zotero-credentials) and [`uv`](#2-uv).

> **Status**: in development on the `web-api` branch. The `master` branch still holds an older MCP-based version of this project packaged as a Claude Code plugin. The two coexist so users can pick whichever they prefer; the skills-only flavor on `web-api` is the actively developed version going forward.

## How it works

Each skill is a short [SKILL.md](https://skills.sh/) (discovery metadata + step-by-step instructions for the agent) paired with a self-contained Python script. The scripts use [PEP 723 inline metadata](https://peps.python.org/pep-0723/) to declare their own dependencies, which `uv run` bootstraps into an ephemeral venv on first run — no `pip install`, no `requirements.txt`, no virtualenv management.

The scripts talk directly to the [Zotero Web API](https://www.zotero.org/support/dev/web_api/v3/basics) over HTTPS, so they work from any environment with internet access: your laptop, cloud sandboxes, CI, containers.

```
skills/
├── zotero-find/
│   ├── SKILL.md              # agent instructions
│   └── scripts/
│       └── zotero_find.py    # PEP 723 script, deps: httpx
├── zotero-read/
│   ├── SKILL.md
│   └── scripts/
│       └── zotero_read.py    # PEP 723 script, deps: httpx, pypdf
└── zotero-compare/
    └── SKILL.md              # orchestrates zotero_read.py — no dedicated script
```

## Prerequisites

### 1. Zotero credentials

Get them at <https://www.zotero.org/settings/keys>:
- **API key** — create a new key with *"Allow library access"* (read is enough)
- **User ID** — shown on the same page as *"Your userID for use in API calls"*

Set them as environment variables in whatever runtime you're using:

```bash
export ZOTERO_API_KEY='...'
export ZOTERO_USER_ID='12345678'
```

Persist them in your shell rc file (`~/.zshrc`, `~/.bashrc`, `~/.config/fish/config.fish`) or in your agent runtime's secrets/config.

### 2. `uv`

Install if missing:

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
```

Or, if you already have Python: `pip install uv`.

That's it. `uv` will bootstrap its own Python and download the scripts' dependencies (`httpx`, `pypdf`) on first use. First run takes ~5 seconds; subsequent runs are instant.

### 3. Zotero file sync (for reading PDFs)

The `zotero-read` and `zotero-compare` skills download PDFs from Zotero cloud storage. This requires:
- **Stored attachments**, not linked files. Right-click a PDF in Zotero → *"Show File"* — if it's in `~/Zotero/storage/...`, it's stored (good). If it's in `~/Documents/...`, it's a linked file (won't work from the cloud).
- **File sync enabled** in Zotero → Preferences → Sync → File Syncing. Free tier gives 300 MB; larger libraries need a paid plan.

If an item has only a linked file, the `pages` / `outline` / `annotations` / `fulltext` subcommands will exit with a clear error. Metadata (`abstract`, `bibtex`, `metadata`) still works.

## Installation

Install all three skills with one command:

```bash
npx skills add philipnickel/zotero-research-plugin@web-api -g -a claude-code
```

Flag breakdown:
- `-g` / `--global` — install at user level (`~/.agents/skills/`) rather than project level
- `-a claude-code` — target Claude Code (use `-a '*'` to install for every agent you have configured, e.g. `cursor`, `cline`, `codex`)
- `@web-api` — pin to the branch while the skills-only rewrite is in progress; drop this (or switch to `@master`) once the branch is merged

`skills add` clones the repo to `~/.agents/skills/<skill>/` and symlinks it into each target agent's skills directory. For Claude Code that's `~/.claude/skills/<skill>/`, which Claude Code auto-discovers on session start.

### Update

```bash
npx skills update
```

### Uninstall

```bash
npx skills remove zotero-find zotero-read zotero-compare
```

### Local development (editable install)

```bash
git clone -b web-api https://github.com/philipnickel/zotero-research-plugin.git
cd zotero-research-plugin
npx skills add . -g -a claude-code
```

`skills add` accepts a local path, so you can iterate on the repo in place and the symlinks in `~/.agents/skills/` will reflect your edits immediately.

## Skills

### `zotero-find`

Discover items by topic, author, or title. Runs metadata and full-text searches in parallel and cross-validates results.

```
"Which papers do I have about p-multigrid methods?"
"Do I have anything by Stomakhin?"
"What do I have on artificial compressibility for incompressible flow?"
```

Under the hood: `uv run zotero_find.py --query "multigrid" --mode both --limit 15`.

### `zotero-read`

Extract content from a specific paper or book with precise page references. Two-phase strategy: structure/annotations first, then targeted page ranges. Caches PDFs at `/tmp/zotero-cache/` for repeated reads.

```
"What does the Hesthaven book say about boundary conditions for DG methods?"
"Read section 5 of the Stomakhin snow paper"
"Extract the constitutive model equations from that paper"
```

Subcommands: `abstract`, `metadata`, `children`, `bibtex`, `fulltext`, `outline`, `pages KEY RANGE`, `annotations`, `notes`.

### `zotero-compare`

Compare and synthesize content across multiple items. Reads relevant sections in parallel and produces structured comparisons with source attribution. Orchestrates `zotero_read.py` — no script of its own.

```
"Compare the constitutive models in the Stomakhin and Hu papers"
"How do these two papers differ in their approach to time integration?"
```

## Design principles

1. **Runtime-agnostic** — pure shell + Python, no MCP, no plugin-specific tool names, no runtime-specific path assumptions inside the scripts
2. **Minimal dependencies** — `uv` + `httpx` + `pypdf`. Everything else is stdlib. `pypdf` is pure Python, so no poppler / `pdftotext` binary needed
3. **JSON in, JSON out** — scripts take CLI args, emit JSON to stdout, errors to stderr, exit codes for branch logic. The agent parses structured output instead of greping text
4. **Quote/summary separation** — extracted content is always attributable to specific page numbers. The SKILL.md files enforce that quotes must be verbatim and summaries must be clearly labeled
5. **Caching is disk-based and content-keyed** — PDFs cache by attachment key at `/tmp/zotero-cache/`. Repeated reads are free

## Why not MCP, why not a plugin?

The older `zotero-research` plugin (on `master`) used the [Zotero MCP server](https://github.com/agents365-ai/zotero-mcp), which required a local Zotero desktop app running, a `pip install` of the MCP package, and Claude-Code-specific MCP configuration in `~/.claude.json`. It also exposed Claude-Code-specific tool names (`mcp__zotero__zotero_search_items`) that wouldn't port to Codex, Cursor, or any other runtime. It was packaged as a Claude Code plugin to tie all of that together.

Going pure Web API + SKILL.md-format skills drops all of that. One config surface (env vars), one install step (`uv`), one install command (`npx skills add`), one set of skills that works everywhere SKILL.md works. No plugin wrapper needed.

The trade-off: **no AI semantic search**. The MCP server had an embedding-based semantic mode (`zotero_semantic_search`); the Web API doesn't. In practice, running metadata and full-text searches in parallel with smart query classification covers most of what semantic search did — but if you rely on fuzzy conceptual discovery ("papers about snow simulation" matching a paper titled "Material Point Method for Viscoelastic Materials"), you'll notice the gap.

## Troubleshooting

**`ERROR: Set ZOTERO_API_KEY and ZOTERO_USER_ID env vars`**
They're not exported in the current shell. Check with `env | grep ZOTERO`.

**`HTTP 403: Forbidden`**
API key is wrong, expired, or missing library read permission. Regenerate at <https://www.zotero.org/settings/keys>.

**`HTTP 404: Not Found`**
Wrong `ZOTERO_USER_ID`, or the item key doesn't exist in your library.

**`HTTP 429: Too Many Requests`**
You hit Zotero's rate limit. Wait for the `Retry-After` seconds indicated in the response.

**`No PDF attachment found under item XXX`**
The item either has no attachment, has a linked (not stored) file, or has a non-PDF attachment. Check with `uv run zotero_read.py children XXX`.

**First `uv run` is slow (~5s)**
`uv` is downloading `httpx` and `pypdf` into its cache. Subsequent runs use the cached venv and are instant.

## License

MIT
