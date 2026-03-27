---
name: zotero-compare
description: >
  Compare, contrast, or synthesize content across multiple papers or books from the user's
  Zotero library. Use this skill when the user wants to compare approaches between papers,
  synthesize findings across multiple sources, understand how different authors treat the
  same topic, or build a literature overview. Triggers on: "compare these papers",
  "how do X and Y differ in their approach to Z", "summarize what my papers say about X",
  "literature review on X", or any request requiring cross-document analysis of Zotero items.
---

# Zotero Compare

Compare, contrast, and synthesize content across multiple items in the user's Zotero library.

## Prerequisites

- Items should already be identified (via `zotero-find` or named by the user).
- `zot` CLI required for page extraction from large documents.

## Step 1: Identify the items and comparison dimension

Clarify with the user:
1. **Which items** to compare (resolve to item keys if needed)
2. **What dimension** to compare along (e.g., "how they handle boundary conditions", "their approach to time integration", "accuracy vs performance")

If the user is vague about items, suggest using `zotero-find` first. If the comparison dimension is vague, ask — a focused comparison is far more useful than a generic "compare everything."

## Step 2: Parallel extraction

Spawn **one subagent per item** to extract content relevant to the comparison dimension. This is the key efficiency gain — read all items simultaneously rather than sequentially.

Each subagent should:
1. Get the PDF outline: `mcp__zotero__zotero_get_pdf_outline(item_key="<KEY>")`
2. Identify sections relevant to the comparison dimension
3. Extract those sections with `zot pdf <KEY> --pages X-Y` (or fulltext for short papers)
4. Return structured findings with precise page/section references

Subagent prompt template:
```
You are reading "<title>" by <author> (<year>) from Zotero (item key: <KEY>).

1. Get the PDF outline: mcp__zotero__zotero_get_pdf_outline(item_key="<KEY>")
2. Identify sections related to: <comparison dimension>
3. Extract those sections using `zot pdf <KEY> --pages <range>`
4. For short papers (< 20 pages), use mcp__zotero__zotero_get_item_fulltext instead.

Return your findings as:
- **Key points** related to <comparison dimension>, each with section/page references
- **Methods/approaches** described (if applicable)
- **Equations or definitions** central to the topic (with equation numbers and page refs)
- **Limitations or assumptions** mentioned by the authors
```

## Step 3: Synthesize comparison

Once all subagents return, build a structured comparison. Choose the format that best fits the comparison:

### Table format (for feature/property comparison)
| Aspect | Paper A (Author, Year) | Paper B (Author, Year) |
|--------|----------------------|----------------------|
| Method | ... (Section X, p. N) | ... (Section Y, p. M) |
| Key result | ... | ... |

### Narrative format (for deeper conceptual comparison)
Use when the differences are nuanced or require explanation:

> **On time integration:**
> Hesthaven & Warburton (2008, Section 4.3, pp. 89-95) use explicit Runge-Kutta methods,
> arguing that... By contrast, Ferrer (2012, Section 3.1, pp. 12-14) employs implicit-explicit
> splitting because...

### Both
For complex comparisons, use a summary table followed by narrative elaboration on the most interesting differences.

## Rules

- **Separate quotes from interpretation.** For every comparison point, first show what each source actually says (direct quotes with page refs), then provide your comparative analysis. The user must always know which words are from the document and which are yours.
- **Never fabricate quotes.** If you can't find exact wording, describe what the section covers and cite the location — don't invent a quotation.
- **Every claim must have a reference** — (Author Year, Section X.Y, p. N). No unsourced statements.
- **Be honest about gaps** — if one paper doesn't address a comparison dimension, say so rather than forcing a comparison.
- **Highlight agreements and disagreements** — where papers align is as informative as where they differ.
- **Don't over-extract** — focus on the comparison dimension. The user asked for a comparison, not a full summary of each paper.

## Tools reference

| Tool | Purpose |
|------|---------|
| `zotero_search_items` | Resolve title/author to item key |
| `zotero_get_pdf_outline` | Get document structure |
| `zotero_get_item_fulltext` | Full text (short papers only) |
| `zotero_get_item_metadata` | Metadata and BibTeX |
| `zot pdf <KEY> --pages X-Y` | Targeted page extraction |
