#!/usr/bin/env python3
"""Single-call Stage 1+2 bootstrap for evidence-grounded-introduction (v2.0).

Responsibilities:
  1. Immediately creates a minimal honest partial result.json if none exists (timeout-safe)
  2. Runs ingest_sources.py within a global monotonic deadline (--deadline-seconds)
  3. Recursively parses case.json output_contract + task.md (single source of truth shared with audit_delivery.py)
  4. Writes /app/work/extraction_plan.json, initializes /app/output/evidence_map.json (if missing),
     and writes contract-aligned early partial /app/output/result.json (rerun-safe: never wipes non-skeleton work)
"""

import argparse
import json
import os
import re
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

sys.dont_write_bytecode = True
SCRIPT_DIR = Path(__file__).resolve().parent

EDITABLE_PREVIEW_EXTS = (".docx", ".pptx", ".xlsx", ".html", ".htm", ".svg")

META_KEYS = {
    "required_fields", "fields", "keys", "required", "properties",
    "artifacts", "files", "required_files", "deliverables", "output_files",
    "json_schema", "result_json", "schema", "output_schema",
    "format", "type", "description", "title", "additionalProperties", "$schema",
    "$defs", "definitions", "oneOf", "anyOf", "allOf", "not", "items",
    "patternProperties", "propertyNames", "examples", "default", "enum", "const",
    "$ref", "$id", "$comment", "deprecated", "readOnly", "writeOnly",
    "minimum", "maximum", "minItems", "maxItems", "uniqueItems",
    "minLength", "maxLength", "pattern",
    "grading", "grading_notes", "rubric", "scoring", "notes", "comment",
    "instructions", "weight", "points",
}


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


def load_json_safe(path: Path) -> Dict[str, Any]:
    if not path.exists() or path.is_dir():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def read_text_safe(path: Path) -> str:
    if not path.exists() or path.is_dir():
        return ""
    try:
        return path.read_text(encoding="utf-8-sig")
    except Exception:
        return path.read_bytes().decode("utf-8", errors="replace")


def last_json_object(text: str) -> Dict[str, Any]:
    stripped = text.strip()
    if not stripped:
        return {}
    try:
        parsed = json.loads(stripped)
        if isinstance(parsed, dict):
            return parsed
    except Exception:
        pass
    for line in reversed(stripped.splitlines()):
        ln = line.strip()
        if ln.startswith("{") and ln.endswith("}"):
            try:
                parsed = json.loads(ln)
                if isinstance(parsed, dict):
                    return parsed
            except Exception:
                continue
    return {}


def _resolve_local_ref(root: Any, ref: str) -> Optional[Any]:
    if not isinstance(root, dict) or not ref.startswith("#/"):
        return None
    cur: Any = root
    for part in ref[2:].split("/"):
        part = part.replace("~1", "/").replace("~0", "~")
        if isinstance(cur, dict) and part in cur:
            cur = cur[part]
        else:
            return None
    return cur


def walk_contract_schema(
    node: Any,
    root: Any = None,
    path: Tuple[str, ...] = (),
    out: Optional[List[Dict[str, Any]]] = None,
    seen_refs: Optional[Set[str]] = None,
) -> List[Dict[str, Any]]:
    """Recursively harvest top-level and nested output_contract field descriptors (respects required vs optional)."""
    if out is None:
        out = []
    if root is None:
        root = node
    if seen_refs is None:
        seen_refs = set()

    def record(p: Tuple[str, ...], name: str, required: bool) -> None:
        clean = name.strip()
        if not clean or clean in META_KEYS:
            return
        for existing in out:
            if existing["path"] == list(p):
                existing["required"] = existing["required"] or required
                return
        out.append({"path": list(p), "name": clean, "required": required, "top_level": len(p) == 1})

    if isinstance(node, list):
        for item in node:
            if isinstance(item, str):
                record(path + (item,), item, True)
            elif isinstance(item, dict):
                nm = next((str(item[k]).strip() for k in ("name", "key", "id", "field") if isinstance(item.get(k), str) and item[k].strip()), "")
                if nm:
                    req = bool(item.get("required", True))
                    record(path + (nm,), nm, req)
                    for subk in ("properties", "fields", "required_fields", "items", "schema"):
                        if subk in item:
                            walk_contract_schema(item[subk], root, path + (nm,), out, seen_refs)
                else:
                    walk_contract_schema(item, root, path, out, seen_refs)
        return out

    if not isinstance(node, dict):
        return out

    ref = node.get("$ref")
    if isinstance(ref, str) and ref.startswith("#/") and ref not in seen_refs:
        seen_refs.add(ref)
        target = _resolve_local_ref(root, ref)
        if target is not None:
            walk_contract_schema(target, root, path, out, seen_refs)

    for container in ("json_schema", "result_json", "schema", "output_schema"):
        if isinstance(node.get(container), (dict, list)):
            sub_root = node[container] if isinstance(node[container], dict) and ("$defs" in node[container] or "definitions" in node[container]) else root
            walk_contract_schema(node[container], sub_root, path, out, seen_refs)

    for comb in ("oneOf", "anyOf", "allOf"):
        if isinstance(node.get(comb), list):
            for sub in node[comb]:
                walk_contract_schema(sub, root, path, out, seen_refs)

    if isinstance(node.get("items"), (dict, list)):
        walk_contract_schema(node["items"], root, path + ("[]",), out, seen_refs)

    has_req_key = "required" in node and isinstance(node.get("required"), list)
    req_list = [str(r) for r in (node.get("required") or []) if isinstance(r, str)]
    props = node.get("properties")
    if isinstance(props, dict):
        for name, sub in props.items():
            nm = str(name)
            is_req = (nm in req_list) if has_req_key else True
            record(path + (nm,), nm, is_req)
            walk_contract_schema(sub, root, path + (nm,), out, seen_refs)

    for rname in req_list:
        record(path + (rname,), rname, True)

    for k in ("required_fields", "fields", "keys"):
        val = node.get(k)
        if isinstance(val, list):
            walk_contract_schema(val, root, path, out, seen_refs)
        elif isinstance(val, dict):
            for fk, fv in val.items():
                nm = str(fk)
                record(path + (nm,), nm, True)
                if isinstance(fv, (dict, list)):
                    walk_contract_schema(fv, root, path + (nm,), out, seen_refs)

    # Flat field-description mapping at root (e.g. {"draft": "intro text", "sources": "used refs"})
    if not path and not props and not req_list and not any(
        k in node for k in ("json_schema", "result_json", "schema", "output_schema", "required_fields", "fields", "keys")
    ):
        for k, v in node.items():
            if str(k) in META_KEYS or isinstance(v, (dict, list)):
                continue
            record((str(k),), str(k), True)

    return out


def detect_strict_additional_properties(case_data: Dict[str, Any]) -> bool:
    for ck in ("output_contract", "output_schema", "required_outputs"):
        oc = case_data.get(ck)
        if isinstance(oc, dict):
            if oc.get("additionalProperties") is False:
                return True
            for nk in ("json_schema", "result_json", "schema", "output_schema"):
                sub = oc.get(nk)
                if isinstance(sub, dict) and sub.get("additionalProperties") is False:
                    return True
    return False


def extract_contract_details(case_data: Dict[str, Any], task_md: str = "") -> Dict[str, Any]:
    """Single source of truth shared between bootstrap_writing.py and audit_delivery.py."""
    all_paths: List[Dict[str, Any]] = []
    artifacts: List[str] = []

    def add_art(p: str) -> None:
        c = p.strip()
        if c and c not in artifacts:
            artifacts.append(c)

    has_explicit_contract = False
    for ck in ("output_contract", "output_schema", "required_outputs"):
        if ck in case_data and case_data.get(ck) is not None:
            has_explicit_contract = True
            oc = case_data[ck]
            walk_contract_schema(oc, root=oc, path=(), out=all_paths)
            if isinstance(oc, dict):
                for ak in ("artifacts", "files", "required_files", "deliverables", "output_files"):
                    val = oc.get(ak)
                    if isinstance(val, list):
                        for item in val:
                            if isinstance(item, str):
                                add_art(item)
                            elif isinstance(item, dict):
                                ap = item.get("path") or item.get("file") or item.get("filename")
                                if isinstance(ap, str):
                                    add_art(ap)

    for k in ("expected_artifacts", "required_files", "output_files", "deliverables"):
        val = case_data.get(k)
        if isinstance(val, list):
            for item in val:
                if isinstance(item, str):
                    add_art(item)
                elif isinstance(item, dict) and isinstance(item.get("path"), str):
                    add_art(item["path"])

    for m in re.finditer(r"/app/output/([A-Za-z0-9_.\-/]+)", task_md):
        add_art(m.group(1))

    top_required: List[str] = []
    for entry in all_paths:
        if entry["top_level"] and entry["required"] and entry["name"] not in top_required:
            top_required.append(entry["name"])

    return {
        "required_top_fields": top_required,
        "output_contract_paths": all_paths,
        "required_artifacts": artifacts,
        "strict_additional_properties": detect_strict_additional_properties(case_data),
        "contract_source": "case_json_contract" if has_explicit_contract else ("task_md_only" if task_md.strip() else "unspecified"),
    }


def infer_language_and_style(case_data: Dict[str, Any], task_md: str) -> Tuple[str, str]:
    blob = task_md + "\n" + json.dumps(case_data, ensure_ascii=False)
    low = blob.lower()
    cjk = sum(1 for ch in blob if "\u4e00" <= ch <= "\u9fff")
    lat = sum(1 for ch in blob if ("A" <= ch <= "Z") or ("a" <= ch <= "z"))
    if ("双语" in blob or "bilingual" in low) or (cjk >= 40 and lat >= 40):
        lang = "bilingual"
    elif cjk >= 25:
        lang = "zh"
    else:
        lang = "en"

    style = "preserve_or_unspecified"
    if "gb/t" in low or "7714" in low:
        style = "gbt7714"
    elif "ieee" in low:
        style = "ieee_numeric"
    elif "apa" in low or "author-year" in low or "author year" in low:
        style = "apa_author_year"
    elif "latex" in low or "\\cite" in low or "bibtex" in low:
        style = "latex"
    return lang, style


def _is_skeleton(res: Dict[str, Any]) -> bool:
    if not res:
        return True
    if str(res.get("status", "")).lower() == "complete":
        return False
    for k in ("draft", "manuscript", "introduction", "related_work", "revised_text", "translated_text"):
        if isinstance(res.get(k), str) and len(res[k].strip()) > 20:
            return False
    core = {"case_id", "status", "status_reason", "sources", "uncertainties", "change_records", "artifacts"}
    for k, v in res.items():
        if k not in core and v not in (None, "", [], {}):
            return False
    return True


def write_startup_checkpoint(output_dir: Path, case_id: str, deterministic: bool) -> None:
    res_path = output_dir / "result.json"
    if res_path.exists():
        return
    ts = "1970-01-01T00:00:00Z" if deterministic else datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    atomic_write_json(res_path, {
        "case_id": case_id,
        "status": "partial",
        "status_reason": "Bootstrap ingestion in progress; awaiting drafting and reverse audit.",
        "sources": [],
        "uncertainties": ["Bootstrap in progress; drafting not yet completed."],
        "change_records": [{"timestamp_utc": ts, "stage": "bootstrap_startup", "reason": "Created startup checkpoint."}],
        "artifacts": [],
    })


def main() -> int:
    parser = argparse.ArgumentParser(description="One-call Stage 1+2 bootstrap for evidence-grounded-introduction.")
    parser.add_argument("--input-dir", required=True)
    parser.add_argument("--work-dir", required=True)
    parser.add_argument("--output-dir", required=True)
    parser.add_argument("--resources", default=None)
    parser.add_argument("--config", default=None)
    parser.add_argument("--overwrite", action="store_true", help="Force overwrite result.json even if non-skeleton work exists.")
    parser.add_argument("--deterministic", action="store_true")
    parser.add_argument("--deadline-seconds", type=float, default=180.0)
    args = parser.parse_args()

    inp, work, out = Path(args.input_dir), Path(args.work_dir), Path(args.output_dir)
    work.mkdir(parents=True, exist_ok=True)
    out.mkdir(parents=True, exist_ok=True)
    deadline = time.monotonic() + max(5.0, float(args.deadline_seconds))
    ts = "1970-01-01T00:00:00Z" if args.deterministic else datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    case_data = load_json_safe(inp / "case.json")
    task_md = read_text_safe(inp / "task.md")
    case_id = str(case_data.get("case_id") or case_data.get("id") or inp.name or "unknown-case")

    write_startup_checkpoint(out, case_id, args.deterministic)

    # 1. Run ingest_sources.py
    ing_args = [sys.executable, "-B", str(SCRIPT_DIR / "ingest_sources.py"), "--input-dir", str(inp), "--work-dir", str(work)]
    if args.resources:
        ing_args += ["--resources", args.resources]
    if args.config:
        ing_args += ["--config", args.config]
    if args.deterministic:
        ing_args.append("--deterministic")

    try:
        proc = subprocess.run(
            ing_args,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=max(5.0, deadline - time.monotonic()),
        )
    except subprocess.TimeoutExpired:
        msg = f"ingest_sources.py exceeded deadline ({args.deadline_seconds}s)"
        print(json.dumps({"status": "error", "stage": "ingest_timeout", "detail": msg}, ensure_ascii=False))
        return 1

    if proc.returncode != 0:
        err = (proc.stderr.strip() or proc.stdout.strip() or f"exit {proc.returncode}")[:400]
        print(json.dumps({"status": "error", "stage": "ingest_sources", "detail": err}, ensure_ascii=False))
        return 1

    ingest_summary = last_json_object(proc.stdout)
    registry = load_json_safe(work / "source_registry.json")
    reg_sources = registry.get("sources") if isinstance(registry.get("sources"), list) else []

    # 2. Extract contract & plan
    cdetails = extract_contract_details(case_data, task_md)
    target_lang, cite_style = infer_language_and_style(case_data, task_md)
    req_arts = cdetails["required_artifacts"]
    requires_preview = any(any(a.lower().endswith(ext) for ext in EDITABLE_PREVIEW_EXTS) for a in req_arts)

    plan = {
        "schema_version": "2.0",
        "generated_at_utc": ts,
        "case_id": case_id,
        "target_language": target_lang,
        "citation_style_hint": cite_style,
        "contract_source": cdetails["contract_source"],
        "output_contract_fields": cdetails["required_top_fields"],
        "output_contract_paths": cdetails["output_contract_paths"],
        "strict_additional_properties": cdetails["strict_additional_properties"],
        "required_artifacts": req_arts,
        "requires_visual_preview": requires_preview,
        "source_count": len(reg_sources),
        "bibliography_keys": registry.get("bibliography_keys", []),
        "hazards": ingest_summary.get("hazards", []),
    }
    atomic_write_json(work / "extraction_plan.json", plan)

    # 3. Initialize evidence_map.json if missing
    ev_path = out / "evidence_map.json"
    if not ev_path.exists():
        atomic_write_json(ev_path, {
            "sources": reg_sources,
            "claims": [],
            "comparison": [],
            "gaps": [],
            "contributions": [],
        })

    # 4. Write or preserve result.json checkpoint
    res_path = out / "result.json"
    existing = load_json_safe(res_path)
    existing_preserved = False
    if not args.overwrite and existing and not _is_skeleton(existing):
        existing_preserved = True
        for fk in cdetails["required_top_fields"]:
            if fk not in existing:
                existing[fk] = None
        existing.setdefault("change_records", []).append({
            "timestamp_utc": ts,
            "stage": "bootstrap_writing",
            "reason": "Re-ran bootstrap_writing; preserved existing non-skeleton work.",
        })
        atomic_write_json(res_path, existing)
    else:
        hazards = ingest_summary.get("hazards", [])
        checkpoint: Dict[str, Any] = {
            "case_id": case_id,
            "status": "partial",
            "status_reason": "Early contract-aligned checkpoint created; awaiting drafting and reverse audit.",
            "sources": reg_sources,
            "uncertainties": [
                f"{h.get('type')}: {h.get('detail')} ({h.get('file', '')})"
                for h in hazards
                if isinstance(h, dict)
            ],
            "change_records": [
                {"timestamp_utc": ts, "stage": "bootstrap_writing", "reason": f"Ingested {len(reg_sources)} source/bibliography records and aligned contract."}
            ],
            "artifacts": [{"kind": "evidence_map", "path": "evidence_map.json"}],
        }
        for fk in cdetails["required_top_fields"]:
            if fk not in checkpoint:
                checkpoint[fk] = None
        atomic_write_json(res_path, checkpoint)

    dashboard = {
        "status": "ok",
        "case_id": case_id,
        "existing_work_preserved": existing_preserved,
        "target_language": target_lang,
        "citation_style_hint": cite_style,
        "output_contract_fields": cdetails["required_top_fields"],
        "strict_additional_properties": cdetails["strict_additional_properties"],
        "required_artifacts": req_arts,
        "requires_visual_preview": requires_preview,
        "stats": ingest_summary.get("stats", {}),
        "hazards": ingest_summary.get("hazards", []),
        "next_files_to_read": [
            str(work / "extraction_plan.json"),
            str(work / "source_registry.json"),
            str(work / "target_evidence_brief.json"),
        ],
    }
    print(json.dumps(dashboard, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
