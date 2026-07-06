import sys, os
sys.path.insert(0, r"E:\software\ANSYS Inc\v251\Lumerical\api\python")
os.environ["ANSYSLMD_LICENSE_FILE"] = "1055@localhost"
import lumapi
import numpy as np
import json

fdtd = lumapi.FDTD(r"E:\Ph.D_Folder\PECVD-Ge\02_simulations\new_model\Ge_PD_model_A_8nm.fsp", hide=True)
print("Loaded project")

fdtd.select("field_Ge")

# Get spatial grid
x_data = np.array(fdtd.getdata("field_Ge", "x")).flatten()
y_data = np.array(fdtd.getdata("field_Ge", "y")).flatten()
print(f"x: {len(x_data)} pts, {x_data[0]:.6e} to {x_data[-1]:.6e}")
print(f"y: {len(y_data)} pts, {y_data[0]:.6e} to {y_data[-1]:.6e}")

# Try to get transmission data using different approaches
# Method 1: Try getdata with various component names
components_to_try = ["E2", "H2", "P", "S", "I", "intensity", "transmission", "T_avg"]
for comp in components_to_try:
    try:
        d = fdtd.getdata("field_Ge", comp)
        arr = np.array(d)
        print(f"  '{comp}': shape={arr.shape}, range=[{arr.min():.6e}, {arr.max():.6e}]")
    except Exception as e:
        print(f"  '{comp}': FAILED - {str(e)[:80]}")

# Method 2: Try using result names
results = fdtd.getresult("field_Ge")
print(f"\nNumber of result datasets: {len(results)}")
for i, r in enumerate(results):
    try:
        # Try to access the data through getdata with result name
        d = fdtd.getdata("field_Ge", r)
        arr = np.array(d)
        sz = arr.shape
        if sz[0] > 1 or sz[1] > 1:
            print(f"  [{i}] '{r}': shape={sz}, min={arr.min():.4e}, max={arr.max():.4e}")
    except:
        pass  # skip results that can't be fetched this way

# Method 3: Use the transmission function along x
# For a 2D monitor, we can get transmission integrated over y
fdtd.select("field_Ge")
T_total = fdtd.transmission("field_Ge")
print(f"\nTotal transmission (field_Ge): {T_total:.4f}")

# Method 4: Create 1D transmission profile by slicing
# Use an analysis script in Lumerical
script = """
select("field_Ge");
# Get the transmission data matrix
# For frequency monitors, try to access via the raw result
Tmatrix = getdata("field_Ge","T");
xvec = getdata("field_Ge","x");
yvec = getdata("field_Ge","y");
# Integrate over y to get 1D profile
Tprofile = integrate(Tmatrix, 2, yvec);
# Save
matlabsave("E:\\\\Ph.D_Folder\\\\PECVD-Ge\\\\02_simulations\\\\new_model\\\\power_profile.mat", Tprofile, xvec);
"""
try:
    # This might fail because of T keyword
    fdtd.eval(script)
except Exception as e:
    print(f"Script failed: {e}")

fdtd.close()
print("\nDone")
