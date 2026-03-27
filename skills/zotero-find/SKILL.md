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

Find and identify items in the user's Zotero library. This skill focuses on **discovery** — figuring out *which* papers/books are relevant. For deep reading, hand off to `zotero-read`. For comparing papers, hand off to `zotero-compare`.

## Step 1: Scope to a collection

Before searching, help the user narrow the search space. This avoids wasting time searching the entire library when results would be more precise within a specific collection.

```
mcp__zotero__zotero_get_collections()
```

Present the collections as a short list and ask the user which one(s) to search in. For example:

> I found these collections in your library:
> 1. DG-SpecialCourse (12 items)
> 2. MPM-Research (8 items)
> 3. CUDA-Papers (5 items)
>
> Which collection(s) should I search in, or should I search all?

**Skip scoping when:**
- The user's query is very specific (exact title, citekey, or "that Hesthaven book")
- The user explicitly says "search everything" or "across my whole library"
- There are very few collections (< 3)

## Step 2: Parallel multi-mode search

Launch **two parallel searches** to maximize recall, then cross-validate:

### Subagent A: Semantic search (conceptual matching)
```
mcp__zotero__zotero_semantic_search(query="<natural language query>", limit=10)
```
If a collection filter is available, pass it via the `filters` parameter.

Semantic search is good at understanding *what* the user means even if they don't use the exact terms from the paper. It finds conceptually related items.

### Subagent B: Keyword search (precision matching)
```
mcp__zotero__zotero_search_items(query="<key terms>", qmode="everything", limit=10)
```
The `qmode="everything"` searches Zotero's full-text index — it matches terms inside the actual PDFs, not just title/author/year.

For author-specific queries, also run with `qmode="titleCreatorYear"`:
```
mcp__zotero__zotero_search_items(query="<author name>", qmode="titleCreatorYear", limit=10)
```

### Search query tips
- For topic queries: use the user's natural language for semantic, extract key technical terms for keyword
- For author queries: try both "Lastname" and "Firstname Lastname" in keyword search
- For title queries: use a distinctive fragment, not the full title
- Users often misspell author names — try alternate spellings if no results
- If a keyword search returns no results, simplify: try just the first author's last name, or a single distinctive term from the title. Compound queries like "Hu MLS-MPM" may fail if the index doesn't tokenize them well — try "Hu" alone or "MLS-MPM" alone.

### When semantic and keyword results don't overlap
If the two search modes return completely different result sets with zero overlap, this is informative:
- **Keyword-only hits** are likely the most precise — they contain the exact terms the user asked about
- **Semantic-only hits** may be conceptually related but use different terminology
- Flag this divergence to the user — it means the topic may be described with different vocabulary across papers

## Step 3: Merge and rank results

Combine results from both searches:

1. **High confidence** — items found by both semantic AND keyword search. These go to the top.
2. **Keyword-only hits** — found in full-text index but not semantically matched. Likely a direct term match — keep these, they're precise.
3. **Semantic-only hits** — conceptually related but no keyword match. Flag these as "possibly relevant" — the semantic model thought they were related but the exact terms aren't there.

**Deduplicate by item key** — the same paper may appear in both result sets.

**If scoped to a collection:** cross-reference results against `zotero_get_collection_items(collection_key=...)` to filter out items not in the target collection. Only do this if the keyword search couldn't be scoped directly.

## Step 4: Present results

Show results as a concise, scannable list:

> **Found 4 relevant items in DG-SpecialCourse:**
>
> 1. **Hesthaven & Warburton (2008)** — *Nodal Discontinuous Galerkin Methods* [book]
>    Matched on: full-text ("p-multigrid", "Navier-Stokes") + semantic
>
> 2. **Fidkowski et al. (2005)** — *p-Multigrid solution of high-order DG discretizations* [paper]
>    Matched on: full-text ("p-multigrid") + semantic
>
> 3. **Ferrer (2012)** — *A high-order DG solver for stability analysis* [paper]
>    Matched on: semantic only (possibly relevant)

Include:
- Author, year, title, item type
- Which search mode(s) matched (helps the user gauge confidence)
- Citekey if available (useful for follow-up with `zotero-read`)

**Do not** extract PDF content at this stage — that's `zotero-read`'s job.

## Handoff

After presenting results, if the user wants to dig deeper into a specific item:
- "What does it say about X?" → triggers `zotero-read`
- "Compare these two" → triggers `zotero-compare`
- "Give me the BibTeX" → use `mcp__zotero__zotero_get_item_metadata(item_key="<KEY>", format="bibtex")`

## Tools reference

| Tool | Purpose |
|------|---------|
| `zotero_get_collections` | List all collections (for scoping) |
| `zotero_search_collections` | Find a collection by name |
| `zotero_get_collection_items` | List items in a collection |
| `zotero_semantic_search` | AI-powered conceptual search |
| `zotero_search_items` | Keyword search (title/author/year or full-text) |
| `zotero_advanced_search` | Multi-criteria structured search |
| `zotero_get_item_metadata` | Get metadata, abstract, BibTeX |
