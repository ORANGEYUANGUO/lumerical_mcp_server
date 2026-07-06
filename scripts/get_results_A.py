import sys, os, json
sys.path.insert(0, r"E:\software\ANSYS Inc\v251\Lumerical\api\python")
os.environ["ANSYSLMD_LICENSE_FILE"] = "1055@localhost"
import lumapi
p = lambda s: print(s, flush=True)

OUT = r"E:\Ph.D_Folder\PECVD-Ge\02_simulations\new_model"

fdtd = lumapi.FDTD(hide=True)
fdtd.load(os.path.join(OUT, "Ge_PD_model_A.fsp"))
p("Loaded!")

# List objects via getnamed
p("\n=== Objects via getnamed('name') ===")
try:
    names = fdtd.getnamed("name")
    p(f"Count: {len(names)}")
    for n in names:
        p(f"  {n}")
except Exception as e:
    p(f"  Error: {e}")

# Try each monitor for results
monitors = ["field_Ge", "gen_rate", "P_in", "P_out", "monitor_input", "monitor_output"]
result_types = ["E", "H", "T", "power", "generation", "Pabs", "Pabs_total"]

p("\n=== Monitor Results ===")
for mon in monitors:
    found = False
    for rtype in result_types:
        try:
            data = fdtd.getresult(mon, rtype)
            if hasattr(data, "shape"):
                p(f"  [{mon}] {rtype}: shape={data.shape}")
            elif hasattr(data, "__len__") and not isinstance(data, str):
                p(f"  [{mon}] {rtype}: length={len(data)}")
            else:
                p(f"  [{mon}] {rtype}: {data}")
            found = True
        except:
            pass
    if not found:
        p(f"  [{mon}] No results found")

# FDTD region info
p("\n=== FDTD Settings ===")
try:
    sim_t = fdtd.getnamed("FDTD", "simulation time")
    p(f"  sim_time = {sim_t*1e15:.0f} fs")
except: pass
try:
    xmax = fdtd.getnamed("FDTD", "x max")
    p(f"  x_max = {xmax*1e6:.1f} um")
except: pass

fdtd.close()
