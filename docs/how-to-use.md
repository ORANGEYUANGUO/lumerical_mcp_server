# How to Use — Lumerical MCP Server 操作指南

## 目录

1. [环境准备与启动](#1-环境准备与启动)
2. [MCP 工具概述](#2-mcp-工具概述)
3. [典型工作流](#3-典型工作流)
4. [FDTD 光学仿真](#4-fdtd-光学仿真)
5. [CHARGE 电学仿真](#5-charge-电学仿真)
6. [MODE 波导模式求解](#6-mode-波导模式求解)
7. [数据导出与可视化](#7-数据导出与可视化)
8. [仿真审核机制](#8-仿真审核机制)
9. [故障排查](#9-故障排查)

---

## 1. 环境准备与启动

### 1.1 前提条件

- **Ansys Lumerical 2025 R1** 已安装
- **Python 3.11+**
- **License Server** 在 `localhost:1055` 运行
- **Codex Desktop** 或支持 MCP 的客户端

### 1.2 手动启动（调试用）

```powershell
$env:PYTHONPATH = "E:\software\ANSYS Inc\v251\Lumerical\api\python"
$env:ANSYSLMD_LICENSE_FILE = "1055@localhost"
python -X utf8 "E:\Ph.D_Folder\PECVD-Ge\codex_agent\lumerical_mcp_server.py"
```

服务器会在 stdin/stdout 上监听 JSON-RPC 2.0 消息。启动后会自动：
- 加载 `lumapi` 库
- 注册 Lumerical MCP 工具
- 等待客户端连接

### 1.3 Codex Desktop 集成（自动启动）

服务器已配置在 `C:\Users\Guosj_\.codex\config.toml`：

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

重启 Codex Desktop 后即可通过自然语言调用。

### 1.4 验证是否启动成功

```
Lumerical MCP Server starting...
Python: 3.11.9 ...
lumapi: E:\software\...\lumapi.py
Available tools: ['open_solver', 'close_solver', ...]
```

---

## 2. MCP 工具概述

服务器提供 FDTD/CHARGE/MODE 建模、仿真、导出和只读检查工具，按功能分组：

| 分组 | 工具 | 说明 |
|---|---|---|
| **基础** | `open_solver` / `close_solver` | 打开/关闭求解器会话 |
| | `eval_script` | 执行原始 Lumerical 脚本 |
| | `set_param` / `get_param` | 设置/读取求解器变量 |
| **FDTD 建模** | `add_rect` / `add_poly` | 添加矩形/多边形结构 |
| | `add_fdtd_region` | 设置仿真区域 |
| | `add_mode_source` | 添加模式光源 |
| | `add_monitor` | 添加监视器（折射率/功率/场） |
| | `add_generation_monitor` | 添加光学产生率监视器 |
| **FDTD 仿真** | `run_simulation` | 运行 FDTD 仿真（需审核） |
| **CHARGE** | `charge_set_contact` | 设置电极边界条件 |
| | `charge_import_generation` | 导入光学产生率 |
| | `charge_run` | 运行 CHARGE 仿真（需审核） |
| | `charge_get_result` | 获取 I-V 结果 |
| **MODE** | `mode_find_modes` | 求解波导模式（需审核） |
| | `mode_get_data` | 获取模式数据（neff/loss） |
| **文件** | `save_project` / `load_project` | 保存/加载项目文件 |
| | `export_data` | 导出数据为 CSV/JSON |
| **可视化** | `plot_xy` / `plot_2d` | 生成 SVG 曲线图/热力图 |
| **COMSOL 桥接** | `export_generation_for_comsol` | 将 FDTD 光生载流子产生率导出为 COMSOL 插值表 |
| **只读检查** | `inspect_project` | 查看对象、材料、几何、源、监视器和 FDTD 区域 |
| | `get_fdtd_run_summary` | 查看已保存 FDTD 状态、auto shutoff、内存和模式摘要 |
| | `get_monitor_result_summary` | 查看监视器结果、坐标范围、数据形状和关键标量 |
| | `compute_x_power_profile` | 用 3D 场监视器计算 x 方向坡印廷矢量功率剖面 |
| **PECVD-Ge MSM P0** | `build_plasmonic_msm_ge_pd` | 构建 plasmonic MSM Ge PD 初始 FDTD 模型，不运行仿真 |
| | `check_fabrication_rules` | 检查 PECVD/Au/slot/介质层/电场等一阶工艺风险 |
| | `estimate_msm_pd_metrics` | 快速估算电场、电容、RC 带宽、渡越时间带宽和响应度上限 |
| **安全** | `request_simulation_approval` | 批准仿真执行 |
| | `set_output_dir` | 修改输出目录 |

---

## 3. 典型工作流

### 3.1 完整 Ge 光电探测器仿真流程

```
   ┌──────────────┐
   │ ① 打开 FDTD  │
   └──────┬───────┘
          ▼
   ┌──────────────┐
   │ ② 构建结构   │  ← add_rect / add_poly
   │   设置光源   │  ← add_mode_source
   │   添加监视器 │  ← add_monitor / add_generation_monitor
   └──────┬───────┘
          ▼
   ┌──────────────┐
   │ ③ 审核并运行 │  ← request_simulation_approval + run_simulation
   └──────┬───────┘
          ▼
   ┌──────────────┐
   │ ④ 打开 CHARGE│
   └──────┬───────┘
          ▼
   ┌──────────────┐
   │ ⑤ 导入产生率 │  ← charge_import_generation
   │   设置电极   │  ← charge_set_contact
   └──────┬───────┘
          ▼
   ┌──────────────┐
   │ ⑥ 审核并运行 │  ← request_simulation_approval + charge_run
   └──────┬───────┘
          ▼
   ┌──────────────┐
   │ ⑦ 获取结果   │  ← charge_get_result + plot_xy
   └──────────────┘
```

### 3.2 自然语言示例（在 Codex 中）

```
"打开 FDTD 并加载 Opt.fsp 模型"
"帮我查看 Ge 结构的尺寸"
"设置电极，做 -1V 到 0V 的反向扫描，11 个点"
"导入光学产生率"
"运行仿真"        ← 会触发审核，需要先确认
"导出 I-V 数据为 CSV"
"画 I-V 曲线图"
```

---

## 4. FDTD 光学仿真

### 4.1 打开求解器

```python
open_solver(type="FDTD")
```

同一时间只能打开一个求解器。如果已有打开的求解器，需要先关闭。

### 4.2 添加结构

**矩形结构：**
```python
add_rect(
  name="Ge",           # 结构名称
  x_min=7.9e-6,        # X 起点 (m)
  x_max=19.9e-6,       # X 终点 (m)
  y=0,                 # Y 中心 (m)
  y_span=0.1e-6,       # Y 跨度 (m)
  z_min=-0.11e-6,      # Z 下边界 (m)
  z_max=0.11e-6,       # Z 上边界 (m)
  material="Ge_CBand", # 材料名称
  mesh_order=3         # 网格优先级（数值越大越优先）
)
```

**多边形结构（如楔形波导）：**
```python
add_poly(
  name="Taper",
  vertices=[["0", "0"], ["5e-6", "0"], ["5e-6", "0.5e-6"], ["0", "0.5e-6"]],
  z_min=-0.11e-6,
  z_max=0.11e-6,
  material="Si",
  mesh_order=2
)
```

### 4.3 设置仿真区域

```python
add_fdtd_region(
  x_min=-0.7e-6,
  x_max=11.9e-6,
  y=0,
  y_span=4e-6,
  z=0,
  z_span=4e-6,
  mesh_accuracy=3,   # 1-6，越高越精细
  sim_time=1e-12     # 仿真时长 (s)
)
```

### 4.4 添加模式光源

```python
add_mode_source(
  injection_axis="x-axis",  # 注入方向
  x=-0.6e-6,               # 光源位置 (m)
  y_span=0.5e-6,           # Y 跨度 (m)
  z=0,
  z_span=0.5e-6,           # Z 跨度 (m)
  mode="fundamental TE",    # 模式类型
  wavelength=1.55e-6        # 波长 (m)
)
```

### 4.5 添加监视器

```python
# 功率/场监视器（2D Z-normal 截面）
add_monitor(
  monitor_type="power",      # "index" / "power" / "field"
  name="profile",
  orientation="z-normal",
  x_min=2e-6,
  x_max=8e-6,
  y=0,
  y_span=4e-6,
  z=0
)

# 光学产生率监视器（用于 CHARGE 耦合）
add_generation_monitor(
  x=5.6e-6,
  y=0,
  z=0,
  x_span=2e-6,
  y_span=2e-6,
  z_span=1e-6,
  source_intensity=1.0,
  export_filename="gen_2d.mat"
)
```

---

## 5. CHARGE 电学仿真

### 5.1 打开求解器

```python
open_solver(type="DEVICE")
```

### 5.2 设置电极

```python
# 阳极 - 稳态
charge_set_contact(contact_name="anode", bc_mode="steady state voltage")

# 阴极 - 电压扫描
charge_set_contact(
  contact_name="cathode",
  bc_mode="voltage sweep",
  sweep_type="reverse",
  sweep_start=0,
  sweep_stop=-1,
  sweep_points=11
)
```

### 5.3 导入光学产生率

```python
charge_import_generation(
  filename="gen_2d.mat",  # 从 FDTD 导出的 .mat 文件
  source_intensity=1.0,
  x=5.6e-6, y=0, z=0,
  x_span=2e-6, y_span=2e-6, z_span=1e-6
)
```

### 5.4 运行仿真并获取结果

```python
# 先批准，再运行
request_simulation_approval(confirm=true)
charge_run(timeout_minutes=30)

# 获取 I-V 曲线
charge_get_result(contact_name="anode")
# 返回: {"I": [电流数组], "V": [电压数组]}

# 绘制 I-V 曲线
plot_xy(
  x=[电压数组],
  y=[电流数组],
  xlabel="Voltage (V)",
  ylabel="Current (A)",
  title="I-V Curve",
  filename="iv_curve.svg"
)
```

---

## 6. MODE 波导模式求解

### 6.1 打开求解器

```python
open_solver(type="MODE")
```

### 6.2 求解模式

```python
# 查找模式（需审核）
request_simulation_approval(confirm=true)
mode_find_modes(wavelength=1.55e-6, n_modes=5)
```

### 6.3 获取模式数据

```python
mode_get_data(mode_index=1)
# 返回: {"mode": 1, "neff": 2.45, "loss_dB_per_m": 0.5}
```

---

## 7. 数据导出与可视化

### 7.1 导出数据

```python
# 导为 CSV
export_data(format="csv", filename="sweep_results.csv")

# 导为 JSON
export_data(format="json", filename="sweep_results.json")
```

文件保存在 `OUTPUT_DIR`（默认 `E:\Ph.D_Folder\PECVD-Ge\02_simulations`）。

### 7.2 修改输出目录

```python
set_output_dir(path="E:\Ph.D_Folder\PECVD-Ge\02_simulations\my_project")
```

### 7.3 可视化图表

**XY 曲线图：**
```python
plot_xy(
  x=["0", "-0.1", "-0.2", "-0.3", "-0.4", "-0.5", "-0.6", "-0.7", "-0.8", "-0.9", "-1.0"],
  y=["1e-9", "8e-10", "6e-10", "5e-10", "4e-10", "3e-10", "2e-10", "1.5e-10", "1e-10", "8e-11", "5e-11"],
  xlabel="Voltage (V)",
  ylabel="Current (A)",
  title="I-V Curve",
  filename="iv_curve.svg"
)
```

**2D 热力图：**
```python
plot_2d(
  data=[["0", "0.1", "0.2"], ["0.3", "0.8", "0.5"], ["0.1", "0.4", "0.6"]],
  xlabel="X (um)",
  ylabel="Y (um)",
  title="Field Intensity",
  filename="heatmap.svg"
)
```

生成的 SVG 文件存放在 `OUTPUT_DIR`，可在浏览器或支持 SVG 的工具中查看。

### 7.4 保存/加载项目

```python
# 保存项目
save_project(filename="my_simulation.fsp")

# 加载已有项目
load_project(filename="E:\Ph.D_Folder\PECVD-Ge\02_simulations\Opt\Opt\Opt.fsp")
```

### 7.5 导出到 COMSOL

```python
export_generation_for_comsol(
  monitor_name="generation rate",
  result_name="G",
  data_name="G",
  filename="comsol_generation.txt",
  coordinate_unit="um"
)
```

成功标志：返回结果中的 `rows` 大于 0，且 `filename` 指向生成的表格文件。
在 COMSOL 中使用 `Definitions > Functions > Interpolation` 导入该文件，参数为
`x, y, z`。详细步骤见 `docs/comsol_generation_bridge.md`。

---

## 8. 仿真审核机制

### 8.1 为什么需要审核

FDTD 和 CHARGE 仿真可能耗时 **5-30 分钟**，消耗大量计算资源。
服务器实施了三层保护：

1. 审核标志 `_sim_approved` 默认 `false`
2. `run_simulation`、`charge_run`、`mode_find_modes` 会检查该标志
3. 关闭求解器后标志自动重置

### 8.2 如何批准仿真

```python
# 必须显式调用 approve
request_simulation_approval(confirm=true)
# 返回: "Simulation execution approved for current session."

# 然后才能运行
run_simulation(timeout_minutes=15)
```

### 8.3 注意事项

- 每次打开新求解器后都需要重新批准
- `confirm=false` 或调用其他工具不会误触审批
- 建议先在视觉上确认模型参数正确后再批准

---

## 9. 故障排查

### 9.1 常见错误

| 错误信息 | 原因 | 解决方法 |
|---|---|---|
| `No solver open` | 未打开求解器 | 先调用 `open_solver` |
| `Wrong solver: FDTD (need DEVICE)` | 求解器类型不匹配 | 关闭当前求解器后打开正确类型 |
| `Solver already open` | 未关闭前一个求解器 | 先调用 `close_solver` |
| `lumapi not found` | PYTHONPATH 未设置 | 确认环境变量正确 |
| `Simulation not approved` | 未批准仿真 | 先调用 `request_simulation_approval` |
| `License checkout` 相关错误 | License 不可用 | 确认 license server 在 `1055` 端口运行 |

### 9.2 调试技巧

**查看服务器日志** — 服务器日志输出到 stderr，如果通过 Codex Desktop 启动，可在开发者工具中查看：

```powershell
# 手动启动时查看日志（与输出分开）：
python lumerical_mcp_server.py 2>debug.log
```

**测试 Lumerical API 是否可用：**
```python
# 启动 MCP 后，查看启动日志中是否包含：
# Lumerical MCP Server starting...
# lumapi: E:\software\...\lumapi.py
```

**使用 eval_script 调试：**
```python
# 直接执行 Lumerical 脚本进行诊断
eval_script(script="?getnamed('Ge','x');")
# 等价于在 Lumerical 脚本编辑器中执行
```

### 9.3 重置会话

如果遇到求解器状态异常：
```python
close_solver()
open_solver(type="FDTD")  # 或需要的类型
```

---

## 附录

### A. 文件路径速查

| 项目 | 路径 |
|---|---|
| MCP 服务器 | `E:\Ph.D_Folder\PECVD-Ge\codex_agent\lumerical_mcp_server.py` |
| Codex 配置 | `C:\Users\Guosj_\.codex\config.toml` |
| Lumerical API | `E:\software\ANSYS Inc\v251\Lumerical\api\python` |
| 默认输出目录 | `E:\Ph.D_Folder\PECVD-Ge\02_simulations` |
| 现有模型 | `E:\Ph.D_Folder\PECVD-Ge\02_simulations\Opt\Opt\Opt.fsp` |

### B. 工具调用速查表

| 按需 | 调用工具 |
|---|---|
| 开始项目 | `open_solver` → 各种 `add_*` 工具 |
| 运行仿真 | `request_simulation_approval` → `run_simulation` / `charge_run` |
| 获取数据 | `charge_get_result` / `mode_get_data` |
| 可视化 | `plot_xy` / `plot_2d` |
| 保存结果 | `save_project` / `export_data` |
| 清理退出 | `close_solver` |
