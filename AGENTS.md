# PECVD-Ge Codex Agent - Lumerical MCP Server

## 项目概述

本项目是一个 [MCP (Model Context Protocol)](https://modelcontextprotocol.io) 服务器，用于通过自然语言驱动 **Ansys Lumerical 2025 R1** 进行光电仿真（FDTD/CHARGE/MODE），主要用于 Ge 光电探测器的设计和分析。

- 主程序: `lumerical_mcp_server.py`
- 纯 Python 标准库实现，无外部依赖
- 仿真数据目录: `E:\Ph.D_Folder\PECVD-Ge\simulation\`

## 环境配置

### 必要环境变量
```powershell
$env:PYTHONPATH="E:\software\ANSYS Inc\v251\Lumerical\api\python"
$env:ANSYSLMD_LICENSE_FILE="1055@localhost"
```

### Codex Desktop 集成
MCP 服务器已注册在 `C:\Users\Guosj_\.codex\config.toml` 中：
```toml
[mcp_servers.lumerical]
command = "python"
args = ["E:\\Ph.D_Folder\\PECVD-Ge\\codex_agent\\lumerical_mcp_server.py"]
env = { PYTHONPATH = "E:\\software\\ANSYS Inc\\v251\\Lumerical\\api\\python", ANSYSLMD_LICENSE_FILE = "1055@localhost" }
```

## 可用工具分类

### 基础操作
- `open_solver` - 打开 FDTD / DEVICE(CHARGE) / MODE 求解器
- `close_solver` - 关闭当前求解器会话
- `eval_script` - 执行 Lumerical 脚本命令
- `set_param` / `get_param` - 设置/获取求解器参数

### FDTD 建模
- `add_rect` - 添加矩形结构
- `add_poly` - 添加多边形结构
- `add_fdtd_region` - 设置 FDTD 仿真区域
- `add_mode_source` - 添加模式光源
- `add_monitor` - 添加监视器(折射率/功率/场)
- `add_generation_monitor` - 添加光学产生率监视器(用于 CHARGE 耦合)

### CHARGE/DEVICE 仿真
- `charge_set_contact` - 设置电极边界条件(支持电压扫描)
- `charge_import_generation` - 从 FDTD 导入光学产生率数据
- `charge_run` - 运行 CHARGE 仿真
- `charge_get_result` - 获取 I-V 扫描结果

### MODE 求解
- `mode_find_modes` - 求解波导模式
- `mode_get_data` - 获取模式数据(neff, loss, 场分布)

### 数据与可视化
- `save_project` / `load_project` - 保存/加载项目文件
- `export_data` - 导出数据为 CSV/JSON
- `plot_xy` - 生成 XY 曲线 SVG 图
- `plot_2d` - 生成 2D 热力图 SVG

### 安全和配置
- `request_simulation_approval` - **仿真审核**：运行仿真前必须显式批准
- `set_output_dir` - 设置输出目录

## 仿真审核机制

所有耗时仿真操作(`run_simulation`、`charge_run`、`mode_find_modes`)都受到审核保护。
必须先调用 `request_simulation_approval(confirm=true)` 批准后，才能触发仿真。

## 工作约定

### 代码规范
- 所有 Python 文件使用 UTF-8 编码（无 BOM）
- 保持纯 Python 标准库，避免引入外部依赖
- MCP 协议遵循 JSON-RPC 2.0 over stdio

### 文件路径
- 所有仿真输出的默认目录: `E:\Ph.D_Folder\PECVD-Ge\simulation\`
- 可通过 `set_output_dir` 工具临时修改
- 本地模型文件通过 `load_project` 加载（需绝对路径）

### Git 提交流程
- 提交前运行 `git status` 确认变更范围
- `.gitignore` 已忽略: `__pycache__/`、`*.ps1`、`*.txt`、测试 SVG 文件
- 远程仓库: `https://github.com/ORANGEYUANGUO/PECVD-Ge-codex-agent.git`

## 注意事项
- **FDTD 和 CHARGE 仿真耗时很长（5-30 分钟）**，务必先请求审核
- Lumerical 脚本错误信息可能不直观，通过 `eval_script` 返回的错误信息进行诊断
- 修改此项目中的 JavaScript 文件后必须运行 `npm test`
- 安装新依赖时优先使用 `pnpm`
- 添加新的生产依赖前先询问确认
