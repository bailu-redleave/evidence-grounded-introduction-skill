#!/usr/bin/env python3
"""Deterministic query CLI over /app/work/source_index.json for evidence-grounded-introduction (v2.0).

Supports cursor-based pagination (--after / next_cursor), inline table display,
regex search, verbatim quote lookup, bibliography inspection, and garbled-paragraph marking.
"""

import argparse
import json
import re
import sys
import unicodedata
from pathlib import Path
from typing import Any, Dict, List, Optional

sys.dont_write_bytecode = True


def die(detail: str, code: int = 1) -> int:
    print(json.dumps({"status": "error", "stage": "query_sources", "detail": detail}, ensure_ascii=False))
    return code


def norm_match(text: str) -> str:
    s = unicodedata.normalize("NFKC", text)
    s = re.sub(r"\s+", " ", s).strip().lower()
    prev = None
    while prev != s:
        prev = s
        s = re.sub(r"([\u4e00-\u9fff])\s+([\u4e00-\u9fff])", r"\1\2", s)
    return s


def filter_sources(idx: Dict[str, Any], source_filter: Optional[str]) -> List[Dict[str, Any]]:
    srcs = [s for s in (idx.get("sources") or []) if isinstance(s, dict)]
    if not source_filter:
        return srcs
    return [
        s for s in srcs
        if source_filter in (s.get("source_id"), s.get("source_file"), s.get("basename"))
    ]


def apply_after(paras: List[Dict[str, Any]], after_pid: Optional[str]) -> List[Dict[str, Any]]:
    if not after_pid:
        return paras
    for i, p in enumerate(paras):
        if p.get("paragraph_id") == after_pid:
            return paras[i + 1:]
    return paras


def main() -> int:
    parser = argparse.ArgumentParser(description="Deterministic query CLI over source_index.json.")
    parser.add_argument("--index", required=True, help="Path to /app/work/source_index.json")
    parser.add_argument("--source", default=None, help="Filter by source_id (e.g. S0), source_file, or basename")
    parser.add_argument("--after", default=None, help="Resume --pages strictly after paragraph_id cursor")
    parser.add_argument("--max-chars", type=int, default=16000)
    parser.add_argument("--limit", type=int, default=30)

    grp = parser.add_mutually_exclusive_group(required=True)
    grp.add_argument("--list-sources", action="store_true", help="List all ingested sources and bibliography stats")
    grp.add_argument("--list-bib", action="store_true", help="List parsed BibTeX/RIS/JSON bibliography entries")
    grp.add_argument("--pages", help="Dump page range (e.g. 1 or 1-3) with [source_id | p.X | PX.Y] tags & inline tables")
    grp.add_argument("--search", help="Regex search across indexed paragraphs")
    grp.add_argument("--locate-quote", help="Locate exact source_id, page, and paragraph_id for a verbatim snippet")
    args = parser.parse_args()

    idx_path = Path(args.index)
    if not idx_path.exists() or idx_path.is_dir():
        return die(f"Index file not found: {idx_path}")
    try:
        idx = json.loads(idx_path.read_text(encoding="utf-8-sig"))
        if not isinstance(idx, dict):
            return die("source_index.json root must be a JSON object.")
    except Exception as exc:
        return die(f"Failed to read {idx_path}: {exc}")

    try:
        if args.list_sources:
            out = {
                "sources": [
                    {
                        "source_id": s.get("source_id"),
                        "source_file": s.get("source_file"),
                        "role": s.get("role"),
                        "access": s.get("access"),
                        "pages": s.get("page_count"),
                        "chars": s.get("total_chars"),
                        "tables": len(s.get("tables") or []),
                        "objects": len(s.get("objects") or []),
                    }
                    for s in filter_sources(idx, args.source)
                ],
                "bibliography_count": len(idx.get("bibliography") or []),
                "hazards": idx.get("hazards") or [],
            }
            print(json.dumps(out, ensure_ascii=False, indent=2))
            return 0

        if args.list_bib:
            bib = idx.get("bibliography") or []
            print(json.dumps({"count": len(bib), "entries": bib[: args.limit]}, ensure_ascii=False, indent=2))
            return 0

        if args.pages:
            if "-" in args.pages:
                a, b = args.pages.split("-", 1)
                p0, p1 = int(a.strip()), int(b.strip())
            else:
                p0 = p1 = int(args.pages.strip())
            if p0 < 1 or p1 < p0:
                return die(f"Invalid page range: {args.pages}")
            lines: List[str] = []
            total = 0
            for src in filter_sources(idx, args.source):
                matching = [p for p in (src.get("paragraphs") or []) if p0 <= int(p["page"]) <= p1]
                matching = apply_after(matching, args.after)
                if not matching:
                    continue
                lines.append(f"=== {src['source_id']} ({src['source_file']}) | Pages {p0}-{p1} | access={src.get('access')} ===")
                last_pid = ""
                for p in matching:
                    gw = " [GARBLED - DO NOT QUOTE]" if p.get("quotable") is False else ""
                    blk = f"[{src['source_id']} | p.{p['page']} | {p['paragraph_id']}]{gw} {p['text']}"
                    if total + len(blk) > args.max_chars and last_pid:
                        lines.append(f"... [TRUNCATED at {args.max_chars} chars; next_cursor={last_pid}; resume with --after {last_pid}]")
                        print("\n\n".join(lines))
                        return 0
                    lines.append(blk)
                    total += len(blk)
                    last_pid = str(p["paragraph_id"])
                for tb in (src.get("tables") or []):
                    tpg = int(tb.get("page", 0) or 0)
                    if p0 <= tpg <= p1 and tb.get("markdown"):
                        tblk = f"[[Table {tb.get('table_index')} p.{tpg}]]\n{tb['markdown']}"
                        if total + len(tblk) <= args.max_chars:
                            lines.append(tblk)
                            total += len(tblk)
            print("\n\n".join(lines) if lines else f"No paragraphs found for pages '{args.pages}'.")
            return 0

        if args.search:
            rx = re.compile(args.search, re.IGNORECASE)
            hits: List[Dict[str, Any]] = []
            for src in filter_sources(idx, args.source):
                for p in (src.get("paragraphs") or []):
                    m = rx.search(p.get("text", ""))
                    if m:
                        st = max(0, m.start() - 70)
                        ed = min(len(p["text"]), m.end() + 140)
                        hits.append({
                            "source_id": src["source_id"],
                            "source_file": src["source_file"],
                            "page": p["page"],
                            "paragraph_id": p["paragraph_id"],
                            "matched": m.group(0),
                            "snippet": p["text"][st:ed],
                        })
                        if len(hits) >= args.limit:
                            print(json.dumps({"pattern": args.search, "hit_count": len(hits), "truncated": True, "hits": hits}, ensure_ascii=False, indent=2))
                            return 0
            print(json.dumps({"pattern": args.search, "hit_count": len(hits), "truncated": False, "hits": hits}, ensure_ascii=False, indent=2))
            return 0

        if args.locate_quote:
            nq = norm_match(args.locate_quote)
            matches: List[Dict[str, Any]] = []
            for src in filter_sources(idx, args.source):
                for p in (src.get("paragraphs") or []):
                    if nq and nq in norm_match(p.get("text", "")):
                        matches.append({
                            "source_id": src["source_id"],
                            "source_file": src["source_file"],
                            "page": p["page"],
                            "paragraph_id": p["paragraph_id"],
                            "verbatim_paragraph": p["text"][:400],
                        })
            print(json.dumps({"query": args.locate_quote, "match_count": len(matches), "matches": matches}, ensure_ascii=False, indent=2))
            return 0
    except (ValueError, re.error) as exc:
        return die(f"Invalid query argument: {exc}")
    except Exception as exc:
        return die(f"Unexpected error: {type(exc).__name__}: {exc}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
