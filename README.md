# PECVD-Ge Codex Agent

This repository contains a local MCP server for driving Ansys Lumerical from
Codex Desktop, plus project-specific scripts and notes for PECVD Ge
photodetector simulation analysis.

## Main Entry Points

- `lumerical_mcp_server.py` - MCP server for FDTD, CHARGE/DEVICE, and MODE.
- `AGENTS.md` - project conventions and safety rules.
- `docs/how-to-use.md` - detailed MCP usage guide.
- `docs/project_structure.md` - file layout and where new artifacts should go.
- `docs/mcp_configuration.md` - Codex Desktop MCP configuration notes.
- `scripts/` - one-off model building, inspection, and analysis helpers.

## Environment

Required local environment variables:

```powershell
$env:PYTHONPATH = "E:\software\ANSYS Inc\v251\Lumerical\api\python"
$env:ANSYSLMD_LICENSE_FILE = "1055@localhost"
```

The simulation data directory is outside this repo:

```text
E:\Ph.D_Folder\PECVD-Ge\simulation\
```

Do not commit generated `.fsp`, `.h5`, `.ldf`, `.mat`, log, or temporary
simulation outputs to this agent repo.

## Safety Rules

- Do not run FDTD, CHARGE, or MODE simulations without explicit approval through
  `request_simulation_approval(confirm=true)`.
- Prefer read-only MCP tools for inspecting saved projects and results:
  `load_project`, `inspect_project`, `get_fdtd_run_summary`,
  `get_monitor_result_summary`, and `compute_x_power_profile`.
- Treat `field_Ge` `T` from a `2D Z-normal` monitor as a monitor-plane flux
  result, not as strict x-direction output transmission.
- For Ge longitudinal power trends, use 3D monitor fields and compute
  `Sx = 0.5*real(Ey*conj(Hz)-Ez*conj(Hy))`.

## Quick Checks

Compile the MCP server:

```powershell
python -m py_compile lumerical_mcp_server.py
```

List MCP tools with a JSON-RPC `tools/list` request after the server starts.

