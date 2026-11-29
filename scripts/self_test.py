#!/usr/bin/env python3
"""Offline 20-scenario regression suite for evidence-grounded-introduction (v2.0.0).

Runs entirely inside tempfile.TemporaryDirectory() using `python -B` (zero repo side effects).
Tests real PyMuPDF multi-column PDFs + BibTeX/RIS + nested JSON Schema + adversarial citation,
numeric-mutation, polarity-flip, access-discipline, gap-chain, rerun-protection & executable-example checks.
"""

import argparse
import contextlib
import csv
import json
import re
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path
from typing import Any, Callable, List, Optional, Tuple

sys.dont_write_bytecode = True

SCRIPTS_DIR = Path(__file__).resolve().parent
SKILL_ROOT = SCRIPTS_DIR.parent


def _import_pymupdf_silent() -> Optional[Any]:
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


def run_script(name: str, args: list) -> subprocess.CompletedProcess:
    cmd = [sys.executable, "-B", str(SCRIPTS_DIR / name)] + [str(a) for a in args]
    return subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8")


SAMPLE_TARGET = """Title: Sparse Thermal Sensing via Boundary-Calibrated Physics Priors

1. Method
We formulate BC-PIO coupling sparse thermocouple readings with heat-conduction boundary residuals (Eq. (1)).

2. Experiments and Limitations
On the Industrial Furnace Benchmark (IFB), BC-PIO reduces steady-state RMSE from 4.6 K to 3.1 K using 40% fewer sensors (Table 1). Ablation removing boundary residuals degrades RMSE to 3.9 K (Table 2). Transient startup dynamics were not tested.
"""

SAMPLE_BIB = """@article{chen2023dense,
  author = {Chen, Wei and Liu, Fang},
  title = {Dense Convolutional Surrogates for Thermal Field Reconstruction},
  journal = {Journal of Thermal Modeling},
  year = {2023},
  abstract = {Dense CNN models reconstruct 2D thermal fields with 4.6 K RMSE on IFB but require dense full-grid sensor arrays.}
}
@inproceedings{patel2024pinn,
  author = {Patel, Raj and Gomez, Ana},
  title = {Boundary-Free Physics-Informed Neural Networks under Sparse Probes},
  booktitle = {Proc. Thermal AI Workshop},
  year = {2024},
  abstract = {Physics-informed neural networks operate with sparse probes, yet omit explicit boundary residual coupling and exhibit drift near furnace walls.}
}
"""


def build_clean_delivery(case_id: str) -> Tuple[dict, dict]:
    ev = {
        "sources": [
            {"source_id": "S0", "role": "target_paper", "access": "full_text", "metadata_status": "provided", "path_or_url": "target_paper.txt"},
            {"source_id": "chen2023dense", "cite_key": "chen2023dense", "role": "prior_work", "access": "abstract_only", "metadata_status": "provided", "authors": "Chen, Wei and Liu, Fang", "year": "2023", "venue": "Journal of Thermal Modeling", "path_or_url": "prior_works.bib"},
            {"source_id": "patel2024pinn", "cite_key": "patel2024pinn", "role": "prior_work", "access": "abstract_only", "metadata_status": "provided", "authors": "Patel, Raj and Gomez, Ana", "year": "2024", "venue": "Proc. Thermal AI Workshop", "path_or_url": "prior_works.bib"},
        ],
        "claims": [
            {
                "claim_id": "C1", "manuscript_locator": "para 1", "claim_text": "Dense CNN models achieve 4.6 K RMSE on IFB with full-grid sensors.",
                "claim_type": "prior_work", "source_ids": ["chen2023dense"], "locators": ["prior_works.bib abstract"],
                "excerpt": "Dense CNN models reconstruct 2D thermal fields with 4.6 K RMSE on IFB but require dense full-grid sensor arrays.",
                "support": "limited", "scope": "IFB abstract-only",
            },
            {
                "claim_id": "C2", "manuscript_locator": "para 1", "claim_text": "Sparse PINNs omit boundary residual coupling and drift near walls.",
                "claim_type": "prior_work", "source_ids": ["patel2024pinn"], "locators": ["prior_works.bib abstract"],
                "excerpt": "omit explicit boundary residual coupling and exhibit drift near furnace walls.",
                "support": "limited", "scope": "abstract-only",
            },
        ],
        "comparison": [
            {"route": "Dense Surrogates", "source_ids": ["chen2023dense"], "task_and_scope": "IFB 2D field", "inputs_and_assumptions": "Full-grid sensors", "method": "CNN", "evaluation": "4.6 K RMSE", "finding": "4.6 K RMSE", "limitation": "Requires full-grid sensors", "limitation_basis": "author_stated"},
            {"route": "Sparse PINNs", "source_ids": ["patel2024pinn"], "task_and_scope": "Sparse probes", "inputs_and_assumptions": "Boundary-free", "method": "PINN", "evaluation": "Qualitative drift", "finding": "Operates with sparse probes", "limitation": "Near-wall drift without boundary coupling", "limitation_basis": "author_stated"},
        ],
        "gaps": [
            {"gap_id": "G1", "statement": "Reviewed dense surrogates need full grids while sparse PINNs omit wall-boundary residuals.", "derived_from": ["C1", "C2"], "inference_scope": "Reviewed supplied literature", "target_response": "BC-PIO couples sparse thermocouples with heat-conduction boundary residuals.", "target_evidence": ["S0 p.1 Eq. (1)", "S0 p.1 Table 1"], "status": "supported"}
        ],
        "contributions": [
            {"contribution_id": "K1", "text": "Formulates BC-PIO reducing steady-state IFB RMSE from 4.6 K to 3.1 K with 40% fewer sensors (Table 1; ablation 3.9 K in Table 2).", "target_evidence": ["S0 p.1 Eq. (1)", "S0 p.1 Table 1", "S0 p.1 Table 2"], "scope": "Steady-state IFB only", "claim_strength": "calibrated", "status": "verified"}
        ],
    }
    res = {
        "case_id": case_id,
        "draft": (
            "Steady-state furnace thermal reconstruction under sparse sensors is constrained by instrumentation cost and wall error. "
            "Dense convolutional surrogates achieve 4.6 K RMSE on IFB but require full-grid sensors \\cite{chen2023dense}, "
            "whereas sparse PINNs omit boundary residual coupling and exhibit wall drift \\cite{patel2024pinn}. "
            "Within the reviewed regimes, we formulate BC-PIO coupling sparse probes with boundary residuals (Eq. (1)), "
            "lowering steady-state IFB RMSE from 4.6 K to 3.1 K using 40% fewer sensors (Table 1; ablation 3.9 K, Table 2)."
        ),
        "status": "complete",
        "sources": ev["sources"],
        "uncertainties": ["Prior works inspected via BibTeX abstracts only; transient startup dynamics untested."],
        "change_records": [{"stage": "draft", "reason": "Initial evidence-grounded draft."}],
        "artifacts": [{"kind": "evidence_map", "path": "evidence_map.json"}],
    }
    return res, ev


def _setup_case(tmp: Path, name: str, case_obj: dict) -> Tuple[Path, Path, Path]:
    inp, work, out = tmp / f"{name}_in", tmp / f"{name}_work", tmp / f"{name}_out"
    inp.mkdir(parents=True)
    out.mkdir(parents=True)
    (inp / "case.json").write_text(json.dumps(case_obj, ensure_ascii=False), encoding="utf-8")
    (inp / "target_paper.txt").write_text(SAMPLE_TARGET, encoding="utf-8")
    (inp / "prior_works.bib").write_text(SAMPLE_BIB, encoding="utf-8")
    return inp, work, out


def test_1_happy_path_full_pipeline(tmp: Path) -> None:
    inp, work, out = _setup_case(tmp, "s1", {
        "case_id": "case-01",
        "output_contract": {"fields": ["draft", "sources", "uncertainties", "change_records", "status"]},
    })
    pb = run_script("bootstrap_writing.py", ["--input-dir", inp, "--work-dir", work, "--output-dir", out])
    assert pb.returncode == 0, pb.stderr
    assert json.loads(pb.stdout)["status"] == "ok"
    assert (work / "target_evidence_brief.json").exists()

    res, ev = build_clean_delivery("case-01")
    (out / "result.json").write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
    (out / "evidence_map.json").write_text(json.dumps(ev, ensure_ascii=False, indent=2), encoding="utf-8")

    pa = run_script("audit_delivery.py", ["--case", inp / "case.json", "--result", out / "result.json", "--output-dir", out, "--source-index", work / "source_index.json", "--report", out / "self_check.json"])
    assert pa.returncode == 0, f"audit failed: {pa.stdout}\n{pa.stderr}"
    rep = json.loads((out / "self_check.json").read_text(encoding="utf-8"))
    assert rep["ok"] is True and rep["errors"] == [] and rep["warnings"] == []
    assert rep["excerpt_checked"] == 2 and rep["excerpt_verified"] == 2
    assert rep["inline_citations"]["inline_citations_count"] == 2

    pr = run_script("render_writing_pack.py", ["--evidence-map", out / "evidence_map.json", "--output-dir", out])
    assert pr.returncode == 0
    assert (out / "comparison_matrix.md").exists() and (out / "contribution_alignment.md").exists() and (out / "citation_coverage.csv").exists()


def test_2_nested_schema_and_optional_fields(tmp: Path) -> None:
    case = {
        "case_id": "case-02",
        "output_contract": {
            "json_schema": {
                "type": "object",
                "required": ["draft", "sections", "status"],
                "properties": {
                    "draft": {"type": "string"},
                    "status": {"type": "string"},
                    "optional_note": {"type": "string"},
                    "sections": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "required": ["heading", "body"],
                            "properties": {
                                "heading": {"type": "string"},
                                "body": {"type": "string"},
                                "optional_comment": {"type": "string"},
                            },
                        },
                    },
                },
            }
        },
    }
    inp, work, out = _setup_case(tmp, "s2", case)
    assert run_script("bootstrap_writing.py", ["--input-dir", inp, "--work-dir", work, "--output-dir", out]).returncode == 0
    res, ev = build_clean_delivery("case-02")
    res["sections"] = [{}]  # empty item inside array -> MUST fail!
    (out / "result.json").write_text(json.dumps(res, ensure_ascii=False), encoding="utf-8")
    (out / "evidence_map.json").write_text(json.dumps(ev, ensure_ascii=False), encoding="utf-8")

    p_bad = run_script("audit_delivery.py", ["--case", inp / "case.json", "--result", out / "result.json", "--output-dir", out, "--report", out / "bad.json"])
    assert p_bad.returncode == 1
    rb = json.loads((out / "bad.json").read_text(encoding="utf-8"))
    assert "sections[0].heading" in rb["missing_contract_paths"] and "sections[0].body" in rb["missing_contract_paths"]
    assert not any("optional" in m for m in rb["missing_contract_paths"])

    # Empty list [] MUST also fail (fixes v1 nonempty([]) bug!)
    res["sections"] = []
    (out / "result.json").write_text(json.dumps(res, ensure_ascii=False), encoding="utf-8")
    assert run_script("audit_delivery.py", ["--case", inp / "case.json", "--result", out / "result.json", "--output-dir", out, "--report", out / "empty.json"]).returncode == 1

    # Valid required nested fields (optional fields omitted) -> MUST pass!
    res["sections"] = [{"heading": "1. Introduction", "body": "Grounded body text."}]
    (out / "result.json").write_text(json.dumps(res, ensure_ascii=False), encoding="utf-8")
    p_ok = run_script("audit_delivery.py", ["--case", inp / "case.json", "--result", out / "result.json", "--output-dir", out, "--report", out / "ok.json"])
    assert p_ok.returncode == 0, p_ok.stdout


def test_3_fabricated_latex_citation_blocked(tmp: Path) -> None:
    inp, work, out = _setup_case(tmp, "s3", {"case_id": "case-03", "output_contract": {"fields": ["draft", "status"]}})
    assert run_script("bootstrap_writing.py", ["--input-dir", inp, "--work-dir", work, "--output-dir", out]).returncode == 0
    res, ev = build_clean_delivery("case-03")
    res["draft"] += " Fabricated work claims instant convergence \\cite{ghost2026fake}."
    (out / "result.json").write_text(json.dumps(res), encoding="utf-8")
    (out / "evidence_map.json").write_text(json.dumps(ev), encoding="utf-8")
    p = run_script("audit_delivery.py", ["--case", inp / "case.json", "--result", out / "result.json", "--output-dir", out, "--source-index", work / "source_index.json", "--report", out / "rep.json"])
    assert p.returncode == 1
    rep = json.loads((out / "rep.json").read_text(encoding="utf-8"))
    assert rep["readiness_gate_blocking"]["citations_ok"] is False
    assert any(u["citation"] == "ghost2026fake" for u in rep["inline_citations"]["unresolved_inline_citations"])


def test_4_apa_and_ieee_citations_and_mixed_style(tmp: Path) -> None:
    inp, work, out = _setup_case(tmp, "s4", {"case_id": "case-04", "output_contract": {"fields": ["draft", "status"]}})
    assert run_script("bootstrap_writing.py", ["--input-dir", inp, "--work-dir", work, "--output-dir", out]).returncode == 0
    res, ev = build_clean_delivery("case-04")
    # Valid APA citations -> pass
    res["draft"] = "Dense surrogates require full grids (Chen & Liu, 2023), while sparse PINNs omit boundary coupling (Patel et al., 2024)."
    (out / "result.json").write_text(json.dumps(res), encoding="utf-8")
    (out / "evidence_map.json").write_text(json.dumps(ev), encoding="utf-8")
    assert run_script("audit_delivery.py", ["--case", inp / "case.json", "--result", out / "result.json", "--output-dir", out, "--source-index", work / "source_index.json", "--report", out / "rep_ok.json"]).returncode == 0

    # Mixed APA + IEEE [99] (out of range) -> fail + mixed style warning
    res["draft"] += " Unverified claim (Ghost et al., 2025) and [99]."
    (out / "result.json").write_text(json.dumps(res), encoding="utf-8")
    p_bad = run_script("audit_delivery.py", ["--case", inp / "case.json", "--result", out / "result.json", "--output-dir", out, "--source-index", work / "source_index.json", "--report", out / "rep_bad.json"])
    assert p_bad.returncode == 1
    rb = json.loads((out / "rep_bad.json").read_text(encoding="utf-8"))
    assert len(rb["inline_citations"]["unresolved_inline_citations"]) == 2
    assert any("Mixed inline citation styles" in w for w in rb["warnings"])


def test_5_mutated_number_in_fuzzy_excerpt_blocked(tmp: Path) -> None:
    inp, work, out = _setup_case(tmp, "s5", {"case_id": "case-05", "output_contract": {"fields": ["draft", "status"]}})
    assert run_script("bootstrap_writing.py", ["--input-dir", inp, "--work-dir", work, "--output-dir", out]).returncode == 0
    res, ev = build_clean_delivery("case-05")
    # Mutate 4.6 K -> 4.2 K in excerpt (still >95% string similarity!) -> MUST BE REJECTED!
    ev["claims"][0]["excerpt"] = "Dense CNN models reconstruct 2D thermal fields with 4.2 K RMSE on IFB but require dense full-grid sensor arrays."
    (out / "result.json").write_text(json.dumps(res), encoding="utf-8")
    (out / "evidence_map.json").write_text(json.dumps(ev), encoding="utf-8")
    p = run_script("audit_delivery.py", ["--case", inp / "case.json", "--result", out / "result.json", "--output-dir", out, "--source-index", work / "source_index.json", "--report", out / "rep.json"])
    assert p.returncode == 1
    rep = json.loads((out / "rep.json").read_text(encoding="utf-8"))
    assert any("numeric_mismatch_in_quote" in e for e in rep["errors"])


def test_6_polarity_flip_in_fuzzy_excerpt_blocked(tmp: Path) -> None:
    inp, work, out = _setup_case(tmp, "s6", {"case_id": "case-06", "output_contract": {"fields": ["draft", "status"]}})
    assert run_script("bootstrap_writing.py", ["--input-dir", inp, "--work-dir", work, "--output-dir", out]).returncode == 0
    res, ev = build_clean_delivery("case-06")
    ev["claims"][1]["excerpt"] = "Physics-informed neural networks do not operate with sparse probes, yet omit explicit boundary residual coupling and exhibit drift near furnace walls."
    (out / "result.json").write_text(json.dumps(res), encoding="utf-8")
    (out / "evidence_map.json").write_text(json.dumps(ev), encoding="utf-8")
    p = run_script("audit_delivery.py", ["--case", inp / "case.json", "--result", out / "result.json", "--output-dir", out, "--source-index", work / "source_index.json", "--report", out / "rep.json"])
    assert p.returncode == 1
    rep = json.loads((out / "rep.json").read_text(encoding="utf-8"))
    assert any("polarity_mismatch_in_quote" in e for e in rep["errors"])


def test_7_access_vs_support_discipline(tmp: Path) -> None:
    inp, work, out = _setup_case(tmp, "s7", {"case_id": "case-07", "output_contract": {"fields": ["draft", "status"]}})
    assert run_script("bootstrap_writing.py", ["--input-dir", inp, "--work-dir", work, "--output-dir", out]).returncode == 0
    res, ev = build_clean_delivery("case-07")
    ev["sources"][1]["access"] = "metadata_only"
    ev["claims"][0]["support"] = "direct"
    res["sources"] = ev["sources"]
    (out / "result.json").write_text(json.dumps(res), encoding="utf-8")
    (out / "evidence_map.json").write_text(json.dumps(ev), encoding="utf-8")
    p = run_script("audit_delivery.py", ["--case", inp / "case.json", "--result", out / "result.json", "--output-dir", out, "--report", out / "rep.json"])
    assert p.returncode == 1
    rep = json.loads((out / "rep.json").read_text(encoding="utf-8"))
    assert rep["readiness_gate_blocking"]["access_discipline_ok"] is False


def test_8_vague_opening_and_overclaim_warnings(tmp: Path) -> None:
    inp, work, out = _setup_case(tmp, "s8", {"case_id": "case-08", "output_contract": {"fields": ["draft", "status"]}})
    assert run_script("bootstrap_writing.py", ["--input-dir", inp, "--work-dir", work, "--output-dir", out]).returncode == 0
    res, ev = build_clean_delivery("case-08")
    res["draft"] = "In recent years, thermal modeling has attracted wide attention. 近年来受到广泛关注。No prior study has solved this, and BC-PIO outperforms all baselines \\cite{chen2023dense}."
    (out / "result.json").write_text(json.dumps(res, ensure_ascii=False), encoding="utf-8")
    (out / "evidence_map.json").write_text(json.dumps(ev, ensure_ascii=False), encoding="utf-8")
    run_script("audit_delivery.py", ["--case", inp / "case.json", "--result", out / "result.json", "--output-dir", out, "--report", out / "rep.json"])
    rep = json.loads((out / "rep.json").read_text(encoding="utf-8"))
    assert rep["readiness_gate_advisory"]["no_vague_openings_ok"] is False
    assert rep["readiness_gate_advisory"]["no_overclaims_ok"] is False


def test_9_placeholder_blocking_on_complete(tmp: Path) -> None:
    inp, work, out = _setup_case(tmp, "s9", {"case_id": "case-09", "output_contract": {"fields": ["draft", "status"]}})
    assert run_script("bootstrap_writing.py", ["--input-dir", inp, "--work-dir", work, "--output-dir", out]).returncode == 0
    res, ev = build_clean_delivery("case-09")
    res["draft"] += " 另见待补引。"
    (out / "result.json").write_text(json.dumps(res, ensure_ascii=False), encoding="utf-8")
    (out / "evidence_map.json").write_text(json.dumps(ev, ensure_ascii=False), encoding="utf-8")
    p = run_script("audit_delivery.py", ["--case", inp / "case.json", "--result", out / "result.json", "--output-dir", out, "--report", out / "rep.json"])
    assert p.returncode == 1
    rep = json.loads((out / "rep.json").read_text(encoding="utf-8"))
    assert rep["readiness_gate_blocking"]["no_placeholders_ok"] is False


def test_10_gap_derivation_chain_audit(tmp: Path) -> None:
    inp, work, out = _setup_case(tmp, "s10", {"case_id": "case-10", "output_contract": {"fields": ["draft", "status"]}})
    assert run_script("bootstrap_writing.py", ["--input-dir", inp, "--work-dir", work, "--output-dir", out]).returncode == 0
    res, ev = build_clean_delivery("case-10")
    ev["gaps"][0]["derived_from"] = ["UNKNOWN_CLAIM"]
    ev["gaps"][0]["target_evidence"] = []
    (out / "result.json").write_text(json.dumps(res), encoding="utf-8")
    (out / "evidence_map.json").write_text(json.dumps(ev), encoding="utf-8")
    run_script("audit_delivery.py", ["--case", inp / "case.json", "--result", out / "result.json", "--output-dir", out, "--report", out / "rep.json"])
    rep = json.loads((out / "rep.json").read_text(encoding="utf-8"))
    assert rep["readiness_gate_advisory"]["gap_chain_ok"] is False


def test_11_contribution_s0_alignment_and_numeric_check(tmp: Path) -> None:
    inp, work, out = _setup_case(tmp, "s11", {"case_id": "case-11", "output_contract": {"fields": ["draft", "status"]}})
    assert run_script("bootstrap_writing.py", ["--input-dir", inp, "--work-dir", work, "--output-dir", out]).returncode == 0
    res, ev = build_clean_delivery("case-11")
    ev["contributions"][0]["text"] = "Reduces RMSE by 87.6% across all benchmarks."
    ev["contributions"][0]["target_evidence"] = []
    (out / "result.json").write_text(json.dumps(res), encoding="utf-8")
    (out / "evidence_map.json").write_text(json.dumps(ev), encoding="utf-8")
    p = run_script("audit_delivery.py", ["--case", inp / "case.json", "--result", out / "result.json", "--output-dir", out, "--source-index", work / "source_index.json", "--report", out / "rep.json"])
    assert p.returncode == 1
    rep = json.loads((out / "rep.json").read_text(encoding="utf-8"))
    assert rep["readiness_gate_blocking"]["contributions_ok"] is False
    assert any("87.6%" in w for w in rep["warnings"])


def test_12_artifact_missing_and_path_escape_blocked(tmp: Path) -> None:
    inp, work, out = _setup_case(tmp, "s12", {"case_id": "case-12", "output_contract": {"fields": ["draft", "status"]}})
    assert run_script("bootstrap_writing.py", ["--input-dir", inp, "--work-dir", work, "--output-dir", out]).returncode == 0
    outside = tmp / "outside_secret.txt"
    outside.write_text("outside", encoding="utf-8")
    res, ev = build_clean_delivery("case-12")
    res["artifacts"] = [
        {"kind": "missing", "path": "does_not_exist.md"},
        {"kind": "escaped", "path": str(outside)},
    ]
    (out / "result.json").write_text(json.dumps(res), encoding="utf-8")
    (out / "evidence_map.json").write_text(json.dumps(ev), encoding="utf-8")
    p = run_script("audit_delivery.py", ["--case", inp / "case.json", "--result", out / "result.json", "--output-dir", out, "--report", out / "rep.json"])
    assert p.returncode == 1
    rep = json.loads((out / "rep.json").read_text(encoding="utf-8"))
    assert rep["readiness_gate_blocking"]["artifacts_ok"] is False


def test_13_bibtex_and_ris_ingestion(tmp: Path) -> None:
    inp, work = tmp / "s13_in", tmp / "s13_work"
    inp.mkdir()
    (inp / "refs.bib").write_text(SAMPLE_BIB, encoding="utf-8")
    (inp / "more.ris").write_text("TY  - JOUR\nID  - wang2025ris\nAU  - Wang, Bo\nTI  - Thermal Priors\nPY  - 2025\nJO  - Heat Transfer\nER  -\n", encoding="utf-8")
    (inp / "json_bib.json").write_text(json.dumps([{"cite_key": "li2022json", "title": "JSON Ref", "authors": "Li, M.", "year": "2022"}]), encoding="utf-8")
    p = run_script("ingest_sources.py", ["--input-dir", inp, "--work-dir", work])
    assert p.returncode == 0, p.stderr
    reg = json.loads((work / "source_registry.json").read_text(encoding="utf-8"))
    keys = set(reg["bibliography_keys"])
    assert {"chen2023dense", "patel2024pinn", "wang2025ris", "li2022json"}.issubset(keys)
    by_id = {s["source_id"]: s for s in reg["sources"]}
    assert by_id["chen2023dense"]["access"] == "abstract_only"
    assert by_id["wang2025ris"]["access"] == "metadata_only"


def test_14_docx_and_resources_yaml_discovery(tmp: Path) -> None:
    inp, env_d, work = tmp / "s14_in", tmp / "s14_env", tmp / "s14_work"
    inp.mkdir()
    (env_d / "bundled").mkdir(parents=True)
    docx_xml = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>'
        '<w:p><w:r><w:t>Target manuscript achieved 94.2% F1 in Table 1.</w:t></w:r></w:p>'
        '<w:tbl><w:tr><w:tc><w:p><w:r><w:t>Model</w:t></w:r></w:p></w:tc><w:tc><w:p><w:r><w:t>F1</w:t></w:r></w:p></w:tc></w:tr>'
        '<w:tr><w:tc><w:p><w:r><w:t>Ours</w:t></w:r></w:p></w:tc><w:tc><w:p><w:r><w:t>94.2%</w:t></w:r></w:p></w:tc></w:tr></w:tbl>'
        '</w:body></w:document>'
    )
    with zipfile.ZipFile(env_d / "bundled" / "target_draft.docx", "w") as zf:
        zf.writestr("word/document.xml", docx_xml)
    (env_d / "resources.yaml").write_text("resources:\n  - path: bundled/target_draft.docx\n", encoding="utf-8")

    p = run_script("ingest_sources.py", ["--input-dir", inp, "--work-dir", work, "--resources", env_d / "resources.yaml"])
    assert p.returncode == 0, p.stderr
    idx = json.loads((work / "source_index.json").read_text(encoding="utf-8"))
    assert any(s["basename"] == "target_draft.docx" and len(s["tables"]) == 1 for s in idx["sources"])


def test_15_real_pdf_and_bibtex_pipeline(tmp: Path) -> None:
    pymupdf = _import_pymupdf_silent()
    inp, work, out = tmp / "s15_in", tmp / "s15_work", tmp / "s15_out"
    inp.mkdir()
    (inp / "case.json").write_text(json.dumps({"case_id": "case-15", "output_contract": {"fields": ["draft", "status"]}}), encoding="utf-8")
    (inp / "prior_works.bib").write_text(SAMPLE_BIB, encoding="utf-8")

    if pymupdf is None:
        (inp / "target_paper.txt").write_text(SAMPLE_TARGET, encoding="utf-8")
        assert run_script("bootstrap_writing.py", ["--input-dir", inp, "--work-dir", work, "--output-dir", out]).returncode == 0
        return

    doc = pymupdf.open()
    for pno in range(1, 3):
        pg = doc.new_page(width=612, height=792)
        pg.insert_text((200, 30), "Preprint Review Copy 2026", fontsize=9)
        pg.insert_text((300, 770), str(pno), fontsize=9)
        if pno == 1:
            pg.insert_textbox(pymupdf.Rect(50, 70, 285, 300), "LEFT_P1: We propose BC-PIO coupling sparse sensors with heat boundary residuals (Eq. (1)) achieving 3.1 K RMSE vs 4.6 K baseline in Table 1.", fontsize=10)
            pg.insert_textbox(pymupdf.Rect(320, 70, 560, 300), "RIGHT_P1: Ablation study in Table 2 removes boundary residuals and degrades RMSE to 3.9 K across 40% fewer sensors.", fontsize=10)
        else:
            pg.insert_textbox(pymupdf.Rect(50, 70, 285, 300), "LEFT_P2: Limitations: Evaluation is bounded to steady-state regimes in Fig. 1; transient startups were not tested.", fontsize=10)
            pg.insert_textbox(pymupdf.Rect(320, 70, 560, 300), "RIGHT_P2: Future work will extend BC-PIO to unsteady multiphase domains.", fontsize=10)
    doc.save(str(inp / "target_manuscript.pdf"))
    doc.close()

    pb = run_script("bootstrap_writing.py", ["--input-dir", inp, "--work-dir", work, "--output-dir", out])
    assert pb.returncode == 0, f"bootstrap failed: {pb.stdout}\n{pb.stderr}"
    dash = json.loads(pb.stdout)  # MUST be clean JSON (zero import fitz stdout banner!)
    assert dash["status"] == "ok" and dash["stats"]["bibliography_entries"] == 2
    idx = json.loads((work / "source_index.json").read_text(encoding="utf-8"))
    s0 = next(s for s in idx["sources"] if s["source_id"] == "S0")
    p1 = s0["pages"][0]["text"]
    assert "Preprint Review Copy" not in p1 and p1.index("LEFT_P1") < p1.index("RIGHT_P1")
    brief = json.loads((work / "target_evidence_brief.json").read_text(encoding="utf-8"))
    assert len(brief["objects"]) >= 3 and len(brief["quantitative_hits"]) >= 1 and len(brief["ablation_and_limitation_hits"]) >= 1


def test_16_bom_and_corrupt_file_isolation(tmp: Path) -> None:
    inp, work, out = tmp / "s16_in", tmp / "s16_work", tmp / "s16_out"
    inp.mkdir()
    (inp / "case.json").write_bytes(b"\xef\xbb\xbf" + json.dumps({"case_id": "case-16-bom"}).encode("utf-8"))
    (inp / "task.md").write_bytes(b"\xef\xbb\xbf" + "Draft introduction.".encode("utf-8"))
    (inp / "target_paper.txt").write_text(SAMPLE_TARGET, encoding="utf-8")
    with zipfile.ZipFile(inp / "broken.docx", "w") as zf:
        zf.writestr("word/document.xml", "<w:document><unclosed>")

    p = run_script("bootstrap_writing.py", ["--input-dir", inp, "--work-dir", work, "--output-dir", out])
    assert p.returncode == 0, p.stderr
    dash = json.loads(p.stdout)
    assert dash["case_id"] == "case-16-bom"
    assert any("broken.docx" in h.get("file", "") for h in dash["hazards"])


def test_17_query_cursor_and_update_atomic(tmp: Path) -> None:
    inp, work, out = _setup_case(tmp, "s17", {"case_id": "case-17", "output_contract": {"fields": ["draft", "status"]}})
    assert run_script("bootstrap_writing.py", ["--input-dir", inp, "--work-dir", work, "--output-dir", out]).returncode == 0

    pq1 = run_script("query_sources.py", ["--index", work / "source_index.json", "--source", "S0", "--pages", "1", "--max-chars", "160"])
    assert pq1.returncode == 0 and "next_cursor=" in pq1.stdout
    cur = re.search(r"next_cursor=(P\d+\.\d+)", pq1.stdout).group(1)  # type: ignore
    pq2 = run_script("query_sources.py", ["--index", work / "source_index.json", "--source", "S0", "--pages", "1", "--after", cur])
    assert pq2.returncode == 0 and cur not in pq2.stdout and "3.1 K" in pq2.stdout

    # Atomic update protects case_id and upserts claim by claim_id
    (work / "rp.json").write_text(json.dumps({"case_id": "WRONG", "draft": "Updated clean draft with real text."}), encoding="utf-8")
    (work / "ep.json").write_text(json.dumps({"claims": [{"claim_id": "C1", "claim_text": "Claim one", "source_ids": ["S0"], "locators": ["p.1"], "support": "direct"}]}), encoding="utf-8")
    assert run_script("update_delivery.py", ["--result", out / "result.json", "--merge-result", work / "rp.json", "--evidence-map", out / "evidence_map.json", "--merge-evidence", work / "ep.json", "--set-status", "partial", "--reason", "test update"]).returncode == 0
    updated = json.loads((out / "result.json").read_text(encoding="utf-8"))
    assert updated["case_id"] == "case-17" and "Updated clean draft" in updated["draft"]


def test_18_rerun_bootstrap_preserves_work(tmp: Path) -> None:
    inp, work, out = _setup_case(tmp, "s18", {"case_id": "case-18", "output_contract": {"fields": ["draft", "status"]}})
    assert run_script("bootstrap_writing.py", ["--input-dir", inp, "--work-dir", work, "--output-dir", out]).returncode == 0
    cur = json.loads((out / "result.json").read_text(encoding="utf-8"))
    cur["draft"] = "Real synthesized introduction prose that must never be overwritten on rerun."
    (out / "result.json").write_text(json.dumps(cur, ensure_ascii=False), encoding="utf-8")

    p2 = run_script("bootstrap_writing.py", ["--input-dir", inp, "--work-dir", work, "--output-dir", out])
    assert p2.returncode == 0
    assert json.loads(p2.stdout)["existing_work_preserved"] is True
    after = json.loads((out / "result.json").read_text(encoding="utf-8"))
    assert after["draft"] == "Real synthesized introduction prose that must never be overwritten on rerun."


def test_19_documented_example_verifiable(tmp: Path) -> None:
    doc_path = SKILL_ROOT / "references" / "usage-and-example.md"
    md = doc_path.read_text(encoding="utf-8")

    def grab(heading: str, lang: str) -> str:
        m = re.search(heading + r".*?```" + lang + r"\n(.*?)\n```", md, re.DOTALL)
        assert m is not None, f"Missing block for {heading}"
        return m.group(1)

    inp, work, out = tmp / "s19_in", tmp / "s19_work", tmp / "s19_out"
    inp.mkdir(); out.mkdir()
    (inp / "case.json").write_text(grab(r"### `/input/case\.json`", "json"), encoding="utf-8")
    (inp / "target_paper.txt").write_text(grab(r"### `/input/target_paper\.txt`", "text"), encoding="utf-8")
    (inp / "prior_works.bib").write_text(grab(r"### `/input/prior_works\.bib`", "bibtex"), encoding="utf-8")
    (out / "evidence_map.json").write_text(grab(r"### `/app/output/evidence_map\.json`", "json"), encoding="utf-8")
    (out / "result.json").write_text(grab(r"### `/app/output/result\.json`", "json"), encoding="utf-8")

    assert run_script("ingest_sources.py", ["--input-dir", inp, "--work-dir", work]).returncode == 0
    pa = run_script("audit_delivery.py", ["--case", inp / "case.json", "--result", out / "result.json", "--output-dir", out, "--source-index", work / "source_index.json", "--report", out / "self_check.json"])
    assert pa.returncode == 0, f"Documented example failed audit: {pa.stdout}\n{pa.stderr}"
    rep = json.loads((out / "self_check.json").read_text(encoding="utf-8"))
    assert rep["ok"] is True and rep["errors"] == [] and rep["excerpt_verified"] == 2


def test_20_deterministic_byte_exact_and_render_pack(tmp: Path) -> None:
    inp = tmp / "s20_in"
    inp.mkdir()
    (inp / "case.json").write_text(json.dumps({"case_id": "case-20", "output_contract": {"fields": ["draft", "status"]}}), encoding="utf-8")
    (inp / "target_paper.txt").write_text(SAMPLE_TARGET, encoding="utf-8")
    (inp / "prior_works.bib").write_text(SAMPLE_BIB, encoding="utf-8")

    w1, o1 = tmp / "s20_w1", tmp / "s20_o1"
    w2, o2 = tmp / "s20_w2", tmp / "s20_o2"
    for w, o in ((w1, o1), (w2, o2)):
        assert run_script("bootstrap_writing.py", ["--input-dir", inp, "--work-dir", w, "--output-dir", o, "--deterministic"]).returncode == 0
        assert run_script("render_writing_pack.py", ["--evidence-map", o / "evidence_map.json", "--output-dir", o]).returncode == 0

    for rel in ("source_registry.json", "target_evidence_brief.json", "extraction_plan.json"):
        assert (w1 / rel).read_bytes() == (w2 / rel).read_bytes(), f"non-deterministic work/{rel}"
    for rel in ("result.json", "evidence_map.json", "citation_coverage.csv"):
        assert (o1 / rel).read_bytes() == (o2 / rel).read_bytes(), f"non-deterministic output/{rel}"
    rows = list(csv.reader((o1 / "citation_coverage.csv").read_text(encoding="utf-8").splitlines()))
    assert len(rows) >= 4  # header + S0 + bib file + 2 bib entries


ALL_TESTS: List[Tuple[str, Callable[[Path], None]]] = [
    ("1_happy_path_full_pipeline", test_1_happy_path_full_pipeline),
    ("2_nested_schema_and_optional_fields", test_2_nested_schema_and_optional_fields),
    ("3_fabricated_latex_citation_blocked", test_3_fabricated_latex_citation_blocked),
    ("4_apa_and_ieee_citations_and_mixed_style", test_4_apa_and_ieee_citations_and_mixed_style),
    ("5_mutated_number_in_fuzzy_excerpt_blocked", test_5_mutated_number_in_fuzzy_excerpt_blocked),
    ("6_polarity_flip_in_fuzzy_excerpt_blocked", test_6_polarity_flip_in_fuzzy_excerpt_blocked),
    ("7_access_vs_support_discipline", test_7_access_vs_support_discipline),
    ("8_vague_opening_and_overclaim_warnings", test_8_vague_opening_and_overclaim_warnings),
    ("9_placeholder_blocking_on_complete", test_9_placeholder_blocking_on_complete),
    ("10_gap_derivation_chain_audit", test_10_gap_derivation_chain_audit),
    ("11_contribution_s0_alignment_and_numeric_check", test_11_contribution_s0_alignment_and_numeric_check),
    ("12_artifact_missing_and_path_escape_blocked", test_12_artifact_missing_and_path_escape_blocked),
    ("13_bibtex_and_ris_ingestion", test_13_bibtex_and_ris_ingestion),
    ("14_docx_and_resources_yaml_discovery", test_14_docx_and_resources_yaml_discovery),
    ("15_real_pdf_and_bibtex_pipeline", test_15_real_pdf_and_bibtex_pipeline),
    ("16_bom_and_corrupt_file_isolation", test_16_bom_and_corrupt_file_isolation),
    ("17_query_cursor_and_update_atomic", test_17_query_cursor_and_update_atomic),
    ("18_rerun_bootstrap_preserves_work", test_18_rerun_bootstrap_preserves_work),
    ("19_documented_example_verifiable", test_19_documented_example_verifiable),
    ("20_deterministic_byte_exact_and_render_pack", test_20_deterministic_byte_exact_and_render_pack),
]


def main() -> int:
    parser = argparse.ArgumentParser(description="Offline 20-scenario regression suite for evidence-grounded-introduction (v2.0.0).")
    parser.add_argument("--list", action="store_true")
    parser.add_argument("--only", nargs="+", default=None)
    args = parser.parse_args()

    if args.list:
        for name, _ in ALL_TESTS:
            print(name)
        return 0

    selected = ALL_TESTS
    if args.only:
        selected = [(n, fn) for n, fn in ALL_TESTS if any(tok in n for tok in args.only)]
        if not selected:
            print(f"No scenarios matched --only {args.only}", file=sys.stderr)
            return 1

    with tempfile.TemporaryDirectory(prefix="egi_selftest_") as td:
        tmp = Path(td)
        for name, fn in selected:
            fn(tmp)
            print(f"[PASS] {name}")
    print(f"All {len(selected)}/{len(selected)} self-tests passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
