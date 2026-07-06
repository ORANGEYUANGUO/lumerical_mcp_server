# Scripts

This directory contains project-specific helpers for building, upgrading, and
inspecting Lumerical simulation projects.

## Current Standard Helpers

- `upgrade_model_b_balanced.py` - opens `Ge_PD_model_B_fine.fsp`, adds
  x-direction power-budget monitors, reduces memory-heavy monitor output, and
  saves `Ge_PD_model_B_balanced.fsp`. It does not run FDTD.
- `model_summary.py` - lightweight model summary helper.
- `test_license.py` - checks whether the Lumerical license/API can be reached.
- `export_generation_for_comsol.py` - converts already exported JSON
  optical-generation data into a COMSOL interpolation table.
- `comsol/templates/` - Java templates rendered by the COMSOL MCP server.
- `comsol/plot_barrier_sweep_iv.py` - reads
  `barrier_sweep_summary.mat` from a COMSOL barrier sweep and writes the
  dark/light/photo IV PNG figures.

## Model Builders

- `build_ge_pd_model.py`
- `build_models.py`
- `build_final.py`
- `build_final_v2.py`
- `rebuild_fine.py`
- `rebuild_8nm.py`

These are historical model construction scripts. Prefer preserving them instead
of editing in place unless the target output model is clear.

## Analysis Helpers

- `compare_models.py`
- `extract_results.py`
- `final_analysis.py`
- `full_analysis.py`
- `get_results_A.py`
- `load_results_A.py`
- `analysis/extract_power_profile.py`
- `analysis/extract_power_v2.py`

Many of these scripts were exploratory. For current Ge longitudinal power
analysis, prefer the MCP `compute_x_power_profile` tool because it implements
the corrected `Sx` method.

## Safety

- These scripts may open Lumerical projects, but they should not run expensive
  simulations unless the user explicitly approves.
- Keep generated simulation files under
  `E:\Ph.D_Folder\PECVD-Ge\02_simulations\`, not in this repo.
