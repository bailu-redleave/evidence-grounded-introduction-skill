# Evidence-Grounded Introduction & Related Work Outline Template

Fill in the evidence pointers BEFORE writing full prose; drop bracketed metadata comments before finalizing the clean manuscript.

## 1. Research Background (*立得住*)
- **Concrete task / object definition**: `<what problem/system is studied>` (Source: `S0` p.X)
- **Technical constraints**: `<why existing practice hits a concrete physical, computational, or data bottleneck>` (Citations: `[key_bg1]`, `[key_bg2]`)
- *Guard*: Zero generic *"in recent years... attracted wide attention"* boilerplate.

## 2. Related Work by Methodological Route (*分得清*)
- **Route 1 — `<Route Name>`**:
  - Shared principle & representative works (`[key1]`, `[key2]`)
  - Comparative tradeoff on `<dimension>`
  - Scope-dependent limitation (`limitation_basis`: `author_stated` / `reported_scope`)
- **Route 2 — `<Route Name>`**:
  - Shared principle & representative works (`[key3]`, `[key4]`)
  - Comparative tradeoff on `<dimension>`
  - Scope-dependent limitation (`limitation_basis`)
- *(Optional Route 3 / cross-route synthesis if studies span paradigms)*

## 3. Derived Research Gap & Positioning (*说得实*)
- **Observed literature boundary (`derived_from: [C1, C2]`)**: Within the reviewed routes, Route 1 requires `<constraint A>` while Route 2 omits `<constraint B>`.
- **Consequence for the stated problem**: `<why this unresolved tension matters quantitatively/operationally>`.
- **Target paper response (`S0`)**: We address this gap under `<explicit scope>` by `<method component>` (`Eq. (X)` / `Sec. Y`).

## 4. Calibrated Contributions (*对得上*)
- **Contribution 1 (Method)**: `<verb calibrated: formulates / introduces>` `<component>` (`S0` Sec. X / Eq. (Y)).
- **Contribution 2 (Empirical)**: On `<dataset/condition>`, achieves `<exact metric + unit + baseline comparison>` (`S0` Table X / Fig. Y), bounded to `<tested regime>`.
- **Contribution 3 (Analysis / Ablation / Resource)**: Controlled ablation isolates `<effect>` (`S0` Table Z) / releases `<actually supplied resource>`.
