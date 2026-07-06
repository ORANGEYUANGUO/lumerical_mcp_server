# Lumerical 光生载流子到 COMSOL 电学仿真

这个功能把 Lumerical FDTD 中的光生载流子产生率 `G` 导出为 COMSOL 可导入的
Interpolation 表格。它只做数据转换，不运行 FDTD，也不运行 COMSOL。

## 输出文件长什么样

默认输出为：

```text
x y z G
...
```

- `x/y/z`：空间坐标，默认单位是 `um`
- `G`：光生载流子产生率，数值默认不缩放

## MCP 用法

先加载已经完成 FDTD 的项目，然后导出：

```text
load_project(filename="E:\\Ph.D_Folder\\PECVD-Ge\\02_simulations\\你的模型.fsp")
export_generation_for_comsol(
  monitor_name="generation rate",
  result_name="G",
  data_name="G",
  filename="comsol_generation.txt",
  coordinate_unit="um"
)
```

输出文件会保存在当前 `OUTPUT_DIR`，默认是：

```text
E:\Ph.D_Folder\PECVD-Ge\02_simulations\
```

## COMSOL 中的导入方法

1. 在 COMSOL 里进入 `Definitions > Functions > Interpolation`。
2. 选择刚导出的 `comsol_generation.txt`。
3. 设置参数数量为 3 个：`x, y, z`。
4. 坐标单位要和导出文件一致，默认是 `um`。
5. 在电学物理场里把最后一列 `G` 用作体产生率或源项。

## 成功标志

- MCP 返回 JSON，里面有：
  - `rows` 大于 0
  - `generation_min` 和 `generation_max`
  - `filename` 指向生成的 `.txt` 文件
- COMSOL 的 Interpolation Function 预览里能看到数据。
- 在 COMSOL 里输入一个器件内部坐标，函数能返回非空的 `G` 值。

## 常见排查

| 现象 | 可能原因 | 处理方法 |
|---|---|---|
| 找不到 `G` | 监视器名或结果名不一致 | 先用 `get_monitor_result_summary(monitor_name="generation rate")` 查看可用结果 |
| 行数太多被拒绝 | 网格点过多，默认上限 250000 行 | 确认不是误操作后，提高 `max_points` |
| COMSOL 坐标对不上 | 导出单位和 COMSOL 几何单位不一致 | 重新导出时设置 `coordinate_unit="m"`、`"um"` 或 `"nm"` |
| 数值整体偏大或偏小 | 光强归一化不同 | 用 `scale` 参数统一乘一个比例系数 |
| `.mat` 不能直接转换 | 项目不添加 `scipy/h5py` 生产依赖 | 先在 Lumerical 中加载结果，再用 MCP 工具导出表格 |

## 命令行离线转换

如果已经有 JSON 数据，格式为：

```json
{
  "x": [0.0, 1e-6],
  "y": [0.0],
  "z": [0.0],
  "G": [[[1e27]], [[2e27]]]
}
```

可以运行：

```powershell
python scripts\export_generation_for_comsol.py input_generation.json comsol_generation.txt --coordinate-unit um
```

