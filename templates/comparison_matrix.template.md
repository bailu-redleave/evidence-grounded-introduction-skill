# Route-Based Related-Work Comparison Matrix Template

Use this matrix before drafting Related Work prose so every paragraph compares studies across shared dimensions instead of summarizing one paper at a time.

| Methodological Route | Representative Sources (`source_ids`) | Task & Evaluation Scope | Inputs & Key Assumptions | Distinguishing Technical Mechanism | Supported Finding (Exact Scope) | Bounded Limitation Relevant to Target Problem | Limitation Basis (`author_stated` / `reported_scope` / `cross_study_synthesis`) |
|-|-|-|-|-|-|-|-|
| **Route A:** `<problem formulation / mechanism>` | `[key1, key2]` | `<datasets, conditions>` | `<supervision, priors, sensors>` | `<operation>` | `<metrics + conditions>` | `<explicit gap/tradeoff>` | `author_stated` |
| **Route B:** `<alternative paradigm>` | `[key3, key4]` | `<datasets, conditions>` | `<assumptions>` | `<operation>` | `<metrics + conditions>` | `<explicit gap/tradeoff>` | `reported_scope` |
| **Target Paper (`S0`)** | `[S0]` | `<target benchmark + bounds>` | `<actual requirements>` | `<proposed mechanism>` | `<Table/Fig exact metrics>` | `<stated limitations of S0>` | `author_stated` |

## Paragraph Synthesis Checklist
1. **Topic sentence**: State the shared principle defining the route.
2. **Comparison sentence**: Contrast representative works on at least one concrete dimension (supervision, assumptions, scalability, or evaluation regime) with inline citations on each exact claim.
3. **Boundary sentence**: State the scope-dependent limitation (clearly distinguishing author-stated limits from synthesis across reported evaluation scopes).
