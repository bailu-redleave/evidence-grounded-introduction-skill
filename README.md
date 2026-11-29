# Evidence-Grounded Introduction & Related Work Skill (`v2.0.0`)

- **Skill 名称**：`evidence-grounded-introduction`
- **版本**：`2.0.0`
- **开源许可**：MIT（见 `LICENSE.txt`）
- **适用环境**：Harbor / DeepSeek Harness（64 请求 / 900 秒预算）、本地 Agent CLI 及任意支持 `SKILL.md` 的学术写作工作流（运行期完全离线，不联网、不装包、脚本不调用大模型）
- **核心依赖**：Python 3.9+ 标准库（零强制第三方 Python 依赖）；二进制 PDF 与 Office 预览自动探测并复用容器预装工具（`pymupdf` / `pdftotext` / `pdfplumber` / `pypdf` / `pdftoppm` / `tesseract` / `libreoffice`）

---

## 1. 聚焦问题与四大核心标准

针对科研人员和基础 Agent 在撰写、修改、翻译与核对**论文引言（Introduction）与相关工作（Related Work）**时最常失真的四大痛点，本 Skill 通过**确定性解析 + 证据台账 + 稿件反向程序化审计**形成闭环：

1. **立得住（研究背景）**：基于真实问题设定与技术约束展开背景，程序化扫描并拦截“近年来受到广泛关注 / in recent years has attracted wide attention”等空泛铺垫。
2. **分得清（相关工作组织）**：强制按问题设定、方法路线或技术假设分组，建立跨研究统一比较矩阵（`comparison_matrix.md`），显式区分 `author_stated` 与 `cross_study_synthesis` 局限来源。
3. **说得实（研究空白推导）**：通过“已引文献局限（`derived_from`）→ 未解决条件/冲突 → 研究影响 → 本文响应（`target_response` + `target_evidence`）”推导研究空白，限制无全库检索依据的绝对化宣称（如“尚无研究 / no study has”）。
4. **对得上（贡献与引用核验）**：逐条核对正文中内联引用（LaTeX `\cite{}`/`\citep{}`/`\citet{}`、IEEE `[1]`、APA `(Author et al., 2024)`、GB/T 7714、`[S1]`）与 `.bib`/来源注册表的一致性；核验引文摘录及数字/否定极性真实性；阻断 `metadata_only`/`unreadable`/`second_hand` 来源被标为 `direct` 直接证据；并将贡献陈述中的数值与目标论文（`S0`）逐项核对，校准动词强度。

---

## 2. 流水线架构

```text
/input (case.json, task.md, 目标论文 PDF/DOCX/TeX/MD, 先前工作, .bib/.ris/.json, resources.yaml)
   │
   ├──[1] scripts/bootstrap_writing.py (一键调用 ingest_sources.py + 嵌套契约解析 + 早落盘)
   │      ├── /app/work/source_index.json        (多栏重排+乱码救援的全文段落/表格索引)
   │      ├── /app/work/source_registry.json     (文件 + BibTeX/RIS 统一来源与访问级别注册表)
   │      ├── /app/work/target_evidence_brief.json (自动预提 S0 图表/公式/定量结果/消融与局限)
   │      ├── /app/work/extraction_plan.json     (语言、引用格式、嵌套 output_contract 路径)
   │      └── /app/output/result.json + evidence_map.json (重跑安全早落盘检查点)
   │
   ├──[2] scripts/query_sources.py + scripts/update_delivery.py
   │      └── Agent 按需带游标 (--after) 读取来源、起草/改写/翻译稿件并原子更新台账
   │
   ├──[3] scripts/audit_delivery.py (--source-index /app/work/source_index.json)
   │      ├── 嵌套 Schema 契约校验 / 产物路径检查 / 4 种内联引用 1-to-1 对账 / 混用格式检测
   │      ├── 原文摘录精确+模糊核验 (带篡改数字与极性拦截) / access-vs-support 纪律门禁
   │      ├── 路线比较 / 空白推导链 / 贡献 S0 数值落地 / 夸大动词与空泛开篇检查
   │      └── /app/output/self_check.json (分层 readiness_gate_blocking + advisory)
   │
   └──[4] scripts/render_writing_pack.py (可选辅助评审视图，不改动主稿)
          └── comparison_matrix.md + contribution_alignment.md + citation_coverage.csv
```

---

## 3. 文件清单（共 21 个 UTF-8 LF 纯文本文件）

| 路径 | 类型 | 用途 |
|-|-|-|
| `SKILL.md` | Skill 本体 | YAML frontmatter 与 DeepSeek Harness 四阶段执行协议 |
| `README.md` | 使用说明 | 完整安装、依赖、调用方式、支持格式、适用边界与维护说明 |
| `REVIEWER_GUIDE.md` | 审阅指南 | 5 分钟离线复现与核心审计指标速查手册 |
| `LICENSE.txt` | 开源许可 | MIT 许可协议（`.txt` 后缀兼容 Harbor 预检） |
| `GITHUB_URL.txt` | 仓库元数据 | 公开 GitHub 仓库链接与入口文件 `SKILL.md` |
| `config/writing_config.json` | 可复用配置 | 解析阈值、空泛开篇/夸大空白/夸大贡献正则词表（中英双语）与占位符规则 |
| `scripts/bootstrap_writing.py` | 一键引导脚本 | 启动即写诚实检查点、调用入库、递归解析嵌套契约（唯一真源）与重跑保护 |
| `scripts/ingest_sources.py` | 多格式入库脚本 | 静默 PyMuPDF 多栏重排、按页乱码救援、纯标准库 `.bib`/`.ris`/`.docx`/`.tex`/`.md`/`.json` 解析与 `S0` 证据预提 |
| `scripts/query_sources.py` | 确定性查询脚本 | 按来源/页码带标签与内联表格读取、`--after` 游标续读、正则检索、引文定位与文献库查看 |
| `scripts/update_delivery.py` | 原子更新脚本 | `.tmp -> os.replace` 安全合并 `result.json` 与 `evidence_map.json`（保护 `case_id`） |
| `scripts/audit_delivery.py` | 反向审计脚本 | 嵌套契约、内联引用核对、摘录数字防篡改核验、`access` 纪律、空白链、贡献对齐与分层门禁 |
| `scripts/render_writing_pack.py` | 审阅视图脚本 | 从 `evidence_map.json` 原子导出路线比较表、贡献对齐表与引用覆盖 CSV |
| `scripts/self_test.py` | 离线自测脚本 | 20 场景端到端回归套件（含真实 PyMuPDF PDF + BibTeX + 可执行文档示例校验，全程临时目录运行） |
| `references/evidence-and-comparison.md` | 核心规范 | `evidence_map.json` 结构、访问级别、路线比较矩阵、空白推导测试与贡献强度校准表 |
| `references/usage-and-example.md` | 调用与示例 | 可执行最小合成示例（Scenario 19 直接提取并通过审计）与 10 类异常处置表 |
| `references/citation_formats_and_bilingual.md` | 引用与双语规范 | IEEE / APA / LaTeX / GB/T 7714 格式规范与中英双语论断强度对齐细则 |
| `references/failure_modes_and_lessons.md` | 失败案例沉淀 | 基础 Agent 在引言与相关工作写作中的 8 类真实失败模式及本 Skill 的针对性拦截 |
| `templates/evidence_map.schema.json` | JSON Schema | 可复用的 `evidence_map.json` 标准 Schema |
| `templates/comparison_matrix.template.md` | Markdown 模板 | 按方法路线分组的相关工作对比矩阵模板 |
| `templates/intro_rw_outline.template.md` | Markdown 模板 | 四段式（背景→路线→空白→贡献）可核验写作提纲模板 |
| `examples/benchmark_and_self_eval_guide.md` | 自评基准指南 | 6 类公开论文写作自评场景与公平 A/B 对照评测记录表 |

---

## 4. 适用范围、支持格式与已知限制

- **适用学科与语言**：学科无关（覆盖计算机、材料、生物医学、物理化学、工程与社科等）；支持中文、英文及中英双语起草、改写、翻译与校对。
- **支持的引用格式**：LaTeX（`\cite{}`/`\citep{}`/`\citet{}` + `.bib`）、IEEE 数字括号（`[1]`、`[1-3]`）、APA/Author-Year（`(Smith et al., 2024)`）、GB/T 7714 及内部来源标识（`[S1]`）；自动检测同一稿件内混用多种格式。
- **已知限制**：
  1. `audit_delivery.py` 保障契约、路径、引用键、摘录与表面数值/访问级别的一致性，但科学逻辑蕴涵深度仍需结合执行 Agent 语义复核或领域作者人工审阅。
  2. 二进制 PDF 依赖运行环境预装至少一种 PDF 工具（`pymupdf`/`pdftotext`/`pdfplumber`/`pypdf`）；全缺失时诚实标为 `unreadable` 并写入 `uncertainties`，绝不凭空编造。
  3. 仅在矢量图中出现且无文字/表格数值的曲线数据需人工对照渲染图确认。

---

## 5. 快速调用与离线自查

```bash
# 一键运行 20 场景离线回归测试（零仓库副作用，含真实 PyMuPDF PDF 与 BibTeX）
python3 -B scripts/self_test.py
python3 -B scripts/self_test.py --list
```

## 6. 版本历史

- **`v2.0.0`**：在原有 `SKILL.md` 与证据比较规范基础上，补齐确定性全链路工具链（`bootstrap_writing.py`、`ingest_sources.py`、`query_sources.py`、`update_delivery.py`、`render_writing_pack.py`）；全面升级 `audit_delivery.py`（修复 `[]/{}` 空值误过检、支持嵌套 Schema 必填/可选校验、新增 4 种内联引用核对与 `.bib` 对账、摘录数字/极性防篡改核验、`access`-vs-`support` 纪律拦截、空白推导链与 `S0` 贡献数值落地、分层阻断/建议门禁）；补齐 `README.md`、`REVIEWER_GUIDE.md`、`LICENSE.txt`、`config/`、`templates/`、`references/`、`examples/` 及 20 场景离线自测套件。
- **`v1.0.0`**：初始 4 文件版本（`SKILL.md`、`audit_delivery.py` 与两份基础参考文档）。
