# PECVD-Ge Plasmonic MSM PD P0 工具说明

本文档说明 `mcp_tools/pecvd_msm_tools.py` 中新增的三类 P0 工具。目标是服务当前方案：
用 PECVD Ge 实现 Ma et al. CLEO 2018 风格的 plasmonic MSM photodetector。

## 设计边界

- P0 工具用于首轮方案筛选和初始 FDTD 结构生成。
- `build_plasmonic_msm_ge_pd` 只建模并保存 `.fsp`，不会运行仿真。
- `check_fabrication_rules` 和 `estimate_msm_pd_metrics` 不需要打开 Lumerical。
- 所有耗时仿真仍必须先调用 `request_simulation_approval(confirm=true)`。

## 工具一：build_plasmonic_msm_ge_pd

用途：在已打开的 FDTD session 中生成 plasmonic MSM Ge PD 初始结构。

默认结构：

- SOI Si 波导：220 nm 高、450 nm 宽。
- 薄介质层：默认 5 nm SiN。
- Au 双侧电极：形成 MSM slot。
- PECVD Ge slot：默认 160 nm 宽、220 nm 厚。
- 光源：x 方向 TE mode source。
- 监视器：`T_in`、`T_out`、`field_Ge`、`gen_rate`。
- 局部网格：slot 区域加密。

典型调用思路：

```text
open_solver(type="FDTD")
build_plasmonic_msm_ge_pd(slot_width_nm=160, active_length_um=3, ge_thickness_nm=220)
inspect_project()
```

注意：`field_Ge` 是 Z-normal 场监视器，只用于场分布/局部能量观察，不能直接当作 x 方向透过率。

## 工具二：check_fabrication_rules

用途：不打开求解器，快速检查工艺风险。

重点检查：

- metal-first Au slot 后的 PECVD 温度和退火温度。
- slot 宽度是否过窄，PECVD Ge 是否可能无空洞填充。
- Ge 厚度与 slot 宽度的纵横比。
- 薄介质层缺失或过厚带来的漏电/光电重叠问题。
- 偏压下横向电场是否过高。
- 有源区过长导致的 RC 带宽风险。

推荐先跑这个工具，再决定是否进入 Lumerical 建模。

## 工具三：estimate_msm_pd_metrics

用途：用解析近似快速估算器件量级。

输出包括：

- 横向电场。
- slot 电容与总电容。
- RC 带宽。
- 渡越时间带宽。
- 简化吸收比例、IQE 上限和响应度上限。

这些结果只用于初筛，不替代 FDTD/CHARGE 或实测。尤其是 PECVD Ge 的缺陷态、
暗电流、实际 `n,k`、金属损耗和耦合损耗，都需要后续仿真与实验校准。

## 推荐工作流

1. 用 `check_fabrication_rules` 比较 160/200/250/300 nm slot。
2. 用 `estimate_msm_pd_metrics` 比较 3/5/10 um 有源长度。
3. 选 2 到 3 组参数，用 `build_plasmonic_msm_ge_pd` 生成 `.fsp`。
4. 用 `inspect_project` 检查结构、材料、monitor 和网格。
5. 得到明确批准后，才运行 FDTD/CHARGE。

