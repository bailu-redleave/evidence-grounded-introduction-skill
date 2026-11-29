#!/usr/bin/env python3
"""Multi-format source, PDF, OOXML & BibTeX/RIS ingestion for evidence-grounded-introduction (v2.0).

Pure Python 3.9+ stdlib core with optional silent runtime support for
PyMuPDF (pymupdf/fitz), pdfplumber, pdftotext, pypdf, pdftoppm, and tesseract.

Produces under --work-dir:
  - source_index.json          (Canonical page/paragraph/table/object index for all readable sources)
  - source_registry.json       (Unified bibliography + file source registry with role, access, metadata_status)
  - target_evidence_brief.json (Auto-extracted S0 figures, tables, equations, metrics, ablations, limitations)
"""

import argparse
import contextlib
import csv
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET
import zipfile
from collections import Counter
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

sys.dont_write_bytecode = True

SCRIPT_DIR = Path(__file__).resolve().parent
DEFAULT_CONFIG_PATH = SCRIPT_DIR.parent / "config" / "writing_config.json"

SKIP_FILENAMES = {"case.json", "task.md", ".ds_store", "thumbs.db"}
TEXT_EXTS = {".md", ".markdown", ".txt", ".text", ".tex", ".rst"}
HTML_EXTS = {".html", ".htm"}
DATA_EXTS = {".json", ".csv", ".tsv"}
BIB_EXTS = {".bib", ".bibtex", ".ris"}
OFFICE_EXTS = {".docx", ".pptx", ".xlsx"}
PDF_EXTS = {".pdf"}

DOI_RE = re.compile(r"\b(10\.\d{4,9}/[-._;()/:A-Za-z0-9]+)\b")
ARXIV_RE = re.compile(r"\b(arXiv:\s*\d{4}\.\d{4,5}(?:v\d+)?)\b", re.IGNORECASE)
_PAGE_NUM_RE = re.compile(r"(?i)^(?:page\s*|p\.?\s*|第\s*)?\d{1,4}(?:\s*(?:/|of)\s*\d{1,4}|\s*页)?$")
_HEADING_LIKE_RE = re.compile(
    r"^(?:#{1,4}\s+\S|\d+(?:\.\d+){0,3}[.)]?\s+[A-Za-z\u4e00-\u9fff]|Appendix\s+[A-Z]|"
    r"(?:Table|Figure|Fig\.|Tab\.)\s*\d+|[一二三四五六七八九十]+、|第[一二三四五六七八九十\d]+[章节部分])"
)
OBJECT_PATTERNS = [
    ("figure", re.compile(r"\b(?:Fig\.?|Figure)\s*([A-Z]?\d+[a-z]?)\b", re.IGNORECASE)),
    ("table", re.compile(r"\b(?:Table|Tab\.?)\s*([A-Z]?\d+[a-z]?)\b", re.IGNORECASE)),
    ("equation", re.compile(r"\b(?:Eq\.?|Equation)\s*\(?([A-Z]?\d+[a-z]?)\)?", re.IGNORECASE)),
    ("algorithm", re.compile(r"\b(?:Algorithm|Alg\.?)\s*([A-Z]?\d+)\b", re.IGNORECASE)),
    ("figure", re.compile(r"(?:图)\s*([A-Z]?\d+(?:[-.]\d+)?[a-z]?)")),
    ("table", re.compile(r"(?:表)\s*([A-Z]?\d+(?:[-.]\d+)?[a-z]?)")),
]
QUANT_RE = re.compile(
    r"(?:\b\d+(?:\.\d+)?\s*%(?!\w)|"
    r"\b\d+(?:\.\d+)?\s*(?:kg|g|mg|ug|um|nm|mm|cm|m|s|ms|min|h|hr|hours|K|C|°C|MPa|kPa|Hz|dB|eV|FLOPs|GB|MB|x|×)\b|"
    r"\b(?:p\s*[<=>]\s*0?\.\d+|n\s*=\s*\d+|F1\s*[=:]\s*0?\.\d+|AUC\s*[=:]\s*0?\.\d+|R\^?2\s*=\s*0?\.\d+))",
    re.IGNORECASE,
)
ABLATION_RE = re.compile(r"\b(ablation|without\s+\w+|w/o\s+\w+|baseline|outperform|robustness|sensitivity|limitation|assumption|caveat|not tested|future work)\b|消融|基线|对比|局限|假设|不足|未来工作", re.IGNORECASE)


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


def load_config(config_path: Optional[Path]) -> Dict[str, Any]:
    defaults: Dict[str, Any] = {
        "scanned_page_min_meaningful_chars": 40,
        "ocr_default_max_pages": 12,
        "ocr_dpi": 200,
        "ocr_languages": ["eng+chi_sim", "eng"],
        "virtual_page_max_chars": 6000,
        "garbled_bad_char_count_threshold": 4,
        "garbled_bad_char_ratio_threshold": 0.015,
        "running_header_footer_min_pages": 2,
        "running_header_footer_min_ratio": 0.4,
        "max_table_rows_markdown": 60,
        "extract_tables": True,
    }
    target = config_path or DEFAULT_CONFIG_PATH
    if target.exists():
        try:
            loaded = json.loads(target.read_text(encoding="utf-8-sig"))
            if isinstance(loaded, dict) and isinstance(loaded.get("ingestion"), dict):
                defaults.update(loaded["ingestion"])
        except Exception:
            pass
    return defaults


def import_pymupdf_silent() -> Optional[Any]:
    with contextlib.redirect_stdout(sys.stderr):
        try:
            import pymupdf  # type: ignore

            return pymupdf
        except ImportError:
            try:
                import fitz  # type: ignore

                return fitz
            except ImportError:
                return None


class SimpleHTMLTextExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self._skip = 0
        self._chunks: List[str] = []

    def handle_starttag(self, tag: str, attrs: List[Tuple[str, Optional[str]]]) -> None:
        t = tag.lower()
        if t in ("script", "style", "noscript"):
            self._skip += 1
        elif t in ("h1", "h2", "h3", "h4", "p", "div", "section", "article", "li", "tr", "br"):
            self._chunks.append("\n")
            if t in ("h1", "h2", "h3", "h4"):
                self._chunks.append("#" * int(t[1]) + " ")

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        if t in ("script", "style", "noscript") and self._skip > 0:
            self._skip -= 1
        elif t in ("h1", "h2", "h3", "h4", "p", "div", "section", "article", "li", "tr"):
            self._chunks.append("\n")

    def handle_data(self, data: str) -> None:
        if self._skip == 0:
            self._chunks.append(data)

    def get_text(self) -> str:
        return re.sub(r"\n{3,}", "\n\n", "".join(self._chunks)).strip()


def sha256_prefix(path: Path, length: int = 16) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        while True:
            chunk = f.read(65536)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()[:length]


def count_meaningful_chars(text: str) -> int:
    return sum(1 for ch in text if ch.isalnum() or ("\u4e00" <= ch <= "\u9fff"))


def dehyphenate(text: str) -> str:
    return re.sub(r"([A-Za-z])[-\u00ad][ \t]*\n[ \t]*([A-Za-z])", r"\1\2", text)


def detect_garbled_ratio(text: str) -> Tuple[float, int]:
    if not text:
        return 0.0, 0
    cid_hits = len(re.findall(r"\(cid:\d+\)", text))
    repl_hits = text.count("\ufffd")
    pua_hits = sum(1 for ch in text if 0xE000 <= ord(ch) <= 0xF8FF)
    ctrl_hits = sum(1 for ch in text if ord(ch) < 32 and ch not in ("\n", "\r", "\t", "\f"))
    bad = cid_hits * 4 + repl_hits + pua_hits + ctrl_hits
    return bad / max(len(text), 1), bad


def _column_bounds(blocks: List[Tuple[float, float, float, float, str]], page_width: float) -> List[Tuple[float, float]]:
    if len(blocks) < 2 or page_width <= 0:
        return []
    w = int(page_width) + 1
    bins = [0.0] * w
    for b in blocks:
        h = max(1.0, b[3] - b[1])
        x0 = max(0, int(b[0]))
        x1 = min(w - 1, int(b[2]))
        for x in range(x0, x1 + 1):
            bins[x] += h
    lo = max(0, int(min(b[0] for b in blocks)))
    hi = min(w - 1, int(max(b[2] for b in blocks)))
    if hi <= lo:
        return []
    peak = max(bins[lo:hi + 1])
    thr = max(2.0, peak * 0.22)
    gaps: List[Tuple[int, int]] = []
    start: Optional[int] = None
    for x in range(lo, hi + 1):
        if bins[x] < thr:
            if start is None:
                start = x
        else:
            if start is not None and (x - start) >= 4:
                gaps.append((start, x))
            start = None
    if not gaps:
        return []
    gaps_sorted = sorted(sorted(gaps, key=lambda g: -(g[1] - g[0]))[:3], key=lambda g: g[0])
    cuts = [(a + z) / 2.0 for a, z in gaps_sorted]
    bounds = [float("-inf")] + cuts + [float("inf")]
    bands = [(bounds[i], bounds[i + 1]) for i in range(len(bounds) - 1)]
    populated = set()
    for b in blocks:
        cx = (b[0] + b[2]) / 2.0
        for idx, (b0, b1) in enumerate(bands):
            if b0 <= cx <= b1:
                populated.add(idx)
                break
    return bands if len(populated) >= 2 else []


def reorder_bbox_blocks(blocks: List[Tuple[float, float, float, float, str]], page_width: float) -> Tuple[str, bool, int]:
    tb = [b for b in blocks if b[4].strip()]
    if not tb or page_width <= 0:
        return "", False, 1
    wide_cut = page_width * 0.55
    wide = [b for b in tb if (b[2] - b[0]) >= wide_cut]
    narrow = [b for b in tb if (b[2] - b[0]) < wide_cut]
    bands = _column_bounds(narrow, page_width)
    if len(bands) < 2:
        ordered = sorted(tb, key=lambda b: (round(b[1] / 6.0), b[0]))
        return "\n\n".join(b[4].strip() for b in ordered), False, 1

    def col_of(b: Tuple[float, float, float, float, str]) -> int:
        cx = (b[0] + b[2]) / 2.0
        return min(
            range(len(bands)),
            key=lambda i: 0.0 if bands[i][0] <= cx <= bands[i][1] else min(abs(cx - bands[i][0]), abs(cx - bands[i][1])),
        )

    def sort_zone(zone: List[Tuple[float, float, float, float, str]]) -> List[Tuple[float, float, float, float, str]]:
        return [b for _, b in sorted(((col_of(b), b) for b in zone), key=lambda ib: (ib[0], ib[1][1], ib[1][0]))]

    out: List[Tuple[float, float, float, float, str]] = []
    used: set = set()
    prev_y = -1e9
    for wb in sorted(wide, key=lambda b: (b[1], b[0])):
        wb_mid = (wb[1] + wb[3]) / 2.0
        z_idx = [i for i, b in enumerate(narrow) if i not in used and prev_y <= ((b[1] + b[3]) / 2.0) < wb_mid]
        used.update(z_idx)
        out.extend(sort_zone([narrow[i] for i in z_idx]))
        out.append(wb)
        prev_y = wb_mid
    rem = [narrow[i] for i in range(len(narrow)) if i not in used]
    out.extend(sort_zone(rem))
    return "\n\n".join(b[4].strip() for b in out), True, len(bands)


def strip_running_headers_footers(raw_pages: List[Dict[str, Any]], cfg: Dict[str, Any]) -> List[Dict[str, Any]]:
    min_pages = int(cfg.get("running_header_footer_min_pages", 2))
    min_ratio = float(cfg.get("running_header_footer_min_ratio", 0.4))
    if len(raw_pages) < min_pages:
        return raw_pages

    def norm_edge(s: str) -> str:
        st = s.strip()
        if _PAGE_NUM_RE.match(st):
            return "<page-number>"
        s2 = re.sub(r"[\s\-–—·|:]*(?:page|p\.|第)?\s*\d{1,4}\s*(?:页)?\s*$", "", st, flags=re.IGNORECASE).strip()
        if not s2 or _PAGE_NUM_RE.match(s2):
            return "<page-number>"
        return re.sub(r"\s+", " ", s2).lower()

    def edge_idx(ne: List[int]) -> List[int]:
        n = len(ne)
        if n <= 1:
            return []
        if n == 2:
            return [ne[0], ne[-1]]
        k = max(1, min(3, n // 3))
        return sorted(set(ne[:k] + ne[-k:]))

    middle_keys = set()
    for p in raw_pages:
        lines = p["text"].splitlines()
        ne = [i for i, ln in enumerate(lines) if ln.strip()]
        es = set(edge_idx(ne))
        for i in ne:
            if i not in es:
                middle_keys.add(norm_edge(lines[i]))

    counts: Counter = Counter()
    for p in raw_pages:
        lines = p["text"].splitlines()
        ne = [i for i, ln in enumerate(lines) if ln.strip()]
        cands = set()
        for idx in edge_idx(ne):
            ln = lines[idx].strip()
            if len(ln) > 65 or _HEADING_LIKE_RE.match(ln):
                continue
            k = norm_edge(ln)
            if k and (k == "<page-number>" or len(k) >= 4):
                cands.add(k)
        for k in cands:
            counts[k] += 1

    thr = 2 if len(raw_pages) == 2 else max(min_pages, int(len(raw_pages) * min_ratio + 0.999))
    drop_keys = {k for k, cnt in counts.items() if cnt >= thr and (k == "<page-number>" or k not in middle_keys)}
    if not drop_keys:
        return raw_pages

    cleaned: List[Dict[str, Any]] = []
    for p in raw_pages:
        lines = p["text"].splitlines()
        ne = [i for i, ln in enumerate(lines) if ln.strip()]
        drop_i = set()
        for idx in edge_idx(ne):
            ln = lines[idx].strip()
            if len(ln) <= 65 and not _HEADING_LIKE_RE.match(ln) and norm_edge(ln) in drop_keys:
                drop_i.add(idx)
        cleaned.append({**p, "text": "\n".join(ln for i, ln in enumerate(lines) if i not in drop_i)})
    return cleaned


def format_table_markdown(rows: List[List[Any]], max_rows: int = 60) -> str:
    clean_rows: List[List[str]] = []
    max_cols = 0
    for r in rows:
        cr = [re.sub(r"\s+", " ", str(c)).strip().replace("|", "\\|") if c is not None else "" for c in r]
        if any(cr):
            clean_rows.append(cr)
            max_cols = max(max_cols, len(cr))
    if not clean_rows or max_cols == 0:
        return ""
    padded = [r + [""] * (max_cols - len(r)) for r in clean_rows]
    lines = ["| " + " | ".join(padded[0]) + " |", "|-" * max_cols + "|"]
    for r in padded[1:max_rows]:
        lines.append("| " + " | ".join(r) + " |")
    return "\n".join(lines)


def parse_bibtex(text: str, source_file: str) -> List[Dict[str, Any]]:
    """Pure-stdlib BibTeX parser extracting entry type, cite_key, title, author, year, venue, doi, abstract."""
    entries: List[Dict[str, Any]] = []
    pos = 0
    n = len(text)
    while pos < n:
        m = re.search(r"@([A-Za-z]+)\s*[{(]\s*([^,\s}]+)\s*,", text[pos:])
        if not m:
            break
        etype = m.group(1).lower()
        ckey = m.group(2).strip()
        start_body = pos + m.end()
        open_ch = "{" if "{" in m.group(0) else "("
        close_ch = "}" if open_ch == "{" else ")"
        depth = 1
        i = start_body
        while i < n and depth > 0:
            if text[i] == open_ch:
                depth += 1
            elif text[i] == close_ch:
                depth -= 1
            i += 1
        body = text[start_body:max(start_body, i - 1)]
        pos = i
        if etype in ("comment", "preamble", "string"):
            continue
        fields: Dict[str, str] = {}
        fi = 0
        bn = len(body)
        while fi < bn:
            fm = re.search(r"([A-Za-z][A-Za-z0-9_\-]*)\s*=\s*", body[fi:])
            if not fm:
                break
            fk = fm.group(1).lower()
            vi = fi + fm.end()
            while vi < bn and body[vi].isspace():
                vi += 1
            if vi >= bn:
                break
            val = ""
            if body[vi] == "{":
                d = 1
                vj = vi + 1
                while vj < bn and d > 0:
                    if body[vj] == "{":
                        d += 1
                    elif body[vj] == "}":
                        d -= 1
                    vj += 1
                val = body[vi + 1:max(vi + 1, vj - 1)]
                fi = vj
            elif body[vi] == '"':
                vj = vi + 1
                while vj < bn:
                    if body[vj] == '"' and body[vj - 1] != "\\":
                        break
                    vj += 1
                val = body[vi + 1:vj]
                fi = vj + 1
            else:
                vj = vi
                while vj < bn and body[vj] not in ",\n\r}":
                    vj += 1
                val = body[vi:vj]
                fi = vj + 1
            clean_v = re.sub(r"\s+", " ", val.replace("{", "").replace("}", "")).strip()
            fields[fk] = clean_v

        venue = fields.get("journal") or fields.get("booktitle") or fields.get("venue") or fields.get("publisher") or ""
        has_abs = bool(fields.get("abstract"))
        entries.append({
            "cite_key": ckey,
            "entry_type": etype,
            "title": fields.get("title", ""),
            "authors": fields.get("author", ""),
            "year": fields.get("year", ""),
            "venue": venue,
            "doi": fields.get("doi", ""),
            "url": fields.get("url", ""),
            "abstract": fields.get("abstract", ""),
            "access": "abstract_only" if has_abs else "metadata_only",
            "metadata_status": "provided",
            "defined_in": source_file,
        })
    return entries


def parse_ris(text: str, source_file: str) -> List[Dict[str, Any]]:
    """Pure-stdlib RIS parser."""
    entries: List[Dict[str, Any]] = []
    cur: Dict[str, Any] = {}
    authors: List[str] = []
    idx = 0
    for raw_ln in text.splitlines():
        m = re.match(r"^([A-Z0-9]{2})\s*-\s*(.*)$", raw_ln.strip())
        if not m:
            continue
        tag, val = m.group(1), m.group(2).strip()
        if tag == "TY":
            cur = {"entry_type": val}
            authors = []
        elif tag == "ER":
            idx += 1
            if cur:
                first_a = re.sub(r"[^A-Za-z]", "", (authors[0].split(",")[0] if authors else "ref")).lower() or "ref"
                yr = cur.get("year", "")[:4]
                ckey = cur.get("cite_key") or f"{first_a}{yr}_{idx}"
                entries.append({
                    "cite_key": ckey,
                    "entry_type": cur.get("entry_type", "article"),
                    "title": cur.get("title", ""),
                    "authors": "; ".join(authors),
                    "year": yr,
                    "venue": cur.get("venue", ""),
                    "doi": cur.get("doi", ""),
                    "url": cur.get("url", ""),
                    "abstract": cur.get("abstract", ""),
                    "access": "abstract_only" if cur.get("abstract") else "metadata_only",
                    "metadata_status": "provided",
                    "defined_in": source_file,
                })
            cur = {}
            authors = []
        elif tag in ("AU", "A1"):
            authors.append(val)
        elif tag in ("TI", "T1"):
            cur["title"] = val
        elif tag in ("PY", "Y1"):
            cur["year"] = val[:4]
        elif tag in ("JO", "JF", "T2"):
            cur.setdefault("venue", val)
        elif tag == "DO":
            cur["doi"] = val
        elif tag == "UR":
            cur["url"] = val
        elif tag in ("AB", "N2"):
            cur["abstract"] = val
        elif tag == "ID":
            cur["cite_key"] = val
    return entries


def extract_pdf(path: Path, work_dir: Path, cfg: Dict[str, Any]) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]], List[Dict[str, Any]], str]:
    hazards: List[Dict[str, Any]] = []
    pages: List[Dict[str, Any]] = []
    tables_out: List[Dict[str, Any]] = []
    backend = "none"
    want_tables = bool(cfg.get("extract_tables", True))
    max_tbl_rows = int(cfg.get("max_table_rows_markdown", 60))
    fitz_mod = import_pymupdf_silent()

    if fitz_mod is not None:
        try:
            doc = fitz_mod.open(str(path))
            if doc.is_encrypted and not doc.authenticate(""):
                hazards.append({"type": "encrypted_pdf", "file": path.name, "detail": "PDF is password-protected."})
                doc.close()
                return [], hazards, tables_out, "pymupdf"
            backend = "pymupdf"
            for idx, page in enumerate(doc, start=1):
                w = float(page.rect.width)
                blocks = [
                    (float(b[0]), float(b[1]), float(b[2]), float(b[3]), str(b[4]))
                    for b in page.get_text("blocks")
                    if len(b) >= 5 and isinstance(b[4], str) and b[4].strip()
                ]
                txt, _, _ = reorder_bbox_blocks(blocks, w)
                if want_tables and hasattr(page, "find_tables"):
                    try:
                        tf = page.find_tables()
                        ft = list(getattr(tf, "tables", []) or [])
                        if not ft:
                            ft = list(getattr(page.find_tables(vertical_strategy="text", horizontal_strategy="lines"), "tables", []) or [])
                        for t_i, tb in enumerate(ft, start=1):
                            rows = tb.extract()
                            md = format_table_markdown(rows, max_rows=max_tbl_rows)
                            if md and len(rows) >= 2:
                                tables_out.append({"table_index": f"p{idx}_t{t_i}", "source_file": path.name, "page": idx, "rows": len(rows), "markdown": md})
                    except Exception:
                        pass
                pages.append({"page": idx, "page_type": "physical", "text": txt, "extraction_method": "pymupdf_blocks"})
            doc.close()
        except Exception as exc:
            hazards.append({"type": "pymupdf_open_warning", "file": path.name, "detail": f"PyMuPDF failed: {exc}"})
            backend = "none"

    if backend == "none" and shutil.which("pdftotext"):
        try:
            proc = subprocess.run(["pdftotext", str(path), "-"], check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=45)
            raw_pages = proc.stdout.decode("utf-8", errors="replace").split("\f")
            if raw_pages and not raw_pages[-1].strip():
                raw_pages = raw_pages[:-1]
            backend = "pdftotext"
            for idx, txt in enumerate(raw_pages, start=1):
                pages.append({"page": idx, "page_type": "physical", "text": txt, "extraction_method": "pdftotext"})
        except Exception:
            backend = "none"

    if backend == "none":
        for mod_name in ("pdfplumber", "pypdf", "PyPDF2"):
            try:
                mod = __import__(mod_name)
                if mod_name == "pdfplumber":
                    with mod.open(str(path)) as pdf:
                        backend = "pdfplumber"
                        for idx, pg in enumerate(pdf.pages, start=1):
                            pages.append({"page": idx, "page_type": "physical", "text": pg.extract_text() or "", "extraction_method": "pdfplumber"})
                else:
                    reader = mod.PdfReader(str(path))
                    if getattr(reader, "is_encrypted", False):
                        hazards.append({"type": "encrypted_pdf", "file": path.name, "detail": "PDF is encrypted."})
                        return [], hazards, tables_out, mod_name
                    backend = mod_name
                    for idx, pg in enumerate(reader.pages, start=1):
                        pages.append({"page": idx, "page_type": "physical", "text": pg.extract_text() or "", "extraction_method": mod_name})
                break
            except Exception:
                continue

    if backend == "none":
        hazards.append({"type": "unreadable_pdf", "file": path.name, "detail": "PDF could not be parsed by available backends."})
        return [], hazards, tables_out, backend

    # Per-page garble rescue using pdftotext if primary was pymupdf
    bad_cnt_th = int(cfg.get("garbled_bad_char_count_threshold", 4))
    bad_ratio_th = float(cfg.get("garbled_bad_char_ratio_threshold", 0.015))
    min_chars = int(cfg.get("scanned_page_min_meaningful_chars", 40))
    garbled_ps = [p for p in pages if detect_garbled_ratio(p["text"])[1] >= bad_cnt_th or detect_garbled_ratio(p["text"])[0] > bad_ratio_th]
    if garbled_ps and backend != "pdftotext" and shutil.which("pdftotext"):
        try:
            proc = subprocess.run(["pdftotext", str(path), "-"], check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=45)
            alt_pages = proc.stdout.decode("utf-8", errors="replace").split("\f")
            for p in garbled_ps:
                pi = p["page"] - 1
                if 0 <= pi < len(alt_pages):
                    alt_t = alt_pages[pi]
                    if detect_garbled_ratio(alt_t)[1] < detect_garbled_ratio(p["text"])[1] and count_meaningful_chars(alt_t) >= min_chars:
                        p["text"] = alt_t
                        p["extraction_method"] = "pdftotext_garble_rescue"
        except Exception:
            pass

    scanned = [p["page"] for p in pages if count_meaningful_chars(p["text"]) < min_chars]
    if scanned:
        hazards.append({"type": "scanned_or_low_text_pdf", "file": path.name, "pages": scanned, "detail": f"Low-text/scanned pages detected: {scanned}."})
    return pages, hazards, tables_out, backend


def extract_docx(path: Path, cfg: Dict[str, Any]) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]], List[Dict[str, Any]], str]:
    hazards: List[Dict[str, Any]] = []
    tables: List[Dict[str, Any]] = []
    max_rows = int(cfg.get("max_table_rows_markdown", 60))

    def local(tag: str) -> str:
        return tag.rsplit("}", 1)[-1] if "}" in tag else tag

    try:
        with zipfile.ZipFile(str(path), "r") as zf:
            if "word/document.xml" not in zf.namelist():
                hazards.append({"type": "corrupt_file", "file": path.name, "detail": "Missing word/document.xml."})
                return [], hazards, tables, "corrupt_docx"
            root = ET.fromstring(zf.read("word/document.xml"))
            body = next((el for el in root.iter() if local(el.tag) == "body"), root)
            chunks: List[str] = []
            t_idx = 0
            for ch in list(body):
                tg = local(ch.tag)
                if tg == "p":
                    txt = "".join(t.text or "" for t in ch.iter() if local(t.tag) == "t").strip()
                    if txt:
                        chunks.append(txt)
                elif tg == "tbl":
                    t_idx += 1
                    rows: List[List[str]] = []
                    for tr in ch:
                        if local(tr.tag) == "tr":
                            rc = ["".join(t.text or "" for t in tc.iter() if local(t.tag) == "t").strip() for tc in tr if local(tc.tag) == "tc"]
                            if any(rc):
                                rows.append(rc)
                    md = format_table_markdown(rows, max_rows=max_rows)
                    if md:
                        tables.append({"table_index": f"docx_t{t_idx}", "source_file": path.name, "page": 1, "rows": len(rows), "markdown": md})
                        chunks.append(md)
            full_t = "\n\n".join(chunks)
            if not full_t.strip():
                hazards.append({"type": "empty_input", "file": path.name, "detail": "DOCX contains no text."})
                return [], hazards, tables, "empty_docx"
            return paginate_text(full_t, int(cfg.get("virtual_page_max_chars", 6000)), "ooxml_docx"), hazards, tables, "ooxml_docx"
    except Exception as exc:
        hazards.append({"type": "corrupt_file", "file": path.name, "detail": f"DOCX parse error: {exc}"})
        return [], hazards, tables, "corrupt_docx"


def paginate_text(raw: str, max_chars: int = 6000, method: str = "plain_text") -> List[Dict[str, Any]]:
    if re.search(r"(?m)^---\s*Page\s+\d+\s*---$", raw):
        parts = re.split(r"(?m)^---\s*Page\s+(\d+)\s*---$", raw)
        out: List[Dict[str, Any]] = []
        i = 1
        while i + 1 < len(parts):
            out.append({"page": int(parts[i]), "page_type": "physical", "text": parts[i + 1].strip(), "extraction_method": method})
            i += 2
        if out:
            return out
    paras = [p.strip() for p in re.split(r"\n\s*\n", raw.replace("\r\n", "\n")) if p.strip()]
    pages: List[Dict[str, Any]] = []
    cur: List[str] = []
    cur_len = 0
    for p in paras:
        if cur and cur_len + len(p) > max_chars:
            pages.append({"page": len(pages) + 1, "page_type": "virtual", "text": "\n\n".join(cur), "extraction_method": method})
            cur = [p]
            cur_len = len(p)
        else:
            cur.append(p)
            cur_len += len(p)
    if cur:
        pages.append({"page": len(pages) + 1, "page_type": "virtual", "text": "\n\n".join(cur), "extraction_method": method})
    return pages


def parse_resources_yaml(yaml_path: Path) -> List[Path]:
    paths: List[Path] = []
    if not yaml_path.exists():
        return paths
    base = yaml_path.parent
    for ln in yaml_path.read_text(encoding="utf-8-sig", errors="replace").splitlines():
        m = re.search(r"\bpath\s*:\s*[\"']?([^\"'#\n]+)[\"']?", ln)
        if m:
            cand = Path(m.group(1).strip())
            resolved = cand if cand.is_absolute() else (base / cand)
            if resolved.exists() and resolved.is_file():
                paths.append(resolved.resolve())
    return paths


def discover_resources_yaml(input_dir: Path, explicit: Optional[Path]) -> Optional[Path]:
    cands = [
        explicit,
        input_dir / "environment" / "resources.yaml",
        input_dir / "resources.yaml",
        input_dir.parent / "environment" / "resources.yaml",
        Path("/environment/resources.yaml"),
    ]
    for c in cands:
        if c is not None and c.exists() and c.is_file():
            return c
    return None


def classify_role(rel_path: str, case_data: Dict[str, Any]) -> str:
    low = rel_path.lower()
    if any(k in low for k in ("prior", "ref", "related", "lit", "bib", "citation")):
        return "prior_work"
    if any(k in low for k in ("draft", "intro", "manuscript", "target", "paper", "main", "result", "experiment")):
        return "target_paper"
    return "prior_work"


def ingest_all(
    input_dir: Path,
    work_dir: Path,
    resources_path: Optional[Path] = None,
    config_path: Optional[Path] = None,
    deterministic: bool = False,
) -> Dict[str, Any]:
    work_dir.mkdir(parents=True, exist_ok=True)
    cfg = load_config(config_path)
    ts = "1970-01-01T00:00:00Z" if deterministic else datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    case_data: Dict[str, Any] = {}
    case_path = input_dir / "case.json"
    if case_path.exists():
        try:
            cd = json.loads(case_path.read_text(encoding="utf-8-sig"))
            if isinstance(cd, dict):
                case_data = cd
        except Exception:
            pass

    discovered: List[Tuple[str, Path]] = []
    seen_real: set = set()
    if input_dir.exists() and input_dir.is_dir():
        for f in sorted(input_dir.rglob("*")):
            if not f.is_file() or f.name.lower() in SKIP_FILENAMES or f.name.startswith("."):
                continue
            rp = str(f.resolve())
            if rp not in seen_real:
                seen_real.add(rp)
                discovered.append((str(f.relative_to(input_dir)).replace("\\", "/"), f))

    ry = discover_resources_yaml(input_dir, resources_path)
    if ry:
        for fp in parse_resources_yaml(ry):
            rp = str(fp.resolve())
            if rp not in seen_real:
                seen_real.add(rp)
                discovered.append((f"resources/{fp.name}", fp))

    indexed_sources: List[Dict[str, Any]] = []
    registry_entries: List[Dict[str, Any]] = []
    bib_entries: List[Dict[str, Any]] = []
    hazards: List[Dict[str, Any]] = []

    if not discovered:
        hazards.append({"type": "empty_input_dir", "file": str(input_dir), "detail": "No source material files found in input directory."})

    # Assign S0 to first target_paper candidate, S1..Sn to remaining files
    file_roles = [(rel, fp, classify_role(rel, case_data)) for rel, fp in discovered]
    target_indices = [i for i, (_, _, r) in enumerate(file_roles) if r == "target_paper"]
    primary_target_idx = target_indices[0] if target_indices else (0 if file_roles else -1)

    next_prior_num = 1
    for idx_f, (rel, fp, role) in enumerate(file_roles):
        ext = fp.suffix.lower()
        if idx_f == primary_target_idx and ext not in BIB_EXTS:
            sid = "S0"
            role = "target_paper"
        else:
            sid = f"S{next_prior_num}"
            next_prior_num += 1
        try:
            if ext in BIB_EXTS:
                raw_bib = fp.read_text(encoding="utf-8-sig", errors="replace")
                parsed_bib = parse_bibtex(raw_bib, rel) if ext in (".bib", ".bibtex") else parse_ris(raw_bib, rel)
                bib_entries.extend(parsed_bib)
                registry_entries.append({
                    "source_id": sid,
                    "role": "bibliography",
                    "access": "metadata_only",
                    "metadata_status": "provided",
                    "path_or_url": rel,
                    "entry_count": len(parsed_bib),
                    "sha256_prefix": sha256_prefix(fp),
                })
                continue

            pages: List[Dict[str, Any]] = []
            tables: List[Dict[str, Any]] = []
            backend = "plain_text"
            if ext in PDF_EXTS:
                pages, f_haz, tables, backend = extract_pdf(fp, work_dir, cfg)
                hazards.extend(f_haz)
                pages = strip_running_headers_footers(pages, cfg)
            elif ext == ".docx":
                pages, f_haz, tables, backend = extract_docx(fp, cfg)
                hazards.extend(f_haz)
            elif ext in HTML_EXTS:
                parser = SimpleHTMLTextExtractor()
                parser.feed(fp.read_text(encoding="utf-8-sig", errors="replace"))
                pages = paginate_text(parser.get_text(), int(cfg.get("virtual_page_max_chars", 6000)), "html")
                backend = "html"
            elif ext in DATA_EXTS:
                raw = fp.read_text(encoding="utf-8-sig", errors="replace")
                if ext == ".json":
                    # Check if this JSON is a bibliography/materials list!
                    try:
                        jobj = json.loads(raw)
                        if isinstance(jobj, list) and jobj and all(isinstance(x, dict) and ("title" in x or "cite_key" in x or "citation_key" in x) for x in jobj[:5]):
                            for bi, item in enumerate(jobj, start=1):
                                ckey = str(item.get("cite_key") or item.get("citation_key") or item.get("key") or item.get("id") or f"ref_{bi}")
                                bib_entries.append({
                                    "cite_key": ckey,
                                    "entry_type": str(item.get("type") or "article"),
                                    "title": str(item.get("title") or ""),
                                    "authors": str(item.get("authors") or item.get("author") or ""),
                                    "year": str(item.get("year") or ""),
                                    "venue": str(item.get("venue") or item.get("journal") or ""),
                                    "doi": str(item.get("doi") or ""),
                                    "url": str(item.get("url") or ""),
                                    "abstract": str(item.get("abstract") or ""),
                                    "access": str(item.get("access") or ("abstract_only" if item.get("abstract") else "metadata_only")),
                                    "metadata_status": str(item.get("metadata_status") or "provided"),
                                    "defined_in": rel,
                                })
                    except Exception:
                        pass
                pages = paginate_text(raw, int(cfg.get("virtual_page_max_chars", 6000)), ext.lstrip("."))
                backend = ext.lstrip(".")
            elif ext in TEXT_EXTS:
                raw = fp.read_text(encoding="utf-8-sig", errors="replace")
                if not raw.strip():
                    hazards.append({"type": "empty_input", "file": rel, "detail": "Text file is empty."})
                else:
                    pages = paginate_text(raw, int(cfg.get("virtual_page_max_chars", 6000)), ext.lstrip("."))
                backend = ext.lstrip(".")
            else:
                hazards.append({"type": "unsupported_format", "file": rel, "detail": f"Unsupported file extension '{ext}'."})
                registry_entries.append({
                    "source_id": sid,
                    "role": role,
                    "access": "unreadable",
                    "metadata_status": "provided",
                    "path_or_url": rel,
                    "sha256_prefix": sha256_prefix(fp),
                })
                continue

            paragraphs: List[Dict[str, Any]] = []
            objects: List[Dict[str, Any]] = []
            total_chars = 0
            for p in pages:
                pnum = int(p["page"])
                txt = dehyphenate(p.get("text", ""))
                p["text"] = txt
                total_chars += len(txt)
                raw_paras = [x.strip() for x in re.split(r"\n\s*\n", txt) if x.strip()]
                for pi, ptxt in enumerate(raw_paras, start=1):
                    pid = f"P{pnum}.{pi}"
                    ratio, bad = detect_garbled_ratio(ptxt)
                    quotable = not (bad >= int(cfg.get("garbled_bad_char_count_threshold", 4)) or ratio > float(cfg.get("garbled_bad_char_ratio_threshold", 0.015)))
                    paragraphs.append({"paragraph_id": pid, "page": pnum, "text": ptxt, "quotable": quotable})
                    for otype, opat in OBJECT_PATTERNS:
                        for om in opat.finditer(ptxt):
                            objects.append({"type": otype, "ref": om.group(0), "page": pnum, "paragraph_id": pid, "snippet": ptxt[:180]})

            access = "unreadable" if total_chars == 0 else ("full_text" if total_chars >= 1200 else "relevant_excerpt")
            first_text = "\n".join(p["text"] for p in pages[:2])[:4000]
            doi_m = DOI_RE.search(first_text)
            arxiv_m = ARXIV_RE.search(first_text)

            indexed_sources.append({
                "source_id": sid,
                "source_file": rel,
                "basename": fp.name,
                "role": role,
                "access": access,
                "file_type": ext.lstrip("."),
                "backend": backend,
                "sha256_prefix": sha256_prefix(fp),
                "page_count": len(pages),
                "total_chars": total_chars,
                "doi_hint": doi_m.group(1) if doi_m else "",
                "arxiv_hint": arxiv_m.group(1) if arxiv_m else "",
                "pages": pages,
                "paragraphs": paragraphs,
                "tables": tables,
                "objects": objects[:150],
            })
            registry_entries.append({
                "source_id": sid,
                "role": role,
                "access": access,
                "metadata_status": "provided",
                "path_or_url": rel,
                "doi": doi_m.group(1) if doi_m else "",
                "arxiv": arxiv_m.group(1) if arxiv_m else "",
                "page_count": len(pages),
                "sha256_prefix": sha256_prefix(fp),
            })
        except Exception as exc:
            hazards.append({"type": "extractor_exception", "file": rel, "detail": f"{type(exc).__name__}: {exc}"})
            registry_entries.append({
                "source_id": sid,
                "role": role,
                "access": "unreadable",
                "metadata_status": "unresolved",
                "path_or_url": rel,
            })

    # Add bibliography entries into source_registry with stable cite_key + source_id
    for b in bib_entries:
        b_id = b["cite_key"]
        registry_entries.append({
            "source_id": b_id,
            "cite_key": b["cite_key"],
            "role": "prior_work",
            "access": b["access"],
            "metadata_status": b["metadata_status"],
            "title": b["title"],
            "authors": b["authors"],
            "year": b["year"],
            "venue": b["venue"],
            "doi": b["doi"],
            "path_or_url": b["url"] or b["defined_in"],
        })

    # Build target_evidence_brief.json for S0 (or all target_paper sources)
    target_brief: Dict[str, Any] = {"target_sources": [], "objects": [], "quantitative_hits": [], "ablation_and_limitation_hits": [], "tables": []}
    for src in indexed_sources:
        if src["role"] == "target_paper":
            target_brief["target_sources"].append({"source_id": src["source_id"], "source_file": src["source_file"], "pages": src["page_count"]})
            target_brief["objects"].extend([{**o, "source_id": src["source_id"], "source_file": src["source_file"]} for o in src["objects"][:60]])
            target_brief["tables"].extend(src["tables"][:20])
            for para in src["paragraphs"]:
                if not para.get("quotable", True):
                    continue
                qhits = QUANT_RE.findall(para["text"])
                if qhits and len(target_brief["quantitative_hits"]) < 60:
                    target_brief["quantitative_hits"].append({
                        "source_id": src["source_id"], "source_file": src["source_file"],
                        "page": para["page"], "paragraph_id": para["paragraph_id"],
                        "values": sorted(set(qhits))[:10], "snippet": para["text"][:220],
                    })
                if ABLATION_RE.search(para["text"]) and len(target_brief["ablation_and_limitation_hits"]) < 40:
                    target_brief["ablation_and_limitation_hits"].append({
                        "source_id": src["source_id"], "source_file": src["source_file"],
                        "page": para["page"], "paragraph_id": para["paragraph_id"],
                        "snippet": para["text"][:220],
                    })

    source_index = {
        "schema_version": "2.0",
        "generated_at_utc": ts,
        "input_dir": str(input_dir),
        "sources": indexed_sources,
        "bibliography": bib_entries,
        "hazards": hazards,
        "stats": {
            "source_files": len(indexed_sources),
            "bibliography_entries": len(bib_entries),
            "total_pages": sum(s["page_count"] for s in indexed_sources),
            "total_chars": sum(s["total_chars"] for s in indexed_sources),
            "hazard_count": len(hazards),
        },
    }
    atomic_write_json(work_dir / "source_index.json", source_index)
    atomic_write_json(work_dir / "source_registry.json", {
        "schema_version": "2.0",
        "generated_at_utc": ts,
        "sources": registry_entries,
        "bibliography_keys": sorted({b["cite_key"] for b in bib_entries}),
    })
    atomic_write_json(work_dir / "target_evidence_brief.json", target_brief)

    return {
        "status": "ok",
        "source_index": str(work_dir / "source_index.json"),
        "source_registry": str(work_dir / "source_registry.json"),
        "target_evidence_brief": str(work_dir / "target_evidence_brief.json"),
        "stats": source_index["stats"],
        "hazards": hazards,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Ingest PDFs, Office docs, text drafts, and BibTeX/RIS files into source_index.json.")
    parser.add_argument("--input-dir", required=True)
    parser.add_argument("--work-dir", required=True)
    parser.add_argument("--resources", default=None)
    parser.add_argument("--config", default=None)
    parser.add_argument("--deterministic", action="store_true")
    args = parser.parse_args()
    try:
        summary = ingest_all(
            Path(args.input_dir),
            Path(args.work_dir),
            resources_path=Path(args.resources) if args.resources else None,
            config_path=Path(args.config) if args.config else None,
            deterministic=args.deterministic,
        )
        print(json.dumps(summary, ensure_ascii=False))
        return 0
    except Exception as exc:
        print(json.dumps({"status": "error", "stage": "ingest_sources", "detail": f"{type(exc).__name__}: {exc}"}, ensure_ascii=False))
        return 1


if __name__ == "__main__":
    sys.exit(main())
