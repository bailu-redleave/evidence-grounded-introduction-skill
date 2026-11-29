---
name: evidence-grounded-introduction
description: >-
  Draft, revise, translate, or audit evidence-grounded research introductions and related-work sections; organize prior studies by methodological route, derive research gaps from cited limitations, align contributions with actual target-paper results, verify inline citations/excerpts against source files, and preserve claim-to-source and change records. Use for requests such as “写引言”, “整理相关工作”, “补引用并核对研究空白”, “核对贡献与图表”, or their English equivalents. Do not use for whole-manuscript peer review, experimental design without a writing deliverable, or bibliography reformatting with no introduction/related-work context.
license: MIT
metadata:
  version: "2.0.0"
  compatibility: "Python 3.9+ stdlib core; optional preinstalled PDF/OCR/Office tools. Strictly offline at execution time (no network fetches, pip installs, or model calls inside scripts)."
---

# Evidence-Grounded Introductions & Related Work (v2.0)

Produce manuscript-ready **Introduction & Related Work** prose plus a programmatically audited evidence package that satisfies all four core standards: **立得住** (concrete problem & technical constraints, no generic filler), **分得清** (route-based comparison matrix), **说得实** (literature-derived gaps with explicit scope), and **对得上** (contributions mapped 1-to-1 to target-paper evidence & verified inline citations).

> **Offline & Role Boundary**: Supplied scripts use Python 3.9+ stdlib + optional preinstalled PDF/Office tools (**zero network, zero pip install, zero LLM calls**). Scripts handle deterministic ingestion, BibTeX parsing, citation/excerpt/contract reverse-auditing, and companion table rendering; **the Agent performs all scientific reading, synthesis, prose drafting, and entailment review**.

---

## Core Non-Negotiable Rules

1. **Contract First**: Always inspect `/input/task.md`, `/input/case.json`, and `environment/resources.yaml` (if present) before drafting. Preserve exact `case_id` and every required field/type/nested path in `output_contract` (if `strict_additional_properties: true`, do not pollute `result.json` with unrequested top-level keys). Respect local editing, translation-only, citation-only, or formatting-only instructions without unrequested rewrites.
2. **Actual Source Truth & Access Discipline**: Never fabricate citations, DOIs, author lists, years, venues, figures, tables, or numbers from memory or wrong domain labels. Distinguish `access`: `full_text`, `relevant_excerpt`, `abstract_only`, `metadata_only`, `second_hand`, `unreadable`. **Never mark a claim `support: "direct"` when backed solely by `metadata_only`, `unreadable`, or `second_hand` sources.**
3. **Manuscript Purity**: Keep workflow commentary (missing abstracts, extraction errors, search limits) in `evidence_map.json` and `uncertainties`, NOT in the main manuscript prose (unless an audit/critique is requested). Express only the resulting scientific scope/caveat in prose.
4. **Honest Status & Uncertainty**: Distinguish `missing`, `unreadable`, `conflicting`, `unverified`, and `not_applicable`. Use `status: complete` only when all required contract paths, inline citations, and evidence links pass; use `status: partial` when a usable deliverable exists with explicit limits; use `status: failed` only when no requested deliverable can be produced.

---

## Four-Stage Execution Workflow (DeepSeek Harness: 64 Requests / 900s)

Resolve scripts from this loaded Skill directory (in Harbor: `/skills/weekly-skill/scripts/`). Write working files under `/app/work` and final deliverables under `/app/output`.

### Stage 1 & 2 — One-Call Bootstrap, Ingestion & Early Checkpoint (Requests 1–4)

Run `bootstrap_writing.py` once to ingest all PDFs (silent multi-column PyMuPDF + per-page garble rescue), `.bib`/`.ris`/`.json` bibliographies, `.docx`/`.tex`/`.md`/`.txt` drafts, and `environment/resources.yaml`, extract target-paper `S0` figures/tables/metrics/limitations, parse nested `output_contract`, initialize `/app/output/evidence_map.json`, and save an immediate rerun-safe partial `/app/output/result.json`:

```bash
python3 /skills/weekly-skill/scripts/bootstrap_writing.py \
  --input-dir /input --work-dir /app/work --output-dir /app/output
```

- **Fallback chain**: If `bootstrap_writing.py` returns non-zero, run `ingest_sources.py --input-dir /input --work-dir /app/work` directly and inspect `/input/case.json` + `/input/task.md` manually.
- Immediately read `/input/task.md`, `/input/case.json`, `/app/work/extraction_plan.json`, `/app/work/source_registry.json`, and `/app/work/target_evidence_brief.json`.

### Stage 3 — Targeted Evidence Reading, Route Matrix & Drafting (Requests 5–42)

**Do not dump raw `source_index.json`!** Slice deterministically with `query_sources.py` (`--after <pid>` resumes cleanly when truncated):

```bash
python3 /skills/weekly-skill/scripts/query_sources.py --index /app/work/source_index.json --list-sources
python3 /skills/weekly-skill/scripts/query_sources.py --index /app/work/source_index.json --list-bib
python3 /skills/weekly-skill/scripts/query_sources.py --index /app/work/source_index.json --source S0 --pages 1-4
python3 /skills/weekly-skill/scripts/query_sources.py --index /app/work/source_index.json --search "ablation|limitation|baseline|Table"
python3 /skills/weekly-skill/scripts/query_sources.py --index /app/work/source_index.json --locate-quote "exact snippet"
```

Convert evidence into a coherent argument following [references/evidence-and-comparison.md](references/evidence-and-comparison.md) and [references/citation_formats_and_bilingual.md](references/citation_formats_and_bilingual.md):

1. **Research Background (立得住)**: Start from the concrete problem, system/object definition, and technical constraints—replace generic openings (*"in recent years... attracted wide attention"*, *"近年来受到广泛关注"*) with verifiable problem statements. Attach citations to the exact proposition they support.
2. **Related Work (分得清)**: Group prior studies by **problem formulation, methodological route, or technical assumption** (not chronological one-paper-per-paragraph lists). Compare routes on shared dimensions (`task_and_scope`, `inputs_and_assumptions`, `method`, `evaluation`, `finding`, `limitation`, `limitation_basis`). Mark inferred limitations as synthesis rather than author-stated claims.
3. **Research Gap (说得实)**: Derive each gap strictly via **cited coverage/limitation (`derived_from`) -> unresolved setting/conflict -> impact on problem -> target paper response (`target_response`, `target_evidence`)**. Prefer *"the reviewed studies do not evaluate..."* over *"no study has..."* unless comprehensive search evidence exists. Do not claim a gap the target paper does not address.
4. **Contributions (对得上)**: Draft only after locating target-paper (`S0`) evidence in `target_evidence_brief.json` / `S0` pages. Calibrate verb strength (*"proposes"* ≠ *"improves"*; single-benchmark gain ≠ *"outperforms all baselines"*). Preserve exact numbers, units, direction, baselines, and delimiting negative/ablation results.
5. **Bilingual / Revision / Citation Style**: Preserve proposition boundaries, qualifiers, citations, signs, units, and claim strength across ZH↔EN; use consistent requested citation syntax (LaTeX `\cite{}`, IEEE `[1]`, APA `(Author et al., 2024)`, GB/T 7714, or local `[S1]`). Record substantive revisions in `change_records`.

Persist progress incrementally with atomic `update_delivery.py` (never risk truncated JSON):

```bash
python3 /skills/weekly-skill/scripts/update_delivery.py \
  --result /app/output/result.json --merge-result /app/work/res_patch.json \
  --evidence-map /app/output/evidence_map.json --merge-evidence /app/work/ev_patch.json \
  --set-status partial --reason "Drafted background and route-based related work"
```

### Stage 4 — Reverse-Audit, Targeted Repair & Final Delivery (Requests 43–60)

Audit from **manuscript sentences back to source files** using `audit_delivery.py` (verifies nested `output_contract`, artifact paths, inline citation keys vs `.bib`/registry, verbatim/fuzzy excerpts with mutated-number blocking, `access`-vs-`support` discipline, route comparison, gap chain, contribution `S0` numeric grounding, overclaims, vague phrases, and placeholders):

```bash
python3 /skills/weekly-skill/scripts/audit_delivery.py \
  --case /input/case.json \
  --result /app/output/result.json \
  --output-dir /app/output \
  --source-index /app/work/source_index.json \
  --report /app/output/self_check.json
```

Inspect `/app/output/self_check.json` and perform **at most 2 targeted repair rounds**:
- Fix every blocking error (`missing_contract_paths`, `unresolved_inline_citations`, `access` violations, unverified/mutated excerpts, missing contribution `target_evidence`, placeholders).
- Review advisory warnings (`no_vague_openings_ok`, `no_overclaims_ok`, `gap_chain_ok`, `comparison_routes_ok`, ungrounded contribution numbers) and verify scientific entailment manually.
- Optionally export human-reviewable companion tables (`comparison_matrix.md`, `contribution_alignment.md`, `citation_coverage.csv`) without touching the main manuscript:
  ```bash
  python3 /skills/weekly-skill/scripts/render_writing_pack.py \
    --evidence-map /app/output/evidence_map.json --output-dir /app/output
  ```
- If `extraction_plan.json` flags `requires_visual_preview: true` (`.docx`/`.pptx`/`.xlsx`/`.html`/`.svg`), generate genuine PDF/PNG previews with `libreoffice --headless --convert-to pdf` + `pdftoppm -png` and inspect them; never claim a preview exists if it could not be rendered.

---

## Budget & Anti-Pressure Guardrails (64 Requests / 900s)

- **Anti-Pressure Rule**: Even under tight request/time budget, **NEVER skip Stage 4 `audit_delivery.py`**. Narrow non-essential prose polish before ever skipping citation/contract reverse-auditing.
- **Requests 1–6**: `bootstrap_writing.py` + inspect contract, registry, and `S0` brief.
- **Requests 7–42**: Targeted reading via `query_sources.py`, drafting manuscript, updating `evidence_map.json` & `result.json` incrementally.
- **Requests 43–56**: `audit_delivery.py` + up to 2 targeted fixes + final status update.
- **Requests ≥ 57 or ≥ 750s**: Stop expanding scope, run one final `audit_delivery.py`, set honest `status` (`complete` or `partial` with explicit limits), and finalize `/app/output/result.json`.

## Companion Resources

- 5-minute reviewer guide: [REVIEWER_GUIDE.md](REVIEWER_GUIDE.md)
- Evidence ledger, comparison matrix, gap & contribution rules: [references/evidence-and-comparison.md](references/evidence-and-comparison.md)
- Executable minimal synthetic example & failure table: [references/usage-and-example.md](references/usage-and-example.md)
- Citation styles (IEEE/APA/LaTeX/GB-T 7714) & bilingual calibration: [references/citation_formats_and_bilingual.md](references/citation_formats_and_bilingual.md)
- Base Agent failure modes & empirical lessons: [references/failure_modes_and_lessons.md](references/failure_modes_and_lessons.md)
- Configurable lexicons & thresholds: `config/writing_config.json`
- Reusable templates: `templates/evidence_map.schema.json`, `templates/comparison_matrix.template.md`, `templates/intro_rw_outline.template.md`
- Self-evaluation & A/B benchmark guide: `examples/benchmark_and_self_eval_guide.md`
- License: `LICENSE.txt` (MIT)
