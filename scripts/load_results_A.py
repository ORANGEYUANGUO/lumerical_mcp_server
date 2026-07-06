import sys, os
sys.path.insert(0, r"E:\software\ANSYS Inc\v251\Lumerical\api\python")
os.environ["ANSYSLMD_LICENSE_FILE"] = "1055@localhost"
import lumapi
p = lambda s: print(s, flush=True)

OUT = r"E:\Ph.D_Folder\PECVD-Ge\02_simulations\new_model"

fdtd = lumapi.FDTD(hide=True)
fdtd.load(os.path.join(OUT, "Ge_PD_model_A.fsp"))
p("Loaded Model A")

# List all objects
p("\n=== Objects ===")
fdtd.eval("ls;")

# Try to get all results
p("\n=== Results ===")
fdtd.eval("getresult('field_Ge','E');")

fdtd.close()
