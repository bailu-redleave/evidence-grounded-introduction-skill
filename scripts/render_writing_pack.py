#!/usr/bin/env python3
"""Render human-reviewable comparison matrix, contribution alignment table, and citation CSV (v2.0).

Reads /app/output/evidence_map.json (never modifies the main manuscript) and atomically writes:
  - comparison_matrix.md
  - contribution_alignment.md
  - citation_coverage.csv
"""

import argparse
import csv
import io
import json
import os
import sys
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List

sys.dont_write_bytecode = True


def die(detail: str, code: int = 1) -> int:
    print(json.dumps({"status": "error", "stage": "render_writing_pack", "detail": detail}, ensure_ascii=False))
    return code


def md_cell(v: Any) -> str:
    if isinstance(v, list):
        v = ", ".join(str(x) for x in v)
    return str(v if v is not None else "-").replace("\n", " ").replace("|", "\\|").strip() or "-"


def render_comparison_md(ev: Dict[str, Any]) -> str:
    rows = [r for r in (ev.get("comparison") or []) if isinstance(r, dict)]
    lines = ["# Related-Work Route Comparison Matrix", ""]
    if not rows:
        lines.append("*(No comparison routes recorded in evidence_map.json.)*")
        return "\n".join(lines) + "\n"
    lines.extend([
        "| Route | Sources | Task & Scope | Inputs & Assumptions | Finding | Limitation | Limitation Basis |",
        "|-|-|-|-|-|-|-|",
    ])
    for r in rows:
        lines.append(
            "| " + " | ".join([
                md_cell(r.get("route")),
                md_cell(r.get("source_ids")),
                md_cell(r.get("task_and_scope")),
                md_cell(r.get("inputs_and_assumptions")),
                md_cell(r.get("finding")),
                md_cell(r.get("limitation")),
                md_cell(r.get("limitation_basis")),
            ]) + " |"
        )
    return "\n".join(lines) + "\n"


def render_contributions_md(ev: Dict[str, Any]) -> str:
    gaps = [g for g in (ev.get("gaps") or []) if isinstance(g, dict)]
    contribs = [c for c in (ev.get("contributions") or []) if isinstance(c, dict)]
    lines = ["# Research Gap Derivation & Contribution Alignment", "", "## 1. Derived Research Gaps", ""]
    if gaps:
        lines.extend(["| Gap ID | Statement | Derived From | Inference Scope | Target Response | Target Evidence | Status |", "|-|-|-|-|-|-|-|"])
        for g in gaps:
            lines.append("| " + " | ".join([
                md_cell(g.get("gap_id")),
                md_cell(g.get("statement")),
                md_cell(g.get("derived_from")),
                md_cell(g.get("inference_scope")),
                md_cell(g.get("target_response")),
                md_cell(g.get("target_evidence")),
                md_cell(g.get("status")),
            ]) + " |")
    else:
        lines.append("*(No gaps recorded.)*")

    lines.extend(["", "## 2. Contribution-to-Evidence Alignment", ""])
    if contribs:
        lines.extend(["| ID | Contribution Statement | Target Evidence | Scope | Claim Strength | Status |", "|-|-|-|-|-|-|"])
        for c in contribs:
            lines.append("| " + " | ".join([
                md_cell(c.get("contribution_id")),
                md_cell(c.get("text") or c.get("statement")),
                md_cell(c.get("target_evidence")),
                md_cell(c.get("scope")),
                md_cell(c.get("claim_strength")),
                md_cell(c.get("status")),
            ]) + " |")
    else:
        lines.append("*(No contributions recorded.)*")
    return "\n".join(lines) + "\n"


def render_citation_csv(ev: Dict[str, Any]) -> str:
    sources = [s for s in (ev.get("sources") or []) if isinstance(s, dict)]
    claims = [c for c in (ev.get("claims") or []) if isinstance(c, dict)]
    counts: Counter = Counter()
    for cl in claims:
        for sid in (cl.get("source_ids") or []):
            counts[str(sid)] += 1
        if cl.get("source_id"):
            counts[str(cl["source_id"])] += 1

    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow(["source_id", "cite_key", "role", "access", "metadata_status", "claims_linked", "year", "venue", "title", "path_or_url"])
    for s in sources:
        sid = str(s.get("source_id") or "")
        ck = str(s.get("cite_key") or sid)
        writer.writerow([
            sid,
            ck,
            s.get("role", ""),
            s.get("access", ""),
            s.get("metadata_status", ""),
            counts.get(sid, 0) + (counts.get(ck, 0) if ck != sid else 0),
            s.get("year", ""),
            s.get("venue", ""),
            s.get("title", ""),
            s.get("path_or_url", ""),
        ])
    return buf.getvalue()


def main() -> int:
    parser = argparse.ArgumentParser(description="Render comparison_matrix.md, contribution_alignment.md, and citation_coverage.csv.")
    parser.add_argument("--evidence-map", required=True, type=Path)
    parser.add_argument("--output-dir", required=True, type=Path)
    args = parser.parse_args()

    if not args.evidence_map.exists() or args.evidence_map.is_dir():
        return die(f"Evidence map not found: {args.evidence_map}")
    try:
        ev = json.loads(args.evidence_map.read_text(encoding="utf-8-sig"))
        if not isinstance(ev, dict):
            return die("evidence_map.json root must be a JSON object.")
        args.output_dir.mkdir(parents=True, exist_ok=True)
        writes = [
            (args.output_dir / "comparison_matrix.md", render_comparison_md(ev)),
            (args.output_dir / "contribution_alignment.md", render_contributions_md(ev)),
            (args.output_dir / "citation_coverage.csv", render_citation_csv(ev)),
        ]
        staged = []
        try:
            for dst, content in writes:
                tmp = dst.with_name(dst.name + ".tmp")
                tmp.write_text(content, encoding="utf-8")
                staged.append((tmp, dst))
            for tmp, dst in staged:
                os.replace(tmp, dst)
        except Exception:
            for tmp, _ in staged:
                if tmp.exists():
                    try:
                        tmp.unlink()
                    except OSError:
                        pass
            raise
        print(json.dumps({"status": "ok", "files": [str(d) for _, d in writes]}, ensure_ascii=False))
        return 0
    except Exception as exc:
        return die(f"{type(exc).__name__}: {exc}")


if __name__ == "__main__":
    sys.exit(main())
