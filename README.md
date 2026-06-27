# PECVD-Ge Codex Agent

这是用于 `PECVD-Ge` 课题的本地 Lumerical MCP server。它让 Codex Desktop
通过自然语言调用 Ansys Lumerical 2025 R1，完成 Ge 光电探测器的建模、只读检查、
结果导出和受控仿真。

## 主要入口

- `lumerical_mcp_server.py`：MCP server 主入口，只负责工具注册、会话管理和分发。
- `mcp_tools/pecvd_msm_tools.py`：PECVD-Ge plasmonic MSM PD 的 P0 专用工具。
- `docs/how-to-use.md`：通用 MCP 使用说明。
- `docs/pecvd_msm_p0_tools.md`：P0 工具说明、推荐参数和安全边界。
- `docs/security_audit.md`：MCP 安全检查记录与后续重构建议。
- `docs/mcp_configuration.md`：Codex Desktop MCP 配置说明。
- `scripts/`：历史模型构建、检查和结果分析脚本。

## 环境变量

```powershell
$env:PYTHONPATH = "E:\software\ANSYS Inc\v251\Lumerical\api\python"
$env:ANSYSLMD_LICENSE_FILE = "1055@localhost"
```

仿真项目和原始输出默认放在：

```text
E:\Ph.D_Folder\PECVD-Ge\simulation\
```

不要把 `.fsp`、`.h5`、`.ldf`、`.mat`、日志或临时仿真输出提交到此 MCP 项目仓库。

## 当前 P0 能力

围绕“PECVD Ge 实现 Ma-style plasmonic MSM photodetector”的首版方案，新增三个工具：

- `build_plasmonic_msm_ge_pd`：构建初始 FDTD 结构，不运行仿真。
- `check_fabrication_rules`：检查 slot、PECVD 温度、Au 后热预算、介质层和电场风险。
- `estimate_msm_pd_metrics`：快速估算电场、电容、RC 带宽、渡越时间带宽和响应度上限。

推荐先用 `check_fabrication_rules` 和 `estimate_msm_pd_metrics` 筛参数，再打开 FDTD
并调用 `build_plasmonic_msm_ge_pd` 生成模型。

## 安全规则

- 不要在未显式调用 `request_simulation_approval(confirm=true)` 前运行 FDTD、CHARGE 或 MODE。
- 优先用只读工具检查保存项目：`load_project`、`inspect_project`、
  `get_fdtd_run_summary`、`get_monitor_result_summary`、`compute_x_power_profile`。
- `field_Ge` 是 Z-normal 场监视器；它的 `T` 不能直接解释为 x 方向透过率。
- Ge 内部纵向功率趋势应使用 `gen_rate` 的场分量计算：
  `Sx = 0.5*real(Ey*conj(Hz)-Ez*conj(Hy))`。

## 快速检查

```powershell
python -m py_compile lumerical_mcp_server.py mcp_tools\pecvd_msm_tools.py
```

启动 MCP 后，可用 JSON-RPC `tools/list` 确认新工具已经注册。
