#!/usr/bin/env python3
"""Atomic incremental updater for /app/output/result.json and /app/output/evidence_map.json (v2.0).

Uses .tmp -> os.replace for crash-safe persistence, protects immutable case_id,
merges evidence records by ID (claim_id/gap_id/contribution_id/source_id/route),
and compacts change_records cleanly.
"""

import argparse
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

sys.dont_write_bytecode = True

VALID_STATUSES = {"complete", "partial", "failed"}
ID_KEY_FOR_BUCKET = {
    "sources": "source_id",
    "claims": "claim_id",
    "comparison": "route",
    "gaps": "gap_id",
    "contributions": "contribution_id",
}


def die(detail: str, code: int = 1) -> int:
    print(json.dumps({"status": "error", "stage": "update_delivery", "detail": detail}, ensure_ascii=False))
    return code


def atomic_write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    try:
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        os.replace(tmp, path)
    finally:
        if tmp.exists():
            try:
                tmp.unlink()
            except OSError:
                pass


def load_json_dict(path: Path) -> Dict[str, Any]:
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(data, dict):
        raise ValueError(f"{path} must contain a JSON object.")
    return data


def upsert_by_id(existing: List[Any], incoming: List[Any], id_key: str) -> List[Any]:
    out = list(existing)
    for item in incoming:
        if not isinstance(item, dict):
            if item not in out:
                out.append(item)
            continue
        iv = item.get(id_key)
        if iv:
            pos = next((i for i, cur in enumerate(out) if isinstance(cur, dict) and cur.get(id_key) == iv), None)
            if pos is not None:
                merged = dict(out[pos])
                merged.update(item)
                out[pos] = merged
                continue
        out.append(item)
    return out


def merge_result(target: Dict[str, Any], patch: Dict[str, Any]) -> Dict[str, Any]:
    out = dict(target)
    orig_cid = out.get("case_id")
    for k, v in patch.items():
        if k == "case_id" and orig_cid:
            continue
        if isinstance(v, list) and isinstance(out.get(k), list) and len(v) > 0:
            if k in ID_KEY_FOR_BUCKET:
                out[k] = upsert_by_id(out[k], v, ID_KEY_FOR_BUCKET[k])
            elif k == "artifacts":
                out[k] = upsert_by_id(out[k], v, "path")
            else:
                out[k] = v
        else:
            out[k] = v
    if orig_cid:
        out["case_id"] = orig_cid
    return out


def merge_evidence_map(ev: Dict[str, Any], patch: Dict[str, Any]) -> Dict[str, Any]:
    out = dict(ev)
    for bucket, id_key in ID_KEY_FOR_BUCKET.items():
        if bucket in patch and isinstance(patch[bucket], list):
            cur = out.get(bucket) if isinstance(out.get(bucket), list) else []
            out[bucket] = upsert_by_id(cur, patch[bucket], id_key)
    for k, v in patch.items():
        if k not in ID_KEY_FOR_BUCKET:
            out[k] = v
    return out


def main() -> int:
    parser = argparse.ArgumentParser(description="Atomically merge updates into result.json and/or evidence_map.json.")
    parser.add_argument("--result", default=None, help="Path to /app/output/result.json")
    parser.add_argument("--merge-result", default=None, help="JSON patch file to merge into result.json")
    parser.add_argument("--evidence-map", default=None, help="Path to /app/output/evidence_map.json")
    parser.add_argument("--merge-evidence", default=None, help="JSON patch file to merge into evidence_map.json")
    parser.add_argument("--set-status", choices=sorted(VALID_STATUSES), default=None)
    parser.add_argument("--reason", default=None, help="Change log reason for change_records")
    parser.add_argument("--deterministic", action="store_true")
    args = parser.parse_args()

    ts = "1970-01-01T00:00:00Z" if args.deterministic else datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    updated_files: List[str] = []

    try:
        if args.result:
            rp = Path(args.result)
            if not rp.exists():
                return die(f"Result file not found: {rp}")
            res = load_json_dict(rp)
            if args.merge_result:
                res = merge_result(res, load_json_dict(Path(args.merge_result)))
            if args.set_status:
                res["status"] = args.set_status
            if args.reason:
                crs = res.setdefault("change_records", [])
                if isinstance(crs, list):
                    crs.append({"timestamp_utc": ts, "stage": "update_delivery", "reason": args.reason})
                    if len(crs) > 80:
                        res["change_records"] = crs[:2] + crs[-78:]
            atomic_write_json(rp, res)
            updated_files.append(str(rp))

        if args.evidence_map and args.merge_evidence:
            ep = Path(args.evidence_map)
            ev = load_json_dict(ep) if ep.exists() else {"sources": [], "claims": [], "comparison": [], "gaps": [], "contributions": []}
            ev = merge_evidence_map(ev, load_json_dict(Path(args.merge_evidence)))
            atomic_write_json(ep, ev)
            updated_files.append(str(ep))

        print(json.dumps({"status": "ok", "updated": updated_files}, ensure_ascii=False))
        return 0
    except Exception as exc:
        return die(f"{type(exc).__name__}: {exc}")


if __name__ == "__main__":
    sys.exit(main())
