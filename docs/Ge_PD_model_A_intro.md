# Ge-PD 仿真模型 A 技术说明

## 模型概述

基于 **PECVD 生长 Ge-on-Si** 工艺的 butt-coupled 横向 PIN 波导型光电探测器，工作波长 1550nm（通信 C 波段）。

参考文献：
- Littlejohns et al. (2015) — PECVD Ge-on-Si, 低热预算工艺
- Chen et al. (2017) — Si-LPIN 结构, 67 GHz 带宽
- Vivien et al. (2012) — 零偏压 40Gb/s butt-coupled Ge PD
- Ma et al. (2018) — 等离激元 Ge PD

## 结构图

```
                          FDTD Region  (X: -2~17µm, Y: ±2.5µm, Z: ±1.5µm)
        ┌──────────────────────────────────────────────────┐
        │                                                    │
  Z     │  ──────── SiO₂ 衬底 ─────────────────────────     │
  ↑     │  │▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓│     │
  │ →X  │  │ Si 波导 (220nm) │   Ge PD (350nm)      │     │
        │  │▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓│██████████████████████│     │
        │  └──────────────────┴──────────────────────┘     │
        │  X=-5              X=10                   X=15   │
        │                      ↑ butt-coupling 接口          │
        └──────────────────────────────────────────────────┘
```

## 三层结构

| 层 | 材料 | 尺寸 (L×W×H) | X 范围 | 作用 |
|---|---|---|---|---|
| **SiO₂ 衬底** | SiO₂ (Glass) - Palik | 22 × 10 × 0.2 µm | -5 ~ 17 µm | 光学隔离/支撑 |
| **Si 波导** | Si (Silicon) - Palik | 15 × 0.45 × 0.22 µm | -5 ~ 10 µm | 单模传输 1550nm 光 |
| **Ge 吸收区** | Ge (Germanium) - Palik | **5 × 1.5 × 0.35 µm** | 10 ~ 15 µm | 光电转换区 |

## 仿真配置

| 项目 | 设置 |
|---|---|
| 求解器 | FDTD (Lumerical 2025 R1) |
| 光源类型 | Mode source |
| 模式/偏振 | Fundamental TE |
| 注入方向 | x-axis, 正向 |
| 光源位置 | x = -1.0 µm |
| 光源跨度 | y_span = 2.0 µm, z_span = 1.0 µm |
| 波长 | **1550 nm**（单波长） |
| 仿真时长 | 1000 fs |
| FDTD 网格精度 | 3 |
| Ge 区网格覆盖 | dx=dy=dz=**8 nm** |
| Ge 区网格点数 | 750 × 312 × 68 = **1590 万点** |
| 边界条件 | PML |

## 监视器

| 名称 | 类型 | 位置/范围 | 用途 |
|---|---|---|---|
| `field_Ge` | 2D Z-normal | z = 175 nm (Ge 中部) | 电场分布、透射率 T |
| `gen_rate` | 3D | 覆盖整个 Ge 区域 | 光学产生率 (用于 CHARGE 联合仿真) |

## 耦合方式

**Butt-coupling（端面直接对接）**

Si 波导末端 (x=10µm) 与 Ge 吸收区起始端直接物理接触，光无需过渡层或 taper 结构直接注入 Ge。

选择理由（基于文献分析）：
- PECVD 生长的 Ge 缺陷密度较高 (TDD ~10⁸–10⁹ cm⁻²)，butt-coupling 使光在 Ge 中路径最短，对材料质量容忍度最高
- 与 Littlejohns (2015) 和 Vivien (2012) 采用相同方案，有工艺参考
- evanescent coupling 需要更长的耦合段，放大 PECVD 缺陷影响

## 设计参数与文献对照

| 参数 | 本模型 | Littlejohns 2015 | Vivien 2012 | Chen 2017 |
|---|---|---|---|---|
| Ge 长度 | **5 µm** | 5 µm | 10 µm | 14 µm |
| Ge 宽度 | **1.5 µm** | 1.5 µm | — | 0.5 µm |
| Ge 厚度 | **0.35 µm** | 0.35 µm | ~0.5 µm | 0.16 µm |
| 耦合方式 | Butt | Butt | Butt | Evanescent |
| 生长工艺 | PECVD | PECVD | Selective Epi | RPCVD |
| 材料模型 | Palik | — | — | — |

## 粗网格仿真结果 (dx=20nm)

| 指标 | 数值 |
|---|---|
| 波长 | 1550 nm |
| 光透射率 T | 41.4% |
| Ge 内吸收率 | **58.6%** |
| 等效响应度 (100% IQE) | 0.73 A/W |
| 预估响应度 (65% IQE, PECVD) | **~0.47 A/W** |
| 场强峰值位置 | x ≈ 13.3 µm, y ≈ -0.13 µm |

## 与文献对比

| 模型/文献 | 长度 | 吸收率 | 等效 R | 工艺 |
|---|---|---|---|---|
| **本模型 (粗网格)** | 5 µm | 58.6% | ~0.47 A/W | 仿真 |
| Littlejohns 2015 | 5 µm | ~8% | 0.1 A/W | PECVD 未退火 |
| Chen 2017 | 14 µm | — | 0.74 A/W | RPCVD |

本模型吸收率远超 Littlejohns（58.6% vs ~8%），原因可能是：
1. Palik 材料模型中 Ge 消光系数 k 更准确
2. Butt-coupling 效率更高（无中间损耗层）
3. Littlejohns 实验器件可能存在额外耦合损耗和缺陷复合

## 模型文件

| 文件 | 网格 | 用途 |
|---|---|---|
| `Ge_PD_model_A_8nm.fsp` | 8 nm | 当前推荐版本 |
| `Ge_PD_model_A_fine.fsp` | 5 nm | GPU 显存不足无法运行 |
| `Ge_PD_model_B_8nm.fsp` | 8 nm | 对比模型 (10µm Ge) |

文件路径: `E:\Ph.D_Folder\PECVD-Ge\02_simulations\new_model\`
