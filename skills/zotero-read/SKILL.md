---
name: zotero-read
description: >
  Read and extract content from a specific paper or book in the user's Zotero library.
  Use this skill when the user wants to know what a specific item says about a topic,
  needs content from particular sections/pages, or asks questions that require reading
  the actual document. Triggers on: "what does [paper] say about X", "read chapter 3",
  "find the section on X in [book]", "extract the equation for X", "summarize [paper]",
  or any request that requires extracting content from a known Zotero item. This skill
  assumes the item is already identified — if the user hasn't specified which paper/book,
  use zotero-find first.
---

# Zotero Read

Extract and present content from a specific item in the user's Zotero library. This skill is about **reading** — getting precise content with page/section references.

## Prerequisites

- **`zot` CLI**: Required for targeted page extraction. Install with `uv tool install zotero-cli-cc`.
- **MCP zotero server**: Must be configured and running.

## Step 1: Identify the item

The user should have already identified which item they want to read (via `zotero-find` or by naming it directly). If not clear, ask.

If you have a title/author, resolve to an item key:
```
mcp__zotero__zotero_search_items(query="Hesthaven Warburton", limit=3)
```
If you have a citekey:
```
mcp__zotero__zotero_search_by_citation_key(citation_key="hesthaven2008")
```

## Step 2: Get structure first

**Always get metadata and the PDF outline before reading content.** This is critical — it tells you where to look and prevents wasting context on irrelevant pages.

Run in parallel:
```
mcp__zotero__zotero_get_item_metadata(item_key="<KEY>")
mcp__zotero__zotero_get_pdf_outline(item_key="<KEY>")
```

The outline gives you a table of contents with PDF page numbers (e.g., "7.4 The incompressible Navier-Stokes equations (p. 309)").

**Important:** These are PDF page numbers (starting from page 1 of the PDF file), which may differ from printed page numbers. Use PDF page numbers with `zot pdf --pages`.

## Step 3: Extract content

Choose the extraction strategy based on document size:

### Short papers (< 20 pages)
Use fulltext — it's fast and gets everything:
```
mcp__zotero__zotero_get_item_fulltext(item_key="<KEY>")
```

### Large documents (books, long papers)
**Never use fulltext for large documents** — it dumps everything and overwhelms context.

Instead, use the outline from Step 2 to identify **all** relevant sections — scan the entire outline, not just the first cluster of matches. A topic like "boundary conditions" may appear in multiple chapters (e.g., Chapter 6 for hyperbolic problems AND Chapter 7 for elliptic problems). Missing a later chapter means missing significant content.

Then extract targeted page ranges:

```bash
zot pdf <KEY> --pages 308-314
```

If multiple sections are relevant, spawn **parallel subagents** to read different page ranges simultaneously. Each subagent must return:
- The exact page numbers where information was found
- The section/chapter name
- The extracted content

Subagent prompt template:
```
Run `zot pdf <KEY> --pages <range>` to extract pages <range>.
Find information relevant to: <user's question>
For every finding, format as:
  "Section X.Y 'Section Name' (pp. A-B): <content>"
```

### Annotations and highlights
If the user has annotated the PDF:
```
mcp__zotero__zotero_get_annotations(item_key="<KEY>")
```
These come with page numbers and are a great shortcut — the user already marked what matters.

## Step 4: Present with references — separating source from summary

This is the most important step. The user must always be able to distinguish between **what the document actually says** and **your interpretation/summary**. Mixing these is dangerous — it can present hallucinated content as if it came from the source.

### Structure every finding as:

**1. Direct quote(s) from the document** — use blockquotes, with exact page reference:

> "The exponential filter is applied in the modal space, damping the highest-order modes while preserving the lower-order content..."
> — Hesthaven & Warburton (2008), Section 6.1, p. 134

**2. Your summary/interpretation** — clearly labeled and separated:

**Summary:** The authors use modal filtering to stabilize aliasing-driven instabilities. The filter transfer function (Eq. 6.3, p. 134) controls which modes are damped. This is relevant to your question because...

### Rules

- **Always quote first, summarize second.** The quote is the evidence; the summary is your reading of it.
- **Never paraphrase and present it as a quote.** If you can't find the exact wording, say "The authors discuss [topic] in Section X.Y (pp. N-M)" — don't fabricate a quote.
- **If you're uncertain about something, say so explicitly.** "I could not find a direct discussion of X in this document" is far better than guessing.
- **Page numbers must be verifiable.** Only cite page numbers from content you actually extracted — never guess a page number.
- **Include equation/figure/table numbers** when they exist — these are unambiguous anchors the user can verify.

### Format reference:
- `(Author Year, Section X.Y, p. N)` for single-page references
- `(Author Year, Section X.Y, pp. N-M)` for page ranges

## Step 5: Citations on request

If the user needs citation data:
```
mcp__zotero__zotero_get_item_metadata(item_key="<KEY>", format="bibtex")
```
Or via CLI:
```bash
zot export <KEY>              # BibTeX (default)
zot export <KEY> --format csl-json
```

## Tools reference

| Tool | Purpose |
|------|---------|
| `zotero_search_items` | Resolve title/author to item key |
| `zotero_search_by_citation_key` | Resolve citekey to item key |
| `zotero_get_item_metadata` | Metadata, abstract, BibTeX |
| `zotero_get_pdf_outline` | Table of contents with page numbers |
| `zotero_get_item_fulltext` | Full text (short papers only, < 20 pages) |
| `zotero_get_annotations` | User's highlights and notes |
| `zot pdf <KEY> --pages X-Y` | Extract specific pages (large docs) |
| `zot export <KEY>` | Export BibTeX/CSL-JSON/RIS |

## Tips

- `zot pdf` caches extracted text locally — repeated reads of the same pages are instant.
- When the user asks about a broad topic in a large book, scan the **entire** outline for relevant sections — don't stop at the first match. A topic may be covered in multiple chapters with different emphasis (e.g., boundary conditions for hyperbolic problems in one chapter and for elliptic problems in another). Pick all relevant sections, then prioritize by relevance.
- If the outline is missing or unhelpful, try extracting the first few pages to find a table of contents, or use annotations as navigation hints.
