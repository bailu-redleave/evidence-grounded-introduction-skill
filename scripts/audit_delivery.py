#!/usr/bin/env python3
"""Programmatic Reverse-Auditor for evidence-grounded-introduction (v2.0).

Verifies an academic-writing delivery (Introduction & Related Work) from manuscript back to sources:
  1. Single-source-of-truth nested JSON Schema output_contract validation (required vs optional; fixes []/{} false pass)
  2. Artifact path existence & output-directory confinement
  3. Inline manuscript citation extraction & 1-to-1 verification against sources/BibTeX
     (LaTeX \\cite/\\citep/\\citet, [S1], IEEE [1], APA (Author et al., 2024), GB/T 7714) + mixed-style detection
  4. Optional source_index.json verbatim/fuzzy excerpt verification with anti-mutated-number & polarity guard
  5. Access-vs-support discipline (blocks 'direct' support from metadata_only / unreadable / second_hand sources)
  6. Route-based comparison matrix, 4-step gap derivation chain, and contribution-to-S0 evidence & numeric grounding
  7. Vague background openings, gap/contribution overclaiming verbs, and unresolved placeholder checks
  8. Split blocking vs advisory readiness gates + atomic report write
"""

import argparse
import difflib
import importlib.util
import json
import os
import re
import sys
import time
import unicodedata
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Set, Tuple

sys.dont_write_bytecode = True

SCRIPT_DIR = Path(__file__).resolve().parent
DEFAULT_CONFIG_PATH = SCRIPT_DIR.parent / "config" / "writing_config.json"

EVIDENCE_KEYS = {"claims", "evidence", "fact_source_map", "claim_source_map", "source_claims"}
SOURCE_KEYS = {"sources", "source_registry", "references_used"}
PATH_KEYS = {"path", "file", "filepath", "file_path", "artifact_path", "output_path", "preview_path"}
ARTIFACT_CONTAINERS = {"artifacts", "files", "deliverables", "previews"}
SOURCE_ID_KEYS = {"source_id", "source_ids"}
LOCATOR_KEYS = {
    "locator", "locators", "source_location", "page", "pages", "section",
    "paragraph", "paragraph_id", "table", "figure", "equation", "json_pointer", "line", "lines",
}
CLAIM_TEXT_KEYS = {"claim", "claim_text", "statement", "text", "manuscript_text"}
EXCERPT_KEYS = {"excerpt", "quote", "supporting_excerpt", "verbatim_quote"}
TARGET_EVIDENCE_KEYS = {"target_evidence", "evidence", "evidence_ids", "source_ids", "locators"}
DRAFT_KEYS = {"draft", "manuscript", "introduction", "related_work", "revised_text", "translated_text"}
URL_PATTERN = re.compile(r"^(?:https?|ftp|doi):", re.IGNORECASE)

RESTRICTED_ACCESS_FOR_DIRECT = {"metadata_only", "unreadable", "second_hand"}

# Inline citation extraction patterns
LATEX_CITE_RE = re.compile(r"\\cite[a-zA-Z*]*\s*(?:\[[^\]]*\])*\s*\{([^}]+)\}")
LOCAL_SID_RE = re.compile(r"\[(S\d+(?:\s*[,;]\s*S\d+)*)\]")
NUMERIC_BRACKET_RE = re.compile(r"\[(\d+(?:\s*[-–,]\s*\d+)*)\]")
APA_CITE_RE = re.compile(r"\(([A-Z][A-Za-z\-']+(?:\s+(?:et\s+al\.|&|and)\s+[A-Z][A-Za-z\-']+|\s+et\s+al\.)?),?\s*((?:19|20)\d{2}[a-z]?)\)")

NUM_RE = re.compile(
    r"(?<![A-Za-z0-9.])((?:(?<!\d)-)?(?:\d+(?:,\d{3})*(?:\.\d+)?\s*%|\d+(?:\.\d+)?[eE][+-]?\d+|\d+\.\d+|\d{2,}))(?!\d)"
)
NEG_RE = re.compile(r"\b(?:not|no|never|without|cannot|failed|neither|nor)\b|未|不|无")


def atomic_write_json(path: Path, data: Any) -> None:
    if path.exists() and path.is_dir():
        raise IsADirectoryError(f"Target path is a directory: {path}")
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


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def _load_contract_extractor() -> Optional[Any]:
    bw = SCRIPT_DIR / "bootstrap_writing.py"
    if not bw.exists():
        return None
    try:
        spec = importlib.util.spec_from_file_location("_egi_bootstrap_writing", bw)
        if spec and spec.loader:
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            return getattr(mod, "extract_contract_details", None)
    except Exception:
        return None
    return None


_EXTRACT_CONTRACT = _load_contract_extractor()


def load_audit_config(config_path: Optional[Path]) -> Dict[str, Any]:
    defaults: Dict[str, Any] = {
        "fuzzy_quote_threshold": 0.85,
        "suspect_quote_threshold": 0.70,
        "page_scan_budget_seconds": 15.0,
        "require_quote_numeric_fidelity": True,
        "check_inline_citations": True,
        "check_access_support_discipline": True,
        "check_gap_derivation_chain": True,
        "check_contribution_alignment": True,
        "vague_opening_patterns": [
            r"\bin recent years\b",
            r"\bhas (?:attracted|received) (?:wide|broad|increasing|extensive) attention\b",
            r"近年来.{0,24}(?:广泛关注|研究热点)",
            r"受到(?:了)?(?:国内外)?广泛关注",
        ],
        "overclaim_gap_patterns": [
            r"\bno (?:prior |previous )?(?:study|work|method) has\b",
            r"\bnever been (?:studied|explored|addressed)\b",
            r"尚无(?:任何)?研究",
            r"从未被(?:研究|探讨|解决)",
        ],
        "overclaim_contribution_patterns": [
            r"\boutperforms? all (?:existing |prior )?(?:baselines|methods|models)\b",
            r"\buniversally (?:superior|effective)\b",
            r"全面超越所有",
            r"彻底解决了",
        ],
        "placeholder_patterns": [
            r"\b(?:TODO|TBD|FIXME|PLACEHOLDER|CITATION\s+NEEDED|INSERT\s+CITATION)\b",
            r"待补(?:引|引用|文献)?|待核(?:实|引文)?|\[\?\]|××+",
        ],
    }
    target = config_path or DEFAULT_CONFIG_PATH
    if target.exists():
        try:
            loaded = load_json(target)
            if isinstance(loaded, dict) and isinstance(loaded.get("audit"), dict):
                defaults.update(loaded["audit"])
        except Exception:
            pass
    return defaults


class Audit:
    def __init__(self) -> None:
        self.errors: List[str] = []
        self.warnings: List[str] = []

    def error(self, message: str) -> None:
        if message not in self.errors:
            self.errors.append(message)

    def warn(self, message: str) -> None:
        if message not in self.warnings:
            self.warnings.append(message)


def is_empty_val(value: Any) -> bool:
    if value is None:
        return True
    if isinstance(value, str):
        return not bool(value.strip())
    if isinstance(value, (list, dict)):
        return len(value) == 0
    return False


def nonempty(value: Any) -> bool:
    return not is_empty_val(value)


def normalize_text(text: str) -> str:
    if not text:
        return ""
    s = unicodedata.normalize("NFKC", text)
    s = re.sub(r"([A-Za-z])[-\u00ad][ \t]*\n[ \t]*([A-Za-z])", r"\1\2", s)
    s = s.replace("\u00ad", "").replace("$", "")
    s = s.replace("\u201c", '"').replace("\u201d", '"').replace("\u2018", "'").replace("\u2019", "'")
    s = s.replace("\u2013", "-").replace("\u2014", "-").replace("\u2212", "-")
    s = re.sub(r"\s+", " ", s).strip().lower()
    s = re.sub(r"\s+%", "%", s)
    prev = None
    while prev != s:
        prev = s
        s = re.sub(r"([\u4e00-\u9fff])\s+([\u4e00-\u9fff])", r"\1\2", s)
    s = re.sub(r"([\u4e00-\u9fff])\s+([a-z0-9])", r"\1\2", s)
    s = re.sub(r"([a-z0-9])\s+([\u4e00-\u9fff])", r"\1\2", s)
    return s


def fuzzy_substring_score(needle: str, haystack: str) -> float:
    if not needle or not haystack:
        return 0.0
    if needle in haystack:
        return 1.0
    n_len = len(needle)
    if len(haystack) <= n_len + 20:
        return round(difflib.SequenceMatcher(None, needle, haystack, autojunk=False).ratio(), 4)
    cands: List[int] = []
    sm = difflib.SequenceMatcher(None, needle, haystack, autojunk=False)
    lm = sm.find_longest_match(0, n_len, 0, len(haystack))
    if lm.size >= 4:
        cands.append(max(0, lm.b - lm.a))
    toks = sorted([t for t in re.split(r"[\s,.;:()\[\]]+", needle) if len(t) >= 3], key=len, reverse=True)
    for tok in toks[:5]:
        pos = haystack.find(tok)
        if pos != -1:
            cands.append(max(0, pos - n_len // 2))
    if not cands:
        step = max(20, n_len // 3)
        cands = list(range(0, max(1, len(haystack) - n_len + 1), step))[:20]
    best = 0.0
    win = int(n_len * 1.2) + 12
    for pos in cands[:20]:
        sc = difflib.SequenceMatcher(None, needle, haystack[pos:pos + win], autojunk=False).ratio()
        if sc > best:
            best = sc
            if best >= 0.96:
                break
    return round(best, 4)


def _has_boundary_number(num_str: str, norm_text: str) -> bool:
    return bool(re.search(r"(?<![\d.])" + re.escape(num_str.lower()) + r"(?!\d)", norm_text))


def number_grounded_in_text(tok: str, norm_text: str) -> bool:
    is_pct = tok.endswith("%")
    raw = tok.rstrip("%").replace(",", "").replace(" ", "")
    if _has_boundary_number(raw, norm_text):
        return True
    try:
        val = float(raw)
    except ValueError:
        return False
    compact = f"{val:g}".lower()
    if _has_boundary_number(compact, norm_text):
        return True
    if is_pct:
        r_str = f"{val / 100.0:.8f}".rstrip("0").rstrip(".")
        if _has_boundary_number(r_str, norm_text):
            return True
    elif 0.0 < abs(val) < 1.0:
        p_str = f"{val * 100.0:.6f}".rstrip("0").rstrip(".") + "%"
        if _has_boundary_number(p_str, norm_text):
            return True
    return False


def walk(value: Any, path: Tuple[str, ...] = ()) -> Iterable[Tuple[Tuple[str, ...], Any]]:
    yield path, value
    if isinstance(value, dict):
        for key, item in value.items():
            yield from walk(item, path + (str(key),))
    elif isinstance(value, list):
        for index, item in enumerate(value):
            yield from walk(item, path + (str(index),))


def normalized_key(key: str) -> str:
    return re.sub(r"[^a-z0-9_]+", "_", key.lower()).strip("_")


def is_relative_to(path: Path, parent: Path) -> bool:
    try:
        path.relative_to(parent)
        return True
    except ValueError:
        return False


def resolve_artifact(value: str, output_dir: Path) -> Path:
    candidate = Path(value).expanduser()
    if not candidate.is_absolute():
        candidate = output_dir / candidate
    return candidate.resolve()


def validate_nested_contract_paths(result: Dict[str, Any], contract_paths: List[Dict[str, Any]]) -> Tuple[int, int, List[str]]:
    req_entries = [e for e in contract_paths if isinstance(e, dict) and e.get("required") and e.get("path")]
    if not req_entries:
        return 0, 0, []
    total = 0
    present = 0
    missing: List[str] = []

    def check_path(node: Any, segs: List[str], prefix: str) -> Tuple[int, int, List[str]]:
        if not segs:
            return (1, 0, [prefix]) if is_empty_val(node) else (1, 1, [])
        head, tail = segs[0], segs[1:]
        if head == "[]":
            if not isinstance(node, list) or len(node) == 0:
                return 1, 0, [f"{prefix}[]"]
            st, so, sm = 0, 0, []
            for idx, elem in enumerate(node):
                t, o, m = check_path(elem, tail, f"{prefix}[{idx}]")
                st += t
                so += o
                sm.extend(m)
            return st, so, sm
        lbl = f"{prefix}.{head}" if prefix else head
        if not isinstance(node, dict) or head not in node:
            return 1, 0, [lbl]
        if not tail:
            return (1, 0, [lbl]) if is_empty_val(node.get(head)) else (1, 1, [])
        return check_path(node.get(head), tail, lbl)

    seen: Set[str] = set()
    for e in req_entries:
        segs = [str(x) for x in e["path"]]
        pk = "/".join(segs)
        if pk in seen:
            continue
        seen.add(pk)
        t, o, m = check_path(result, segs, "")
        total += t
        present += o
        for mp in m:
            if mp not in missing:
                missing.append(mp)
    return total, present, missing


def audit_paths(result: Any, output_dir: Path, audit: Audit) -> Tuple[List[Path], List[Tuple[str, str]]]:
    artifacts: List[Path] = []
    draft_texts: List[Tuple[str, str]] = []
    seen: Set[str] = set()

    for path, value in walk(result):
        if not path:
            continue
        key = normalized_key(path[-1])
        parents = {normalized_key(part) for part in path[:-1]}
        in_artifact_container = bool(parents & ARTIFACT_CONTAINERS)

        is_change_revision = key == "revised_text" and "change_records" in parents
        if key in DRAFT_KEYS and not is_change_revision and isinstance(value, str) and len(value.strip()) > 20:
            draft_texts.append(("result." + ".".join(path), value))

        if key not in PATH_KEYS or not isinstance(value, str) or not value.strip():
            continue
        if URL_PATTERN.match(value.strip()):
            continue
        # Only treat paths inside artifact containers or explicit output paths as output artifacts
        if not in_artifact_container and key not in {"artifact_path", "output_path", "preview_path"}:
            continue
        try:
            resolved = resolve_artifact(value.strip(), output_dir)
        except (OSError, RuntimeError, ValueError) as exc:
            audit.error(f"Invalid path at result.{'.'.join(path)}: {exc}")
            continue
        rk = str(resolved)
        if rk in seen:
            continue
        seen.add(rk)
        if not resolved.exists():
            audit.error(f"Referenced artifact does not exist at result.{'.'.join(path)}: {resolved}")
            continue
        if in_artifact_container and not is_relative_to(resolved, output_dir):
            audit.error(f"Artifact is outside output_dir at result.{'.'.join(path)}: {resolved}")
        artifacts.append(resolved)
        if resolved.is_file() and resolved.suffix.lower() in {".md", ".txt", ".tex", ".html"}:
            try:
                draft_texts.append((str(resolved), resolved.read_text(encoding="utf-8-sig")))
            except (OSError, UnicodeError) as exc:
                audit.warn(f"Could not inspect text artifact {resolved}: {exc}")
    return artifacts, draft_texts


def collect_named_records(value: Any, names: Set[str]) -> List[Dict[str, Any]]:
    records: List[Dict[str, Any]] = []
    for path, item in walk(value):
        if not path or normalized_key(path[-1]) not in names:
            continue
        if isinstance(item, list):
            records.extend(entry for entry in item if isinstance(entry, dict))
        elif isinstance(item, dict):
            if set(item) & (CLAIM_TEXT_KEYS | SOURCE_ID_KEYS | TARGET_EVIDENCE_KEYS):
                records.append(item)
            else:
                records.extend(entry for entry in item.values() if isinstance(entry, dict))
    return records


def source_identifier(record: Dict[str, Any]) -> Optional[str]:
    for key in ("source_id", "cite_key", "citation_key", "id", "key"):
        value = record.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return None


def record_source_ids(record: Dict[str, Any]) -> List[str]:
    refs: List[str] = []
    for key, value in record.items():
        nk = normalized_key(str(key))
        if nk in {"source_id", "cite_key", "citation_key"} and isinstance(value, str) and value.strip():
            refs.append(value.strip())
        elif nk in {"source_ids", "cite_keys", "citation_keys"} and isinstance(value, list):
            refs.extend(item.strip() for item in value if isinstance(item, str) and item.strip())
    return refs


def has_source_reference(record: Dict[str, Any]) -> bool:
    if record_source_ids(record):
        return True
    ref_keys = {"source", "citation", "reference", "references", "source_ref", "bibliography_key"}
    return any(normalized_key(str(k)) in ref_keys and nonempty(v) for k, v in record.items())


def audit_inline_citations(
    draft_texts: Sequence[Tuple[str, str]],
    known_ids: Set[str],
    author_years: Set[Tuple[str, str]],
    numeric_cap: int,
    overall_status: str,
    audit: Audit,
) -> Dict[str, Any]:
    """Extract inline citations across LaTeX, [S1], IEEE [1], and APA (Author, Year) and check against registry."""
    styles_seen: Set[str] = set()
    cited_keys: Set[str] = set()
    unresolved: List[Dict[str, str]] = []

    known_lower = {k.lower() for k in known_ids}

    for loc, text in draft_texts:
        # 1. LaTeX \cite{a, b}
        for m in LATEX_CITE_RE.finditer(text):
            styles_seen.add("latex")
            for raw_k in m.group(1).split(","):
                ck = raw_k.strip()
                if not ck:
                    continue
                cited_keys.add(ck)
                if known_ids and ck not in known_ids and ck.lower() not in known_lower:
                    unresolved.append({"location": loc, "citation": ck, "style": "latex"})

        # 2. Local source IDs [S1] or [S1, S2]
        for m in LOCAL_SID_RE.finditer(text):
            styles_seen.add("local_source_id")
            for raw_k in re.split(r"[,;]", m.group(1)):
                ck = raw_k.strip()
                if not ck:
                    continue
                cited_keys.add(ck)
                if known_ids and ck not in known_ids and ck.lower() not in known_lower:
                    unresolved.append({"location": loc, "citation": ck, "style": "local_source_id"})

        # 3. IEEE / GB-T numeric brackets [1], [2, 3], [1-3] (skip Markdown link syntax [1](url))
        for m in NUMERIC_BRACKET_RE.finditer(text):
            end_pos = m.end()
            if end_pos < len(text) and text[end_pos] == "(":
                continue
            styles_seen.add("numeric_bracket")
            spec = m.group(1)
            nums: List[int] = []
            for part in spec.split(","):
                part = part.strip()
                if "-" in part or "–" in part:
                    ab = re.split(r"[-–]", part, maxsplit=1)
                    try:
                        lo, hi = int(ab[0].strip()), int(ab[1].strip())
                        nums.extend(range(lo, min(hi, lo + 50) + 1))
                    except ValueError:
                        pass
                else:
                    try:
                        nums.append(int(part))
                    except ValueError:
                        pass
            for num in nums:
                cited_keys.add(f"[{num}]")
                if numeric_cap > 0 and (num < 1 or num > numeric_cap):
                    unresolved.append({"location": loc, "citation": f"[{num}]", "style": "numeric_bracket"})

        # 4. APA / Author-Year (Smith et al., 2024)
        for m in APA_CITE_RE.finditer(text):
            styles_seen.add("apa_author_year")
            auth_raw = m.group(1).strip()
            yr = m.group(2)[:4]
            surname = re.split(r"[\s,&]+", auth_raw)[0].lower()
            cited_keys.add(f"{auth_raw}, {yr}")
            if author_years and (surname, yr) not in author_years:
                unresolved.append({"location": loc, "citation": f"({auth_raw}, {yr})", "style": "apa_author_year"})

    # Warn if conflicting prose citation styles are mixed (e.g. latex + apa)
    if len(styles_seen - {"local_source_id"}) > 1:
        audit.warn(f"Mixed inline citation styles detected across manuscript: {sorted(styles_seen)}.")

    for u in unresolved:
        msg = f"Unresolved inline citation {u['citation']!r} ({u['style']}) in {u['location']} not found in registered sources/bibliography."
        if overall_status == "complete":
            audit.error(msg)
        else:
            audit.warn(msg)

    return {
        "styles_detected": sorted(styles_seen),
        "inline_citations_count": len(cited_keys),
        "unresolved_inline_citations": unresolved,
    }


def verify_excerpt_against_index(
    excerpt: str,
    ref_ids: List[str],
    source_texts_by_id: Dict[str, str],
    all_corpus_norm: str,
    fuzzy_th: float,
    req_num_fidelity: bool,
) -> Tuple[str, float, str]:
    """Verify excerpt against referenced source text(s) with strict numeric & polarity guard."""
    nq = normalize_text(excerpt)
    if not nq:
        return "empty", 0.0, ""
    haystacks = [source_texts_by_id[sid] for sid in ref_ids if sid in source_texts_by_id]
    hay = "\n".join(haystacks) if haystacks else all_corpus_norm
    if not hay:
        return "no_source_text", 0.0, ""
    if nq in hay:
        return "verified_exact", 1.0, ""
    sc = fuzzy_substring_score(nq, hay)
    if sc >= fuzzy_th:
        if req_num_fidelity:
            q_nums = [m.group(1) for m in NUM_RE.finditer(nq)]
            missing_nums = [qn for qn in q_nums if not number_grounded_in_text(qn, hay)]
            if missing_nums:
                return "numeric_mismatch_in_quote", sc, f"Fuzzy quote ({sc}) rejected: numeric token(s) {missing_nums} not in source text."
            if NEG_RE.search(nq) and not NEG_RE.search(hay):
                return "polarity_mismatch_in_quote", sc, f"Fuzzy quote ({sc}) rejected: negation polarity not present in source text."
        return "verified_fuzzy", sc, ""
    return "unverified_quote", sc, f"Excerpt not found in source text (best similarity {sc})."


def audit_all(
    case: Dict[str, Any],
    result: Dict[str, Any],
    output_dir: Path,
    source_index: Optional[Dict[str, Any]] = None,
    config_path: Optional[Path] = None,
) -> Dict[str, Any]:
    cfg = load_audit_config(config_path)
    fuzzy_th = float(cfg.get("fuzzy_quote_threshold", 0.85))
    req_num_fid = bool(cfg.get("require_quote_numeric_fidelity", True))
    audit = Audit()

    # 1. case_id check
    if "case_id" not in result or not nonempty(result.get("case_id")):
        audit.error("result.case_id is missing or empty")
    elif case.get("case_id") is not None and result.get("case_id") != case.get("case_id"):
        audit.error("result.case_id does not match case.case_id")
    elif case.get("case_id") is None:
        audit.warn("case.case_id is absent; exact identity could not be compared")

    status = str(result.get("status", "")).lower().strip()
    if status not in {"complete", "partial", "failed"}:
        audit.warn("result.status is not one of complete, partial, failed; follow the active contract")

    # 2. Nested JSON Schema output_contract validation (single source of truth!)
    cdetails = _EXTRACT_CONTRACT(case) if _EXTRACT_CONTRACT else {"required_top_fields": [], "output_contract_paths": [], "contract_source": "fallback"}
    c_paths = list(cdetails.get("output_contract_paths") or [])
    c_total, c_present, missing_paths = validate_nested_contract_paths(result, c_paths)
    if not c_paths:
        audit.warn(f"No structured output_contract fields inferred (contract_source={cdetails.get('contract_source')}).")
    for mp in missing_paths:
        if status in ("complete", "partial"):
            audit.error(f"Required output_contract path is missing or empty: {mp}")
        else:
            audit.warn(f"Required output_contract path is missing or empty: {mp}")
    contract_rate = round(c_present / c_total, 4) if c_total else 1.0

    # 3. Artifact path existence & confinement + collect manuscript texts
    artifacts, draft_texts = audit_paths(result, output_dir, audit)

    # 4. Load evidence_map.json sidecar if present
    documents: List[Tuple[str, Any]] = [("result.json", result)]
    evidence_sidecar = output_dir / "evidence_map.json"
    if evidence_sidecar.is_file():
        try:
            documents.append(("evidence_map.json", load_json(evidence_sidecar)))
        except (OSError, UnicodeError, json.JSONDecodeError) as exc:
            audit.error(f"Could not parse evidence_map.json: {exc}")

    # 5. Collect sources & build source lookup (access, cite_keys, author-years, source texts)
    source_records: List[Dict[str, Any]] = []
    for _, doc in documents:
        source_records.extend(collect_named_records(doc, SOURCE_KEYS))

    known_source_ids: Set[str] = set()
    source_access_map: Dict[str, str] = {}
    author_years: Set[Tuple[str, str]] = set()
    missing_meta_sources: List[str] = []

    def index_author_year(authors_val: Any, year_val: Any) -> None:
        yr = str(year_val or "")[:4]
        if not re.fullmatch(r"(?:19|20)\d{2}", yr):
            return
        astr = "; ".join(str(x) for x in authors_val) if isinstance(authors_val, list) else str(authors_val or "")
        for part in re.split(r"\band\b|;|,", astr):
            toks = [t for t in re.findall(r"[A-Za-z\-']+", part) if len(t) >= 2]
            if toks:
                author_years.add((toks[0].lower(), yr))
                author_years.add((toks[-1].lower(), yr))

    for rec in source_records:
        sid = source_identifier(rec)
        if sid:
            known_source_ids.add(sid)
            acc = str(rec.get("access") or "").lower().strip()
            if acc:
                source_access_map[sid] = acc
        if isinstance(rec.get("cite_key"), str) and rec["cite_key"].strip():
            ck = rec["cite_key"].strip()
            known_source_ids.add(ck)
            if rec.get("access"):
                source_access_map[ck] = str(rec["access"]).lower().strip()
        index_author_year(rec.get("authors") or rec.get("author"), rec.get("year"))
        if rec.get("role") == "prior_work" and not (rec.get("authors") or rec.get("author") or rec.get("title") or rec.get("path_or_url")):
            missing_meta_sources.append(sid or "unnamed_source")

    # Merge bibliography & indexed full texts from source_index.json if available
    source_texts_by_id: Dict[str, str] = {}
    s0_norm_text = ""
    bib_count = 0
    if isinstance(source_index, dict):
        for b in (source_index.get("bibliography") or []):
            if isinstance(b, dict) and b.get("cite_key"):
                bib_count += 1
                ck = str(b["cite_key"]).strip()
                known_source_ids.add(ck)
                source_access_map.setdefault(ck, str(b.get("access") or "metadata_only").lower())
                index_author_year(b.get("authors"), b.get("year"))
                if b.get("abstract"):
                    source_texts_by_id[ck] = normalize_text(f"{b.get('title', '')} {b.get('abstract', '')}")
        for s in (source_index.get("sources") or []):
            if isinstance(s, dict):
                sid = str(s.get("source_id") or "")
                norm_full = normalize_text("\n".join(str(p.get("text", "")) for p in (s.get("pages") or [])))
                if sid:
                    known_source_ids.add(sid)
                    source_texts_by_id[sid] = norm_full
                    if s.get("role") == "target_paper" or sid == "S0":
                        s0_norm_text += "\n" + norm_full
                if s.get("source_file"):
                    source_texts_by_id[str(s["source_file"])] = norm_full
                if s.get("basename"):
                    source_texts_by_id[str(s["basename"])] = norm_full

    all_corpus_norm = "\n".join(source_texts_by_id.values())

    # 6. Audit claims, excerpts, and access-vs-support discipline
    evidence_count = 0
    excerpt_checked = 0
    excerpt_verified = 0
    claim_ids: Set[str] = set()
    access_violations = 0

    for doc_name, doc in documents:
        records = collect_named_records(doc, EVIDENCE_KEYS)
        evidence_count += len(records)
        for idx, rec in enumerate(records, start=1):
            label = f"{doc_name} claim {idx}"
            if isinstance(rec.get("claim_id"), str) and rec["claim_id"].strip():
                claim_ids.add(rec["claim_id"].strip())
            if not (set(rec) & CLAIM_TEXT_KEYS):
                audit.warn(f"{label} has no recognizable claim/statement text.")
            if not has_source_reference(rec):
                audit.error(f"{label} has no source reference.")
            refs = record_source_ids(rec)
            if known_source_ids:
                for ref in refs:
                    if ref not in known_source_ids:
                        audit.error(f"{label} references unknown source_id/cite_key: {ref}")
            if not (set(rec) & LOCATOR_KEYS):
                audit.warn(f"{label} has no precise source locator.")

            support = str(rec.get("support", rec.get("support_type", ""))).lower().strip()
            rec_status = str(rec.get("status", "")).lower().strip()
            excluded = rec_status in {"excluded", "rejected", "unused", "removed"}
            if support == "unsupported" and not excluded:
                msg = f"{label} is marked unsupported"
                if status == "complete":
                    audit.error(msg + " while overall status is complete")
                else:
                    audit.warn(msg)

            # Access-vs-support discipline!
            if cfg.get("check_access_support_discipline", True) and support == "direct" and not excluded and refs:
                bad_acc = [r for r in refs if source_access_map.get(r) in RESTRICTED_ACCESS_FOR_DIRECT]
                if bad_acc and len(bad_acc) == len(refs):
                    access_violations += 1
                    msg = (
                        f"{label} claims support='direct' solely from restricted-access source(s) "
                        f"{[(r, source_access_map.get(r)) for r in bad_acc]}; downgrade support or read full text."
                    )
                    if status == "complete":
                        audit.error(msg)
                    else:
                        audit.warn(msg)

            # Verify verbatim/fuzzy excerpt against source_index.json if present!
            if source_index is not None and not excluded:
                ex_val = next((str(rec[k]).strip() for k in EXCERPT_KEYS if isinstance(rec.get(k), str) and rec[k].strip()), "")
                if ex_val:
                    excerpt_checked += 1
                    vstat, vscore, vdet = verify_excerpt_against_index(
                        ex_val, refs, source_texts_by_id, all_corpus_norm, fuzzy_th, req_num_fid
                    )
                    if vstat in ("verified_exact", "verified_fuzzy"):
                        excerpt_verified += 1
                    elif vstat != "no_source_text":
                        msg = f"{label} excerpt verification failed ({vstat}): {vdet}"
                        if status == "complete":
                            audit.error(msg)
                        else:
                            audit.warn(msg)

    # 7. Audit comparison routes & 4-step gap derivation chain
    comparison_records: List[Dict[str, Any]] = []
    gap_records: List[Dict[str, Any]] = []
    route_names: Set[str] = set()
    gap_chain_ok = True

    for doc_name, doc in documents:
        comparison_records.extend(collect_named_records(doc, {"comparison", "comparison_matrix", "routes"}))
        gap_records.extend(collect_named_records(doc, {"gaps", "research_gaps"}))

    for idx, comp in enumerate(comparison_records, start=1):
        rname = str(comp.get("route") or "").strip()
        if rname:
            route_names.add(rname)
        else:
            audit.warn(f"comparison row {idx} is missing declared 'route'.")
        if not comp.get("limitation") or not comp.get("limitation_basis"):
            audit.warn(f"comparison row {idx} ('{rname}') should specify both 'limitation' and 'limitation_basis'.")
        for ref in record_source_ids(comp):
            if known_source_ids and ref not in known_source_ids:
                audit.error(f"comparison row {idx} references unknown source_id: {ref}")

    valid_derivation_ids = claim_ids | route_names | known_source_ids
    if cfg.get("check_gap_derivation_chain", True):
        for idx, g in enumerate(gap_records, start=1):
            gid = str(g.get("gap_id") or f"gap_{idx}")
            derived = g.get("derived_from")
            d_list = derived if isinstance(derived, list) else ([derived] if isinstance(derived, str) and derived.strip() else [])
            if not d_list:
                gap_chain_ok = False
                audit.warn(f"Gap {gid} has empty 'derived_from'; link it to explicit claim_ids or comparison routes.")
            elif valid_derivation_ids:
                bad_d = [str(x) for x in d_list if str(x) not in valid_derivation_ids]
                if bad_d:
                    gap_chain_ok = False
                    audit.warn(f"Gap {gid} derived_from references unknown IDs: {bad_d}")
            if not nonempty(g.get("target_response")) or not nonempty(g.get("target_evidence")):
                gap_chain_ok = False
                audit.warn(f"Gap {gid} should link to both 'target_response' and 'target_evidence'.")

    # 8. Audit contributions (target_evidence mapping + S0 numeric grounding)
    contribution_count = 0
    contrib_issues = 0
    for doc_name, doc in documents:
        contribs = collect_named_records(doc, {"contributions"})
        contribution_count += len(contribs)
        for idx, rec in enumerate(contribs, start=1):
            has_ev = any(nonempty(rec.get(k)) for k in TARGET_EVIDENCE_KEYS)
            if not has_ev:
                contrib_issues += 1
                msg = f"{doc_name} contribution {idx} has no target-paper evidence mapping."
                if status == "complete":
                    audit.error(msg)
                else:
                    audit.warn(msg)
            # Check numeric tokens inside contribution text against target paper S0!
            ctext = str(rec.get("text") or rec.get("claim") or rec.get("statement") or "")
            if s0_norm_text and ctext:
                cleaned_c = re.sub(r"\b(?:Fig\.?|Figure|Table|Tab\.?|Eq\.?|Section|Sec\.?|S)\s*\d+(?:\.\d+)*", " ", ctext, flags=re.IGNORECASE)
                for m in NUM_RE.finditer(cleaned_c):
                    tok = m.group(1).replace(",", "").replace(" ", "")
                    if re.fullmatch(r"(?:19|20)\d{2}", tok):
                        continue
                    if not number_grounded_in_text(tok, s0_norm_text):
                        audit.warn(f"{doc_name} contribution {idx}: number '{tok}' not found in target paper (S0) text; verify alignment.")

    if not documents[1:] and evidence_count == 0:
        audit.warn("No evidence map detected; source-to-claim traceability needs manual review.")

    # 9. Inline citations & prose quality (placeholders, vague openings, overclaims)
    cite_report = {"styles_detected": [], "inline_citations_count": 0, "unresolved_inline_citations": []}
    if cfg.get("check_inline_citations", True) and draft_texts:
        cite_report = audit_inline_citations(
            draft_texts,
            known_source_ids,
            author_years,
            numeric_cap=max(len(known_source_ids), bib_count),
            overall_status=status,
            audit=audit,
        )

    ph_res = [re.compile(p, re.IGNORECASE) for p in cfg.get("placeholder_patterns", [])]
    vague_res = [re.compile(p, re.IGNORECASE) for p in cfg.get("vague_opening_patterns", [])]
    over_gap_res = [re.compile(p, re.IGNORECASE) for p in cfg.get("overclaim_gap_patterns", [])]
    over_con_res = [re.compile(p, re.IGNORECASE) for p in cfg.get("overclaim_contribution_patterns", [])]

    placeholders_found = 0
    vague_found = 0
    overclaims_found = 0

    for loc, text in draft_texts:
        for pat in ph_res:
            m = pat.search(text)
            if m:
                placeholders_found += 1
                msg = f"Unresolved placeholder {m.group(0)!r} in {loc}"
                if status == "complete":
                    audit.error(msg + " while status is complete")
                else:
                    audit.warn(msg)
        for pat in vague_res:
            m = pat.search(text)
            if m:
                vague_found += 1
                audit.warn(f"Generic background phrase {m.group(0)!r} in {loc}; replace with concrete problem & technical constraint unless justified.")
        for pat in over_gap_res + over_con_res:
            m = pat.search(text)
            if m:
                overclaims_found += 1
                audit.warn(f"Potential overclaim {m.group(0)!r} in {loc}; calibrate wording to observed scope and evidence.")

    # 10. Split blocking vs advisory readiness gates
    blocking = {
        "case_id_ok": not any("case_id" in e for e in audit.errors),
        "contract_ok": contract_rate == 1.0,
        "artifacts_ok": not any("artifact" in e.lower() or "path" in e.lower() for e in audit.errors),
        "citations_ok": len(cite_report["unresolved_inline_citations"]) == 0 if status == "complete" else True,
        "access_discipline_ok": access_violations == 0 if status == "complete" else True,
        "contributions_ok": contrib_issues == 0 if status == "complete" else True,
        "no_placeholders_ok": placeholders_found == 0 if status == "complete" else True,
    }
    advisory = {
        "no_vague_openings_ok": vague_found == 0,
        "no_overclaims_ok": overclaims_found == 0,
        "gap_chain_ok": gap_chain_ok,
        "comparison_routes_ok": len(route_names) >= 2 if comparison_records else True,
    }
    ok = (len(audit.errors) == 0) and all(blocking.values())

    return {
        "schema_version": "2.0",
        "ok": ok,
        "errors": audit.errors,
        "warnings": audit.warnings,
        "case_id": result.get("case_id"),
        "status": status or None,
        "contract_completeness_rate": contract_rate,
        "missing_contract_paths": missing_paths,
        "checked_artifacts": [str(p) for p in artifacts],
        "source_records": len(known_source_ids) if known_source_ids else len(source_records),
        "evidence_records": evidence_count,
        "excerpt_checked": excerpt_checked,
        "excerpt_verified": excerpt_verified,
        "comparison_routes": sorted(route_names),
        "gap_records": len(gap_records),
        "contribution_records": contribution_count,
        "inline_citations": cite_report,
        "text_regions_checked": len(draft_texts),
        "readiness_gate_blocking": blocking,
        "readiness_gate_advisory": advisory,
        "scope": "Automated contract, citation, excerpt, access-discipline, and alignment checks; scientific judgment still requires human/agent source review.",
    }


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Reverse-audit an introduction/related-work delivery against contract, citations, and sources.")
    parser.add_argument("--case", required=True, type=Path, help="Input case.json")
    parser.add_argument("--result", required=True, type=Path, help="Delivered result.json")
    parser.add_argument("--output-dir", required=True, type=Path, help="Directory for final artifacts")
    parser.add_argument("--source-index", default=None, type=Path, help="Optional /app/work/source_index.json for verbatim quote & S0 numeric checks")
    parser.add_argument("--config", default=None, type=Path, help="Optional config/writing_config.json")
    parser.add_argument("--report", type=Path, help="JSON report path; defaults to <output-dir>/self_check.json")
    args = parser.parse_args(argv)

    case_path = args.case.expanduser().resolve()
    result_path = args.result.expanduser().resolve()
    output_dir = args.output_dir.expanduser().resolve()
    report_path = (args.report or (result_path.parent / "self_check.json")).expanduser().resolve()

    try:
        case = load_json(case_path)
        result = load_json(result_path)
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        print(json.dumps({"ok": False, "error": f"Input error: {exc}"}, ensure_ascii=False), file=sys.stderr)
        return 2
    if not isinstance(case, dict) or not isinstance(result, dict):
        print(json.dumps({"ok": False, "error": "case and result must both be JSON objects"}, ensure_ascii=False), file=sys.stderr)
        return 2
    if not output_dir.is_dir():
        print(json.dumps({"ok": False, "error": f"output directory does not exist: {output_dir}"}, ensure_ascii=False), file=sys.stderr)
        return 2
    if report_path.exists() and report_path.is_dir():
        print(json.dumps({"ok": False, "error": f"report path is a directory: {report_path}"}, ensure_ascii=False), file=sys.stderr)
        return 2

    src_index: Optional[Dict[str, Any]] = None
    si_cand = args.source_index
    if si_cand is not None and si_cand.exists() and si_cand.is_file():
        try:
            loaded_si = load_json(si_cand)
            if isinstance(loaded_si, dict):
                src_index = loaded_si
        except Exception:
            pass

    report = audit_all(case, result, output_dir, source_index=src_index, config_path=args.config)
    try:
        atomic_write_json(report_path, report)
    except OSError as exc:
        print(json.dumps({"ok": False, "error": f"Could not write report: {exc}"}, ensure_ascii=False), file=sys.stderr)
        return 2

    print(json.dumps({
        "ok": report["ok"],
        "errors": len(report["errors"]),
        "warnings": len(report["warnings"]),
        "contract_completeness_rate": report["contract_completeness_rate"],
        "inline_citations": report["inline_citations"]["inline_citations_count"],
        "unresolved_citations": len(report["inline_citations"]["unresolved_inline_citations"]),
        "excerpt_verified": f"{report['excerpt_verified']}/{report['excerpt_checked']}",
        "report": str(report_path),
    }, ensure_ascii=False))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
