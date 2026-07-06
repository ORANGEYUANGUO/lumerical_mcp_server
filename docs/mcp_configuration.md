# MCP Configuration

The Lumerical MCP server is registered in:

```text
C:\Users\Guosj_\.codex\config.toml
```

Current recommended configuration:

```toml
[mcp_servers.lumerical]
command = "C:\\Users\\Guosj_\\AppData\\Local\\Programs\\Python\\Python311\\python.exe"
args = ["-X", "utf8", "E:\\Ph.D_Folder\\PECVD-Ge\\codex_agent\\lumerical_mcp_server.py"]
startup_timeout_sec = 60

[mcp_servers.lumerical.env]
PYTHONPATH = "E:\\software\\ANSYS Inc\\v251\\Lumerical\\api\\python"
ANSYSLMD_LICENSE_FILE = "1055@localhost"
PYTHONIOENCODING = "utf-8"
```

Optional COMSOL MCP configuration:

```toml
[mcp_servers.comsol]
command = "C:\\Users\\Guosj_\\AppData\\Local\\Programs\\Python\\Python311\\python.exe"
args = ["-X", "utf8", "E:\\Ph.D_Folder\\PECVD-Ge\\codex_agent\\comsol_mcp_server.py"]
startup_timeout_sec = 60

[mcp_servers.comsol.env]
PYTHONIOENCODING = "utf-8"
```

Recommended explicitly approved read-only/inspection tools:

```toml
[mcp_servers.lumerical.tools.open_solver]
approval_mode = "approve"

[mcp_servers.lumerical.tools.load_project]
approval_mode = "approve"

[mcp_servers.lumerical.tools.inspect_project]
approval_mode = "approve"

[mcp_servers.lumerical.tools.get_fdtd_run_summary]
approval_mode = "approve"

[mcp_servers.lumerical.tools.get_monitor_result_summary]
approval_mode = "approve"

[mcp_servers.lumerical.tools.compute_x_power_profile]
approval_mode = "approve"

[mcp_servers.lumerical.tools.eval_script]
approval_mode = "approve"
```

## Verification

After editing the config, restart Codex Desktop or reload the MCP connection,
then confirm `tools/list` includes:

- `inspect_project`
- `get_fdtd_run_summary`
- `get_monitor_result_summary`
- `compute_x_power_profile`

For the COMSOL server, confirm `tools/list` includes:

- `inspect_generation_file`
- `prepare_comsol_generation_table`
- `build_comsol_semiconductor_model`
- `run_comsol_iv`

Do not use `run_simulation`, `charge_run`, or `mode_find_modes` unless
`request_simulation_approval(confirm=true)` has been called first.
Do not use `run_comsol_iv` unless
`request_comsol_simulation_approval(confirm=true)` has been called first.
