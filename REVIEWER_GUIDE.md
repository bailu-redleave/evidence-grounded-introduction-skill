# Reviewer Quick-Start Guide (5-Minute Offline Audit)

Verify `evidence-grounded-introduction` (`v2.0.0`) completely offline in under 5 minutes without modifying any file inside the Skill directory.

---

## 1. Run the 20-Scenario Offline Regression Suite (< 15s)

All scenarios run inside `tempfile.TemporaryDirectory()` with `python3 -B` (zero `__pycache__` or workspace side effects):

```bash
python3 -B scripts/self_test.py
```

- **Expected output**: `All 20/20 self-tests passed.` (exit code `0`).
- **Selective execution**:
  ```bash
  python3 -B scripts/self_test.py --list
  python3 -B scripts/self_test.py --only 15_real_pdf_and_bibtex 19_documented_example
  ```

---

## 2. Minimal End-to-End Pipeline Walkthrough

```bash
# Stage 1 & 2: Ingest PDF/BibTeX/DOCX/MD + extract S0 evidence brief + align nested contract + early checkpoint
python3 -B scripts/bootstrap_writing.py --input-dir /input --work-dir /app/work --output-dir /app/output

# Stage 3: Deterministic source slicing (with --after pagination cursor) & atomic updates
python3 -B scripts/query_sources.py --index /app/work/source_index.json --list-sources
python3 -B scripts/query_sources.py --index /app/work/source_index.json --source S0 --pages 1-3
python3 -B scripts/update_delivery.py --result /app/output/result.json --merge-result /app/work/patch.json --evidence-map /app/output/evidence_map.json --merge-evidence /app/work/ev.json

# Stage 4: Reverse-audit manuscript -> sources + optional review tables
python3 -B scripts/audit_delivery.py \
  --case /input/case.json \
  --result /app/output/result.json \
  --output-dir /app/output \
  --source-index /app/work/source_index.json \
  --report /app/output/self_check.json

python3 -B scripts/render_writing_pack.py --evidence-map /app/output/evidence_map.json --output-dir /app/output
```

---

## 3. Key Fields to Inspect in `self_check.json`

| Field | Meaning | Passing Standard |
|-|-|-|
| `ok` | `(len(errors) == 0) and all(readiness_gate_blocking.values())` | `true` |
| `contract_completeness_rate` & `missing_contract_paths` | Nested JSON Schema validation (checks `answers[0].question`, skips optional fields, rejects empty `[]`/`{}`) | `1.0` & `[]` |
| `inline_citations` | Detected styles (`latex`/`numeric_bracket`/`apa_author_year`/`local_source_id`), count, and `unresolved_inline_citations` | `unresolved == []` |
| `excerpt_verified` / `excerpt_checked` | Claims whose verbatim/fuzzy excerpt matched source text **without** mutated numbers or flipped negation | Equal when checked |
| `readiness_gate_blocking` | 7 hard gates: `case_id_ok`, `contract_ok`, `artifacts_ok`, `citations_ok`, `access_discipline_ok`, `contributions_ok`, `no_placeholders_ok` | All `true` |
| `readiness_gate_advisory` | 4 editorial quality gates: `no_vague_openings_ok`, `no_overclaims_ok`, `gap_chain_ok`, `comparison_routes_ok` | Review if `false` |

---

## 4. Packaging & Offline Guarantees

- **Zero network / zero LLM calls / zero `pip install`** inside all scripts.
- **Executable documentation**: `references/usage-and-example.md` is extracted directly and verified end-to-end in Scenario 19.
- **Rerun safety**: Re-running `bootstrap_writing.py` preserves non-skeleton `result.json` work unless `--overwrite` is passed (Scenario 18).
