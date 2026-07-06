import sys, os
sys.path.insert(0, r"E:\software\ANSYS Inc\v251\Lumerical\api\python")
os.environ["ANSYSLMD_LICENSE_FILE"] = "1055@localhost"
import lumapi
import numpy as np

fdtd = lumapi.FDTD(r"E:\Ph.D_Folder\PECVD-Ge\02_simulations\new_model\Ge_PD_model_A_8nm.fsp", hide=True)
print("Loaded")

fdtd.select("field_Ge")
results = fdtd.getresult("field_Ge")

# Print ALL result names to find the transmission matrix
print(f"Total results: {len(results)}")
for i, r in enumerate(results):
    try:
        d = fdtd.getdata("field_Ge", r)
        arr = np.array(d)
        sz = arr.shape
        # Only show non-scalar data
        if sz[0] > 1 and sz[1] > 1:
            print(f"  [{i}] name='{r}' shape={sz} min={arr.min():.4e} max={arr.max():.4e} dtype={arr.dtype}")
    except:
        pass

# Also try: the monitor might store data with compound names
# Try accessing T via the electric field data
fdtd.select("field_Ge")
# The power monitor stores: x, y, z, f and the actual field data
# Try common FDTD power monitor data names
for comp_name in ["T_display", "P_display", "E_display", "field", "power_density", 
                  "Poynting_vector", "Sx", "Sy", "Sz", "Pabs"]:
    try:
        d = fdtd.getdata("field_Ge", comp_name)
        arr = np.array(d)
        sz = arr.shape
        print(f"  component='{comp_name}': shape={sz} range=[{arr.min():.4e}, {arr.max():.4e}]")
    except Exception as e:
        print(f"  component='{comp_name}': not found")

# Method: access the script workspace
# In FDTD, results are stored as analysis groups  
# Use the frequency-domain power monitor's built-in functions
fdtd.select("field_Ge")
try:
    # Direct access: the power monitor data might be in the workspace
    T_matrix = fdtd.getdata("field_Ge")
    arr = np.array(T_matrix)
    print(f"\nRaw getdata: shape={arr.shape}")
except Exception as e:
    print(f"Raw getdata failed: {str(e)[:100]}")

fdtd.close()
print("Done")
