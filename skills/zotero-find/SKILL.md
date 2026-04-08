---
name: zotero-find
description: >
  Find papers, books, and references in the user's Zotero library by topic, author, or title.
  Use this skill whenever the user wants to find, locate, or discover items in their research
  library. Triggers on: "find papers about X", "what do I have on X", "search my library",
  "which paper covers X", "do I have anything by [author]", "that paper about X", or any
  question that requires identifying which items in Zotero are relevant — even if the user
  doesn't say "Zotero" explicitly. Also triggers when the user asks a content question like
  "which paper explains how to do X" — that requires searching inside documents, not just metadata.
---

# Zotero Find

Discover items in the user's Zotero library via the Zotero Web API. Runtime-agnostic — works in Claude Code, Codex, Cursor, or any agent with a shell tool. For reading a specific item, hand off to `zotero-read`. For comparing, hand off to `zotero-compare`.

## Prerequisites

1. **Environment variables** (set once in the runtime's environment):
   - `ZOTERO_API_KEY` — https://www.zotero.org/settings/keys (needs library read access)
   - `ZOTERO_USER_ID` — numeric ID, same settings page

2. **`uv`** — the script uses PEP 723 inline dependencies, bootstrapped by `uv run`. Install if missing: `curl -LsSf https://astral.sh/uv/install.sh | sh`. First run downloads `httpx` (~5s); subsequent runs use the cached venv (~20ms).

## Locating the script

The search script lives at `scripts/zotero_find.py` in the same directory as this SKILL.md. When installed via `npx skills add`, this resolves to `~/.agents/skills/zotero-find/scripts/zotero_find.py` (with a symlink into `~/.claude/skills/` for Claude Code).

In all the examples below, `zotero_find.py` stands for that absolute path. A reliable way to find it in any runtime:

```bash
SCRIPT="$(dirname "$(realpath "${BASH_SOURCE[0]:-$0}")")/scripts/zotero_find.py"
# or, if you know the canonical install location:
SCRIPT="$HOME/.agents/skills/zotero-find/scripts/zotero_find.py"
```

## Step 1: Classify the query

| Query type | Example | Strategy |
|---|---|---|
| **Author** | "anything by Stomakhin" | `--mode metadata` |
| **Topic / keyword** | "papers about p-multigrid" | `--mode both` (default) |
| **Specific item** | "the Hesthaven book" | `--mode metadata` |
| **Content question** | "which paper explains multigrid smoothers" | `--mode fulltext` |
| **Author + year** | "Stomakhin 2013" | `--mode metadata`, then filter results by `year` field client-side |

## Step 2: Run the search

**Topic / keyword (default, runs metadata + full-text in parallel and merges):**
```bash
uv run zotero_find.py --query "multigrid" --limit 15
```

**Author query:**
```bash
uv run zotero_find.py --query "Stomakhin" --mode metadata --limit 5
```

**Content question (full-text only):**
```bash
uv run zotero_find.py --query "vertex patch smoother" --mode fulltext --limit 10
```

**Scoped to a collection:**
```bash
uv run zotero_find.py --query "multigrid" --collection HN3XX96E --limit 10
```

**List all collections:**
```bash
uv run zotero_find.py --list-collections
```

## Step 3: Read the JSON output

The script prints JSON to stdout with this shape:

```json
{
  "query": "multigrid",
  "mode": "both",
  "collection": null,
  "count": 7,
  "results": [
    {
      "key": "DFXGQV8D",
      "title": "Multigrid p-Robustness at Jacobi Speeds...",
      "creators": ["Wichrowski"],
      "year": "2025",
      "itemType": "preprint",
      "collections": ["HN3XX96E"],
      "abstract": "Vertex-patch smoothers are essential...",
      "match": "metadata+fulltext"
    },
    ...
  ]
}
```

The `match` field is the ranking signal:
- **`metadata+fulltext`** — found in both searches; highest confidence, top of list
- **`metadata`** — title/creator match; precise
- **`fulltext`** — mentions the term inside the PDF; present in `--mode fulltext` or `--mode both`

Results are pre-sorted by confidence. Trust the order.

## Step 4: Collection scoping (conditional)

Only scope to a collection if the query mentions a domain keyword that might match a collection name. Otherwise skip this step.

1. Run `--list-collections`
2. Client-side match the collection names against the query (substring or fuzzy match)
3. If a relevant collection is found, ask the user: *"I see a 'Multigrid Methods' collection — should I search there, or across your whole library?"*
4. If scoping, re-run the search with `--collection <KEY>`

**Skip scoping entirely when:** the query is very specific (exact title, author, citekey) or the user says "across my whole library".

## Step 5: Present

Scannable list, one item per line block. Include the 8-character Zotero key, author(s), year, title, and the match mode:

> **Found 3 items:**
>
> 1. **Wichrowski (2025)** — *Multigrid p-Robustness at Jacobi Speeds: Efficient Matrix-Free Implementation...*
>    `DFXGQV8D` · match: metadata + fulltext · collection: Multigrid Methods
>
> 2. **Ghia et al. (1982)** — *High-Re solutions for incompressible flow using the Navier-Stokes equations and a multigrid method*
>    `FA87NP3W` · match: metadata + fulltext
>
> 3. **Zhang et al. (2010)** — *Chebyshev pseudospectral multigrid...*
>    `DEF456` · match: fulltext only (mentions multigrid in a cited section)

**Always include the 8-character Zotero key.** `zotero-read` and `zotero-compare` need it. Do not extract PDF content in this skill — that's `zotero-read`'s job.

## Fallback tips

- **Compound queries often miss.** If `--query "Hu MLS-MPM"` returns nothing, break it up: try `--query "Hu"` and `--query "MLS-MPM"` separately.
- **If metadata returns nothing**, try `--mode fulltext` — the term may only exist inside PDF text.
- **Sanity-check connectivity** with any trivial query (e.g., `--query "the" --limit 3`). If that fails, verify `ZOTERO_API_KEY` and `ZOTERO_USER_ID`.
- **HTTP 403** → wrong/expired API key. **HTTP 404** → wrong user ID. **HTTP 429** → rate-limited; wait and retry.

## Exit codes

- `0` — success
- `1` — HTTP error (network, auth, not-found)
- `2` — missing env vars or invalid arguments
