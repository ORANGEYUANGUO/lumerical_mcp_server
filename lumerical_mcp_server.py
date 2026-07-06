# lumerical_mcp_server.py -- MCP Server for Ansys Lumerical 2025 R1

# Ge photodetector FDTD + CHARGE + MODE workflow

# Pure Python stdlib, no external dependencies

#

# Usage:

#   $env:PYTHONPATH="E:\software\ANSYS Inc\v251\Lumerical\api\python"

#   python lumerical_mcp_server.py



import sys

import os

import json

import traceback

import io

import math

import re



# ---------------------------------------------------------------------------

# lumapi setup

# ---------------------------------------------------------------------------

LUMAPI_PYTHON = r"E:\software\ANSYS Inc\v251\Lumerical\api\python"

if LUMAPI_PYTHON not in sys.path:

    sys.path.insert(0, LUMAPI_PYTHON)



import lumapi

from mcp_tools.comsol_bridge import (
    COMSOL_GENERATION_TOOL_NAMES,
    COMSOL_GENERATION_TOOLS,
    extract_generation_from_session,
    write_comsol_interpolation_table,
)
from mcp_tools.pecvd_msm_tools import (
    PECVD_MSM_TOOL_NAMES,
    PECVD_MSM_TOOLS,
    handle_pecvd_msm_tool,
)



# ---------------------------------------------------------------------------

# JSON-RPC 2.0 handler

# ---------------------------------------------------------------------------

def log(msg):

    """Write to stderr (not mixed with stdout JSON-RPC)."""

    print(f"[lumerical-mcp] {msg}", file=sys.stderr, flush=True)



def send_response(id_, result):

    """Send JSON-RPC success response."""

    resp = {"jsonrpc": "2.0", "id": id_, "result": result}

    sys.stdout.write(json.dumps(resp) + "\n")

    sys.stdout.flush()



def send_error(id_, code, message):

    """Send JSON-RPC error response."""

    resp = {"jsonrpc": "2.0", "id": id_, "error": {"code": code, "message": message}}

    sys.stdout.write(json.dumps(resp) + "\n")

    sys.stdout.flush()



# ---------------------------------------------------------------------------

# Session manager (single session)

# ---------------------------------------------------------------------------

class SessionManager:

    def __init__(self):

        self.session = None

        self.solver_type = None  # "FDTD", "DEVICE", "MODE"



    def open(self, solver_type):

        if self.session is not None:

            return False, f"Solver already open: {self.solver_type}. Close it first."

        try:

            cls = getattr(lumapi, solver_type)

            self.session = cls()

            self.solver_type = solver_type

            log(f"Opened {solver_type} solver")

            return True, f"Opened {solver_type}"

        except Exception as e:

            return False, str(e)



    def close(self):

        if self.session is None:

            return False, "No solver open."

        try:

            self.session.close()

            log(f"Closed {self.solver_type} solver")

        except Exception as e:

            log(f"Close warning: {e}")

        self.session = None

        self.solver_type = None

        return True, "Solver closed."



    def require(self, solver_type=None):

        """Return (ok, msg, session_obj). solver_type=None means any."""

        if self.session is None:

            return False, "No solver open. Use open_solver first.", None

        if solver_type and self.solver_type != solver_type:

            return False, f"Wrong solver: {self.solver_type} (need {solver_type})", None

        return True, None, self.session



_last_result = None  # cache for export_data



sessions = SessionManager()


_sim_approved = False  # Simulation approval flag (resets per session)

OUTPUT_DIR = r"E:\Ph.D_Folder\PECVD-Ge\02_simulations"  # Default output directory for all simulation data

SIMULATION_ROOT = OUTPUT_DIR


def _is_under_dir(path, root):
    path = os.path.abspath(path)
    root = os.path.abspath(root)
    return path == root or path.startswith(root + os.sep)


def _safe_output_path(filename, allowed_exts=None):
    """把写入文件限制在 OUTPUT_DIR 下，避免路径穿越。"""
    name = os.path.basename(str(filename))
    if not name:
        raise ValueError("filename is empty")
    ext = os.path.splitext(name)[1].lower()
    if allowed_exts and ext not in allowed_exts:
        raise ValueError(f"extension {ext} is not allowed")
    path = os.path.abspath(os.path.join(OUTPUT_DIR, name))
    if not _is_under_dir(path, OUTPUT_DIR):
        raise ValueError("output path escapes OUTPUT_DIR")
    return path


def _safe_load_path(filename):
    """加载项目只允许 simulation 根目录内的 Lumerical 工程文件。"""
    raw = str(filename)
    path = raw if os.path.isabs(raw) else os.path.join(OUTPUT_DIR, raw)
    path = os.path.abspath(path)
    if not _is_under_dir(path, SIMULATION_ROOT):
        raise ValueError("project path must stay under simulation root")
    if os.path.splitext(path)[1].lower() not in (".fsp", ".ldev", ".lms"):
        raise ValueError("unsupported project extension")
    return path


def _script_requests_simulation(script):
    """拦截 raw eval_script 绕过审批运行仿真的情况。"""
    text = str(script).lower()
    patterns = [
        r"(^|[^a-z0-9_])run\s*(;|\()",
        r"(^|[^a-z0-9_])findmodes\s*(;|\()",
        r"(^|[^a-z0-9_])runanalysis\s*(;|\()",
    ]
    return any(re.search(pattern, text) for pattern in patterns)


# ---------------------------------------------------------------------------
# Result inspection helpers
# ---------------------------------------------------------------------------

def _clean_scalar(value):
    """Convert lumapi/numpy scalar-like values to JSON-safe Python values."""
    if hasattr(value, "item"):
        try:
            value = value.item()
        except Exception:
            pass
    if isinstance(value, complex):
        if abs(value.imag) < 1e-15:
            return float(value.real)
        return {"real": float(value.real), "imag": float(value.imag)}
    if isinstance(value, float):
        if math.isnan(value) or math.isinf(value):
            return str(value)
        return value
    if isinstance(value, (str, int, bool)) or value is None:
        return value
    return str(value)


def _array_shape(value):
    if hasattr(value, "shape"):
        try:
            return list(value.shape)
        except Exception:
            pass
    if isinstance(value, (list, tuple)):
        shape = []
        cur = value
        while isinstance(cur, (list, tuple)):
            shape.append(len(cur))
            cur = cur[0] if cur else []
        return shape
    return []


def _iter_values(value):
    """Yield scalar values from array/list-like results without importing numpy."""
    if hasattr(value, "flat"):
        try:
            for item in value.flat:
                yield item
            return
        except Exception:
            pass
    if isinstance(value, (list, tuple)):
        for item in value:
            yield from _iter_values(item)
    else:
        yield value


def _numeric_summary(value, max_samples=5):
    vals = []
    count = 0
    min_v = None
    max_v = None
    for raw in _iter_values(value):
        scalar = _clean_scalar(raw)
        if isinstance(scalar, dict):
            num = math.hypot(scalar["real"], scalar["imag"])
        elif isinstance(scalar, (int, float)):
            num = float(scalar)
        else:
            continue
        if math.isnan(num) or math.isinf(num):
            continue
        if len(vals) < max_samples:
            vals.append(scalar)
        min_v = num if min_v is None else min(min_v, num)
        max_v = num if max_v is None else max(max_v, num)
        count += 1
    return {
        "shape": _array_shape(value),
        "numeric_count": count,
        "min_abs_or_value": min_v,
        "max_abs_or_value": max_v,
        "samples": vals
    }


def _get_obj_prop(obj, prop):
    try:
        return _clean_scalar(getattr(obj, prop))
    except Exception:
        return None


def _object_summary(obj):
    typ = _get_obj_prop(obj, "type")
    props = ["name", "type", "enabled"]
    if typ == "Rectangle":
        props += ["material", "x min", "x max", "x span", "y", "y min", "y max",
                  "y span", "z min", "z max", "z span", "mesh order"]
    elif typ == "DFTMonitor":
        props += ["monitor type", "x min", "x max", "x span", "y", "y min",
                  "y max", "y span", "z", "z min", "z max", "z span",
                  "frequency points", "wavelength center", "wavelength span",
                  "output power", "output Ex", "output Ey", "output Ez",
                  "output Hx", "output Hy", "output Hz"]
    elif typ == "Mesh":
        props += ["x min", "x max", "x span", "y", "y min", "y max", "y span",
                  "z min", "z max", "z span", "dx", "dy", "dz",
                  "override x mesh", "override y mesh", "override z mesh"]
    elif typ == "ModeSource":
        props += ["injection axis", "direction", "mode selection", "x", "y",
                  "y span", "z", "z span", "center wavelength",
                  "wavelength start", "wavelength stop", "selected mode number"]
    elif typ == "FDTD":
        props += ["dimension", "x min", "x max", "x span", "y", "y span", "z",
                  "z span", "simulation time", "mesh accuracy",
                  "background material", "x min bc", "x max bc", "y min bc",
                  "y max bc", "z min bc", "z max bc", "auto shutoff min",
                  "auto shutoff max"]
    return {p.replace(" ", "_"): _get_obj_prop(obj, p) for p in props}


def _list_result_names(ses, monitor_name):
    try:
        text = ses.getresult(monitor_name)
    except Exception:
        return []
    if not isinstance(text, str):
        return []
    names = []
    for raw in text.replace("\r", "\n").split("\n"):
        name = raw.strip()
        if name and name not in names:
            names.append(name)
    return names


def _get_result_dataset_summary(ses, object_name, result_name):
    data = ses.getresult(object_name, result_name)
    if isinstance(data, dict):
        out = {}
        for key, value in data.items():
            if key == "Lumerical_dataset":
                continue
            out[key] = _numeric_summary(value)
        return out
    return _numeric_summary(data)


def _as_float_vector(value):
    return [float(_clean_scalar(v)) for v in _iter_values(value)]


def _nested_get3(arr, i, j, k):
    return arr[i][j][k]


def _to_complex_scalar(value):
    """Unwrap lumapi/numpy singleton arrays and return a complex scalar."""
    while True:
        if hasattr(value, "flat"):
            try:
                value = next(iter(value.flat))
                continue
            except Exception:
                pass
        if isinstance(value, (list, tuple)):
            if not value:
                return 0j
            value = value[0]
            continue
        break
    value = _clean_scalar(value)
    if isinstance(value, dict):
        return complex(value["real"], value["imag"])
    return complex(value)


# ---------------------------------------------------------------------------

# Tool definitions

# ---------------------------------------------------------------------------

TOOLS = [

    # --- General ---

    {"name": "open_solver", "description": "Open a Lumerical solver session. Close existing solver first if any.",

     "inputSchema": {"type": "object", "properties": {"type": {"type": "string", "enum": ["FDTD", "DEVICE", "MODE"]}}, "required": ["type"]}},

    {"name": "close_solver", "description": "Close the current solver session.",

     "inputSchema": {"type": "object", "properties": {}}},

    {"name": "eval_script", "description": "Execute raw Lumerical script on the current solver.",

     "inputSchema": {"type": "object", "properties": {"script": {"type": "string"}}, "required": ["script"]}},

    {"name": "inspect_project", "description": "Inspect loaded project objects, geometry, sources, monitors, mesh overrides, and FDTD region without running a simulation.",

     "inputSchema": {"type": "object", "properties": {}}},

    {"name": "get_fdtd_run_summary", "description": "Read existing FDTD run status, timing, auto shutoff, memory, and source mode summary without running a simulation.",

     "inputSchema": {"type": "object", "properties": {"source_name": {"type": "string", "default": "src"}}, "required": []}},

    {"name": "get_monitor_result_summary", "description": "Summarize available data/results for a monitor. If result_name is set, summarize that result dataset.",

     "inputSchema": {"type": "object", "properties": {
         "monitor_name": {"type": "string"},
         "result_name": {"type": "string"}},
         "required": ["monitor_name"]}},

    {"name": "compute_x_power_profile", "description": "Compute x-direction power profile from a 3D field monitor using Sx=0.5*real(Ey*conj(Hz)-Ez*conj(Hy)).",

     "inputSchema": {"type": "object", "properties": {
         "monitor_name": {"type": "string", "default": "gen_rate"},
         "smooth_points": {"type": "integer", "default": 25},
         "sample_count": {"type": "integer", "default": 21}},
         "required": []}},



    # --- FDTD ---

    {"name": "set_param", "description": "Set a parameter/variable in the current solver.",

     "inputSchema": {"type": "object", "properties": {"name": {"type": "string"}, "value": {}}, "required": ["name", "value"]}},

    {"name": "get_param", "description": "Get a parameter/variable value from the current solver.",

     "inputSchema": {"type": "object", "properties": {"name": {"type": "string"}}, "required": ["name"]}},

    {"name": "add_rect", "description": "Add a rectangular structure.",

     "inputSchema": {"type": "object", "properties": {

         "name": {"type": "string"}, "x_min": {"type": "number"}, "x_max": {"type": "number"},

         "y": {"type": "number"}, "y_span": {"type": "number"}, "z_min": {"type": "number"},

         "z_max": {"type": "number"}, "material": {"type": "string"}, "mesh_order": {"type": "integer", "default": 2},

         "alpha": {"type": "number"}}, "required": ["name", "x_min", "x_max", "y", "y_span", "z_min", "z_max", "material"]}},

    {"name": "add_poly", "description": "Add a polygon structure. vertices is list of [x,y] pairs in meters.",

     "inputSchema": {"type": "object", "properties": {

         "name": {"type": "string"}, "vertices": {"type": "array"},

         "z_min": {"type": "number"}, "z_max": {"type": "number"},

         "material": {"type": "string"}, "mesh_order": {"type": "integer", "default": 2}},

         "required": ["name", "vertices", "z_min", "z_max", "material"]}},

    {"name": "add_fdtd_region", "description": "Set up the FDTD simulation region.",

     "inputSchema": {"type": "object", "properties": {

         "x_min": {"type": "number"}, "x_max": {"type": "number"}, "y": {"type": "number"},

         "y_span": {"type": "number"}, "z": {"type": "number"}, "z_span": {"type": "number"},

         "sim_time": {"type": "number", "default": 5000e-15}, "mesh_accuracy": {"type": "integer", "default": 3}},

         "required": ["x_min", "x_max", "y", "y_span", "z_span"]}},

    {"name": "add_mode_source", "description": "Add a mode source for excitation.",

     "inputSchema": {"type": "object", "properties": {

         "injection_axis": {"type": "string", "enum": ["x-axis", "y-axis", "z-axis"]},

         "mode": {"type": "string", "default": "fundamental TE mode"},

         "x": {"type": "number"}, "y_span": {"type": "number"}, "z_span": {"type": "number"},

         "wavelength": {"type": "number", "default": 1.55e-6}, "z": {"type": "number"}},

         "required": ["injection_axis", "x", "y_span", "z_span"]}},

    {"name": "add_monitor", "description": "Add a monitor (index, power, or field).",

     "inputSchema": {"type": "object", "properties": {

         "monitor_type": {"type": "string"}, "orientation": {"type": "string", "default": "2D Z-normal"},

         "x_min": {"type": "number"}, "x_max": {"type": "number"}, "y": {"type": "number"},

         "y_span": {"type": "number"}, "z": {"type": "number"}, "name": {"type": "string"}},

         "required": ["monitor_type", "x_min", "x_max", "y", "y_span", "z"]}},

    {"name": "add_generation_monitor", "description": "Add optical generation rate monitor for CHARGE coupling.",

     "inputSchema": {"type": "object", "properties": {

         "x": {"type": "number"}, "y": {"type": "number"}, "z": {"type": "number"},

         "x_span": {"type": "number"}, "y_span": {"type": "number"}, "z_span": {"type": "number"},

         "export_filename": {"type": "string", "default": "gen_2d"}, "source_intensity": {"type": "number", "default": 1.0}},

         "required": ["x", "y", "z", "x_span", "y_span", "z_span"]}},

    {"name": "run_simulation", "description": "Run the current solver simulation.",

     "inputSchema": {"type": "object", "properties": {"timeout_minutes": {"type": "number", "default": 30}}}},



    # --- CHARGE / DEVICE ---

    {"name": "charge_set_contact", "description": "Set electrode boundary condition with optional voltage sweep.",

     "inputSchema": {"type": "object", "properties": {

         "contact_name": {"type": "string"}, "bc_mode": {"type": "string", "default": "steady state"},

         "sweep_type": {"type": "string", "default": "range"},

         "sweep_start": {"type": "number", "default": 0}, "sweep_stop": {"type": "number", "default": -1},

         "sweep_points": {"type": "integer", "default": 11}}, "required": ["contact_name"]}},

    {"name": "charge_import_generation", "description": "Import optical generation data from FDTD.",

     "inputSchema": {"type": "object", "properties": {"filename": {"type": "string", "default": "gen_2d"},

         "x": {"type": "number"}, "y": {"type": "number"}, "z": {"type": "number"},

         "x_span": {"type": "number"}, "y_span": {"type": "number"}, "z_span": {"type": "number"},

         "source_intensity": {"type": "number", "default": 1.0}}, "required": ["x", "y", "z", "x_span", "y_span", "z_span"]}},

    {"name": "charge_run", "description": "Run the CHARGE/DEVICE simulation.",

     "inputSchema": {"type": "object", "properties": {"timeout_minutes": {"type": "number", "default": 30}}}},

    {"name": "charge_get_result", "description": "Get simulation result from CHARGE. Returns I and V for I-V sweep.",

     "inputSchema": {"type": "object", "properties": {"contact_name": {"type": "string", "default": "anode"}}, "required": []}},



    # --- MODE ---

    {"name": "mode_find_modes", "description": "Run eigenmode solver to find waveguide modes.",

     "inputSchema": {"type": "object", "properties": {

         "wavelength": {"type": "number", "default": 1.55e-6}, "n_modes": {"type": "integer", "default": 5}},

         "required": []}},

    {"name": "mode_get_data", "description": "Get mode data: neff, loss, and field profile.",

     "inputSchema": {"type": "object", "properties": {"mode_index": {"type": "integer", "default": 1}}, "required": []}},



    # --- Simulation approval ---
    {"name": "request_simulation_approval", "description": "Approve simulation execution. WARNING: FDTD/CHARGE simulations consume significant time (5-30 min) and computing resources. Call this tool to explicitly confirm before running run_simulation, charge_run, or mode_find_modes.",
     "inputSchema": {"type": "object", "properties": {"confirm": {"type": "boolean", "description": "Set to true to approve simulation execution."}},
     "required": ["confirm"]}},

    # --- Output directory ---
    {"name": "set_output_dir", "description": "Set the output directory for all simulation data files (plots, exports, projects).",
     "inputSchema": {"type": "object", "properties": {
         "path": {"type": "string", "description": "Absolute path to output directory"}},
     "required": ["path"]}},

    # --- File & Data ---
    {"name": "save_project", "description": "Save current project to a .fsp/.ldev/.lms file.",
     "inputSchema": {"type": "object", "properties": {"filename": {"type": "string"}}, "required": ["filename"]}},
    {"name": "load_project", "description": "Load an existing project file. Auto-detects solver type.",
     "inputSchema": {"type": "object", "properties": {"filename": {"type": "string"}}, "required": ["filename"]}},
    {"name": "export_data", "description": "Export latest result data as CSV or JSON.",
     "inputSchema": {"type": "object", "properties": {
         "format": {"type": "string", "enum": ["csv", "json"]}, "filename": {"type": "string"}},
         "required": ["format", "filename"]}},
    {"name": "plot_xy", "description": "Generate SVG line plot from x,y data arrays.",

     "inputSchema": {"type": "object", "properties": {

         "x": {"type": "array"}, "y": {"type": "array"}, "xlabel": {"type": "string"},

         "ylabel": {"type": "string"}, "title": {"type": "string"}, "filename": {"type": "string"}},

         "required": ["x", "y", "filename"]}},

    {"name": "plot_2d", "description": "Generate SVG heatmap from 2D matrix data.",

     "inputSchema": {"type": "object", "properties": {

         "data": {"type": "array"}, "xlabel": {"type": "string"}, "ylabel": {"type": "string"},

         "title": {"type": "string"}, "filename": {"type": "string"}},

         "required": ["data", "filename"]}},

]


TOOLS.extend(PECVD_MSM_TOOLS)
TOOLS.extend(COMSOL_GENERATION_TOOLS)

TOOL_MAP = {t["name"]: t for t in TOOLS}



# ---------------------------------------------------------------------------

# SVG visualization (pure Python)

# ---------------------------------------------------------------------------

def make_svg_line_plot(x, y, xlabel, ylabel, title, width=800, height=500):

    """Pure Python SVG line chart."""

    if len(x) < 2 or len(y) < 2:

        return None, "Need at least 2 data points."

    margin = {"top": 50, "right": 40, "bottom": 60, "left": 70}

    pw = width - margin["left"] - margin["right"]

    ph = height - margin["top"] - margin["bottom"]



    xmin, xmax = min(x), max(x)

    ymin, ymax = min(y), max(y)

    xr = xmax - xmin if xmax != xmin else 1

    yr = ymax - ymin if ymax != ymin else 1

    # Add 5% padding

    xmin, xmax = xmin - 0.05*xr, xmax + 0.05*xr

    ymin, ymax = ymin - 0.05*yr, ymax + 0.05*yr

    xr, yr = xmax - xmin, ymax - ymin



    def tx(v): return margin["left"] + (v - xmin) / xr * pw

    def ty(v): return margin["top"] + (ymax - v) / yr * ph



    # Build points string

    points = " ".join(f"{tx(xi):.1f},{ty(yi):.1f}" for xi, yi in zip(x, y))



    # Axis ticks

    def fmt(v):

        if abs(v) < 0.01 and v != 0: return f"{v:.2e}"

        return f"{v:.3g}"

    xticks = [xmin + i * xr / 5 for i in range(6)]

    yticks = [ymin + i * yr / 5 for i in range(6)]



    svg = f'''<?xml version="1.0" encoding="UTF-8"?>

<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" style="background:white;font-family:Arial,sans-serif">

  <!-- Grid -->

  {"".join(f'<line x1="{margin["left"]}" y1="{ty(t):.1f}" x2="{width-margin["right"]}" y2="{ty(t):.1f}" stroke="#eee" stroke-width="1"/>' for t in yticks)}

  {"".join(f'<line x1="{tx(t):.1f}" y1="{margin["top"]}" x2="{tx(t):.1f}" y2="{height-margin["bottom"]}" stroke="#eee" stroke-width="1"/>' for t in xticks)}

  <!-- Axes -->

  <line x1="{margin["left"]}" y1="{ty(ymin):.1f}" x2="{margin["left"]}" y2="{ty(ymax):.1f}" stroke="#333" stroke-width="1.5"/>

  <line x1="{tx(xmin):.1f}" y1="{ty(ymin):.1f}" x2="{tx(xmax):.1f}" y2="{ty(ymin):.1f}" stroke="#333" stroke-width="1.5"/>

  <!-- Ticks -->

  {"".join(f'<text x="{tx(t):.1f}" y="{ty(ymin)+18}" text-anchor="middle" font-size="11" fill="#555">{fmt(t)}</text>' for t in xticks)}

  {"".join(f'<text x="{margin["left"]-8}" y="{ty(t)+4}" text-anchor="end" font-size="11" fill="#555">{fmt(t)}</text>' for t in yticks)}

  <!-- Data line -->

  <polyline points="{points}" fill="none" stroke="#2563eb" stroke-width="2" stroke-linejoin="round"/>

  <!-- Labels -->

  <text x="{width/2:.0f}" y="{height-10}" text-anchor="middle" font-size="14" fill="#333">{xlabel}</text>

  <text x="15" y="{height/2:.0f}" text-anchor="middle" font-size="14" fill="#333" transform="rotate(-90,15,{height/2:.0f})">{ylabel}</text>

  <text x="{width/2:.0f}" y="25" text-anchor="middle" font-size="16" font-weight="bold" fill="#111">{title}</text>

</svg>'''

    return svg, None



def make_svg_heatmap(data, xlabel, ylabel, title, width=600, height=500):

    """Pure Python SVG heatmap from 2D list/array."""

    if not data or not data[0]:

        return None, "Empty data."

    rows, cols = len(data), len(data[0])

    if any(len(row) != cols for row in data):

        return None, "All rows must have same length."



    margin = {"top": 50, "right": 60, "bottom": 60, "left": 70}

    pw = width - margin["left"] - margin["right"]

    ph = height - margin["top"] - margin["bottom"]

    cw, ch = pw / cols, ph / rows



    flat = [v for row in data for v in row]

    vmin, vmax = min(flat), max(flat)

    vr = vmax - vmin if vmax != vmin else 1



    def color(v):

        """Hot colormap: black->red->yellow->white."""

        t = (v - vmin) / vr

        t = max(0, min(1, t))

        if t < 0.33:  # black to red

            r, g, b = int(255 * t / 0.33), 0, 0

        elif t < 0.66:  # red to yellow

            r, g, b = 255, int(255 * (t - 0.33) / 0.33), 0

        else:  # yellow to white

            r, g, b = 255, 255, int(255 * (t - 0.66) / 0.34)

        return f"rgb({r},{g},{b})"



    rects = []

    for i in range(rows):

        for j in range(cols):

            x = margin["left"] + j * cw

            y = margin["top"] + i * ch

            rects.append(f'<rect x="{x:.1f}" y="{y:.1f}" width="{cw:.1f}" height="{ch:.1f}" fill="{color(data[i][j])}" stroke="none"/>')



    # Colorbar

    cb_x = width - margin["right"] + 10

    cb_w = 15

    cb_h = ph

    cb_y = margin["top"]

    stops = "".join(f'<stop offset="{i*100/10:.0f}%" stop-color="{color(vmin + i*vr/10)}"/>' for i in range(11))

    cb = f'''

  <defs><linearGradient id="cb" x1="0" y1="1" x2="0" y2="0">{stops}</linearGradient></defs>

  <rect x="{cb_x}" y="{cb_y}" width="{cb_w}" height="{cb_h}" fill="url(#cb)" stroke="#333" stroke-width="0.5"/>

  <text x="{cb_x+cb_w+5}" y="{cb_y+4}" font-size="10" fill="#555">{vmax:.2e}</text>

  <text x="{cb_x+cb_w+5}" y="{cb_y+cb_h}" font-size="10" fill="#555">{vmin:.2e}</text>'''



    svg = f'''<?xml version="1.0" encoding="UTF-8"?>

<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" style="background:white;font-family:Arial,sans-serif">

  {''.join(rects)}

  {cb}

  <text x="{width/2:.0f}" y="25" text-anchor="middle" font-size="16" font-weight="bold" fill="#111">{title}</text>

  <text x="{width/2:.0f}" y="{height-10}" text-anchor="middle" font-size="14" fill="#333">{xlabel}</text>

  <text x="15" y="{height/2:.0f}" text-anchor="middle" font-size="14" fill="#333" transform="rotate(-90,15,{height/2:.0f})">{ylabel}</text>

</svg>'''

    return svg, None



# ---------------------------------------------------------------------------

# Tool implementation

# ---------------------------------------------------------------------------

def handle_tool_call(name, args):

    """Execute a tool. Returns (ok, result_text)."""

    global _last_result, _sim_approved, OUTPUT_DIR

    ok, err_msg, ses = sessions.require()

    no_solver_tools = (
        "open_solver",
        "close_solver",
        "load_project",
        "request_simulation_approval",
        "set_output_dir",
        "check_fabrication_rules",
        "estimate_msm_pd_metrics",
    )
    need_solver = name not in no_solver_tools



    if need_solver and not ok:

        return False, err_msg


    # Simulation approval guard
    SIM_WARNINGS = {
        "run_simulation": "FDTD simulation (5-30 min)",
        "charge_run": "CHARGE simulation (5-30 min)",
        "mode_find_modes": "MODE eigenmode solve (1-5 min)"
    }
    if name in SIM_WARNINGS and not _sim_approved:
        w = ("** Simulation requires approval **\n\n"
             + SIM_WARNINGS[name] + "\n\n"
             + "Please confirm by calling:\n"
             + "request_simulation_approval(confirm=true)\n\n"
             + "Once approved, subsequent simulations can run directly.")
        return True, w



    try:

        # --- PECVD-Ge MSM 专用 P0 工具 ---
        if name in PECVD_MSM_TOOL_NAMES:

            ok, result, data = handle_pecvd_msm_tool(
                name, args, ses, sessions.solver_type, OUTPUT_DIR
            )

            if data is not None:

                _last_result = data

            return ok, result

        if name in COMSOL_GENERATION_TOOL_NAMES:

            if sessions.solver_type != "FDTD":

                return False, f"Wrong solver: {sessions.solver_type} (need FDTD)"

            monitor_name = args.get("monitor_name", "generation rate")

            result_name = args.get("result_name", "G")

            data_name = args.get("data_name", "G")

            fname = _safe_output_path(args.get("filename", "comsol_generation.txt"), (".txt", ".csv"))

            x, y, z, generation, generation_key = extract_generation_from_session(
                ses, monitor_name, result_name, data_name
            )

            summary = write_comsol_interpolation_table(
                fname,
                x,
                y,
                z,
                generation,
                coordinate_unit=args.get("coordinate_unit", "um"),
                scale=float(args.get("scale", 1.0)),
                max_points=int(args.get("max_points", 250000)),
                include_zero_coordinates=bool(args.get("include_zero_coordinates", True)),
            )

            summary["monitor_name"] = monitor_name

            summary["generation_key"] = generation_key

            _last_result = summary

            return True, json.dumps(summary, indent=2)

        # --- General ---

        if name == "open_solver":

            ok, msg = sessions.open(args["type"])

            return ok, msg



        elif name == "close_solver":

            ok, msg = sessions.close()

            return ok, msg



        elif name == "eval_script":

            if _script_requests_simulation(args["script"]) and not _sim_approved:

                return True, (
                    "** Script requires simulation approval **\n\n"
                    "eval_script contains run/findmodes/runanalysis-like commands.\n"
                    "Call request_simulation_approval(confirm=true) first."
                )

            ses.eval(args["script"])

            return True, "Script executed."



        elif name == "inspect_project":

            ses.selectall()

            objects = [_object_summary(obj) for obj in ses.getAllSelectedObjects()]

            return True, json.dumps({
                "solver_type": sessions.solver_type,
                "object_count": len(objects),
                "objects": objects
            }, indent=2)



        elif name == "get_fdtd_run_summary":

            if sessions.solver_type != "FDTD":

                return False, f"Wrong solver: {sessions.solver_type} (need FDTD)"

            source_name = args.get("source_name", "src")

            summary = {}

            for result_name in ["status", "simulation run time", "peak memory usage"]:

                try:

                    summary[result_name.replace(" ", "_")] = _clean_scalar(ses.getresult("FDTD", result_name))

                except Exception as e:

                    summary[result_name.replace(" ", "_")] = {"error": str(e)}

            try:

                shutoff = ses.getresult("FDTD", "autoshutoff level")

                autoshutoff = shutoff.get("autoshutoff", [])

                times = shutoff.get("t", [])

                walls = shutoff.get("wall clock time", [])

                auto_vals = [float(_clean_scalar(v)) for v in _iter_values(autoshutoff)]

                t_vals = [float(_clean_scalar(v)) for v in _iter_values(times)]

                wall_vals = [float(_clean_scalar(v)) for v in _iter_values(walls)]

                summary["autoshutoff"] = {
                    "points": len(auto_vals),
                    "min": min(auto_vals) if auto_vals else None,
                    "max": max(auto_vals) if auto_vals else None,
                    "final": auto_vals[-1] if auto_vals else None,
                    "final_time_s": t_vals[-1] if t_vals else None,
                    "final_wall_clock_s": wall_vals[-1] if wall_vals else None
                }

            except Exception as e:

                summary["autoshutoff"] = {"error": str(e)}

            source = {}

            for result_name in ["neff", "TE polarization fraction", "loss", "P0"]:

                try:

                    source[result_name.replace(" ", "_")] = _get_result_dataset_summary(ses, source_name, result_name)

                except Exception as e:

                    source[result_name.replace(" ", "_")] = {"error": str(e)}

            summary["source_name"] = source_name

            summary["source"] = source

            return True, json.dumps(summary, indent=2)



        elif name == "get_monitor_result_summary":

            monitor_name = args["monitor_name"]

            result_name = args.get("result_name")

            available_data = []

            try:

                raw_data_names = ses.getdata(monitor_name)

                if isinstance(raw_data_names, str):

                    available_data = [n for n in raw_data_names.replace("\r", " ").replace("\n", " ").split(" ") if n]

            except Exception:

                pass

            summary = {
                "monitor_name": monitor_name,
                "available_results": _list_result_names(ses, monitor_name),
                "available_data": available_data,
                "coordinates": {}
            }

            for coord in ["x", "y", "z", "f"]:

                try:

                    values = _as_float_vector(ses.getdata(monitor_name, coord))

                    summary["coordinates"][coord] = {
                        "points": len(values),
                        "min": min(values) if values else None,
                        "max": max(values) if values else None
                    }

                except Exception:

                    pass

            if result_name:

                summary["result_name"] = result_name

                summary["result"] = _get_result_dataset_summary(ses, monitor_name, result_name)

                if result_name == "T":

                    summary["warning"] = (
                        "T is the transmission result of this monitor orientation. "
                        "For a Z-normal monitor such as field_Ge, it is not a strict "
                        "x-direction output transmission through the Ge absorber."
                    )

            return True, json.dumps(summary, indent=2)



        elif name == "compute_x_power_profile":

            monitor_name = args.get("monitor_name", "gen_rate")

            smooth_points = max(1, int(args.get("smooth_points", 25)))

            sample_count = max(2, int(args.get("sample_count", 21)))

            x = _as_float_vector(ses.getdata(monitor_name, "x"))

            y = _as_float_vector(ses.getdata(monitor_name, "y"))

            z = _as_float_vector(ses.getdata(monitor_name, "z"))

            ey = ses.getdata(monitor_name, "Ey")

            ez = ses.getdata(monitor_name, "Ez")

            hy = ses.getdata(monitor_name, "Hy")

            hz = ses.getdata(monitor_name, "Hz")

            if not x or not y or not z:

                return False, "Monitor coordinates are empty."

            wy = []

            for j in range(len(y)):

                if len(y) == 1:

                    wy.append(1.0)

                elif j == 0:

                    wy.append((y[1] - y[0]) / 2)

                elif j == len(y) - 1:

                    wy.append((y[-1] - y[-2]) / 2)

                else:

                    wy.append((y[j + 1] - y[j - 1]) / 2)

            wz = []

            for k in range(len(z)):

                if len(z) == 1:

                    wz.append(1.0)

                elif k == 0:

                    wz.append((z[1] - z[0]) / 2)

                elif k == len(z) - 1:

                    wz.append((z[-1] - z[-2]) / 2)

                else:

                    wz.append((z[k + 1] - z[k - 1]) / 2)

            try:

                import numpy as _np

                weights = _np.asarray(wy)[:, None] * _np.asarray(wz)[None, :]

                sx = 0.5 * (_np.asarray(ey) * _np.conjugate(_np.asarray(hz)) -
                            _np.asarray(ez) * _np.conjugate(_np.asarray(hy))).real

                sx = _np.squeeze(sx)

                power = _np.sum(sx * weights[None, :, :], axis=(1, 2)).astype(float).tolist()

            except Exception:

                power = []

                for i in range(len(x)):

                    total = 0.0

                    for j in range(len(y)):

                        row_weight = wy[j]

                        for k in range(len(z)):

                            eyv = _to_complex_scalar(_nested_get3(ey, i, j, k))

                            ezv = _to_complex_scalar(_nested_get3(ez, i, j, k))

                            hyv = _to_complex_scalar(_nested_get3(hy, i, j, k))

                            hzv = _to_complex_scalar(_nested_get3(hz, i, j, k))

                            sx = 0.5 * (eyv * hzv.conjugate() - ezv * hyv.conjugate()).real

                            total += sx * row_weight * wz[k]

                    power.append(total)

            entry_n = min(max(3, smooth_points), len(power))

            entry_raw = sum(power[:entry_n]) / entry_n

            if entry_raw < 0:

                power = [-p for p in power]

                entry_raw = -entry_raw

            smooth = []

            half = smooth_points // 2

            for i in range(len(power)):

                lo = max(0, i - half)

                hi = min(len(power), i + half + 1)

                smooth.append(sum(power[lo:hi]) / (hi - lo))

            entry_smooth = sum(smooth[:entry_n]) / entry_n

            exit_smooth = sum(smooth[-entry_n:]) / entry_n

            step = max(1, (len(x) - 1) // (sample_count - 1))

            samples = []

            for idx in range(0, len(x), step):

                samples.append({
                    "x_m": x[idx],
                    "x_um": x[idx] * 1e6,
                    "power": power[idx],
                    "power_norm_entry": power[idx] / entry_raw if entry_raw else None,
                    "smooth_power_norm_entry": smooth[idx] / entry_smooth if entry_smooth else None
                })

            if samples[-1]["x_m"] != x[-1]:

                idx = len(x) - 1

                samples.append({
                    "x_m": x[idx],
                    "x_um": x[idx] * 1e6,
                    "power": power[idx],
                    "power_norm_entry": power[idx] / entry_raw if entry_raw else None,
                    "smooth_power_norm_entry": smooth[idx] / entry_smooth if entry_smooth else None
                })

            result = {
                "monitor_name": monitor_name,
                "formula": "Sx = 0.5*real(Ey*conj(Hz)-Ez*conj(Hy)); P(x)=integral_yz(Sx)",
                "coordinate_points": {"x": len(x), "y": len(y), "z": len(z)},
                "x_range_um": [x[0] * 1e6, x[-1] * 1e6],
                "smooth_points": smooth_points,
                "entry_power": entry_raw,
                "exit_power": sum(power[-entry_n:]) / entry_n,
                "entry_smooth_power": entry_smooth,
                "exit_smooth_power": exit_smooth,
                "exit_over_entry": (sum(power[-entry_n:]) / entry_n) / entry_raw if entry_raw else None,
                "exit_smooth_over_entry": exit_smooth / entry_smooth if entry_smooth else None,
                "samples": samples
            }

            _last_result = result

            return True, json.dumps(result, indent=2)



        # --- Parameters ---

        elif name == "set_param":

            ses.putv(args["name"], args["value"])

            return True, f"Set {args['name']} = {args['value']}"



        elif name == "get_param":

            val = ses.getv(args["name"])

            return True, str(val)



        # --- FDTD ---

        elif name == "add_rect":

            ses.eval("addrect;")

            for key, val in args.items():

                if key == "mesh_order":

                    ses.eval(f'set("override mesh order from material database",1);')

                    ses.eval(f'set("mesh order",{val});')

                elif key == "alpha":

                    ses.eval(f'set("override color opacity from material database",1);')

                    ses.eval(f'set("alpha",{val});')

                else:

                    lname = key.replace("_", " ")

                    ses.eval(f'set("{lname}",{val});')

            return True, f"Added rectangle: {args['name']}"



        elif name == "add_poly":

            vtx = args["vertices"]

            vtx_str = ";".join(f"{p[0]},{p[1]}" for p in vtx)

            ses.eval(f"addpoly; set('name','{args['name']}'); set('z min',{args['z_min']}); set('z max',{args['z_max']});")

            ses.eval(f"V=[{vtx_str}]; set('vertices',V);")

            ses.eval(f"set('material','{args['material']}');")

            ses.eval("set('override mesh order from material database',1);")

            ses.eval(f"set('mesh order',{args.get('mesh_order',2)});")

            return True, f"Added polygon: {args['name']}"



        elif name == "add_fdtd_region":

            ses.eval("addfdtd;")

            ses.eval(f"set('simulation time',{args.get('sim_time',5000e-15)});")

            ses.eval(f"set('mesh accuracy',{args.get('mesh_accuracy',3)});")

            for k in ["x_min", "x_max", "y", "y_span", "z", "z_span"]:

                if k in args:

                    ses.eval(f"set('{k.replace('_',' ')}',{args[k]});")

            return True, "FDTD region configured."



        elif name == "add_mode_source":

            ses.eval("addmode;")

            ses.eval(f"set('injection axis','{args['injection_axis']}');")

            ses.eval(f"set('mode selection','{args.get('mode','fundamental TE mode')}');")

            ses.eval(f"set('x',{args['x']});")

            ses.eval(f"set('y span',{args['y_span']});")

            ses.eval(f"set('z span',{args['z_span']});")

            wl = args.get("wavelength", 1.55e-6)

            ses.eval(f"set('wavelength start',{wl}); set('wavelength stop',{wl});")

            return True, f"Mode source added at x={args['x']}"



        elif name == "add_monitor":

            mtype = args["monitor_type"]

            orient = args.get("orientation", "2D Z-normal")

            ses.eval(f"add{mtype};")

            ses.eval(f"set('monitor type','{orient}');")

            for k in ["x_min", "x_max", "y", "y_span", "z"]:

                if k in args:

                    ses.eval(f"set('{k.replace('_',' ')}',{args[k]});")

            return True, f"Added {mtype} monitor."



        elif name == "add_generation_monitor":

            ses.eval('addobject("CW_generation");')

            ses.eval(f"set('name','generation rate');")

            for k, lk in [("x","x"),("y","y"),("z","z"),("x_span","x span"),("y_span","y span"),("z_span","z span")]:

                if k in args:

                    ses.eval(f"set('{lk}',{args[k]});")

            ses.eval(f"set('export filename','{args.get('export_filename','gen_2d')}');")

            ses.eval("set('average dimension','x');")

            ses.eval("set('make plots',1);")

            ses.eval(f"set('source intensity',{args.get('source_intensity',1.0)});")

            return True, "Generation monitor added."



        elif name == "set_output_dir":
            new_dir = args["path"]
            abs_dir = os.path.abspath(new_dir)
            if not _is_under_dir(abs_dir, SIMULATION_ROOT):
                return False, f"Output directory must stay under: {SIMULATION_ROOT}"
            if not os.path.isdir(new_dir):
                os.makedirs(abs_dir, exist_ok=True)
            OUTPUT_DIR = abs_dir
            return True, f"Output directory set to: {OUTPUT_DIR}"

        elif name == "request_simulation_approval":
            if args.get("confirm") == True:
                _sim_approved = True
                return True, "Simulation approved. You can now run simulations."
            else:
                return True, "Simulation approval cancelled."

        elif name == "run_simulation":

            timeout = args.get("timeout_minutes", 30)

            log(f"Running {sessions.solver_type} simulation (timeout: {timeout} min)...")

            ses.eval("run;")

            return True, f"{sessions.solver_type} simulation completed."



        # --- CHARGE ---

        elif name == "charge_set_contact":

            ses.eval("switchtolayout;")

            cname = args["contact_name"]

            ses.eval(f"setnamed('CHARGE::boundary conditions::{cname}','bc mode','{args.get('bc_mode','steady state')}');")

            ses.eval(f"setnamed('CHARGE::boundary conditions::{cname}','apply ac small signal','none');")

            if args.get("sweep_type"):

                ses.eval(f"setnamed('CHARGE::boundary conditions::{cname}','sweep type','{args['sweep_type']}');")

                ses.eval(f"setnamed('CHARGE::boundary conditions::{cname}','range start',{args.get('sweep_start',0)});")

                ses.eval(f"setnamed('CHARGE::boundary conditions::{cname}','range stop',{args.get('sweep_stop',-1)});")

                ses.eval(f"setnamed('CHARGE::boundary conditions::{cname}','range num points',{args.get('sweep_points',11)});")

            return True, f"Contact '{cname}' configured."



        elif name == "charge_import_generation":

            ses.eval("switchtolayout;")

            ses.eval('addobject("CW_generation");')

            ses.eval("set('name','generation rate');")

            for k, lk in [("x","x"),("y","y"),("z","z"),("x_span","x span"),("y_span","y span"),("z_span","z span")]:

                if k in args:

                    ses.eval(f"set('{lk}',{args[k]});")

            ses.eval(f"set('import filename','{args.get('filename','gen_2d')}');")

            ses.eval(f"set('source intensity',{args.get('source_intensity',1.0)});")

            ses.eval("set('make plots',1);")

            return True, "Generation rate imported."



        elif name == "charge_run":

            timeout = args.get("timeout_minutes", 30)

            log(f"Running CHARGE simulation...")

            ses.eval("run;")

            return True, "CHARGE simulation completed."



        elif name == "save_project":

            fpath = _safe_output_path(args["filename"], (".fsp", ".ldev", ".lms"))
            ses.save(fpath)

            return True, f"Project saved: {fpath}"



        elif name == "load_project":

            fname = _safe_load_path(args["filename"])

            ext = fname.split(".")[-1].lower()

            stype = {"fsp":"FDTD","ldev":"DEVICE","lms":"MODE"}.get(ext, "FDTD")

            sessions.close()

            cls = getattr(lumapi, stype)

            sessions.session = cls(filename=fname)

            sessions.solver_type = stype

            return True, f"Loaded {stype} project: {fname}"



        elif name == "export_data":

            fmt = args["format"]
            fname = _safe_output_path(args["filename"], (".csv", ".json"))

            if _last_result is None:

                return False, "No result data to export. Run a simulation first."

            if fmt == "csv":

                keys = list(_last_result.keys())

                with open(fname, "w") as f:

                    f.write(",".join(keys) + "\n")

                    rows = max(len(_last_result[k]) if isinstance(_last_result[k], list) else 1 for k in keys)

                    for i in range(rows):

                        row = []

                        for k in keys:

                            v = _last_result[k]

                            if isinstance(v, list) and i < len(v):

                                row.append(str(v[i]))

                            elif isinstance(v, list):

                                row.append("")

                            else:

                                row.append(str(v) if i == 0 else "")

                        f.write(",".join(row) + "\n")

            else:

                with open(fname, "w") as f:

                    json.dump(_last_result, f)

            return True, f"Data exported: {fname}"



        elif name == "charge_get_result":

            cname = args.get("contact_name", "anode")

            emitter = ses.getv(f"CHARGE::{cname}")

            I = ses.getv(f"CHARGE::{cname}::I")

            V = ses.getv(f"CHARGE::{cname}::V_{cname}")

            return True, json.dumps({"I": I, "V": V})



        # --- MODE ---

        elif name == "mode_find_modes":

            wl = args.get("wavelength", 1.55e-6)

            n = args.get("n_modes", 5)

            ses.eval(f"set('wavelength',{wl});")

            ses.eval(f"set('number of trial modes',{n});")

            ses.eval("findmodes;")

            return True, f"Modes found at {wl*1e9:.0f} nm."



        elif name == "mode_get_data":

            mi = args.get("mode_index", 1)

            neff = ses.getv(f"neff_{mi}")

            loss = ses.getv(f"loss_{mi}")

            return True, json.dumps({"mode": mi, "neff": neff, "loss_dB_per_m": loss})



        # --- Visualization ---

        elif name == "export_data":

            fmt = args["format"]

            fname = os.path.join(OUTPUT_DIR, args["filename"])

            # Data should be stored from last get_result

            # For now, basic implementation

            return True, f"Export to {fname} (format: {fmt})"



        elif name == "plot_xy":

            svg, err = make_svg_line_plot(

                args["x"], args["y"],

                args.get("xlabel", "X"), args.get("ylabel", "Y"),

                args.get("title", ""))

            if err:

                return False, err

            fname = _safe_output_path(args["filename"], (".svg",))

            with open(fname, "w", encoding="utf-8") as f:

                f.write(svg)

            return True, f"SVG saved: {fname}"



        elif name == "plot_2d":

            svg, err = make_svg_heatmap(

                args["data"],

                args.get("xlabel", "X"), args.get("ylabel", "Y"),

                args.get("title", ""))

            if err:

                return False, err

            fname = _safe_output_path(args["filename"], (".svg",))

            with open(fname, "w", encoding="utf-8") as f:

                f.write(svg)

            return True, f"SVG saved: {fname}"



        else:

            return False, f"Unknown tool: {name}"



    except Exception as e:

        traceback.print_exc(file=sys.stderr)

        return False, f"{type(e).__name__}: {e}"



# ---------------------------------------------------------------------------

# Main loop

# ---------------------------------------------------------------------------

def main():

    log("Lumerical MCP Server starting...")

    log(f"Python: {sys.version}")

    log(f"lumapi: {lumapi.__file__}")

    log(f"Available tools: {list(TOOL_MAP.keys())}")



    for line in sys.stdin:

        line = line.strip()

        if not line:

            continue

        try:

            msg = json.loads(line)

        except json.JSONDecodeError:

            log(f"Invalid JSON: {line[:80]}")

            continue



        method = msg.get("method")

        id_ = msg.get("id")

        params = msg.get("params", {})



        if method == "initialize":

            send_response(id_, {

                "protocolVersion": "2024-11-05",

                "capabilities": {"tools": {}},

                "serverInfo": {"name": "lumerical-mcp", "version": "1.0.0"}

            })



        elif method == "notifications/initialized":

            pass  # no response needed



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



    log("Server shutting down.")

    sessions.close()



if __name__ == "__main__":

    main()
