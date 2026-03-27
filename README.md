# Zotero Research Plugin for Claude Code

A Claude Code plugin for searching, reading, and comparing papers and books in your Zotero library. Uses the [Zotero MCP server](https://github.com/agents365-ai/zotero-mcp) for library access and the [`zot` CLI](https://github.com/agents365-ai/zotero-cli-cc) for targeted PDF extraction.

## Skills

The plugin provides three skills that trigger automatically based on your query:

### zotero-find
Discover items in your library by topic, author, or title. Runs parallel semantic + keyword searches and ranks results by confidence.

```
"Which papers do I have about p-multigrid methods?"
"Do I have anything by Stomakhin?"
"What do I have on artificial compressibility for incompressible flow?"
```

### zotero-read
Extract content from a specific paper or book with precise page/section references. Direct quotes are always separated from AI-generated summaries so you can verify claims.

```
"What does the Hesthaven book say about boundary conditions for DG methods?"
"Read section 5 of the Stomakhin snow paper"
"Extract the constitutive model equations from that paper"
```

### zotero-compare
Compare and synthesize content across multiple items. Reads relevant sections in parallel and produces structured comparisons with source attribution.

```
"Compare the constitutive models in the Stomakhin and Hu papers"
"How do these two papers differ in their approach to time integration?"
```

## Installation

### Prerequisites

1. **Zotero** must be running locally.

2. **Zotero MCP server** — install and configure:
   ```bash
   pip install zotero-mcp
   ```
   Add to your `~/.claude.json` under `mcpServers`:
   ```json
   {
     "mcpServers": {
       "zotero": {
         "type": "stdio",
         "command": "zotero-mcp",
         "args": [],
         "env": {
           "ZOTERO_LOCAL": "true",
           "ZOTERO_API_KEY": "<your-api-key>",
           "ZOTERO_LIBRARY_ID": "<your-library-id>",
           "ZOTERO_LIBRARY_TYPE": "user"
         }
       }
     }
   }
   ```
   Get your API key at https://www.zotero.org/settings/keys. Your library ID is visible in your Zotero web library URL.

3. **`zot` CLI** (required for reading specific pages from large documents):
   ```bash
   uv tool install zotero-cli-cc
   ```

### Install the plugin

**Option A: From GitHub (recommended)**
```
/plugin marketplace add github:philipnickel/zotero-research-plugin
/plugin install zotero-research@philipnickel-zotero-research-plugin
```

**Option B: Local development**
```bash
claude --plugin-dir /path/to/zotero-research-plugin
```

## How it works

### Search strategy
`zotero-find` classifies your query (author, topic, title, or content) and runs only the relevant search modes:

- **Semantic search** — AI embeddings for conceptual matching ("papers about snow simulation")
- **Keyword search** — Zotero's full-text index for precise term matching ("p-multigrid")
- **Advanced search** — structured multi-field queries (author + year)

Results are cross-validated: items found by multiple search modes rank higher.

### Reading strategy
`zotero-read` uses a two-phase approach to control cost:

1. **Phase 1:** Get the PDF outline, identify the top 3-4 relevant sections (~30 pages max), extract and present with quotes
2. **Phase 2:** If you need more depth, ask — additional sections are extracted on demand

### Quote/summary separation
All extracted content follows a strict presentation rule: direct quotes from the source appear in blockquotes with exact page references, clearly separated from AI-generated summaries. This ensures you can always verify what the document actually says vs. what the AI interpreted.

## Pre-approving MCP tools (optional)

To allow subagents (parallel search, background tasks) to use Zotero tools without interactive approval, add this to `~/.claude/settings.json`:

```json
{
  "permissions": {
    "allow": [
      "mcp__zotero__zotero_search_items",
      "mcp__zotero__zotero_semantic_search",
      "mcp__zotero__zotero_advanced_search",
      "mcp__zotero__zotero_get_collections",
      "mcp__zotero__zotero_search_collections",
      "mcp__zotero__zotero_get_collection_items",
      "mcp__zotero__zotero_get_item_metadata",
      "mcp__zotero__zotero_get_pdf_outline",
      "mcp__zotero__zotero_get_item_fulltext",
      "mcp__zotero__zotero_get_annotations",
      "mcp__zotero__zotero_get_notes",
      "mcp__zotero__zotero_search_by_citation_key",
      "Bash(zot:*)"
    ]
  }
}
```

## License

MIT
