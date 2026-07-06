import sys, os
sys.path.insert(0, r"E:\software\ANSYS Inc\v251\Lumerical\api\python")
os.environ["ANSYSLMD_LICENSE_FILE"] = "1055@localhost"
import lumapi
p = lambda s: print(s, flush=True)

fdtd = lumapi.FDTD(hide=True)
fdtd.load(r"E:\Ph.D_Folder\PECVD-Ge\02_simulations\Opt\Opt\Opt.fsp")
p("Loaded!")

# Try known monitor names from the original model
# From handoff: "profile" monitor (2D Z-normal at X=5.6um)
monitor_names = ["profile", "monitor", "generation", "gen_rate", "monitor1", "monitor2", "field", "T", "R", "power"]

for m in monitor_names:
    try:
        # Try transmission
        T = fdtd.getresult(m, "T")
        p(f"[{m}] T data: shape={T.shape if hasattr(T,'shape') else len(T) if hasattr(T,'__len__') else 'scalar'}")
    except:
        pass
    try:
        E = fdtd.getresult(m, "E")
        p(f"[{m}] E data: shape={E.shape}")
    except:
        pass

# Also try loading the .mat file
p("\n=== Reading gen_2d.mat ===")
try:
    from scipy.io import loadmat
    data = loadmat(r"E:\Ph.D_Folder\PECVD-Ge\02_simulations\Opt\Opt\gen_2d.mat")
    p(f"Keys: {list(data.keys())}")
    for k in data:
        if not k.startswith("__"):
            v = data[k]
            p(f"  {k}: shape={v.shape}, type={v.dtype}")
except ImportError:
    p("scipy not available")
except Exception as e:
    p(f"Error: {e}")

fdtd.close()
