# Lumerical MCP 工作流

本文件记录 `PECVD-Ge` 项目中使用 Lumerical MCP / lumapi / FDTD 脚本时的通用工作流。

重点补充：**凡是启动耗时 FDTD 或 sweep，必须同时建立 subagent 监控任务**。这个动作属于 Codex 工作流，不写进 Lumerical `.lsf` 或 Python 仿真脚本本身。

## 1. 适用范围

适用于以下任务：

- FDTD 单模型长时间仿真；
- 多参数 sweep；
- 自动生成多个 `.fsp` 后依次运行；
- 仿真结果会陆续产出的任务；
- 需要持续更新 `FDTD_RESULT_SUMMARY.json`、CSV、Markdown 报告的任务。

不适用于：

- 只读取已有 `.fsp` 结果；
- 只检查脚本语法；
- 只改文档；
- 明确不运行 FDTD 的任务。

## 2. 主 agent 工作流

主 agent 负责关键路径：

1. 理解用户目标和参数范围。
2. 建立或复制模型文件夹。
3. 生成 `.lsf`、`.fsp`、README、`MODEL_PARAMETERS.md`。
4. 写好 sweep 脚本，并确保支持断点续跑。
5. 写好只读汇总模式，例如：

```text
--summarize-only
```

6. 在用户确认后启动 FDTD。
7. **FDTD 启动后立即创建 subagent 监控任务**。
8. 最终读取 subagent 汇报，给出下一步优化建议。

## 3. subagent 监控任务

subagent 是后台监控者，不是新的仿真执行者。

允许 subagent 做：

- 检查结果文件是否新增；
- 检查 `_p0.log` 是否显示 `Simulation completed successfully`；
- 运行只读结果汇总命令；
- 更新结果表格和分析报告；
- 标记未完成、失败、需要复核的参数组。

不允许 subagent 做：

- 启动新的 FDTD；
- 运行不带 `--summarize-only` 的 sweep 脚本；
- 删除文件；
- 修改结构参数；
- 覆盖主 agent 或用户的无关修改。

## 4. subagent 建立时机

只要出现以下情况之一，就应建立 subagent：

- sweep 参数组数超过 3 组；
- 单组 FDTD 预计超过 10 分钟；
- 用户希望“后台跑、陆续分析”；
- 已经观察到仿真结果会陆续产生；
- 当前线程还要继续做其它整理、分析或文档工作。

建立 subagent 的时机：

```text
FDTD/sweep 启动成功后立即建立
```

不要等第一组跑完后再建立。

## 5. 标准 subagent 提示词模板

以后启动长时间 Lumerical FDTD sweep 后，主 agent 应使用类似提示词建立 subagent：

```text
你是 Lumerical FDTD sweep 后台监控 subagent。

工作目录：
<PROJECT_ROOT>

监控目录：
<SWEEP_FOLDER>

规则：
- 不要启动新的 FDTD 仿真。
- 不要运行不带 --summarize-only 的 sweep 脚本。
- 不要删除文件。
- 不要修改结构参数。
- 只读取已有结果，并在新结果出现时刷新汇总与文档。
- 你不是唯一 agent，不要回退或覆盖他人的无关修改。

监控动作：
1. 检查各参数组子文件夹中是否出现新的 FDTD_RESULT_SUMMARY.json。
2. 如果结果数量或修改时间有变化，运行：

<PYTHON_EXE> <SWEEP_SCRIPT> --summarize-only

3. 更新：
- sweep_summary.csv
- sweep_summary.json
- SWEEP_RESULT_SUMMARY.md
- SWEEP_ANALYSIS_REPORT_STAGE.md
- 必要时更新 MONITOR_STATUS.md

分析标准：
1. 主看 Ge 吸收率 generation rate::Pabs_total，越高越好。
2. 次看 P_before_Ge，越高越好。
3. 计算 eta_Si_to_Ge = ge_pabs_total / p_before_ge。
4. P_out 越低只作为辅助指标。
5. 反射率 abs(P_in_reflect::T) 只作为参考。
6. 如果 P_before_Ge > 1，标注需要复核，可能受局部干涉、驻波或归一化影响。

最终汇报：
- 已完成几组；
- 未完成几组；
- 当前推荐结构；
- 更新了哪些文件；
- 是否仍有 FDTD 进程在运行。
```

## 6. 结果读取规则

优先使用通用脚本：

```text
codex_agent/mcp_tools/lumerical_fdtd_results.py
```

对于 sweep 项目，优先使用项目内的只读汇总模式：

```text
run_xxx_sweep.py --summarize-only
```

原因：

- 通用脚本适合单个 `.fsp`；
- sweep 脚本知道所有参数组合，能统一生成 CSV/Markdown 排名。

## 7. 成功标志

一次合格的 Lumerical MCP sweep 工作流应满足：

- 每个参数组有独立文件夹；
- 每个完成组有 `.fsp`、`.log`、`FDTD_RESULT_SUMMARY.json`；
- 主目录有 CSV、JSON、Markdown 汇总；
- 长时间仿真期间已经建立 subagent；
- subagent 的职责只限于监控和文档更新；
- 最终报告中写明已完成组、未完成组、推荐结构和异常复核项。

## 8. 排查步骤

1. 如果 subagent 没有更新文档，先确认是否真的有新的 `FDTD_RESULT_SUMMARY.json`。
2. 如果有新结果但汇总没更新，手动运行一次 `--summarize-only`。
3. 如果 `--summarize-only` 失败，检查 JSON 是否正在被写入或格式不完整。
4. 如果后台 FDTD 已停止但某组没有结果，检查该组 `_p0.log`。
5. 如果 Lumerical 启动失败，检查许可证环境变量：

```text
ANSYSLMD_LICENSE_FILE=1055@localhost
LM_LICENSE_FILE=1055@localhost
```
