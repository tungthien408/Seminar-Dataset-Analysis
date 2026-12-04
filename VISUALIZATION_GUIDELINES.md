# Visualization guidelines — Graph Dataset EDA

## 1. Intent
Research-first, editorial visual language inspired by the design principles at https://diagramdesign.dev/ (one meaningful accent, hierarchy through type and grouping, structure that communicates). Do not clone its website UI. Use the appropriate visualization for the analytical question. The rules below are our proposed project-specific defaults, not official Diagram Design palette specifications.

## 2. Design tokens (light background, print-safe)
| Role | Value |
|---|---|
| Background | #FFFFFF |
| Primary text | #172334 |
| Secondary text | #526174 |
| Grid/divider | #DCE3EB |
| Neutral data | #8191A5 |
| Focus / primary accent | #245BC5 |
| Secondary categorical colors if needed | #007F86, #A65B22 |
| Error/invalid only | #B42318 |

Use one dominant accent per explanatory diagram. For multi-dataset charts only, use a fixed color/marker assignment (LiveJournal blue/circle, SNB teal/square, NetFlow brown/triangle). E1/E2 comparison later: E1 neutral gray dashed, E2 blue solid; do not reuse dataset legend for algorithm legend. Color must not be the sole encoding: labels, markers and line styles. No gradients, shadows, 3D bars, neon, excessive rounded cards, ornamental icons, visual clutter. White space instead of unnecessary borders.

## 3. Typography and layout
Use DejaVu Sans or an installed font verified to render Vietnamese, with font fallback documented. Math via Matplotlib mathtext where practical. Main figure title 14–16 pt, axes labels 10–12 pt, ticks/legend 9–10 pt at final print size. Left-align titles and concise captions; use aligned panels for comparisons, shared axes when meaningful. Default single plot around 6.5 x 4 in, wide plot around 10 x 5.5 in; adjust to avoid clipping. Export light-background SVG (text preserved where portability allows), PNG 300 dpi and optional PDF for print. Verify font rendering and view raster output at report size. Direct label lines when readable; avoid legends obscuring data.

## 4. Required plot choices
| Question | Recommended visualization | Guardrail |
|---|---|---|
| Graph size, raw vs normalized | table + bar/dot comparison | use exact counts and explicit denominators; log scale only when indicated |
| Degree distribution | empirical CCDF and optional log-binned histogram | include zero-degree separately when log axes cannot display it; label bins and direction |
| Connectivity | ranked component size or component-size distribution, largest component share | avoid pie with many categories; show isolates |
| Labels | horizontal frequency bar and top categories + Other | denominator and Other rule explicit; no label chart for truly unlabeled source |
| Structural complexity | clustering/core distributions, triangles summary | exact vs sampled annotation; no unjustified whole-graph estimates |
| Update stream | insert/delete timeline or per-bin counts; size over update index | use timestamp only if genuinely observed; label synthetic stream; bins explicit |
| Sampling validity | original vs sampled ECDF/CCDF, paired dot plot, divergence table | plot each seed or show spread and n; do not treat samples as iid observations blindly |
| Dataset selection | comparison table plus small multiples | use common graph contract; distinguish unavailable from 0; no arbitrary composite ranking |
| Query examples | small node-link diagram | fixed layout seed; explicit induced/non-induced semantics and labels; examples not evidence of representativeness |

## 5. Statistical integrity
All charts derive from saved numeric data and plotting code; no hand-drawn statistical values or AI-generated data charts. Provide units, denominator, dataset variant, sample size, seed(s), method, and status where relevant. Label log axes and handle zeros explicitly. Bar charts use zero baseline unless clearly justified; avoid dual axes unless necessary and documented. No smoothing/interpolation unless method described. Use median/IQR or individual seed values when suitable; distinguish run-to-run variability from uncertainty. If n is small show all points. Missing, failed, skipped, not applicable, and estimated values must be explicit; no zeros as replacements. Avoid comparing projected/unprojected or directed/undirected metrics as if identical. Never render the entire million-node network as a hairball.

## 6. Reproducible chart API and outputs
Centralize theme in src/seminar_eda/plotting/ (or plotting.py) using matplotlib.rc_context or equivalent; do not mutate unrelated global style. Figure functions accept data/config and return figure; export through shared helper, close figures after export. Store `figure_id.svg`, `figure_id.png`, `figure_id.csv` (or link to exact source table), and `figure_id.meta.json` under the run's figures directory. Metadata includes figure ID, question, dataset/source hash, config hash, seed, metric units/definitions, plot method, code version, source table checksum, estimate/limitations, relative file paths. SVG and PNG should show same data. Never overwrite prior run results; save checksum and log.

## 7. Explanatory diagrams
Use Diagram Design skill if available, review official installation docs and obtain authorization before installing. Intended use: source→normalization→sampling→EDA pipeline, stream replay, provenance flow, graph projection and query pattern illustrations. Use semantic grouping, directional connectors, aligned labels, one focal element, and a clear reading order. Use self-contained SVG/HTML if supported, provide static SVG/PNG for reports, keep diagram source. Distinguish schematic examples from observed graph samples in caption. Skill is optional; statistical charts stay in Python even if the skill can draw chart types. No external runtime dependencies for exported diagrams unless documented.

## 8. Quality gate
Before approval: check numeric values against table; inspect labels, legend, log ticks, contrast, grayscale/color-vision readability, cropping, Vietnamese glyphs and small-screen/report sizing; confirm title/caption explain actual question and limitations. Record human visual review or explicitly mark pending. Sources: https://diagramdesign.dev/ (design inspiration); project research plan (scientific requirements). No actual plots have yet been measured or produced by these guidelines.
