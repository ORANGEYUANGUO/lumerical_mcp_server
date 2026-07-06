# Lumerical MCP 安全检查记录

本记录针对当前 `lumerical_mcp_server.py` 与新增 PECVD-Ge MSM P0 工具。

## 已处理

1. `eval_script` 绕过仿真审批

   风险：用户或上层 agent 可通过 raw script 直接执行 `run;`、`findmodes;` 或
   `runanalysis;`，绕过 `request_simulation_approval(confirm=true)`。

   处理：新增 `_script_requests_simulation()` 检查。若 raw script 含运行仿真的
   命令且尚未审批，MCP 会拒绝执行并提示先审批。

2. 输出路径穿越

   风险：`save_project`、`export_data`、`plot_xy`、`plot_2d` 可通过绝对路径或
   `..` 写到非预期位置。

   处理：新增 `_safe_output_path()`，写文件时只保留文件名并限制扩展名；实际写入
   必须位于当前 `OUTPUT_DIR` 下。

3. 输出目录逃逸

   风险：`set_output_dir` 可把输出目录切到项目仿真根目录外。

   处理：`set_output_dir` 现在必须位于
   `E:\Ph.D_Folder\PECVD-Ge\02_simulations` 根目录之内。

4. 项目加载范围

   风险：`load_project` 可读取任意路径。

   处理：新增 `_safe_load_path()`，只允许加载 simulation 根目录内的 `.fsp`、`.ldev`
   和 `.lms` 文件。

5. 新增 P0 建模工具的脚本注入面

   风险：如果用字符串拼接 Lumerical script，材料名、对象名或文件名可能形成注入。

   处理：`build_plasmonic_msm_ge_pd` 使用 `lumapi` 对象方法逐项设置属性，不拼接
   用户输入脚本。

## 仍建议后续重构

1. 旧版通用建模工具仍有字符串拼接

   `add_rect`、`add_poly`、`add_mode_source`、`add_monitor`、
   `add_generation_monitor`、`charge_set_contact` 和 `charge_import_generation`
   仍使用 `ses.eval(f"...{args}...")`。当前高危的直接仿真绕过已被 `eval_script`
   审批拦截覆盖，但这些旧工具仍建议逐步改成 `lumapi` 对象方法。

2. `eval_script` 仍是高权限调试入口

   它对排查 Lumerical 很有用，但本质是 raw command。建议仅在明确调试时使用，
   并保持 MCP 客户端侧审批。

3. `request_simulation_approval` 是进程内状态

   审批标志随 MCP server 进程存在。若未来支持多用户或并发 session，应改成
   session-scoped approval，并记录审批来源与时间。

