# COMSOL MCP Workflow

这个 MCP 用 COMSOL Semiconductor Module 替代 Lumerical CHARGE 的角色：
FDTD 仍负责光学仿真，COMSOL 负责从光生载流子文件建立半导体电学模型并计算 IV。

## 快速流程

1. 检查光生载流子文件：

```text
inspect_generation_file(
  mat_file="E:\\Ph.D_Folder\\PECVD-Ge\\02_simulations\\Opt\\Opt - 副本\\gen_2d.mat"
)
```

成功标志：

- 返回 `G/x/y/z`
- `table_rows` 大于 0
- 坐标范围和 `G` 的最小/最大值不为空

2. 准备 COMSOL 插值表：

```text
prepare_comsol_generation_table(
  mat_file="E:\\Ph.D_Folder\\PECVD-Ge\\02_simulations\\Opt\\Opt - 副本\\gen_2d.mat",
  run_name="gen2d_iv_v1",
  scale=1.0
)
```

成功标志：

- 生成 `generation_m.txt`
- 生成 `generation_report.json`
- 输出目录在 `E:\Ph.D_Folder\PECVD-Ge\02_simulations\comsol_runs\gen2d_iv_v1\`

3. 设置半导体默认参数：

```text
set_comsol_semiconductor_params(run_name="gen2d_iv_v1")
```

默认参数包括 300 K、dark 和 `2e-4` 光强、两端 ohmic contact、Ge 占位掺杂和迁移率。
这些默认值只用于打通工作流，不能直接当作实验校准结果。

4. 构建模型，不求解：

```text
build_comsol_semiconductor_model(run_name="gen2d_iv_v1")
```

成功标志：

- 生成 `ComsolSemiconductorIvModel.java`
- 生成 `ComsolSemiconductorIvModel.class`
- 生成或尝试保存 `model.mph`
- `last_build_result.json` 中 `ok=true`

当前模板已根据 COMSOL 6.4 GUI 导出的 Java 写法，把 `generation_m.txt` 作为
插值函数 `Gint` 导入，并通过 Semiconductor 的 `UDGeneration` 节点设置
`Gn/Gp = lightScale*Gint(x,y,z)`。

5. 审批并运行 IV：

```text
request_comsol_simulation_approval(confirm=true)
run_comsol_iv(run_name="gen2d_iv_v1")
```

成功标志：

- 生成 `dark_iv.csv`
- 生成 `light_0p0002_iv.csv` 或类似 light 文件
- 生成 `iv_summary.json`

## 输出目录

所有 COMSOL 生成文件写到：

```text
E:\Ph.D_Folder\PECVD-Ge\02_simulations\comsol_runs\<run_name>\
```

不要把 `.mph`、`.class`、`.txt`、`.csv`、日志或求解输出提交到此仓库。

## 排查步骤

| 现象 | 可能原因 | 处理方法 |
|---|---|---|
| `h5py/numpy` 错误 | 当前 Python 不能读 MATLAB v7.3 `.mat` | 用 Lumerical 导出 CSV/JSON，或给当前 Python 环境补 h5py |
| `missing required variables` | `.mat` 中没有 `G/x/y/z` | 重新从 FDTD generation monitor 导出 |
| `run_name` 报错 | 名称含中文、空格或特殊符号 | 使用英文、数字、下划线或短横线 |
| 未审批不能运行 | 安全机制拦截了 COMSOL 求解 | 先调用 `request_comsol_simulation_approval(confirm=true)` |
| COMSOL build/run 失败 | Java API tag、license、模块或模型参数问题 | 查看 run 目录里的 `comsol_build.log` 或 `comsol_run.log` |
| Semiconductor Module 不可用 | COMSOL license 或模块未安装 | 确认本机有 Semiconductor Module license |
| light IV 没有光生效应 | `Gint` 单位/坐标不匹配，或 `lightScale` 为 0 | 检查 `generation_report.json`、`build_manifest.json` 和 `comsol_run.log` |

## COMSOL 势垒扫描与 `.mat` 可视化

主结果现在推荐使用 `.mat + Python 图`，CSV 只作为调试辅助。

典型流程：

```text
prepare_comsol_generation_table(
  mat_file="E:\\Ph.D_Folder\\PECVD-Ge\\02_simulations\\Opt\\charge_v1_work\\gen_2d.mat",
  run_name="gen2d_barrier_sweep_v1",
  scale=1.0
)

build_comsol_semiconductor_model(run_name="gen2d_barrier_sweep_v1")

request_comsol_simulation_approval(confirm=true)

run_comsol_barrier_sweep(
  run_name="gen2d_barrier_sweep_v1",
  barrier_heights_eV=[0, 0.05, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6],
  voltages_V=[0, -0.1, -0.2, -0.3, -0.4, -0.5, -0.6, -0.7, -0.8, -0.9, -1.0],
  light_scale=2e-4
)

plot_comsol_iv_mat(run_name="gen2d_barrier_sweep_v1")
```

成功标志：

- `mat/iv_barrier_*.mat`：每个势垒一个文件。
- `mat/barrier_sweep_summary.mat`：总汇总文件。
- `figures/dark_iv_by_barrier.png`
- `figures/light_iv_by_barrier.png`
- `figures/photo_iv_by_barrier.png`
- `figures/photocurrent_at_minus1V_vs_barrier.png`
- `figures/dark_current_at_minus1V_vs_barrier.png`

`.mat` 字段：

- `barrier_eV`
- `V`
- `I_dark`
- `I_light`
- `I_photo`
- `lightScale`
- `converged`
- `notes`

排查步骤：

| 现象 | 可能原因 | 处理方法 |
|---|---|---|
| 未审批时无法运行势垒扫描 | 安全机制拦截 | 先调用 `request_comsol_simulation_approval(confirm=true)` |
| 没有生成 `.mat` | COMSOL 没有输出 IV 行，或 Python 缺少 `scipy/h5py` | 查 `logs/comsol_barrier_*.log` 和 `mat_export_manifest.json` |
| 没有生成 PNG | 当前 Python 缺少 `matplotlib` | 查 `logs/plot_barrier_sweep_iv.log`，按需给当前环境安装 matplotlib |
| dark current 异常大 | 势垒/接触模型未校准或属性未真正接入 | 不把该势垒作为推荐值，优先检查 COMSOL MetalContact 的 barrier/work-function 设置 |
| `I_photo≈0` 或 light/dark 重合 | 光生载流子位置/单位不匹配，或载流子被接触/复合参数限制 | 确认 `Gint` 存在，检查 `lightScale`、`G` 的单位和半导体复合/迁移率参数 |

当前模板会把 `Gint` 接入 `UDGeneration`，并把两端 `MetalContact` 设置为
`Schottky`，势垒高度使用 `Phi_B = contactBarrier_eV`。势垒扫描结果仍需要结合
材料、掺杂、迁移率、寿命和接触参数校准后再作为实验结论。
