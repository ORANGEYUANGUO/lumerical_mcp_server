"""MCP server for COMSOL Semiconductor workflows in the PECVD-Ge project."""

import csv
import json
import math
import os
import re
import shutil
import subprocess
import sys
import traceback


SIMULATION_ROOT = r"E:\Ph.D_Folder\PECVD-Ge\02_simulations"
RUNS_ROOT = os.path.join(SIMULATION_ROOT, "comsol_runs")
COMSOL_COMPILE = r"E:\software\COMSOL\COMSOL64\Multiphysics\bin\win64\comsolcompile.exe"
COMSOL_BATCH = r"E:\software\COMSOL\COMSOL64\Multiphysics\bin\win64\comsolbatch.exe"
TEMPLATE_FILE = os.path.join(
    os.path.dirname(os.path.abspath(__file__)),
    "scripts",
    "comsol",
    "templates",
    "semiconductor_iv_model.java.tpl",
)
PLOT_SCRIPT = os.path.join(
    os.path.dirname(os.path.abspath(__file__)),
    "scripts",
    "comsol",
    "plot_barrier_sweep_iv.py",
)

DEFAULT_BARRIER_HEIGHTS_EV = [0.0, 0.05, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6]
DEFAULT_SWEEP_VOLTAGES_V = [round(-0.1 * i, 10) for i in range(0, 11)]

DEFAULT_PARAMS = {
    "material": "Ge",
    "temperature_K": 300.0,
    "voltages_V": DEFAULT_SWEEP_VOLTAGES_V,
    "light_scales": [0.0, 2e-4],
    "contact_barrier_eV": 0.0,
    "contact_type": "ohmic",
    "contact_model": "CHARGE v1 baseline: anode/cathode force ohmic on L_Metal/R_Metal terminals",
    "geometry_source_note": (
        "CHARGE v1 / Opt.fsp matched baseline. Ge active region is taken from "
        "the optical generation/README evidence unless an inspected Lumerical "
        "geometry export overrides it."
    ),
    "geometry_x_min_m": None,
    "geometry_x_max_m": None,
    "geometry_y_min_m": None,
    "geometry_y_max_m": None,
    "geometry_z_min_m": None,
    "geometry_z_max_m": None,
    "donor_density_m3": 1e20,
    "acceptor_density_m3": 1e20,
    "electron_mobility_m2_Vs": 5e-4,
    "hole_mobility_m2_Vs": 5e-4,
    "bandgap_V": 0.66,
    "electron_affinity_V": 4.0,
    "relative_permittivity": 16.2,
    "conduction_band_density_m3": 1.04e25,
    "valence_band_density_m3": 6.0e24,
    "electron_lifetime_s": 1e-10,
    "hole_lifetime_s": 1e-10,
    "mesh_size": 4,
    "use_parametric_sweep": False,
    "charge_reference_dark_iv": {
        "source": (
            "E:/Ph.D_Folder/PECVD-Ge/02_simulations/Opt/"
            "charge_contact_compare_v1/ohmic_dark_IV_scale_1e-4.csv"
        ),
        "contact": "force ohmic = 1; anode sweep 0 -> -1 V; cathode = 0 V",
        "V_anode_V": [0.0, -0.1, -0.2, -0.3, -0.4, -0.5, -0.6, -0.7, -0.8, -0.9, -1.0],
        "I_dark_A": [
            -0.0,
            1.2655487921930828e-06,
            2.3956566073103804e-06,
            3.5152192973610845e-06,
            4.635473401550166e-06,
            5.756273754693105e-06,
            6.87738623473488e-06,
            7.99867167059955e-06,
            9.120044651933065e-06,
            1.0241450614134154e-05,
            1.1362853645635652e-05,
        ],
    },
    "parameter_warning": (
        "Default semiconductor parameters are placeholders for workflow testing "
        "and must be calibrated before using results as experimental claims."
    ),
}

_comsol_approved = False


TOOLS = [
    {
        "name": "inspect_generation_file",
        "description": "Inspect a Lumerical gen_2d.mat optical generation file without running COMSOL.",
        "inputSchema": {
            "type": "object",
            "properties": {"mat_file": {"type": "string"}},
            "required": ["mat_file"],
        },
    },
    {
        "name": "prepare_comsol_generation_table",
        "description": "Convert gen_2d.mat to a COMSOL interpolation table under comsol_runs/<run_name>.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "mat_file": {"type": "string"},
                "run_name": {"type": "string"},
                "scale": {"type": "number", "default": 1.0},
            },
            "required": ["mat_file", "run_name"],
        },
    },
    {
        "name": "set_comsol_semiconductor_params",
        "description": "Set or update semiconductor defaults for a COMSOL run.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "run_name": {"type": "string"},
                "temperature_K": {"type": "number"},
                "voltages_V": {"type": "array", "items": {"type": "number"}},
                "light_scales": {"type": "array", "items": {"type": "number"}},
                "contact_barrier_eV": {"type": "number"},
                "contact_type": {"type": "string", "enum": ["schottky", "ohmic"]},
                "geometry_x_min_m": {"type": "number"},
                "geometry_x_max_m": {"type": "number"},
                "geometry_y_min_m": {"type": "number"},
                "geometry_y_max_m": {"type": "number"},
                "geometry_z_min_m": {"type": "number"},
                "geometry_z_max_m": {"type": "number"},
                "donor_density_m3": {"type": "number"},
                "acceptor_density_m3": {"type": "number"},
                "electron_mobility_m2_Vs": {"type": "number"},
                "hole_mobility_m2_Vs": {"type": "number"},
                "bandgap_V": {"type": "number"},
                "electron_affinity_V": {"type": "number"},
                "relative_permittivity": {"type": "number"},
                "conduction_band_density_m3": {"type": "number"},
                "valence_band_density_m3": {"type": "number"},
                "electron_lifetime_s": {"type": "number"},
                "hole_lifetime_s": {"type": "number"},
                "mesh_size": {"type": "integer"},
                "use_parametric_sweep": {"type": "boolean"},
            },
            "required": ["run_name"],
        },
    },
    {
        "name": "build_comsol_semiconductor_model",
        "description": "Generate and compile/build the COMSOL Semiconductor model without solving IV.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "run_name": {"type": "string"},
                "generation_table": {"type": "string"},
                "geometry_source": {
                    "type": "string",
                    "enum": ["generation_bounds", "lumerical_fsp"],
                    "default": "generation_bounds",
                },
            },
            "required": ["run_name"],
        },
    },
    {
        "name": "request_comsol_simulation_approval",
        "description": "Approve COMSOL IV simulation for the current MCP process.",
        "inputSchema": {
            "type": "object",
            "properties": {"confirm": {"type": "boolean"}},
            "required": ["confirm"],
        },
    },
    {
        "name": "run_comsol_iv",
        "description": "Run approved COMSOL dark/light IV simulation and export CSV summaries.",
        "inputSchema": {
            "type": "object",
            "properties": {"run_name": {"type": "string"}},
            "required": ["run_name"],
        },
    },
    {
        "name": "run_comsol_barrier_sweep",
        "description": "Run an approved COMSOL contact-barrier sweep and export IV data as .mat files.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "run_name": {"type": "string"},
                "barrier_heights_eV": {
                    "type": "array",
                    "items": {"type": "number"},
                    "default": DEFAULT_BARRIER_HEIGHTS_EV,
                },
                "voltages_V": {
                    "type": "array",
                    "items": {"type": "number"},
                    "default": DEFAULT_SWEEP_VOLTAGES_V,
                },
                "light_scale": {"type": "number", "default": 2e-4},
            },
            "required": ["run_name"],
        },
    },
    {
        "name": "export_comsol_iv_mat",
        "description": "Export existing COMSOL IV JSON/CSV results to per-barrier and summary .mat files.",
        "inputSchema": {
            "type": "object",
            "properties": {"run_name": {"type": "string"}},
            "required": ["run_name"],
        },
    },
    {
        "name": "plot_comsol_iv_mat",
        "description": "Plot barrier-sweep IV curves from barrier_sweep_summary.mat using Python.",
        "inputSchema": {
            "type": "object",
            "properties": {"run_name": {"type": "string"}},
            "required": ["run_name"],
        },
    },
    {
        "name": "get_comsol_result_summary",
        "description": "Read generated COMSOL IV result summaries for a run.",
        "inputSchema": {
            "type": "object",
            "properties": {"run_name": {"type": "string"}},
            "required": ["run_name"],
        },
    },
]


def log(msg):
    print(f"[comsol-mcp] {msg}", file=sys.stderr, flush=True)


def send_response(id_, result):
    sys.stdout.write(json.dumps({"jsonrpc": "2.0", "id": id_, "result": result}) + "\n")
    sys.stdout.flush()


def send_error(id_, code, message):
    sys.stdout.write(
        json.dumps({"jsonrpc": "2.0", "id": id_, "error": {"code": code, "message": message}})
        + "\n"
    )
    sys.stdout.flush()


def _is_under_dir(path, root):
    path = os.path.abspath(path)
    root = os.path.abspath(root)
    return path == root or path.startswith(root + os.sep)


def _safe_input_path(path, allowed_exts):
    raw = str(path)
    full = raw if os.path.isabs(raw) else os.path.join(SIMULATION_ROOT, raw)
    full = os.path.abspath(full)
    if not _is_under_dir(full, SIMULATION_ROOT):
        raise ValueError(f"input path must stay under {SIMULATION_ROOT}")
    if os.path.splitext(full)[1].lower() not in allowed_exts:
        raise ValueError(f"unsupported input extension: {os.path.splitext(full)[1]}")
    if not os.path.isfile(full):
        raise FileNotFoundError(full)
    return full


def _safe_run_name(run_name):
    name = str(run_name).strip()
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,80}", name):
        raise ValueError("run_name must use only letters, numbers, underscore, and hyphen")
    return name


def _run_dir(run_name):
    name = _safe_run_name(run_name)
    path = os.path.abspath(os.path.join(RUNS_ROOT, name))
    if not _is_under_dir(path, RUNS_ROOT):
        raise ValueError("run directory escapes comsol_runs root")
    return path


def _json_path(run_name, name):
    return os.path.join(_run_dir(run_name), name)


def _load_json(path, default=None):
    if not os.path.exists(path):
        return default
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def _write_json(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)


def _ensure_run_layout(run_name):
    run_dir = _run_dir(run_name)
    for name in ("mat", "figures", "logs"):
        os.makedirs(os.path.join(run_dir, name), exist_ok=True)
    return run_dir


def _barrier_token(value):
    text = f"{float(value):.6g}"
    return text.replace("-", "m").replace("+", "").replace(".", "p")


def _load_optional_numpy():
    try:
        import numpy as np  # type: ignore
    except Exception as exc:
        raise RuntimeError(
            "Writing .mat outputs requires numpy plus scipy or h5py in the current "
            "Python environment. No dependency was installed automatically."
        ) from exc
    return np


def _write_mat_file(path, payload):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    np = _load_optional_numpy()
    mat_payload = {}
    for key, value in payload.items():
        if isinstance(value, str):
            mat_payload[key] = value
        elif isinstance(value, (list, tuple)):
            mat_payload[key] = np.array(value)
        else:
            mat_payload[key] = value
    try:
        from scipy.io import savemat  # type: ignore
        savemat(path, mat_payload, do_compression=True)
        return {"path": path, "format": "scipy_mat_v5"}
    except Exception as scipy_exc:
        try:
            import h5py  # type: ignore
            with h5py.File(path, "w") as f:
                for key, value in mat_payload.items():
                    if isinstance(value, str):
                        f.create_dataset(key, data=np.bytes_(value))
                    else:
                        f.create_dataset(key, data=value)
                f.attrs["mat_format_note"] = (
                    "HDF5-backed .mat fallback because scipy.io.savemat was unavailable."
                )
            return {
                "path": path,
                "format": "hdf5_mat_fallback",
                "warning": f"scipy.io.savemat unavailable: {type(scipy_exc).__name__}: {scipy_exc}",
            }
        except Exception as h5_exc:
            raise RuntimeError(
                "Could not write .mat output. scipy.io.savemat failed with "
                f"{type(scipy_exc).__name__}: {scipy_exc}; h5py fallback failed with "
                f"{type(h5_exc).__name__}: {h5_exc}."
            ) from h5_exc


def _require_h5py():
    try:
        import h5py  # type: ignore
        import numpy as np  # type: ignore
    except Exception as exc:
        raise RuntimeError(
            "Reading MATLAB v7.3 .mat files requires h5py/numpy in the current "
            "Python environment. No dependency was installed automatically."
        ) from exc
    return h5py, np


def _read_generation_mat(mat_file):
    h5py, np = _require_h5py()
    with h5py.File(mat_file, "r") as f:
        missing = [key for key in ("G", "x", "y", "z") if key not in f]
        if missing:
            raise ValueError(f".mat file is missing required variables: {missing}")
        x = np.array(f["x"], dtype=float).reshape(-1)
        y = np.array(f["y"], dtype=float).reshape(-1)
        z = np.array(f["z"], dtype=float).reshape(-1)
        g_raw = np.array(f["G"], dtype=float)
    if g_raw.shape == (len(z), len(y), len(x)):
        g_xyz = np.transpose(g_raw, (2, 1, 0))
        orientation = "G[z,y,x] -> table[x,y,z]"
    elif g_raw.shape == (len(x), len(y), len(z)):
        g_xyz = g_raw
        orientation = "G[x,y,z]"
    else:
        raise ValueError(
            f"Unexpected G shape {list(g_raw.shape)} for x/y/z lengths "
            f"{len(x)}/{len(y)}/{len(z)}"
        )
    return x, y, z, g_xyz, orientation


def _finite_summary(arr):
    finite_vals = []
    for raw in arr.reshape(-1):
        val = float(raw)
        if math.isfinite(val):
            finite_vals.append(val)
    return {
        "shape": [int(v) for v in arr.shape],
        "min": min(finite_vals) if finite_vals else None,
        "max": max(finite_vals) if finite_vals else None,
        "mean": sum(finite_vals) / len(finite_vals) if finite_vals else None,
    }


def inspect_mat(mat_file):
    full = _safe_input_path(mat_file, (".mat",))
    x, y, z, g_xyz, orientation = _read_generation_mat(full)
    return {
        "mat_file": full,
        "size_bytes": os.path.getsize(full),
        "variables": ["G", "x", "y", "z"],
        "orientation": orientation,
        "x_m": {"points": len(x), "min": float(x.min()), "max": float(x.max())},
        "y_m": {"points": len(y), "min": float(y.min()), "max": float(y.max())},
        "z_m": {"points": len(z), "min": float(z.min()), "max": float(z.max())},
        "G": _finite_summary(g_xyz),
        "table_rows": int(g_xyz.size),
    }


def prepare_table(mat_file, run_name, scale=1.0):
    full = _safe_input_path(mat_file, (".mat",))
    run_dir = _run_dir(run_name)
    os.makedirs(run_dir, exist_ok=True)
    safe_mat = os.path.join(run_dir, "generation_source.mat")
    if os.path.abspath(full) != os.path.abspath(safe_mat):
        shutil.copy2(full, safe_mat)
    x, y, z, g_xyz, orientation = _read_generation_mat(safe_mat)
    table = os.path.join(run_dir, "generation_m.txt")
    min_g = None
    max_g = None
    with open(table, "w", newline="", encoding="utf-8") as f:
        f.write("% x y z G in SI units\n")
        writer = csv.writer(f, delimiter=" ")
        for i, xv in enumerate(x):
            for j, yv in enumerate(y):
                for k, zv in enumerate(z):
                    val = float(g_xyz[i, j, k]) * float(scale)
                    min_g = val if min_g is None else min(min_g, val)
                    max_g = val if max_g is None else max(max_g, val)
                    writer.writerow([f"{xv:.12e}", f"{yv:.12e}", f"{zv:.12e}", f"{val:.12e}"])
    report = {
        "run_name": _safe_run_name(run_name),
        "run_dir": run_dir,
        "source_mat_original": full,
        "source_mat_safe_copy": safe_mat,
        "generation_table": table,
        "scale": float(scale),
        "coordinate_unit": "m",
        "orientation": orientation,
        "x_m": {"points": len(x), "min": float(x.min()), "max": float(x.max())},
        "y_m": {"points": len(y), "min": float(y.min()), "max": float(y.max())},
        "z_m": {"points": len(z), "min": float(z.min()), "max": float(z.max())},
        "G": _finite_summary(g_xyz),
        "G_scaled_min": min_g,
        "G_scaled_max": max_g,
        "table_rows": int(g_xyz.size),
    }
    _write_json(os.path.join(run_dir, "generation_report.json"), report)
    params_path = os.path.join(run_dir, "semiconductor_params.json")
    if not os.path.exists(params_path):
        _write_json(params_path, DEFAULT_PARAMS)
    return report


def _load_params(run_name):
    params = dict(DEFAULT_PARAMS)
    saved = _load_json(_json_path(run_name, "semiconductor_params.json"), {})
    if saved:
        params.update(saved)
    return params


def set_params(args):
    run_name = args["run_name"]
    run_dir = _run_dir(run_name)
    os.makedirs(run_dir, exist_ok=True)
    params = _load_params(run_name)
    for key, value in args.items():
        if key != "run_name" and value is not None:
            params[key] = value
    _write_json(os.path.join(run_dir, "semiconductor_params.json"), params)
    return {
        "run_name": _safe_run_name(run_name),
        "params_file": os.path.join(run_dir, "semiconductor_params.json"),
        "params": params,
    }


def _java_string(path):
    return os.path.abspath(path).replace("\\", "/")


def _fmt_double(value):
    return f"{float(value):.12e}"


def _render_template(run_name, run_solve, generation_table=None):
    run_dir = _run_dir(run_name)
    report = _load_json(os.path.join(run_dir, "generation_report.json"))
    if not report:
        raise FileNotFoundError("generation_report.json not found; call prepare_comsol_generation_table first")
    params = _load_params(run_name)
    table = generation_table or report["generation_table"]
    table = _safe_input_path(table, (".txt", ".csv")) if os.path.isabs(table) else os.path.join(run_dir, table)
    if not os.path.isfile(table):
        raise FileNotFoundError(table)
    x_min = float(params.get("geometry_x_min_m") or report["x_m"]["min"])
    x_max = float(params.get("geometry_x_max_m") or report["x_m"]["max"])
    y_min = float(params.get("geometry_y_min_m") or report["y_m"]["min"])
    y_max = float(params.get("geometry_y_max_m") or report["y_m"]["max"])
    z_min = float(params.get("geometry_z_min_m") or report["z_m"]["min"])
    z_max = float(params.get("geometry_z_max_m") or report["z_m"]["max"])
    voltages = [float(v) for v in params["voltages_V"]]
    light_scales = [float(v) for v in params["light_scales"]]
    light_labels = ["dark" if abs(v) < 1e-30 else f"light_{v:g}" for v in light_scales]
    contact_type = str(params.get("contact_type", "schottky")).lower()
    if contact_type == "ohmic":
        left_contact_model = '    model.component("comp1").physics("semi").feature("mc_left").set("ContactType", "ohmic");'
        right_contact_model = '    model.component("comp1").physics("semi").feature("mc_right").set("ContactType", "ohmic");'
    elif contact_type == "schottky":
        left_contact_model = "\n".join([
            '    model.component("comp1").physics("semi").feature("mc_left").set("ContactType", "Schottky");',
            '    model.component("comp1").physics("semi").feature("mc_left").set("SpecifyBarrierHeight", "userdef");',
            '    model.component("comp1").physics("semi").feature("mc_left").set("Phi_B", "contactBarrier_eV");',
        ])
        right_contact_model = "\n".join([
            '    model.component("comp1").physics("semi").feature("mc_right").set("ContactType", "Schottky");',
            '    model.component("comp1").physics("semi").feature("mc_right").set("SpecifyBarrierHeight", "userdef");',
            '    model.component("comp1").physics("semi").feature("mc_right").set("Phi_B", "contactBarrier_eV");',
        ])
    else:
        raise ValueError("contact_type must be 'schottky' or 'ohmic'")
    replacements = {
        "CLASS_NAME": "ComsolSemiconductorIvModel",
        "OUT_DIR": _java_string(run_dir),
        "GENERATION_TABLE": _java_string(table),
        "RUN_SOLVE": "true" if run_solve else "false",
        "MODEL_LABEL": "comsol_semiconductor_iv.mph",
        "TEMPERATURE_K": _fmt_double(params["temperature_K"]),
        "X_MIN": _fmt_double(x_min),
        "X_MAX": _fmt_double(x_max),
        "X_SPAN": _fmt_double(max(x_max - x_min, 1e-9)),
        "Y_MIN": _fmt_double(y_min),
        "Y_MAX": _fmt_double(y_max),
        "Y_SPAN": _fmt_double(max(y_max - y_min, 1e-9)),
        "Z_MIN": _fmt_double(z_min),
        "Z_MAX": _fmt_double(z_max),
        "Z_SPAN": _fmt_double(max(z_max - z_min, 1e-9)),
        "DONOR_DENSITY": _fmt_double(params["donor_density_m3"]),
        "ACCEPTOR_DENSITY": _fmt_double(params["acceptor_density_m3"]),
        "ELECTRON_MOBILITY": _fmt_double(params["electron_mobility_m2_Vs"]),
        "HOLE_MOBILITY": _fmt_double(params["hole_mobility_m2_Vs"]),
        "BANDGAP_V": _fmt_double(params.get("bandgap_V", 0.66)),
        "ELECTRON_AFFINITY_V": _fmt_double(params.get("electron_affinity_V", 4.0)),
        "RELATIVE_PERMITTIVITY": _fmt_double(params.get("relative_permittivity", 16.2)),
        "CONDUCTION_BAND_DENSITY": _fmt_double(params.get("conduction_band_density_m3", 1.04e25)),
        "VALENCE_BAND_DENSITY": _fmt_double(params.get("valence_band_density_m3", 6.0e24)),
        "ELECTRON_LIFETIME": _fmt_double(params["electron_lifetime_s"]),
        "HOLE_LIFETIME": _fmt_double(params["hole_lifetime_s"]),
        "CONTACT_BARRIER_EV": _fmt_double(params.get("contact_barrier_eV", 0.0)),
        "MESH_SIZE": str(int(params["mesh_size"])),
        "USE_PARAMETRIC_SWEEP": "true" if params.get("use_parametric_sweep") else "false",
        "VOLTAGES": ", ".join(_fmt_double(v) for v in voltages),
        "LIGHT_SCALES": ", ".join(_fmt_double(v) for v in light_scales),
        "LIGHT_LABELS": ", ".join(json.dumps(label) for label in light_labels),
        "LEFT_CONTACT_MODEL": left_contact_model,
        "RIGHT_CONTACT_MODEL": right_contact_model,
    }
    with open(TEMPLATE_FILE, "r", encoding="utf-8") as f:
        text = f.read()
    for key, value in replacements.items():
        text = text.replace("{{" + key + "}}", value)
    java_path = os.path.join(run_dir, "ComsolSemiconductorIvModel.java")
    with open(java_path, "w", encoding="utf-8") as f:
        f.write(text)
    _write_json(os.path.join(run_dir, "build_manifest.json"), {
        "run_name": _safe_run_name(run_name),
        "java_file": java_path,
        "class_file": os.path.join(run_dir, "ComsolSemiconductorIvModel.class"),
        "model_file": os.path.join(run_dir, "model.mph"),
        "generation_table": table,
        "run_solve": run_solve,
        "params": params,
        "parameter_warning": params["parameter_warning"],
        "geometry_used_m": {
            "x_min": x_min,
            "x_max": x_max,
            "y_min": y_min,
            "y_max": y_max,
            "z_min": z_min,
            "z_max": z_max,
            "source_note": params.get("geometry_source_note"),
        },
        "generation_coupling_status": (
            "generation_m.txt is imported as COMSOL interpolation function Gint, "
            "and COMSOL 6.4 GUI export confirmed the Semiconductor feature "
            "UDGeneration with Gn/Gp = lightScale*Gint(x,y,z)."
        ),
        "barrier_coupling_status": (
            "COMSOL 6.4 GUI export confirmed MetalContact properties "
            "ContactType=Schottky, SpecifyBarrierHeight=userdef, and "
            "Phi_B=contactBarrier_eV for barrier sweeps."
        ),
    })
    return java_path


def _run_process(cmd, cwd, timeout_sec):
    proc = subprocess.run(
        cmd,
        cwd=cwd,
        text=True,
        encoding="utf-8",
        errors="replace",
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        timeout=timeout_sec,
    )
    return {
        "command": cmd,
        "returncode": proc.returncode,
        "stdout": proc.stdout,
        "stderr": proc.stderr,
    }


def _write_log(path, compile_result=None, batch_result=None):
    with open(path, "w", encoding="utf-8") as f:
        for title, result in (("COMPILE", compile_result), ("BATCH", batch_result)):
            if not result:
                continue
            f.write(f"===== {title} =====\n")
            f.write("COMMAND: " + " ".join(result["command"]) + "\n")
            f.write("RETURNCODE: " + str(result["returncode"]) + "\n")
            f.write("STDOUT:\n" + result["stdout"] + "\n")
            f.write("STDERR:\n" + result["stderr"] + "\n")


def _comsol_result_ok(result):
    if result is None or result["returncode"] != 0:
        return False
    text = (result.get("stdout") or "") + "\n" + (result.get("stderr") or "")
    failure_markers = [
        "/*****",
        "Error:",
        "Exception",
        "Compilation failed",
        "运行 Java 类时出错",
        "���� Java ��ʱ������",
    ]
    return not any(marker in text for marker in failure_markers)


def build_model(run_name, generation_table=None, geometry_source="generation_bounds", run_solve=False):
    if geometry_source != "generation_bounds":
        raise NotImplementedError("geometry_source='lumerical_fsp' is reserved for a later read-only FDTD geometry bridge")
    run_dir = _run_dir(run_name)
    java_path = _render_template(run_name, run_solve=run_solve, generation_table=generation_table)
    compile_result = _run_process([COMSOL_COMPILE, java_path], run_dir, 180)
    batch_result = None
    if compile_result["returncode"] == 0:
        class_file = os.path.join(run_dir, "ComsolSemiconductorIvModel.class")
        batch_result = _run_process([COMSOL_BATCH, "-inputfile", class_file], run_dir, 600 if run_solve else 240)
    log_path = os.path.join(run_dir, "comsol_run.log" if run_solve else "comsol_build.log")
    _write_log(log_path, compile_result, batch_result)
    ok = _comsol_result_ok(compile_result) and _comsol_result_ok(batch_result)
    result = {
        "ok": ok,
        "run_name": _safe_run_name(run_name),
        "run_dir": run_dir,
        "java_file": java_path,
        "class_file": os.path.join(run_dir, "ComsolSemiconductorIvModel.class"),
        "model_file": os.path.join(run_dir, "model.mph"),
        "log_file": log_path,
        "compile_returncode": compile_result["returncode"],
        "batch_returncode": batch_result["returncode"] if batch_result else None,
        "stdout_tail": (batch_result["stdout"] if batch_result else compile_result["stdout"])[-4000:],
        "stderr_tail": (batch_result["stderr"] if batch_result else compile_result["stderr"])[-4000:],
        "generation_coupling_status": (
            "Gint interpolation table prepared and connected through Semiconductor "
            "UDGeneration Gn/Gp = lightScale*Gint(x,y,z)."
        ),
        "barrier_coupling_status": (
            "Metal contacts are configured as Schottky contacts with user-defined "
            "Phi_B = contactBarrier_eV."
        ),
    }
    _write_json(os.path.join(run_dir, "last_build_result.json"), result)
    return result


def _parse_iv_lines(text):
    rows = []
    for line in text.splitlines():
        if not line.startswith("IV_RESULT,"):
            continue
        _, label, light, voltage, current = line.split(",", 4)
        rows.append({
            "case": label,
            "lightScale": float(light),
            "Vbias_V": float(voltage),
            "current_A": float(current) if current.lower() != "nan" else math.nan,
        })
    return rows


def _finite_current_rows(rows):
    return [
        row for row in rows
        if math.isfinite(float(row.get("current_A", math.nan)))
    ]


def _write_iv_outputs(run_name, rows):
    run_dir = _run_dir(run_name)
    grouped = {}
    for row in rows:
        grouped.setdefault(row["case"], []).append(row)
    for case, case_rows in grouped.items():
        fname = "dark_iv.csv" if case == "dark" else f"{case.replace('.', 'p').replace('-', 'm')}_iv.csv"
        path = os.path.join(run_dir, fname)
        with open(path, "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=["case", "lightScale", "Vbias_V", "current_A"])
            writer.writeheader()
            writer.writerows(case_rows)
    finite_rows = _finite_current_rows(rows)
    summary = {
        "run_name": _safe_run_name(run_name),
        "rows": rows,
        "cases": sorted(grouped.keys()),
        "status": (
            "success" if rows and len(finite_rows) == len(rows)
            else "partial_failure" if finite_rows
            else "no_finite_iv_currents" if rows
            else "no_iv_rows_found"
        ),
        "finite_points": len(finite_rows),
        "total_points": len(rows),
    }
    dark = grouped.get("dark", [])
    for case, case_rows in grouped.items():
        currents = [r["current_A"] for r in case_rows if math.isfinite(r["current_A"])]
        summary[case] = {
            "points": len(case_rows),
            "current_min_A": min(currents) if currents else None,
            "current_max_A": max(currents) if currents else None,
        }
    if dark:
        dark_by_v = {r["Vbias_V"]: r["current_A"] for r in dark}
        for case, case_rows in grouped.items():
            if case == "dark":
                continue
            photo = []
            for row in case_rows:
                if row["Vbias_V"] in dark_by_v:
                    photo.append({
                        "Vbias_V": row["Vbias_V"],
                        "photocurrent_A": row["current_A"] - dark_by_v[row["Vbias_V"]],
                    })
            summary[f"{case}_minus_dark"] = photo
    _write_json(os.path.join(run_dir, "iv_summary.json"), summary)
    return summary


def _rows_to_iv_payload(rows, barrier_eV, voltages, light_scale, notes, converged):
    by_case = {}
    for row in rows:
        by_case.setdefault(row["case"], {})[float(row["Vbias_V"])] = float(row["current_A"])
    dark_by_v = by_case.get("dark", {})
    light_label = f"light_{light_scale:g}"
    light_by_v = by_case.get(light_label, {})
    if not light_by_v:
        for case, values in by_case.items():
            if case != "dark":
                light_by_v = values
                break
    v_list = [float(v) for v in voltages]
    dark = [dark_by_v.get(v, math.nan) for v in v_list]
    light = [light_by_v.get(v, math.nan) for v in v_list]
    photo = [
        (li - di) if math.isfinite(li) and math.isfinite(di) else math.nan
        for di, li in zip(dark, light)
    ]
    return {
        "barrier_eV": float(barrier_eV),
        "V": v_list,
        "I_dark": dark,
        "I_light": light,
        "I_photo": photo,
        "lightScale": float(light_scale),
        "converged": 1 if converged and _finite_current_rows(rows) else 0,
        "notes": notes,
    }


def _export_barrier_payloads(run_name, barrier_payloads):
    run_dir = _ensure_run_layout(run_name)
    mat_dir = os.path.join(run_dir, "mat")
    mat_files = []
    formats = []
    for payload in barrier_payloads:
        token = _barrier_token(payload["barrier_eV"])
        mat_path = os.path.join(mat_dir, f"iv_barrier_{token}.mat")
        written = _write_mat_file(mat_path, payload)
        mat_files.append(written["path"])
        formats.append(written)

    summary_payload = {
        "barrier_eV": [p["barrier_eV"] for p in barrier_payloads],
        "V": barrier_payloads[0]["V"] if barrier_payloads else [],
        "I_dark": [p["I_dark"] for p in barrier_payloads],
        "I_light": [p["I_light"] for p in barrier_payloads],
        "I_photo": [p["I_photo"] for p in barrier_payloads],
        "lightScale": barrier_payloads[0]["lightScale"] if barrier_payloads else math.nan,
        "converged": [p["converged"] for p in barrier_payloads],
        "notes": "Rows are ordered by barrier_eV. Per-barrier files contain the same fields for one barrier.",
    }
    summary_written = _write_mat_file(os.path.join(mat_dir, "barrier_sweep_summary.mat"), summary_payload)
    manifest = {
        "run_name": _safe_run_name(run_name),
        "run_dir": run_dir,
        "mat_dir": mat_dir,
        "summary_mat": summary_written["path"],
        "per_barrier_mat": mat_files,
        "writers": formats + [summary_written],
        "status": "success" if barrier_payloads else "no_barrier_payloads",
    }
    _write_json(os.path.join(run_dir, "mat_export_manifest.json"), manifest)
    return manifest


def export_iv_mat(run_name):
    run_dir = _ensure_run_layout(run_name)
    sweep = _load_json(os.path.join(run_dir, "barrier_sweep_summary.json"))
    if sweep and sweep.get("barriers"):
        return _export_barrier_payloads(run_name, sweep["barriers"])

    summary = _load_json(os.path.join(run_dir, "iv_summary.json"))
    if not summary:
        raise FileNotFoundError("No iv_summary.json or barrier_sweep_summary.json found for this run")
    params = _load_params(run_name)
    voltages = [float(v) for v in params.get("voltages_V", DEFAULT_PARAMS["voltages_V"])]
    light_scales = [float(v) for v in params.get("light_scales", [0.0, 2e-4]) if abs(float(v)) > 1e-30]
    light_scale = light_scales[0] if light_scales else 0.0
    payload = _rows_to_iv_payload(
        summary.get("rows", []),
        float(params.get("contact_barrier_eV", 0.0)),
        voltages,
        light_scale,
        "Exported from iv_summary.json. This may be a single-barrier run.",
        summary.get("status") == "success",
    )
    return _export_barrier_payloads(run_name, [payload])


def plot_iv_mat(run_name):
    run_dir = _ensure_run_layout(run_name)
    summary_mat = os.path.join(run_dir, "mat", "barrier_sweep_summary.mat")
    if not os.path.isfile(summary_mat):
        export_iv_mat(run_name)
    figures_dir = os.path.join(run_dir, "figures")
    result = _run_process([sys.executable, PLOT_SCRIPT, summary_mat, figures_dir], run_dir, 180)
    log_path = os.path.join(run_dir, "logs", "plot_barrier_sweep_iv.log")
    _write_log(log_path, batch_result=result)
    ok = result["returncode"] == 0
    payload = {
        "ok": ok,
        "run_name": _safe_run_name(run_name),
        "summary_mat": summary_mat,
        "figures_dir": figures_dir,
        "log_file": log_path,
        "stdout_tail": result["stdout"][-4000:],
        "stderr_tail": result["stderr"][-4000:],
    }
    _write_json(os.path.join(run_dir, "plot_manifest.json"), payload)
    return payload


def run_barrier_sweep(run_name, barrier_heights_eV=None, voltages_V=None, light_scale=2e-4):
    run_dir = _ensure_run_layout(run_name)
    barriers = [float(v) for v in (barrier_heights_eV or DEFAULT_BARRIER_HEIGHTS_EV)]
    voltages = [float(v) for v in (voltages_V or DEFAULT_SWEEP_VOLTAGES_V)]
    light_scale = float(light_scale)
    if not barriers:
        raise ValueError("barrier_heights_eV must contain at least one value")
    if not voltages:
        raise ValueError("voltages_V must contain at least one value")

    original_params = _load_params(run_name)
    barrier_payloads = []
    run_results = []
    for barrier in barriers:
        set_params({
            "run_name": run_name,
            "contact_barrier_eV": barrier,
            "voltages_V": voltages,
            "light_scales": [0.0, light_scale],
        })
        result = run_iv(run_name)
        summary = result.get("iv_summary", {})
        rows = summary.get("rows", [])
        converged = (
            bool(result.get("ok"))
            and summary.get("status") == "success"
            and bool(_finite_current_rows(rows))
        )
        notes = (
            "COMSOL barrier sweep point. Gint/barrier physical coupling depends on "
            "the current Java template status recorded in build_manifest.json."
        )
        payload = _rows_to_iv_payload(rows, barrier, voltages, light_scale, notes, converged)
        barrier_payloads.append(payload)
        run_results.append({
            "barrier_eV": barrier,
            "converged": converged,
            "rows": rows,
            "build_ok": result.get("ok"),
            "log_file": result.get("log_file"),
        })
        src_log = os.path.join(run_dir, "comsol_run.log")
        if os.path.exists(src_log):
            dst_log = os.path.join(run_dir, "logs", f"comsol_barrier_{_barrier_token(barrier)}.log")
            shutil.copy2(src_log, dst_log)

    mat_manifest = _export_barrier_payloads(run_name, barrier_payloads)
    sweep_summary = {
        "run_name": _safe_run_name(run_name),
        "run_dir": run_dir,
        "barrier_heights_eV": barriers,
        "voltages_V": voltages,
        "light_scale": light_scale,
        "barriers": barrier_payloads,
        "run_results": run_results,
        "mat_manifest": mat_manifest,
        "original_params_before_sweep": original_params,
        "generation_coupling_status": (
            "Gint is imported and connected through Semiconductor UDGeneration "
            "Gn/Gp = lightScale*Gint(x,y,z), confirmed from COMSOL 6.4 GUI Java export."
        ),
        "barrier_coupling_status": (
            "MetalContact barrier sweep uses ContactType=Schottky, "
            "SpecifyBarrierHeight=userdef, and Phi_B=contactBarrier_eV, confirmed "
            "from COMSOL 6.4 GUI Java export."
        ),
        "selection_rule": (
            "Recommended barrier should avoid abnormal dark current, keep positive "
            "photocurrent, produce smooth IV curves, and converge reliably."
        ),
    }
    _write_json(os.path.join(run_dir, "barrier_sweep_summary.json"), sweep_summary)
    return sweep_summary


def run_iv(run_name):
    result = build_model(run_name, run_solve=True)
    run_dir = _run_dir(run_name)
    rows = []
    log_text = ""
    log_path = os.path.join(run_dir, "comsol_run.log")
    if os.path.exists(log_path):
        with open(log_path, "r", encoding="utf-8", errors="replace") as f:
            log_text = f.read()
    rows = _parse_iv_lines(log_text)
    summary = _write_iv_outputs(run_name, rows)
    result["iv_summary"] = summary
    _write_json(os.path.join(run_dir, "last_run_result.json"), result)
    return result


def get_summary(run_name):
    run_dir = _run_dir(run_name)
    sweep_summary = _load_json(os.path.join(run_dir, "barrier_sweep_summary.json"))
    if sweep_summary is not None:
        sweep_summary["run_dir"] = run_dir
        sweep_summary["mat_export_manifest"] = _load_json(os.path.join(run_dir, "mat_export_manifest.json"), {})
        sweep_summary["plot_manifest"] = _load_json(os.path.join(run_dir, "plot_manifest.json"), {})
        return sweep_summary
    summary = _load_json(os.path.join(run_dir, "iv_summary.json"))
    if summary is None:
        return {
            "run_name": _safe_run_name(run_name),
            "run_dir": run_dir,
            "status": "no_iv_summary",
            "last_build_result": _load_json(os.path.join(run_dir, "last_build_result.json"), {}),
            "last_run_result": _load_json(os.path.join(run_dir, "last_run_result.json"), {}),
        }
    summary["run_dir"] = run_dir
    return summary


def handle_tool_call(name, args):
    global _comsol_approved
    if name == "inspect_generation_file":
        return True, json.dumps(inspect_mat(args["mat_file"]), indent=2)
    if name == "prepare_comsol_generation_table":
        return True, json.dumps(
            prepare_table(args["mat_file"], args["run_name"], args.get("scale", 1.0)),
            indent=2,
        )
    if name == "set_comsol_semiconductor_params":
        return True, json.dumps(set_params(args), indent=2)
    if name == "build_comsol_semiconductor_model":
        return True, json.dumps(
            build_model(
                args["run_name"],
                generation_table=args.get("generation_table"),
                geometry_source=args.get("geometry_source", "generation_bounds"),
                run_solve=False,
            ),
            indent=2,
        )
    if name == "request_comsol_simulation_approval":
        _comsol_approved = bool(args.get("confirm"))
        if _comsol_approved:
            return True, "COMSOL simulation approved for this MCP process."
        return True, "COMSOL simulation approval cancelled."
    if name == "run_comsol_iv":
        if not _comsol_approved:
            return True, (
                "** COMSOL simulation requires approval **\n\n"
                "This will run COMSOL Semiconductor stationary IV solves.\n"
                "Call request_comsol_simulation_approval(confirm=true) first."
            )
        return True, json.dumps(run_iv(args["run_name"]), indent=2)
    if name == "run_comsol_barrier_sweep":
        if not _comsol_approved:
            return True, (
                "** COMSOL simulation requires approval **\n\n"
                "This will run COMSOL Semiconductor stationary IV solves for multiple "
                "contact barrier heights.\n"
                "Call request_comsol_simulation_approval(confirm=true) first."
            )
        return True, json.dumps(
            run_barrier_sweep(
                args["run_name"],
                barrier_heights_eV=args.get("barrier_heights_eV"),
                voltages_V=args.get("voltages_V"),
                light_scale=args.get("light_scale", 2e-4),
            ),
            indent=2,
        )
    if name == "export_comsol_iv_mat":
        return True, json.dumps(export_iv_mat(args["run_name"]), indent=2)
    if name == "plot_comsol_iv_mat":
        return True, json.dumps(plot_iv_mat(args["run_name"]), indent=2)
    if name == "get_comsol_result_summary":
        return True, json.dumps(get_summary(args["run_name"]), indent=2)
    return False, f"Unknown tool: {name}"


def main():
    log("COMSOL MCP Server starting...")
    log(f"COMSOL compile: {COMSOL_COMPILE}")
    log(f"COMSOL batch: {COMSOL_BATCH}")
    log(f"Available tools: {[tool['name'] for tool in TOOLS]}")
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
            method = msg.get("method")
            id_ = msg.get("id")
            params = msg.get("params", {})
            if method == "initialize":
                send_response(id_, {
                    "protocolVersion": "2024-11-05",
                    "capabilities": {"tools": {}},
                    "serverInfo": {"name": "comsol-mcp", "version": "0.1.0"},
                })
            elif method == "notifications/initialized":
                pass
            elif method == "tools/list":
                send_response(id_, {"tools": TOOLS})
            elif method == "tools/call":
                tname = params.get("name", "")
                targs = params.get("arguments", {})
                log(f"Tool call: {tname}({json.dumps(targs, default=str)[:200]})")
                ok, result = handle_tool_call(tname, targs)
                if ok:
                    send_response(id_, {"content": [{"type": "text", "text": result}]})
                else:
                    send_error(id_, -32000, result)
            else:
                send_error(id_, -32601, f"Method not found: {method}")
        except Exception as exc:
            log(traceback.format_exc())
            send_error(msg.get("id") if "msg" in locals() else None, -32000, f"{type(exc).__name__}: {exc}")
    log("Server shutting down.")


if __name__ == "__main__":
    main()
