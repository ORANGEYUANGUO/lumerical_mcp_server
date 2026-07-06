# Lumerical FDTD 结果读取复用脚本

脚本位置：

`codex_agent/mcp_tools/lumerical_fdtd_results.py`

用途：

- 打开已有 `.fsp` 文件；
- 读取已经完成仿真的 monitor 结果；
- 汇总 `T`、`Pabs_total`、`Jsc`、`Pabs`、`G` 等结果；
- 可选读取 `gen_2d.mat` 等 `.mat` 文件的维度和值域；
- 只读取已有结果，不运行 FDTD。

## 基本调用

```powershell
$env:ANSYSLMD_LICENSE_FILE='1055@localhost'
$env:LM_LICENSE_FILE='1055@localhost'
C:\Users\Guosj_\AppData\Local\Programs\Python\Python311\python.exe `
  E:\Ph.D_Folder\PECVD-Ge\codex_agent\mcp_tools\lumerical_fdtd_results.py `
  --folder E:\Ph.D_Folder\PECVD-Ge\02_simulations\MSM-EC\04_schematic_exact_short_ge `
  --fsp MSM_EC_schematic_exact_short_ge.fsp `
  --mat gen_2d.mat
```

成功标志：

- 终端输出 `"ok": true`；
- 模型文件夹下生成或更新 `FDTD_RESULT_SUMMARY.json`。

## 指定 monitor

```powershell
C:\Users\Guosj_\AppData\Local\Programs\Python\Python311\python.exe `
  E:\Ph.D_Folder\PECVD-Ge\codex_agent\mcp_tools\lumerical_fdtd_results.py `
  --folder E:\Ph.D_Folder\PECVD-Ge\02_simulations\MSM-EC\04_schematic_exact_short_ge `
  --fsp MSM_EC_schematic_exact_short_ge.fsp `
  --monitors "P_in_reflect,P_before_Ge,P_Ge_mid,P_out,generation rate" `
  --mat gen_2d.mat
```

## 指定输出文件

```powershell
C:\Users\Guosj_\AppData\Local\Programs\Python\Python311\python.exe `
  E:\Ph.D_Folder\PECVD-Ge\codex_agent\mcp_tools\lumerical_fdtd_results.py `
  --folder E:\Ph.D_Folder\PECVD-Ge\02_simulations\MSM-EC\04_schematic_exact_short_ge `
  --fsp MSM_EC_schematic_exact_short_ge.fsp `
  --output FDTD_RESULT_SUMMARY_custom.json
```

## 与 Lumerical MCP 工作流的关系

本脚本是 Lumerical MCP 工作流中的“结果读取”环节。

对于耗时 FDTD 或 sweep，不应等所有仿真结束后才读取结果。标准流程应为：

1. 主 agent 建立模型和 sweep 脚本；
2. 用户确认后启动 FDTD；
3. **启动仿真后，主 agent 立即建立 subagent 监控任务**；
4. subagent 只监控结果产出，不改结构、不重跑 FDTD；
5. 每当新结果出现，subagent 调用本读取脚本或项目内的 `--summarize-only` 脚本；
6. 自动更新 CSV、JSON 和 Markdown 报告。

详细规则见：

`codex_agent/mcp_tools/LUMERICAL_MCP_WORKFLOW.md`

## 排查步骤

- 如果打不开 Lumerical：检查许可证，并设置 `ANSYSLMD_LICENSE_FILE=1055@localhost` 和 `LM_LICENSE_FILE=1055@localhost`。
- 如果某个 monitor 没有结果：确认 `.fsp` 已经运行过 FDTD，且 monitor 名字拼写正确。
- 如果 `.mat` 读取失败：确认文件存在；脚本支持普通 MATLAB `.mat` 和 HDF5/v7.3 `.mat`。
- 如果路径里有空格：用引号包住路径。
