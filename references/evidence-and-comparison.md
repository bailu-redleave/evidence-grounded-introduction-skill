# Evidence Ledger and Comparison Rules (v2.0)

This file defines the minimum reusable evidence package (`evidence_map.json`, formal schema in `templates/evidence_map.schema.json`). Adapt field names when the case's `output_contract` specifies them, while preserving the same traceability relationships.

## 1. Evidence Map Schema

Keep source identity separate from the claims it supports. A practical `evidence_map.json` contains five top-level arrays:

| Array | Purpose | Minimum useful fields |
|-|-|-|
| `sources` | Identify each source and the access actually obtained | `source_id`, `cite_key`, `role`, `access`, locatable metadata (`title`, `authors`, `year`, `venue`, `doi`), `path_or_url`, `metadata_status` |
| `claims` | Bind a manuscript proposition to its evidence | `claim_id`, `manuscript_locator`, `claim_text`, `claim_type`, `source_ids`, `locators`, `excerpt`, `support`, `scope` |
| `comparison` | Compare works within a declared methodological route | `route`, `source_ids`, `task_and_scope`, `inputs_and_assumptions`, `method`, `evaluation`, `finding`, `limitation`, `limitation_basis` |
| `gaps` | Make the literature-to-gap inference inspectable | `gap_id`, `statement`, `derived_from`, `inference_scope`, `target_response`, `target_evidence`, `status` |
| `contributions` | Bind each contribution to target-paper (`S0`) evidence | `contribution_id`, `text`, `target_evidence`, `scope`, `claim_strength`, `status` |

Use stable local identifiers such as `S0` for the target paper, `S1…Sn` for file sources, or real bibliography keys (`smith2024`) from `.bib`/`.ris` files, plus `C1…Cn`, `G1…Gn`, and `K1…Kn` for claims, gaps, and contributions. Never invent fake bibliographic keys.

### Sources & Access Discipline

For `role`, use values such as `target_paper`, `prior_work`, `bibliography`, `manual`, `data`, or `draft`. For `access`, use one of:

- `full_text`: the relevant original text and needed tables/figures were read;
- `relevant_excerpt`: supplied excerpts support the recorded statement only;
- `abstract_only`: claims are limited to what the abstract actually states;
- `metadata_only`: use for identity or bibliography formatting only—**never** for `support: "direct"` substantive findings;
- `second_hand`: the description comes from another work; retain both the described work and the actual source read—**never** mark as `support: "direct"`;
- `unreadable`: no substantive claim may depend on it until access is restored.

`audit_delivery.py` enforces this discipline automatically: claiming `support: "direct"` solely from `metadata_only`, `unreadable`, or `second_hand` sources fails the blocking `access_discipline_ok` gate when `status == "complete"`.

For `metadata_status`, use `verified` only when an original or authoritative record was checked against the same work; use `provided` when metadata comes solely from supplied material; use `conflicting` or `unresolved` when appropriate. Never silently merge preprint and published-version metadata.

### Claim Locators, Verbatim Excerpts & Support

A locator allows another person to locate the evidence without rerunning the whole workflow (`page`, `section`, `paragraph_id`, `table`, `figure`, `equation`, `json_pointer`, or line range).

Retain a short verbatim `excerpt` in the **original source language** for consequential propositions and numerical values. When `--source-index /app/work/source_index.json` is supplied, `audit_delivery.py` verifies `excerpt` against the ingested source text and **rejects fuzzy matches whose numeric values or negation polarity disagree with the source** (preventing e.g. `91.2%` passing against `91.8%`).

For `support`, use:
- `direct`: the source states or reports the proposition under the same scope;
- `limited`: supported only under the recorded conditions or access limitation;
- `inference`: writer synthesizes multiple observations or infers a limitation from reported scope;
- `unsupported`: no adequate evidence located; never present as established in a `complete` result.

## 2. Route-Based Comparison Matrix

Build rows from the literature actually available (template in `templates/comparison_matrix.template.md`). Select dimensions that distinguish approaches relevant to the target problem:

| Field | Question to answer |
|-|-|
| `route` | What shared problem formulation, mechanism, or technical assumption defines the group? |
| `source_ids` | Which works are being compared? |
| `task_and_scope` | Are they solving the same task under the same conditions? |
| `inputs_and_assumptions` | What supervision, sensors, priors, annotations, or domain assumptions are required? |
| `method` | What is the distinguishing technical operation, stated without promotional wording? |
| `evaluation` | Which datasets/materials, baselines, metrics, and conditions support the findings? |
| `finding` | What result is actually supported, at its reported scope? |
| `limitation` | What explicit limitation or bounded coverage matters for the target problem? |
| `limitation_basis` | `author_stated`, `reported_scope`, `cross_study_synthesis`, or `unknown`. |

Do not infer *"method A cannot handle X"* merely because its paper evaluates only Y. Write *"method A was evaluated on Y, leaving X unexamined in the supplied evidence."* Never compare raw metrics across non-equivalent datasets, splits, units, or experimental conditions.

## 3. Gap Derivation Tests

A gap row is admissible only if it passes all five tests:

1. **Basis (`derived_from`)**: Explicit `claim_id`, `route`, or `source_id` entries motivating the gap.
2. **Scope (`inference_scope`)**: Universal literature absence (requires comprehensive-search evidence), absence within the reviewed set, untested condition, or unresolved conflict.
3. **Consequence**: Why this unresolved issue matters for the precise research question.
4. **Response (`target_response`)**: Which actual component or experiment of `S0` addresses it.
5. **Boundary (`target_evidence`)**: Exact `S0` method/figure/table/ablation locators and whether the gap is addressed partially or under specific conditions.

Reject invalid gaps: *"few studies exist"* without search evidence, limitations guessed from titles, missing features that `S0` also lacks, or broad societal problems unaddressed by the reported experiments.

## 4. Contribution Alignment & Verb-Strength Calibration

Every contribution must survive all applicable checks (and `audit_delivery.py` checks target-paper `S0` evidence mapping, numeric grounding, and overclaim patterns):

| Contribution wording | Required support in `S0` | Typical overstatement to reject |
|-|-|-|
| Proposes a method | Actual method definition or implementation | Treating a concept or planned idea as implemented |
| Improves a metric | Comparable baseline, exact result, dataset/material, metric, units | Universal or cross-domain superiority |
| Outperforms baselines | Every claimed comparator appears in the same valid comparison | *"Outperforms all baselines"* / *"SOTA"* without scope |
| Component is effective | Ablation or controlled comparison | Attributing all gains to one component without isolation |
| Is efficient | Runtime, memory, FLOPs, complexity, or energy measure | *"Lightweight"* based only on intuition |
| Is robust | Perturbation, domain-shift, noise, or stress evaluation | Robustness inferred from one clean benchmark |
| Releases a resource | Actual resource location/status and documented contents | Claiming availability that is only planned |
| Proves a property | Explicit assumptions and theorem/proof | Empirical observation written as proof |

Numbers must match `S0` evidence in direction, units, sign, precision, and absolute vs relative framing.

## 5. Citation Coverage & Placement

Coverage is determined by the argument, not a fixed citation count. Include sources needed for problem definition, principal methodological routes, representative works per route, the limitation/conflict underlying the gap, and direct comparisons to `S0`. `audit_delivery.py` extracts every inline citation (`\cite{}`, `[1]`, `[S1]`, `(Author, Year)`) from the manuscript and checks 1-to-1 resolution against `sources` and ingested `.bib`/`.ris` bibliographies.
