# AGENTS.md — Seminar Dataset Analysis

## 1. Mission and authority
Build a reproducible graph dataset EDA project for E1 (RapidFlow + Framework) and E2 (RapidFlow-APX), not a new matching algorithm. Follow RESEARCH_PLAN.md and VISUALIZATION_GUIDELINES.md. Decisions approved: survey LiveJournal, LDBC SNB, NetFlow before selecting primary datasets; prefer verified RapidFlow artifacts; develop locally in VS Code, execute research workloads in Google Colab. Do not infer missing algorithm semantics. Do not change experimental definitions without recording a proposal and human approval.

## 2. First task: scaffold and audit, not full EDA
1. Inspect workspace and existing files; preserve user work. Create structure only where missing. Read the plan and visual rules.
2. Audit official sources and artifacts, identify exact files, access, schema, license, version/commit and sizes; report unknown fields explicitly. Reference RapidFlow paper and official source. Inspect E1/E2 parsers/tests read-only if accessible (https://github.com/iamqthanq/Seminar_RapidFlow); record commit and actual graph/update/output contract, otherwise mark blocked. Do not guess schema or modify algorithm repository.
3. Create README, project skeleton, source adapters/interfaces, config schema, dependency lock, Colab bootstrap, fixtures and tests. Create 00_source_audit.ipynb first. Leave unsupported dataset-specific parsing clearly blocked until verified. Other notebook templates may be created but not marked executed.
4. Run local fixture tests, lint/check notebooks and report exact commands/results. Provide Colab instructions and stop for review before large downloads or full analysis. Do not claim Colab tests passed unless executed there.

## 3. Repo layout
```
README.md
AGENTS.md
RESEARCH_PLAN.md
VISUALIZATION_GUIDELINES.md
pyproject.toml
uv.lock
.gitignore
configs/                 # dataset registry, pilot configs, paths
src/seminar_eda/         # io, normalize, graph metrics, sampling, replay, plotting, manifests
scripts/                 # bootstrap, audit, download, run, verify, export
notebooks/               # 00..05 defined in plan
tests/                  # fixtures, parser/replay/metrics/sampling tests
docs/                   # decisions, source inventory, data dictionaries, execution guide
data/                   # ignored; raw, normalized, sampled
results/                # run artifacts; ignore large/private files
figures/                # approved exported plots
reports/                # generated summaries
```
Keep implementation simple; avoid duplicated metric logic in notebooks. Use pathlib, parameterized paths, type hints on public functions, deterministic sorting and small focused modules. Prefer pinned Python version compatible with Colab; maintain one dependency source of truth. Use CPU defaults, no GPU requirements. No unnecessary frameworks.

## 4. Scientific integrity (mandatory)
- Raw immutable; normalized and sampled artifacts separate. Record all filters, label/ID mappings, graph semantics, counts and source checksums. Use official sources; no made-up URLs, licenses, figures or citations.
- Distinguish source-reported, observed exact, estimated, not applicable, unavailable, failed and skipped. No zero imputation for unavailable metrics. Sample-based estimates must include method, sample size and seed, and uncertainty where defensible.
- Never silently drop invalid updates, invent labels or treat synthetic updates as observed. Preserve stream ordering and validate replay. Do not silently choose directed/undirected projection or merge parallel edges.
- Run tests on small hand-checkable graphs (isolates, loops, duplicates, directed, disconnected, update invalidity, labels). Verify metrics with independent hand-computed or small oracle results. Verify sample membership, no unintended edges, deterministic seed and final replay state.
- Compare sampling methods without using E2 performance to choose a favorable dataset. Pilot sizes/seeds in plan are configurable defaults; record each actual choice. Separate samples, queries, streams, repetitions. Document failed runs and empty event workloads, not just successes.
- EDA is not final benchmark. No speedup claim from pilot. E1/E2 must have same workload/output semantics for future comparison; RF exact vs E2 only fair at k=0 with matching policy.

## 5. Colab and resource safety
- Use configurable DATA_ROOT, WORK_ROOT, OUTPUT_ROOT. Default temporary work under /content; persistent output in user-authorized Drive path. No hardcoded personal paths or tokens. Never request a GPU for routine EDA.
- Measure RAM/disk/CPU/Python per session. Budget disk for compressed, expanded and intermediate data; pilot 10k/50k before larger sizes. Prefer chunked parsing, compact numeric IDs, sparse representations. Avoid dense N x N matrices and unbounded Python graph objects. Use NetworkX only for small graphs/fixtures; consider igraph/Scipy for larger graphs after checking compatibility and memory.
- Never automatically download multi-GB assets, incur cost, mount Drive, use credentials, push commits or delete user files without authorized action. Document manual instructions where needed. Do not circumvent quotas or access restrictions.
- Store stage outputs locally, validate, then copy to persistent storage. Resume only on matching input/config/commit hashes; use distinct run IDs. Store progress/errors even for partial runs. Do not treat a disconnected session as successful.
- Bootstrap must document how to clone/checkout, install pinned dependencies and verify imports in clean Colab. Use local smoke tests; when Colab access is absent, tell user what to execute and which log to return.

## 6. Run contract and artifacts
Each run gets `results/<dataset>/<run_id>/` or equivalent configurable persistent path. Record run ID, UTC timestamp, git commit/dirty state, input URI/version/SHA-256, config/hash, seed(s), Python/platform/packages, CPU/RAM/disk, method, timing and peak RSS where available, stage status/reason, output paths/checksums. Use CSV/JSON for summaries, Parquet for larger tabular data; figures SVG+PNG with source tables. Include explicit units and column schemas. Store environment snapshot and log. Checkpoint success only after integrity verification. Never overwrite existing run.

## 7. Notebook contract
Six notebooks per plan, ordered 00..05. Every notebook: research question, input/source and config, bootstrap, validation, analysis, charts, interpretation, limitations, export/status. Use Markdown in Vietnamese; code identifiers English. No hidden cell ordering or reliance on manually created state. No real secrets in outputs. Run all in clean kernel for verified configurations; 05 reads exported summaries rather than re-running heavy work. Keep executed output snapshots only if permitted; source notebooks should remain reviewable in Git. A notebook without real data must say NOT RUN or BLOCKED; never generate fictitious observations.

## 8. Visuals
Read VISUALIZATION_GUIDELINES.md. Generate statistical figures with code from exported source tables. Use Diagram Design skill for explanatory diagrams when installed and approved, otherwise follow local guidelines with SVG. Do not use decorative illustrations as evidence or copy website UI. Keep code and source metadata for each chart; export legible vector and raster formats.

## 9. Work and review gates
A: audit + scaffold + fixtures; B: source validation + one small run per accessible dataset; C: EDA + sampling pilot; D: reproducibility replay + cross-dataset decision report. At each gate report changes, tests run/results, unverified assumptions, blockers and next proposed action; wait for explicit human approval before escalating to full-data workloads or changing methodology. Do not imply unattended work will continue. If blocked, complete safe independent work and report the smallest next step. Never fabricate successful tests or output.

## 10. Definition of done
A source manifest (or explicit blocker) for each dataset; reproducible notebook execution for supported datasets; validated sampling and stream handling; traced plots/tables; source audit and recommendation with limitations; independent rerun on at least one pilot configuration. The main dataset selection remains a human decision supported by EDA. Record all deviations in docs/DECISIONS.md.
