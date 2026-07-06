import sys, os
sys.path.insert(0, r"E:\software\ANSYS Inc\v251\Lumerical\api\python")
os.environ["ANSYSLMD_LICENSE_FILE"] = "1055@localhost"
import lumapi, json

p = lambda s: print(s, flush=True)
OUT = r"E:\Ph.D_Folder\PECVD-Ge\02_simulations"

fdtd = lumapi.FDTD(hide=True)
fdtd.load(r"E:\Ph.D_Folder\PECVD-Ge\02_simulations\Opt\Opt\Opt.fsp")
p("Loaded Opt.fsp")

# Try to get available results
p("\n=== Available Results ===")
fdtd.eval("?getresults;")

# Try to get transmission/field data from monitors
p("\n=== Monitor Data ===")
try:
    T = fdtd.getresult("profile", "T")
    p(f"Transmission (T) from profile monitor available: {type(T)}")
except: 
    try:
        T = fdtd.getresult("monitor", "T")
        p(f"Transmission from 'monitor': {type(T)}")
    except:
        p("No 'T' result found")

# Try E field
try:
    E = fdtd.getresult("profile", "E")
    p(f"E field from profile monitor available")
except:
    p("No E field result")

# Try absorption
try:
    abs_data = fdtd.getresult("profile", "absorption")
    p(f"Absorption data available")
except:
    p("No absorption result")

# Get generation rate from the 2D monitor
p("\n=== Source & Monitor Info ===")
try:
    src_wl = fdtd.getnamed("mode_source", "wavelength start")
    p(f"Source wavelength: {src_wl*1e9:.0f} nm")
except: p("No source info")

fdtd.close()
