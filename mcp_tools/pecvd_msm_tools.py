"""PECVD-Ge MSM 等离激元探测器 P0 工具。

本模块只放方案级工具，避免继续拉长 lumerical_mcp_server.py。
所有建模操作使用 lumapi 对象方法设置属性，尽量避免拼接脚本文本。
"""

import json
import math
import os


Q = 1.602176634e-19
H = 6.62607015e-34
C = 299792458.0
EPS0 = 8.8541878128e-12


PECVD_MSM_TOOLS = [
    {
        "name": "build_plasmonic_msm_ge_pd",
        "description": "构建 Ma-style PECVD Ge plasmonic MSM PD 初始 FDTD 模型，不运行仿真。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "slot_width_nm": {"type": "number", "default": 160},
                "active_length_um": {"type": "number", "default": 3},
                "ge_thickness_nm": {"type": "number", "default": 220},
                "au_thickness_nm": {"type": "number", "default": 120},
                "au_rail_width_nm": {"type": "number", "default": 250},
                "interlayer_nm": {"type": "number", "default": 5},
                "si_waveguide_width_nm": {"type": "number", "default": 450},
                "si_waveguide_height_nm": {"type": "number", "default": 220},
                "wavelength_nm": {"type": "number", "default": 1310},
                "ge_material": {"type": "string", "default": "Ge_CBand"},
                "si_material": {"type": "string", "default": "Si (Silicon) - Palik"},
                "sio2_material": {"type": "string", "default": "SiO2 (Glass) - Palik"},
                "au_material": {"type": "string", "default": "Au (Gold) - CRC"},
                "interlayer_material": {"type": "string", "default": "Si3N4 (Silicon Nitride) - Phillip"},
                "save_filename": {"type": "string", "default": "PECVD_Ge_plasmonic_MSM_PD.fsp"},
                "delete_existing": {"type": "boolean", "default": True}
            },
            "required": []
        }
    },
    {
        "name": "check_fabrication_rules",
        "description": "检查 PECVD Ge plasmonic MSM 工艺窗口与一阶风险，不需要打开求解器。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "slot_width_nm": {"type": "number", "default": 160},
                "active_length_um": {"type": "number", "default": 3},
                "ge_thickness_nm": {"type": "number", "default": 220},
                "interlayer_nm": {"type": "number", "default": 5},
                "pecvd_temp_c": {"type": "number", "default": 220},
                "anneal_temp_c": {"type": "number", "default": 220},
                "bias_v": {"type": "number", "default": 1},
                "process_order": {"type": "string", "default": "metal_first"}
            },
            "required": []
        }
    },
    {
        "name": "estimate_msm_pd_metrics",
        "description": "快速估算 MSM PD 电场、电容、RC/渡越时间带宽和响应度上限，不运行仿真。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "slot_width_nm": {"type": "number", "default": 160},
                "active_length_um": {"type": "number", "default": 3},
                "ge_thickness_nm": {"type": "number", "default": 220},
                "bias_v": {"type": "number", "default": 1},
                "wavelength_nm": {"type": "number", "default": 1310},
                "modal_absorption_db_per_um": {"type": "number", "default": 1.0},
                "collection_efficiency": {"type": "number", "default": 0.7},
                "ge_epsilon_r": {"type": "number", "default": 16},
                "pad_cap_fF": {"type": "number", "default": 5},
                "load_ohm": {"type": "number", "default": 50},
                "mobility_cm2_vs": {"type": "number", "default": 100},
                "saturation_velocity_cm_s": {"type": "number", "default": 6e6}
            },
            "required": []
        }
    }
]

PECVD_MSM_TOOL_NAMES = {tool["name"] for tool in PECVD_MSM_TOOLS}


def handle_pecvd_msm_tool(name, args, session, solver_type, output_dir):
    if name == "build_plasmonic_msm_ge_pd":
        return _build_plasmonic_msm_ge_pd(args, session, solver_type, output_dir)
    if name == "check_fabrication_rules":
        data = _fabrication_rules(args)
        return True, json.dumps(data, ensure_ascii=False, indent=2), data
    if name == "estimate_msm_pd_metrics":
        data = _estimate_metrics(args)
        return True, json.dumps(data, ensure_ascii=False, indent=2), data
    return False, f"未知 PECVD MSM 工具: {name}", None


def _num(args, key, default, lo=None, hi=None):
    value = float(args.get(key, default))
    if lo is not None and value < lo:
        raise ValueError(f"{key} 不能小于 {lo}")
    if hi is not None and value > hi:
        raise ValueError(f"{key} 不能大于 {hi}")
    return value


def _clean_filename(value, default_name, ext):
    name = os.path.basename(str(value or default_name))
    if not name:
        name = default_name
    if ext and not name.lower().endswith(ext):
        name += ext
    return name


def _set(obj, prop, value):
    try:
        obj.set(prop, value)
        return True
    except Exception:
        return False


def _delete_if_exists(fdtd, name):
    try:
        fdtd.select(name)
        fdtd.delete()
    except Exception:
        pass


def _rect(fdtd, name, x1, x2, y, ys, z1, z2, material, mesh_order=2):
    fdtd.addrect()
    fdtd.set("name", name)
    fdtd.set("x min", x1)
    fdtd.set("x max", x2)
    fdtd.set("y", y)
    fdtd.set("y span", ys)
    fdtd.set("z min", z1)
    fdtd.set("z max", z2)
    fdtd.set("material", material)
    _set(fdtd, "override mesh order from material database", 1)
    _set(fdtd, "mesh order", int(mesh_order))


def _power_monitor(fdtd, name, monitor_type, x=None, x1=None, x2=None, y=0,
                   ys=1e-6, z=None, zs=None, z1=None, z2=None, outputs=None):
    fdtd.addpower()
    fdtd.set("name", name)
    fdtd.set("monitor type", monitor_type)
    if x is not None:
        fdtd.set("x", x)
    if x1 is not None:
        fdtd.set("x min", x1)
    if x2 is not None:
        fdtd.set("x max", x2)
    fdtd.set("y", y)
    fdtd.set("y span", ys)
    if z is not None:
        fdtd.set("z", z)
    if zs is not None:
        fdtd.set("z span", zs)
    if z1 is not None:
        fdtd.set("z min", z1)
    if z2 is not None:
        fdtd.set("z max", z2)
    _set(fdtd, "override global monitor settings", 1)
    _set(fdtd, "frequency points", 1)
    for comp, enabled in (outputs or {}).items():
        _set(fdtd, f"output {comp}", 1 if enabled else 0)


def _build_plasmonic_msm_ge_pd(args, fdtd, solver_type, output_dir):
    if fdtd is None:
        return False, "请先调用 open_solver(type='FDTD')。", None
    if solver_type != "FDTD":
        return False, f"当前求解器是 {solver_type}，需要 FDTD。", None

    slot = _num(args, "slot_width_nm", 160, 40, 1000) * 1e-9
    length = _num(args, "active_length_um", 3, 0.5, 100) * 1e-6
    ge_h = _num(args, "ge_thickness_nm", 220, 20, 1000) * 1e-9
    au_h = _num(args, "au_thickness_nm", 120, 20, 1000) * 1e-9
    au_w = _num(args, "au_rail_width_nm", 250, 50, 2000) * 1e-9
    il_h = _num(args, "interlayer_nm", 5, 0, 100) * 1e-9
    si_w = _num(args, "si_waveguide_width_nm", 450, 100, 2000) * 1e-9
    si_h = _num(args, "si_waveguide_height_nm", 220, 50, 1000) * 1e-9
    wl = _num(args, "wavelength_nm", 1310, 400, 3000) * 1e-9

    ge_mat = args.get("ge_material", "Ge_CBand")
    si_mat = args.get("si_material", "Si (Silicon) - Palik")
    sio2_mat = args.get("sio2_material", "SiO2 (Glass) - Palik")
    au_mat = args.get("au_material", "Au (Gold) - CRC")
    il_mat = args.get("interlayer_material", "Si3N4 (Silicon Nitride) - Phillip")

    if args.get("delete_existing", True):
        for obj in [
            "SiO2_BOX", "Si_waveguide", "active_SiN_interlayer", "PECVD_Ge_slot",
            "Au_left_rail", "Au_right_rail", "FDTD", "src", "T_in", "T_out",
            "field_Ge", "gen_rate", "mesh_slot", "mesh_coupler"
        ]:
            _delete_if_exists(fdtd, obj)

    x1, x2 = 0.0, length
    z_si_top = si_h
    z_active_min = z_si_top + il_h
    z_ge_max = z_active_min + ge_h
    z_au_max = z_active_min + au_h
    rail_y = slot / 2 + au_w / 2
    sim_y = max(3.0e-6, 2 * (slot + 2 * au_w + 0.8e-6))
    sim_z = max(2.2e-6, z_ge_max + 1.2e-6)

    # 结构层：SOI 波导、薄介质层、Au MSM 电极和 PECVD Ge slot。
    _rect(fdtd, "SiO2_BOX", -3e-6, x2 + 3e-6, 0, sim_y, -2e-6, 0, sio2_mat, 5)
    _rect(fdtd, "Si_waveguide", -3e-6, x2 + 3e-6, 0, si_w, 0, si_h, si_mat, 4)
    if il_h > 0:
        _rect(fdtd, "active_SiN_interlayer", x1, x2, 0, slot + 2 * au_w,
              z_si_top, z_active_min, il_mat, 2)
    _rect(fdtd, "PECVD_Ge_slot", x1, x2, 0, slot, z_active_min, z_ge_max, ge_mat, 2)
    _rect(fdtd, "Au_left_rail", x1, x2, -rail_y, au_w, z_active_min, z_au_max, au_mat, 1)
    _rect(fdtd, "Au_right_rail", x1, x2, rail_y, au_w, z_active_min, z_au_max, au_mat, 1)

    fdtd.addfdtd()
    fdtd.set("x min", -1.2e-6)
    fdtd.set("x max", x2 + 1.2e-6)
    fdtd.set("y", 0)
    fdtd.set("y span", sim_y)
    fdtd.set("z", (z_ge_max - 0.5e-6) / 2)
    fdtd.set("z span", sim_z)
    fdtd.set("mesh accuracy", 2)
    fdtd.set("simulation time", 1e-12)

    fdtd.addmode()
    fdtd.set("name", "src")
    fdtd.set("injection axis", "x-axis")
    fdtd.set("direction", "forward")
    fdtd.set("x", -0.8e-6)
    fdtd.set("y", 0)
    fdtd.set("y span", max(1.2e-6, si_w * 3))
    fdtd.set("z", si_h / 2)
    fdtd.set("z span", max(1.0e-6, si_h * 4))
    fdtd.set("mode selection", "fundamental TE mode")
    fdtd.set("wavelength start", wl)
    fdtd.set("wavelength stop", wl)

    _power_monitor(fdtd, "T_in", "2D X-normal", x=-0.2e-6, ys=sim_y * 0.8,
                   z=z_ge_max / 2, zs=sim_z * 0.7, outputs={"power": True})
    _power_monitor(fdtd, "T_out", "2D X-normal", x=x2 + 0.2e-6, ys=sim_y * 0.8,
                   z=z_ge_max / 2, zs=sim_z * 0.7, outputs={"power": True})
    _power_monitor(fdtd, "field_Ge", "2D Z-normal", x1=x1, x2=x2, ys=slot + 2 * au_w,
                   z=(z_active_min + min(z_ge_max, z_au_max)) / 2,
                   outputs={"power": True, "Ex": True, "Ey": True, "Ez": True})
    _power_monitor(fdtd, "gen_rate", "3D", x1=x1, x2=x2, ys=slot + 0.2e-6,
                   z1=z_active_min, z2=z_ge_max,
                   outputs={"power": True, "Ey": True, "Ez": True, "Hy": True, "Hz": True})

    fdtd.addmesh()
    fdtd.set("name", "mesh_slot")
    fdtd.set("x min", x1 - 0.1e-6)
    fdtd.set("x max", x2 + 0.1e-6)
    fdtd.set("y", 0)
    fdtd.set("y span", slot + 2 * au_w + 0.2e-6)
    fdtd.set("z min", max(0, z_active_min - 0.03e-6))
    fdtd.set("z max", max(z_ge_max, z_au_max) + 0.03e-6)
    fdtd.set("override x mesh", 1)
    fdtd.set("override y mesh", 1)
    fdtd.set("override z mesh", 1)
    fdtd.set("dx", 15e-9)
    fdtd.set("dy", min(8e-9, slot / 12))
    fdtd.set("dz", 8e-9)

    filename = _clean_filename(args.get("save_filename"), "PECVD_Ge_plasmonic_MSM_PD.fsp", ".fsp")
    filepath = os.path.join(output_dir, filename)
    os.makedirs(output_dir, exist_ok=True)
    fdtd.save(filepath)

    data = {
        "saved_project": filepath,
        "note": "已构建初始 FDTD 结构，未运行仿真。",
        "parameters": {
            "slot_width_nm": slot * 1e9,
            "active_length_um": length * 1e6,
            "ge_thickness_nm": ge_h * 1e9,
            "au_thickness_nm": au_h * 1e9,
            "interlayer_nm": il_h * 1e9,
            "wavelength_nm": wl * 1e9
        },
        "monitors": ["T_in", "T_out", "field_Ge", "gen_rate"],
        "caution": "field_Ge 是 Z-normal 场监视器，不能直接当作 x 方向透过率。"
    }
    return True, json.dumps(data, ensure_ascii=False, indent=2), data


def _fabrication_rules(args):
    slot = _num(args, "slot_width_nm", 160, 40, 1000)
    length = _num(args, "active_length_um", 3, 0.5, 100)
    ge_h = _num(args, "ge_thickness_nm", 220, 20, 1000)
    il = _num(args, "interlayer_nm", 5, 0, 100)
    pecvd_t = _num(args, "pecvd_temp_c", 220, 20, 700)
    anneal_t = _num(args, "anneal_temp_c", pecvd_t, 20, 800)
    bias = abs(_num(args, "bias_v", 1, 0, 20))
    order = str(args.get("process_order", "metal_first")).lower()
    field_kv_cm = bias / (slot * 1e-7) / 1000
    aspect = ge_h / slot
    findings = []

    def add(level, item, text):
        findings.append({"level": level, "item": item, "text": text})

    if order == "metal_first" and pecvd_t > 300:
        add("blocker", "热预算", "Au slot 后再做高于 300 C 的 PECVD，金属扩散和污染风险很高。")
    elif order == "metal_first" and pecvd_t > 250:
        add("warning", "热预算", "metal-first 路线建议把 PECVD 温度压到 250 C 左右或以下。")
    if order == "metal_first" and anneal_t > 300:
        add("blocker", "退火", "Au 后退火超过 300 C 不适合作为首版工艺。")
    if slot < 120:
        add("blocker", "slot 填充", "低于 120 nm 的 slot 对 PECVD Ge 无空洞填充过于苛刻。")
    elif slot < 180:
        add("warning", "slot 填充", "160 nm 量级接近 Ma 结构，但必须安排截面 SEM 验证填充。")
    elif slot > 300:
        add("note", "等离激元约束", "slot 变宽有利于填充，但会削弱场约束和高速优势。")
    if aspect > 2:
        add("warning", "纵横比", f"Ge 厚度/slot 宽度为 {aspect:.2f}，填充风险偏高。")
    if il <= 0:
        add("warning", "暗电流", "没有薄介质层会增加金属-Ge 漏电和表面复合风险。")
    elif il > 15:
        add("warning", "光电重叠", "介质层太厚会减弱 slot 内光场/电场重叠。")
    if field_kv_cm > 200:
        add("warning", "电场", f"估算横向电场 {field_kv_cm:.1f} kV/cm，需要注意击穿和暗电流。")
    if length > 10:
        add("warning", "RC 带宽", "长度超过 10 um 会明显增加电容，可能牺牲高速。")
    if not findings:
        add("pass", "总体", "未发现一阶工艺阻断项。")

    status = "pass"
    if any(f["level"] == "blocker" for f in findings):
        status = "blocker"
    elif any(f["level"] == "warning" for f in findings):
        status = "warning"
    return {
        "status": status,
        "inputs": {
            "process_order": order,
            "slot_width_nm": slot,
            "active_length_um": length,
            "ge_thickness_nm": ge_h,
            "interlayer_nm": il,
            "pecvd_temp_c": pecvd_t,
            "anneal_temp_c": anneal_t,
            "bias_v": bias
        },
        "derived": {
            "ge_slot_aspect_ratio": aspect,
            "electric_field_kv_per_cm": field_kv_cm
        },
        "findings": findings
    }


def _estimate_metrics(args):
    slot = _num(args, "slot_width_nm", 160, 40, 1000) * 1e-9
    length = _num(args, "active_length_um", 3, 0.5, 100) * 1e-6
    ge_h = _num(args, "ge_thickness_nm", 220, 20, 1000) * 1e-9
    bias = abs(_num(args, "bias_v", 1, 0, 20))
    wl = _num(args, "wavelength_nm", 1310, 400, 3000) * 1e-9
    loss_db_um = _num(args, "modal_absorption_db_per_um", 1.0, 0, 100)
    collection = _num(args, "collection_efficiency", 0.7, 0, 1)
    eps_r = _num(args, "ge_epsilon_r", 16, 1, 100)
    pad_cap = _num(args, "pad_cap_fF", 5, 0, 1000) * 1e-15
    load = _num(args, "load_ohm", 50, 1, 1e6)
    mu = _num(args, "mobility_cm2_vs", 100, 1, 5000) * 1e-4
    v_sat = _num(args, "saturation_velocity_cm_s", 6e6, 1e5, 2e7) * 1e-2

    area = length * ge_h
    cap_slot = EPS0 * eps_r * area / slot
    cap_total = cap_slot + pad_cap
    f_rc = 1 / (2 * math.pi * load * cap_total)
    field_v_m = bias / slot if slot else 0
    drift_v = min(mu * field_v_m, v_sat)
    transit_s = slot / max(drift_v, 1e-30)
    f_transit = 0.45 / transit_s
    f_est = min(f_rc, f_transit)
    absorption = 1 - 10 ** (-(loss_db_um * length * 1e6) / 10)
    iqe_upper = absorption * collection
    responsivity = iqe_upper * Q * wl / (H * C)

    return {
        "assumptions": {
            "slot_width_nm": slot * 1e9,
            "active_length_um": length * 1e6,
            "ge_thickness_nm": ge_h * 1e9,
            "bias_v": bias,
            "wavelength_nm": wl * 1e9,
            "modal_absorption_db_per_um": loss_db_um,
            "collection_efficiency": collection
        },
        "electrical": {
            "electric_field_kv_per_cm": field_v_m / 1e5,
            "slot_capacitance_fF": cap_slot * 1e15,
            "total_capacitance_fF": cap_total * 1e15,
            "rc_bandwidth_GHz": f_rc / 1e9,
            "transit_time_ps": transit_s * 1e12,
            "transit_bandwidth_GHz": f_transit / 1e9,
            "estimated_bandwidth_limit_GHz": f_est / 1e9
        },
        "optical": {
            "absorbed_fraction_est": absorption,
            "iqe_upper_est": iqe_upper,
            "responsivity_A_per_W_est": responsivity
        },
        "note": "这是首轮解析估算，用于筛选参数；最终结果仍需 FDTD/CHARGE 和实测校准。"
    }

