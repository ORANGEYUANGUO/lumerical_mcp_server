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



# ---------------------------------------------------------------------------

# lumapi setup

# ---------------------------------------------------------------------------

LUMAPI_PYTHON = r"E:\software\ANSYS Inc\v251\Lumerical\api\python"

if LUMAPI_PYTHON not in sys.path:

    sys.path.insert(0, LUMAPI_PYTHON)



import lumapi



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

OUTPUT_DIR = r"E:\Ph.D_Folder\PECVD-Ge\simulation"  # Default output directory for all simulation data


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

    need_solver = name not in ("open_solver", "close_solver", "request_simulation_approval", "set_output_dir")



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

        # --- General ---

        if name == "open_solver":

            ok, msg = sessions.open(args["type"])

            return ok, msg



        elif name == "close_solver":

            ok, msg = sessions.close()

            return ok, msg



        elif name == "eval_script":

            ses.eval(args["script"])

            return True, "Script executed."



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
            global OUTPUT_DIR
            if not os.path.isdir(new_dir):
                os.makedirs(new_dir, exist_ok=True)
            OUTPUT_DIR = new_dir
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

            fpath = os.path.join(OUTPUT_DIR, args["filename"])
            ses.eval(f'save("{fpath}");')

            return True, f"Project saved: {fpath}"



        elif name == "load_project":

            fname = os.path.join(OUTPUT_DIR, args["filename"])

            ext = fname.split(".")[-1].lower()

            stype = {"fsp":"FDTD","ldev":"DEVICE","lms":"MODE"}.get(ext, "FDTD")

            sessions.close()

            cls = getattr(lumapi, stype)

            sessions.session = cls(filename=fname)

            sessions.solver_type = stype

            return True, f"Loaded {stype} project: {fname}"



        elif name == "export_data":

            fname = os.path.join(OUTPUT_DIR, args["filename"])

            fmt = args["format"]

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

            fname = os.path.join(OUTPUT_DIR, args["filename"])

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

            fname = os.path.join(OUTPUT_DIR, args["filename"])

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




