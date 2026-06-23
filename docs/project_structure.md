# Project Structure

This document is the working map for `E:\Ph.D_Folder\PECVD-Ge\codex_agent`.

## Repository Root

- `lumerical_mcp_server.py` - the only MCP server entry point.
- `README.md` - short project overview and quick checks.
- `AGENTS.md` - Codex working rules for this repo.
- `.gitignore` - generated Python, temporary data, and local test outputs.

Keep the root small. New analysis/build helpers should go under `scripts/`, and
new explanations or user-facing notes should go under `docs/`.

## Documentation

- `docs/how-to-use.md` - full usage guide for the Lumerical MCP server.
- `docs/mcp_configuration.md` - current Codex Desktop configuration and update
  checklist.
- `docs/Ge_PD_model_A_intro.md` - beginner-friendly Model A explanation.
- `docs/pecvd_ge_literature_summary.md` - literature summary notes.

## Scripts

- `scripts/build_*.py`, `scripts/rebuild_*.py` - model construction and rebuild
  helpers.
- `scripts/*analysis*.py`, `scripts/*results*.py` - stored-result inspection and
  report generation helpers.
- `scripts/upgrade_model_b_balanced.py` - creates the memory-friendly Model B
  upgrade without running FDTD.
- `scripts/analysis/` - archived or exploratory analysis scripts moved out of
  the repository root.

Scripts are allowed to be project-specific and one-off. If a script becomes part
of the standard workflow, document it in `scripts/README.md`.

## Simulation Data

Simulation projects and raw outputs live outside this repository:

```text
E:\Ph.D_Folder\PECVD-Ge\simulation\
```

Expected raw artifacts include `.fsp`, `.h5`, `.ldf`, `.mat`, and `logs/*.log`.
Generated reports may be stored next to the corresponding simulation when they
are intended to explain that simulation result.

## Maintenance Rules

- Do not delete raw simulation evidence unless the user explicitly requests it.
- Prefer adding a new, named output model over overwriting an existing `.fsp`.
- Keep Python files UTF-8 without BOM.
- Do not add production dependencies to the MCP server.

