#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.10"
# dependencies = [
#     "httpx>=0.27",
#     "pypdf>=4.3",
# ]
# ///
"""Read content from a specific Zotero item via the Web API.

Subcommands:
    metadata KEY              Print full metadata JSON for the item
    abstract KEY              Print just title, creators, year, abstract
    children KEY              List attachments, notes, annotations under the item
    bibtex KEY                Print BibTeX export
    fulltext KEY              Print Zotero's indexed full text (fast, no page numbers)
    pages KEY RANGE           Download PDF, extract a page range via pypdf
                              (RANGE is "10-15" or "7" for a single page)
    outline KEY               Download PDF, list section headings (embedded
                              outline if present, otherwise heuristic scan of
                              first 20 pages)
    annotations KEY           List user highlights/notes on the PDF
    notes KEY                 List standalone notes attached to the item

KEY is the 8-character parent item key from zotero_find.py. The script resolves
the PDF attachment automatically for pages/outline/fulltext/annotations.

Environment:
    ZOTERO_API_KEY (required)
    ZOTERO_USER_ID (required)

PDF cache: PDFs are cached at $ZOTERO_CACHE_DIR (default /tmp/zotero-cache) by
attachment key. Delete the directory to force re-download.

Exit codes: 0 success, 1 HTTP/PDF error, 2 missing env/args, 3 no PDF attachment.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path
from typing import Any

import httpx
from pypdf import PdfReader

API_BASE = "https://api.zotero.org"
CACHE_DIR = Path(os.environ.get("ZOTERO_CACHE_DIR", "/tmp/zotero-cache"))


# ---------- auth & client ----------

def require_env() -> tuple[str, str]:
    key = os.environ.get("ZOTERO_API_KEY")
    uid = os.environ.get("ZOTERO_USER_ID")
    if not key or not uid:
        sys.stderr.write(
            "ERROR: Set ZOTERO_API_KEY and ZOTERO_USER_ID env vars.\n"
        )
        sys.exit(2)
    return key, uid


def make_client(api_key: str) -> httpx.Client:
    return httpx.Client(
        headers={"Zotero-API-Key": api_key, "Zotero-API-Version": "3"},
        timeout=httpx.Timeout(60.0),
        follow_redirects=True,
    )


# ---------- item / attachment resolution ----------

def get_item(client: httpx.Client, uid: str, key: str) -> dict[str, Any]:
    r = client.get(f"{API_BASE}/users/{uid}/items/{key}")
    r.raise_for_status()
    return r.json()


def get_children(
    client: httpx.Client, uid: str, key: str
) -> list[dict[str, Any]]:
    r = client.get(f"{API_BASE}/users/{uid}/items/{key}/children")
    r.raise_for_status()
    return r.json()


def find_pdf_attachment(
    client: httpx.Client, uid: str, parent_key: str
) -> dict[str, Any]:
    """Return the first PDF attachment under the parent item."""
    children = get_children(client, uid, parent_key)
    for c in children:
        data = c.get("data", {})
        if (
            data.get("itemType") == "attachment"
            and data.get("contentType") == "application/pdf"
        ):
            return c
    sys.stderr.write(
        f"ERROR: No PDF attachment found under item {parent_key}. "
        f"This item may have no attachment, a linked (not stored) file, "
        f"or a non-PDF attachment.\n"
    )
    sys.exit(3)


def download_pdf(
    client: httpx.Client, uid: str, attachment_key: str
) -> Path:
    """Download and cache a PDF. Returns the local path."""
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    path = CACHE_DIR / f"{attachment_key}.pdf"
    if path.exists() and path.stat().st_size > 0:
        return path
    r = client.get(f"{API_BASE}/users/{uid}/items/{attachment_key}/file")
    r.raise_for_status()
    if not r.content.startswith(b"%PDF"):
        sys.stderr.write(
            f"ERROR: Downloaded content for {attachment_key} is not a PDF.\n"
        )
        sys.exit(1)
    path.write_bytes(r.content)
    return path


# ---------- content formatters ----------

def format_citation(item: dict[str, Any]) -> str:
    """Short citation string for attribution in extracted content."""
    data = item.get("data", {})
    creators = data.get("creators") or []
    last = next(
        (
            (c.get("lastName") or c.get("name") or "").strip()
            for c in creators
        ),
        "",
    )
    date = data.get("date") or ""
    year = date[:4] if len(date) >= 4 and date[:4].isdigit() else ""
    extra = " et al." if len(creators) > 1 else ""
    return f"{last}{extra} ({year})" if last else data.get("title", "")[:50]


# ---------- page extraction ----------

def parse_page_range(spec: str, total: int) -> tuple[int, int]:
    """Parse '10-15' or '7' into (start, end) 1-indexed, clamped to total."""
    spec = spec.strip()
    if "-" in spec:
        a, b = spec.split("-", 1)
        start = int(a)
        end = int(b)
    else:
        start = end = int(spec)
    start = max(1, start)
    end = min(total, end)
    if start > end:
        raise ValueError(f"Invalid page range {spec!r} (start > end or out of bounds)")
    return start, end


def extract_pages(pdf_path: Path, start: int, end: int) -> str:
    """Extract text from pages [start, end] inclusive, 1-indexed."""
    reader = PdfReader(str(pdf_path))
    total = len(reader.pages)
    if start > total:
        return f"(PDF has only {total} pages; requested page {start})"
    out_parts: list[str] = []
    for p in range(start, min(end, total) + 1):
        text = reader.pages[p - 1].extract_text() or ""
        out_parts.append(f"\n--- Page {p} ---\n{text.strip()}\n")
    return "".join(out_parts)


# ---------- outline discovery ----------

HEADING_RE = re.compile(
    r"^\s*("
    r"(?:Chapter|Section|Part)\s+\d+[\s:.\-]*\S+"  # "Chapter 1: Intro"
    r"|(?:\d+(?:\.\d+)*)\s+[A-Z][^\n]{2,80}"       # "1 Intro", "2.3 Methods"
    r"|[A-Z][A-Z\s]{4,60}"                          # "INTRODUCTION" all caps
    r")\s*$"
)


def flatten_outline(outline: Any, reader: PdfReader, depth: int = 0) -> list[dict[str, Any]]:
    """Turn pypdf's nested outline list into flat [{title, page, depth}]."""
    out: list[dict[str, Any]] = []
    if outline is None:
        return out
    for entry in outline:
        if isinstance(entry, list):
            out.extend(flatten_outline(entry, reader, depth + 1))
            continue
        title = getattr(entry, "title", None) or str(entry)
        try:
            page = reader.get_destination_page_number(entry) + 1
        except Exception:
            page = None
        out.append({"title": title.strip(), "page": page, "depth": depth})
    return out


def discover_outline(pdf_path: Path, scan_pages: int = 20) -> dict[str, Any]:
    """Return embedded outline if present; otherwise heuristic scan."""
    reader = PdfReader(str(pdf_path))
    total = len(reader.pages)
    try:
        embedded = reader.outline
    except Exception:
        embedded = None

    if embedded:
        entries = flatten_outline(embedded, reader)
        if entries:
            return {
                "source": "embedded",
                "total_pages": total,
                "entries": entries,
            }

    # Heuristic fallback: scan first N pages for lines that look like headings.
    entries: list[dict[str, Any]] = []
    for p in range(1, min(scan_pages, total) + 1):
        text = reader.pages[p - 1].extract_text() or ""
        for line in text.splitlines():
            line = line.strip()
            if 3 <= len(line) <= 80 and HEADING_RE.match(line):
                entries.append(
                    {"title": line, "page": p, "depth": 0}
                )
    # Dedupe consecutive duplicates (same line across page wraps)
    dedup: list[dict[str, Any]] = []
    for e in entries:
        if not dedup or dedup[-1]["title"] != e["title"]:
            dedup.append(e)
    return {
        "source": "heuristic",
        "total_pages": total,
        "scanned_pages": min(scan_pages, total),
        "entries": dedup,
    }


# ---------- subcommand handlers ----------

def cmd_metadata(client: httpx.Client, uid: str, key: str) -> int:
    item = get_item(client, uid, key)
    json.dump(item, sys.stdout, indent=2, ensure_ascii=False)
    sys.stdout.write("\n")
    return 0


def cmd_abstract(client: httpx.Client, uid: str, key: str) -> int:
    item = get_item(client, uid, key)
    data = item.get("data", {})
    creators = [
        (c.get("lastName") or c.get("name") or "").strip()
        for c in (data.get("creators") or [])
    ]
    out = {
        "key": item.get("key"),
        "title": data.get("title", ""),
        "creators": [c for c in creators if c],
        "date": data.get("date", ""),
        "itemType": data.get("itemType", ""),
        "abstract": data.get("abstractNote", ""),
        "tags": [t.get("tag") for t in (data.get("tags") or [])],
    }
    json.dump(out, sys.stdout, indent=2, ensure_ascii=False)
    sys.stdout.write("\n")
    return 0


def cmd_children(client: httpx.Client, uid: str, key: str) -> int:
    children = get_children(client, uid, key)
    out = []
    for c in children:
        d = c.get("data", {})
        out.append(
            {
                "key": c.get("key"),
                "itemType": d.get("itemType"),
                "contentType": d.get("contentType"),
                "linkMode": d.get("linkMode"),
                "filename": d.get("filename"),
                "title": d.get("title"),
            }
        )
    json.dump({"parent": key, "children": out, "count": len(out)},
              sys.stdout, indent=2, ensure_ascii=False)
    sys.stdout.write("\n")
    return 0


def cmd_bibtex(client: httpx.Client, uid: str, key: str) -> int:
    r = client.get(
        f"{API_BASE}/users/{uid}/items/{key}",
        params={"format": "bibtex"},
    )
    r.raise_for_status()
    sys.stdout.write(r.text)
    if not r.text.endswith("\n"):
        sys.stdout.write("\n")
    return 0


def cmd_fulltext(client: httpx.Client, uid: str, key: str) -> int:
    attachment = find_pdf_attachment(client, uid, key)
    akey = attachment["key"]
    r = client.get(f"{API_BASE}/users/{uid}/items/{akey}/fulltext")
    if r.status_code == 404:
        sys.stderr.write(
            f"No indexed full text for attachment {akey}. "
            f"Try `pages {key} 1-10` to download and extract directly.\n"
        )
        return 1
    r.raise_for_status()
    data = r.json()
    out = {
        "item": key,
        "attachment": akey,
        "indexed_chars": data.get("indexedChars"),
        "total_chars": data.get("totalChars"),
        "indexed_pages": data.get("indexedPages"),
        "total_pages": data.get("totalPages"),
        "content": data.get("content", ""),
    }
    json.dump(out, sys.stdout, indent=2, ensure_ascii=False)
    sys.stdout.write("\n")
    return 0


def cmd_pages(
    client: httpx.Client, uid: str, key: str, range_spec: str
) -> int:
    item = get_item(client, uid, key)
    citation = format_citation(item)
    attachment = find_pdf_attachment(client, uid, key)
    akey = attachment["key"]
    pdf_path = download_pdf(client, uid, akey)

    reader = PdfReader(str(pdf_path))
    total = len(reader.pages)
    start, end = parse_page_range(range_spec, total)

    text = extract_pages(pdf_path, start, end)
    out = {
        "item": key,
        "attachment": akey,
        "citation": citation,
        "total_pages": total,
        "requested_range": range_spec,
        "extracted_range": f"{start}-{end}",
        "text": text,
    }
    json.dump(out, sys.stdout, indent=2, ensure_ascii=False)
    sys.stdout.write("\n")
    return 0


def cmd_outline(client: httpx.Client, uid: str, key: str) -> int:
    attachment = find_pdf_attachment(client, uid, key)
    akey = attachment["key"]
    pdf_path = download_pdf(client, uid, akey)
    result = discover_outline(pdf_path)
    result["item"] = key
    result["attachment"] = akey
    json.dump(result, sys.stdout, indent=2, ensure_ascii=False)
    sys.stdout.write("\n")
    return 0


def cmd_annotations(client: httpx.Client, uid: str, key: str) -> int:
    """List user's highlights/notes on the PDF. Annotations are children of
    the attachment (not the parent item)."""
    attachment = find_pdf_attachment(client, uid, key)
    akey = attachment["key"]
    r = client.get(f"{API_BASE}/users/{uid}/items/{akey}/children")
    r.raise_for_status()
    children = r.json()
    annotations = []
    for c in children:
        d = c.get("data", {})
        if d.get("itemType") != "annotation":
            continue
        annotations.append(
            {
                "key": c.get("key"),
                "type": d.get("annotationType"),
                "text": d.get("annotationText", ""),
                "comment": d.get("annotationComment", ""),
                "pageLabel": d.get("annotationPageLabel"),
                "color": d.get("annotationColor"),
            }
        )
    json.dump(
        {"item": key, "attachment": akey, "count": len(annotations),
         "annotations": annotations},
        sys.stdout, indent=2, ensure_ascii=False,
    )
    sys.stdout.write("\n")
    return 0


def cmd_notes(client: httpx.Client, uid: str, key: str) -> int:
    """Standalone notes attached to the parent item."""
    children = get_children(client, uid, key)
    notes = []
    for c in children:
        d = c.get("data", {})
        if d.get("itemType") != "note":
            continue
        notes.append(
            {
                "key": c.get("key"),
                "note": d.get("note", ""),
            }
        )
    json.dump(
        {"item": key, "count": len(notes), "notes": notes},
        sys.stdout, indent=2, ensure_ascii=False,
    )
    sys.stdout.write("\n")
    return 0


# ---------- argparse ----------

def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        description="Read content from a Zotero item via the Web API.",
    )
    sub = p.add_subparsers(dest="cmd", required=True)

    for name, helptext in [
        ("metadata", "Full item metadata as JSON"),
        ("abstract", "Title, creators, date, abstract, tags"),
        ("children", "List attachments, notes, annotations under the item"),
        ("bibtex", "BibTeX export"),
        ("fulltext", "Zotero's indexed full text (fast, no page numbers)"),
        ("outline", "PDF section headings (embedded or heuristic)"),
        ("annotations", "User highlights and notes on the PDF"),
        ("notes", "Standalone notes attached to the item"),
    ]:
        sp = sub.add_parser(name, help=helptext)
        sp.add_argument("key", help="8-character parent item key")

    sp_pages = sub.add_parser("pages", help="Extract a page range from the PDF")
    sp_pages.add_argument("key", help="8-character parent item key")
    sp_pages.add_argument("range", help="Page range, e.g. '10-15' or '7'")

    return p


def main() -> int:
    args = build_parser().parse_args()
    api_key, uid = require_env()

    try:
        with make_client(api_key) as client:
            if args.cmd == "metadata":
                return cmd_metadata(client, uid, args.key)
            if args.cmd == "abstract":
                return cmd_abstract(client, uid, args.key)
            if args.cmd == "children":
                return cmd_children(client, uid, args.key)
            if args.cmd == "bibtex":
                return cmd_bibtex(client, uid, args.key)
            if args.cmd == "fulltext":
                return cmd_fulltext(client, uid, args.key)
            if args.cmd == "pages":
                return cmd_pages(client, uid, args.key, args.range)
            if args.cmd == "outline":
                return cmd_outline(client, uid, args.key)
            if args.cmd == "annotations":
                return cmd_annotations(client, uid, args.key)
            if args.cmd == "notes":
                return cmd_notes(client, uid, args.key)
    except httpx.HTTPStatusError as e:
        sys.stderr.write(
            f"HTTP {e.response.status_code}: {e.response.text[:300]}\n"
        )
        return 1
    except httpx.HTTPError as e:
        sys.stderr.write(f"HTTP error: {e}\n")
        return 1
    except ValueError as e:
        sys.stderr.write(f"ERROR: {e}\n")
        return 2

    sys.stderr.write(f"Unknown command: {args.cmd}\n")
    return 2


if __name__ == "__main__":
    sys.exit(main())
