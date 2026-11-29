# Usage, Executable Synthetic Example, and Failure Behavior (v2.0)

## 1. Invocation & Offline Runtime

Load this Skill whenever the task asks to draft, revise, translate, or audit an **Introduction** or **Related Work** section, or align citations, research gaps, and contributions with supplied scientific evidence. No network credentials or third-party `pip install` are required; all scripts run offline on Python 3.9+ stdlib (+ optional preinstalled PDF/Office tools).

---

## 2. Executable Minimal Synthetic Example

> **[SYNTHETIC ILLUSTRATIVE EXAMPLE — NOT AN OFFICIAL TEST CASE OR PREPARED ANSWER]**
> Scenario 19 in `scripts/self_test.py` extracts the exact blocks below and runs `bootstrap_writing.py` + `audit_delivery.py --source-index` + `render_writing_pack.py` to confirm `ok: true` with 0 errors.

### `/input/case.json`
```json
{
  "case_id": "synthetic-intro-001",
  "task": "Draft a concise evidence-grounded introduction excerpt with route-based prior work, derived gap, and aligned contribution.",
  "output_contract": {
    "json_schema": {
      "type": "object",
      "required": ["draft", "sources", "uncertainties", "change_records", "status"],
      "properties": {
        "draft": {"type": "string"},
        "sources": {"type": "array"},
        "uncertainties": {"type": "array"},
        "change_records": {"type": "array"},
        "status": {"type": "string"},
        "optional_notes": {"type": "string"}
      }
    }
  }
}
```

### `/input/target_paper.txt`
```text
Title: Sparse Thermal Sensing via Boundary-Calibrated Physics Priors

1. Method
We formulate a boundary-calibrated physics-informed operator (BC-PIO) that couples sparse thermocouple readings with heat-conduction boundary residuals (Eq. (1)).

2. Experiments and Limitations
On the Industrial Furnace Benchmark (IFB), BC-PIO reduces steady-state RMSE from 4.6 K (dense CNN baseline) to 3.1 K using 40% fewer sensors (Table 1). Ablation removing boundary residuals degrades RMSE to 3.9 K (Table 2). Evaluation is restricted to steady-state steel-furnace regimes; transient startup dynamics were not tested.
```

### `/input/prior_works.bib`
```bibtex
@article{chen2023dense,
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
```

### `/app/output/evidence_map.json`
```json
{
  "sources": [
    {"source_id": "S0", "role": "target_paper", "access": "relevant_excerpt", "metadata_status": "provided", "path_or_url": "target_paper.txt"},
    {"source_id": "chen2023dense", "cite_key": "chen2023dense", "role": "prior_work", "access": "abstract_only", "metadata_status": "provided", "authors": "Chen, Wei and Liu, Fang", "year": "2023", "venue": "Journal of Thermal Modeling", "path_or_url": "prior_works.bib"},
    {"source_id": "patel2024pinn", "cite_key": "patel2024pinn", "role": "prior_work", "access": "abstract_only", "metadata_status": "provided", "authors": "Patel, Raj and Gomez, Ana", "year": "2024", "venue": "Proc. Thermal AI Workshop", "path_or_url": "prior_works.bib"}
  ],
  "claims": [
    {
      "claim_id": "C1",
      "manuscript_locator": "draft para 1",
      "claim_text": "Dense convolutional surrogates achieve 4.6 K RMSE on IFB but require dense full-grid sensor arrays.",
      "claim_type": "prior_work",
      "source_ids": ["chen2023dense"],
      "locators": ["prior_works.bib abstract"],
      "excerpt": "Dense CNN models reconstruct 2D thermal fields with 4.6 K RMSE on IFB but require dense full-grid sensor arrays.",
      "support": "limited",
      "scope": "Abstract-only access; IFB dataset"
    },
    {
      "claim_id": "C2",
      "manuscript_locator": "draft para 1",
      "claim_text": "Sparse-probe PINNs omit explicit boundary residual coupling and drift near furnace walls.",
      "claim_type": "prior_work",
      "source_ids": ["patel2024pinn"],
      "locators": ["prior_works.bib abstract"],
      "excerpt": "Physics-informed neural networks operate with sparse probes, yet omit explicit boundary residual coupling and exhibit drift near furnace walls.",
      "support": "limited",
      "scope": "Abstract-only access"
    }
  ],
  "comparison": [
    {
      "route": "Dense Data-Driven Surrogates",
      "source_ids": ["chen2023dense"],
      "task_and_scope": "2D thermal field reconstruction on IFB",
      "inputs_and_assumptions": "Dense full-grid sensor arrays",
      "method": "Convolutional surrogate regression",
      "evaluation": "IFB, RMSE = 4.6 K",
      "finding": "Reconstructs 2D thermal field at 4.6 K RMSE",
      "limitation": "Requires dense full-grid sensor arrays",
      "limitation_basis": "author_stated"
    },
    {
      "route": "Boundary-Free Sparse PINNs",
      "source_ids": ["patel2024pinn"],
      "task_and_scope": "Sparse-probe thermal estimation",
      "inputs_and_assumptions": "Sparse interior probes without explicit boundary residual coupling",
      "method": "Physics-informed neural network",
      "evaluation": "Qualitative drift noted in abstract",
      "finding": "Operates under sparse probes",
      "limitation": "Omits explicit boundary residual coupling and exhibits drift near furnace walls",
      "limitation_basis": "author_stated"
    }
  ],
  "gaps": [
    {
      "gap_id": "G1",
      "statement": "Within the reviewed routes, dense surrogates require full-grid sensors while sparse PINNs omit boundary residual coupling near furnace walls.",
      "derived_from": ["C1", "C2"],
      "inference_scope": "Reviewed supplied literature",
      "target_response": "BC-PIO couples sparse thermocouple readings with heat-conduction boundary residuals.",
      "target_evidence": ["S0 p.1 Eq. (1)", "S0 p.1 Table 1", "S0 p.1 Table 2"],
      "status": "supported"
    }
  ],
  "contributions": [
    {
      "contribution_id": "K1",
      "text": "Formulates BC-PIO coupling sparse thermocouple readings with heat-conduction boundary residuals (Eq. (1)), reducing steady-state IFB RMSE from 4.6 K to 3.1 K with 40% fewer sensors (Table 1; ablation 3.9 K in Table 2).",
      "target_evidence": ["S0 p.1 Eq. (1)", "S0 p.1 Table 1", "S0 p.1 Table 2"],
      "scope": "Steady-state steel-furnace IFB benchmark only; transient startup untested",
      "claim_strength": "calibrated",
      "status": "verified"
    }
  ]
}
```

### `/app/output/result.json`
```json
{
  "case_id": "synthetic-intro-001",
  "draft": "Reconstructing steady-state industrial furnace thermal fields under sparse sensor placement remains constrained by instrumentation cost and wall-boundary error. Prior methods divide into two main routes: dense convolutional surrogates reconstruct 2D fields at 4.6 K RMSE on IFB but rely on full-grid sensor arrays \\cite{chen2023dense}, whereas sparse-probe physics-informed neural networks reduce sensor density but omit boundary residual coupling and suffer near-wall drift \\cite{patel2024pinn}. To bridge this gap within the reviewed regimes, we formulate BC-PIO, coupling sparse thermocouple readings with heat-conduction boundary residuals (Eq. (1)). On steady-state IFB tests, BC-PIO lowers RMSE from 4.6 K to 3.1 K using 40% fewer sensors (Table 1), with ablations confirming boundary residual coupling (3.9 K without residuals, Table 2).",
  "status": "complete",
  "sources": [
    {"source_id": "S0", "role": "target_paper", "access": "relevant_excerpt", "metadata_status": "provided", "path_or_url": "target_paper.txt"},
    {"source_id": "chen2023dense", "cite_key": "chen2023dense", "role": "prior_work", "access": "abstract_only", "metadata_status": "provided", "path_or_url": "prior_works.bib"},
    {"source_id": "patel2024pinn", "cite_key": "patel2024pinn", "role": "prior_work", "access": "abstract_only", "metadata_status": "provided", "path_or_url": "prior_works.bib"}
  ],
  "uncertainties": [
    "Prior works chen2023dense and patel2024pinn were available as BibTeX abstracts only; full experimental protocols were not inspected.",
    "Target paper evaluation covers steady-state steel-furnace regimes only; transient startup dynamics were not tested."
  ],
  "change_records": [
    {"stage": "drafting", "reason": "Drafted route-based background, derived gap G1, and calibrated contribution K1 against S0 Table 1 and Table 2."}
  ],
  "artifacts": [
    {"kind": "evidence_map", "path": "evidence_map.json"}
  ]
}
```

---

## 3. Failure and Boundary Behavior

| Condition | Required behavior |
|-|-|
| Target methods/results are missing | Do not invent contributions; deliver only supportable portions and mark `status: partial` |
| Literature library is empty | Do not invent citations or universal gaps; note `missing` material in `uncertainties` and mark `partial` |
| Cited original paper unavailable (only metadata or second-hand mention) | Record `access: metadata_only` or `second_hand`; never claim `support: direct`; attribute second-hand summary explicitly |
| Bibliography metadata cannot be resolved | Preserve known fields, mark `metadata_status: unresolved`, never substitute a similarly titled paper |
| Sources conflict | Compare task, dataset, metric, and conditions first; report genuine conflicts with locators rather than picking one silently |
| Target journal citation style unknown | Preserve supplied style if visible; otherwise use one consistent transparent style (`\cite{}` or `[1]`) without claiming journal compliance |
| Language switching (ZH ↔ EN) | Preserve proposition boundaries, qualifiers, citations, numbers, units, signs, and claim strength across both languages |
| PDF extraction fails or garbles text | `ingest_sources.py` cascades PyMuPDF -> `pdftotext` -> `pdfplumber`/`pypdf` and rescues garbled pages; mark remaining unreadable pages `unreadable` |
| Editable Office/slide/diagram preview cannot be rendered | Keep real editable artifact, state preview could not be rendered, mark affected requirement `partial` |
| Python unavailable at runtime | Perform the Stage 4 reverse-audit checklist manually, save deliverables, and record that automated audit did not run |
