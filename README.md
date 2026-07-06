# PECVD-Ge MCP Server

Lumerical + COMSOL MCP 服务，以及两者之间的 FDTD→COMSOL 联动桥接。

## 目录结构

```
codex_agent/
├── lumerical_mcp_server.py          # Lumerical MCP 服务入口
├── comsol_mcp_server.py             # COMSOL MCP 服务入口
│
├── mcp_tools/
│   ├── comsol_bridge.py             # FDTD → COMSOL 产生率桥接
│   └── lumerical_fdtd_results.py    # FDTD 结果提取工具
│
├── scripts/
│   ├── export_generation_for_comsol.py       # 导出 generation rate → .mat
│   ├── lumerical_export_model_for_comsol.py  # 导出模型给 COMSOL
│   └── comsol/
│       ├── build_fdtd_au_ge_model.py         # COMSOL 电学模型构建（含瞬态带宽）
│       ├── build_fdtd_au_ge_2d_dark_model.py
│       ├── build_charge_matched_electrical_model.py
│       ├── plot_barrier_sweep_iv.py
│       ├── plot_lightscale_iv_summary.py
│       ├── plot_lightscale_power_response.py
│       ├── run_progressive_replacement.py
│       └── templates/
│           └── semiconductor_iv_model.java.tpl
│
└── docs/
    ├── mcp_configuration.md         # MCP 配置说明
    ├── comsol_generation_bridge.md  # FDTD→COMSOL 桥接文档
    └── comsol_mcp_workflow.md       # COMSOL MCP 工作流
```

## 两个 MCP 服务

### Lumerical MCP (`lumerical_mcp_server.py`)

- FDTD 光学仿真：构建结构、运行、提取结果
- CHARGE 电学仿真：载流子传输分析
- 模式分析：波导模式求解

### COMSOL MCP (`comsol_mcp_server.py`)

- Semiconductor 模块：暗 IV / 光 IV / 瞬态带宽
- FDTD generation rate 插值导入
- 势垒扫描、lightScale 扫描

## 联动桥接

FDTD 仿真输出 `gen_2d.mat` → COMSOL 读取并构建电学模型：

1. `export_generation_for_comsol.py` — 从 FDTD 导出产生率
2. `mcp_tools/comsol_bridge.py` — 格式转换和桥接
3. `scripts/comsol/build_fdtd_au_ge_model.py` — 构建 COMSOL 模型并求解

## 环境变量

```powershell
$env:PYTHONPATH = "E:\software\ANSYS Inc\v251\Lumerical\api\python"
$env:ANSYSLMD_LICENSE_FILE = "1055@localhost"
```

## 快速验证

```powershell
python -m py_compile lumerical_mcp_server.py
python -m py_compile comsol_mcp_server.py
```
