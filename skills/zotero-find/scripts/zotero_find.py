#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.10"
# dependencies = [
#     "httpx>=0.27",
# ]
# ///
"""Search a Zotero library via the Web API.

Runs metadata and/or full-text searches, merges and ranks results, emits JSON.

Examples:
    uv run zotero_find.py --query "multigrid" --mode both --limit 15
    uv run zotero_find.py --query "Stomakhin"
    uv run zotero_find.py --list-collections
    uv run zotero_find.py --query "multigrid" --collection ABCDEFGH

Environment:
    ZOTERO_API_KEY (required) — https://www.zotero.org/settings/keys
    ZOTERO_USER_ID (required) — numeric ID, same page

Exit codes:
    0 on success, 1 on HTTP error, 2 on missing env/args.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
from typing import Any

import httpx

API_BASE = "https://api.zotero.org"


def require_env() -> tuple[str, str]:
    key = os.environ.get("ZOTERO_API_KEY")
    uid = os.environ.get("ZOTERO_USER_ID")
    if not key or not uid:
        sys.stderr.write(
            "ERROR: Set ZOTERO_API_KEY and ZOTERO_USER_ID env vars.\n"
            "Get them at https://www.zotero.org/settings/keys\n"
        )
        sys.exit(2)
    return key, uid


def auth_headers(key: str) -> dict[str, str]:
    return {"Zotero-API-Key": key, "Zotero-API-Version": "3"}


async def search(
    client: httpx.AsyncClient,
    user_id: str,
    query: str,
    *,
    fulltext: bool = False,
    collection: str | None = None,
    limit: int = 15,
) -> list[dict[str, Any]]:
    """Run a single /items/top search. Returns the raw item list."""
    if collection:
        path = f"/users/{user_id}/collections/{collection}/items/top"
    else:
        path = f"/users/{user_id}/items/top"
    params: dict[str, str | int] = {"q": query, "limit": limit}
    if fulltext:
        params["qmode"] = "everything"
    r = await client.get(API_BASE + path, params=params)
    r.raise_for_status()
    return r.json()


async def list_collections(client: httpx.AsyncClient, user_id: str) -> list[dict[str, Any]]:
    r = await client.get(
        f"{API_BASE}/users/{user_id}/collections",
        params={"limit": 100},
    )
    r.raise_for_status()
    return r.json()


def summarize(item: dict[str, Any]) -> dict[str, Any]:
    data = item.get("data", {})
    creators_raw = data.get("creators") or []
    creators = [
        (c.get("lastName") or c.get("name") or "").strip()
        for c in creators_raw
    ]
    creators = [c for c in creators if c]
    date = data.get("date") or ""
    year = date[:4] if len(date) >= 4 and date[:4].isdigit() else ""
    abstract = (data.get("abstractNote") or "").strip()
    return {
        "key": item.get("key"),
        "title": (data.get("title") or "").strip(),
        "creators": creators,
        "year": year,
        "itemType": data.get("itemType", ""),
        "collections": data.get("collections") or [],
        "abstract": abstract[:300] + ("…" if len(abstract) > 300 else ""),
    }


def merge(
    metadata_hits: list[dict[str, Any]],
    fulltext_hits: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Dedupe, tag match mode, sort by confidence."""
    meta_keys = {i.get("key") for i in metadata_hits if i.get("key")}
    full_keys = {i.get("key") for i in fulltext_hits if i.get("key")}

    by_key: dict[str, dict[str, Any]] = {}
    for item in metadata_hits + fulltext_hits:
        s = summarize(item)
        if s["key"] and s["key"] not in by_key:
            by_key[s["key"]] = s

    results = []
    for key, s in by_key.items():
        in_meta = key in meta_keys
        in_full = key in full_keys
        if in_meta and in_full:
            s["match"] = "metadata+fulltext"
            rank = 0
        elif in_meta:
            s["match"] = "metadata"
            rank = 1
        else:
            s["match"] = "fulltext"
            rank = 2
        results.append((rank, s))

    results.sort(key=lambda t: t[0])
    return [s for _, s in results]


async def main_async(args: argparse.Namespace) -> int:
    key, uid = require_env()
    async with httpx.AsyncClient(
        headers=auth_headers(key),
        timeout=httpx.Timeout(30.0),
        follow_redirects=True,
    ) as client:
        if args.list_collections:
            cols = await list_collections(client, uid)
            out = sorted(
                (
                    {
                        "key": c["key"],
                        "name": c["data"]["name"],
                        "parentCollection": c["data"].get("parentCollection") or None,
                    }
                    for c in cols
                ),
                key=lambda x: x["name"].lower(),
            )
            json.dump(
                {"collections": out, "count": len(out)},
                sys.stdout, indent=2, ensure_ascii=False,
            )
            sys.stdout.write("\n")
            return 0

        if not args.query:
            sys.stderr.write(
                "ERROR: --query is required (or use --list-collections)\n"
            )
            return 2

        if args.mode == "metadata":
            metadata_hits = await search(
                client, uid, args.query,
                collection=args.collection, limit=args.limit,
            )
            fulltext_hits: list[dict[str, Any]] = []
        elif args.mode == "fulltext":
            metadata_hits = []
            fulltext_hits = await search(
                client, uid, args.query, fulltext=True,
                collection=args.collection, limit=args.limit,
            )
        else:  # both
            metadata_hits, fulltext_hits = await asyncio.gather(
                search(client, uid, args.query,
                       collection=args.collection, limit=args.limit),
                search(client, uid, args.query, fulltext=True,
                       collection=args.collection, limit=args.limit),
            )

        results = merge(metadata_hits, fulltext_hits)
        payload = {
            "query": args.query,
            "mode": args.mode,
            "collection": args.collection,
            "count": len(results),
            "results": results,
        }
        json.dump(payload, sys.stdout, indent=2, ensure_ascii=False)
        sys.stdout.write("\n")
        return 0


def main() -> int:
    p = argparse.ArgumentParser(
        description="Search a Zotero library via the Web API.",
    )
    p.add_argument("--query", "-q", help="Search query")
    p.add_argument(
        "--mode",
        choices=["metadata", "fulltext", "both"],
        default="both",
        help="metadata (titles/creators/years), fulltext (PDF text), or both (default)",
    )
    p.add_argument("--collection", "-c", help="Scope search to a collection key")
    p.add_argument(
        "--limit", "-l", type=int, default=15,
        help="Max results per search (1-100, default 15)",
    )
    p.add_argument(
        "--list-collections", action="store_true",
        help="List all collections in the library and exit",
    )
    args = p.parse_args()

    try:
        return asyncio.run(main_async(args))
    except httpx.HTTPStatusError as e:
        sys.stderr.write(
            f"HTTP {e.response.status_code}: {e.response.text[:300]}\n"
        )
        return 1
    except httpx.HTTPError as e:
        sys.stderr.write(f"HTTP error: {e}\n")
        return 1


if __name__ == "__main__":
    sys.exit(main())
