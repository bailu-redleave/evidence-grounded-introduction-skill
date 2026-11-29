# Citation Formats & Bilingual Claim-Strength Calibration (v2.0)

## 1. Supported Inline Citation Formats

Select the format requested by `/input/task.md` or `/input/case.json`; if unspecified, preserve the supplied draft's existing style or default to one consistent style throughout (mixing styles triggers an `audit_delivery.py` warning).

| Style | Inline Syntax | Reference Entry Convention | Checked by `audit_delivery.py` |
|-|-|-|-|
| **LaTeX / BibTeX** | `\cite{chen2023dense}`, `\citep{a,b}`, `\citet{patel2024pinn}` | Exact `cite_key` from supplied `.bib`/`.ris` | Every key resolved against `sources` + ingested `.bib` |
| **IEEE Numeric** | `[1]`, `[2, 3]`, `[1-3]` | Order of first appearance; `[1] F. Last, "Title," Venue, Year.` | Numeric index bounded by registered source count |
| **APA / Author-Year** | `(Chen & Liu, 2023)`, `(Patel et al., 2024)` | Alphabetical; `Last, F. (Year). Title. Venue.` | `(surname, year)` matched against registered sources/BibTeX |
| **GB/T 7714 (中文期刊)** | 顺序编码 `[1]` 或著者-出版年 `(陈伟等, 2023)` | `[1] 作者. 题名[J]. 刊名, 年, 卷(期): 页码.` | Numeric index bounded by registered source count |
| **Internal Local ID** | `[S1]`, `[S1, S2]` (for structured drafts without `.bib`) | Registered in `evidence_map.json["sources"]` | Exact `source_id` resolution |

### Metadata Integrity Rules
- Never invent a DOI, page span, volume, issue, or venue from memory.
- Preserve incomplete fields explicitly as `null` or omit them with `metadata_status: "unresolved"` or `"provided"`.
- Never replace an unavailable citation with a similarly titled paper to pad coverage.

---

## 2. Bilingual (ZH ↔ EN) Claim-Strength Calibration

When translating or drafting bilingual Introduction & Related Work sections, keep **identical epistemic strength** across both languages:

| English Calibrated Expression | Faithful Chinese Academic Equivalent | Overclaim to Avoid |
|-|-|-|
| *Within the reviewed studies, ... has not been evaluated under X* | 在已有代表性研究中，……尚未在条件 X 下得到评估 | 学术界尚无任何研究（无全库检索依据） |
| *We propose / formulate ...* | 本文提出 / 构建了…… | 本文首次彻底解决了…… |
| *Reduces RMSE from 4.6 K to 3.1 K on benchmark B* | 在基准 B 上将 RMSE 由 4.6 K 降至 3.1 K | 全面超越所有现有方法 |
| *Ablation confirms component C contributes under setting S* | 消融实验表明模块 C 在设定 S 下有效 | 证明模块 C 具有普适最优性 |
| *Evaluated on steady-state regimes; transient behavior remains untested* | 本文仅在稳态工况下评估，暂态过程尚未验证 | （删除适用边界） |

### Translation Verification Checklist
1. Every number, unit, sign (`-`, `±`, `<=`), percentage, and sample size matches identically in both versions.
2. Every inline citation sits on the exact same proposition in both versions.
3. No qualifier (*"under steady-state conditions"*, *"on IFB"*, *"in abstract-only reports"*) is dropped in either language.
