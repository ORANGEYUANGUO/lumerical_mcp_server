import sys
sys.path.insert(0, r"E:\software\ANSYS Inc\v251\Lumerical\api\python")
import lumapi
import json

fdtd = lumapi.FDTD(r"E:\Ph.D_Folder\PECVD-Ge\02_simulations\new_model\Ge_PD_model_A_8nm.fsp", False)

# Get all result names
results = fdtd.getresult()
print(f"Number of results: {len(results)}")
print("Results:")
for r in results:
    print(f"  {r}")

# Get field_Ge monitor data
fdtd.select("field_Ge")
T = fdtd.getdata("field_Ge", "T")
x = fdtd.getdata("field_Ge", "x")
y = fdtd.getdata("field_Ge", "y")
E = fdtd.getdata("field_Ge", "E")
Ex = fdtd.getdata("field_Ge", "Ex")
Ey = fdtd.getdata("field_Ge", "Ey")

import numpy as np
print(f"\n=== field_Ge Monitor ===")
print(f"T shape: {np.array(T).shape}")
print(f"x range: {np.min(x):.6e} to {np.max(x):.6e} m")
print(f"y range: {np.min(y):.6e} to {np.max(y):.6e} m")
print(f"T max: {np.max(T):.6f}")
print(f"T min: {np.min(T):.6f}")
print(f"T mean: {np.mean(T):.6f}")

print(f"E max: {np.max(np.abs(E)):.6f}")
print(f"Ex max: {np.max(np.abs(Ex)):.6f}")
print(f"Ey max: {np.max(np.abs(Ey)):.6f}")

# Get source power
fdtd.select("source")
src_power = fdtd.transmission("source")
print(f"\n=== Source ===")
print(f"Source power: {src_power}")

# Get transmission through the device  
fdtd.select("field_Ge")
T_trans = fdtd.transmission("field_Ge")
print(f"Transmission (field_Ge): {T_trans}")

# Try to get gen_rate monitor data if exists
try:
    fdtd.select("gen_rate")
    G = fdtd.getdata("gen_rate", "G")
    print(f"\n=== gen_rate Monitor ===")
    print(f"G shape: {np.array(G).shape}")
    print(f"G max: {np.max(np.abs(G)):.6e}")
except:
    print("gen_rate monitor not available or no data")

# Save summary
summary = {
    "simulation_completed": True,
    "wall_time_sec": 1495.38,
    "mesh_accuracy": 8,
    "field_Ge": {
        "T_max": float(np.max(T)),
        "T_min": float(np.min(T)),
        "T_mean": float(np.mean(T)),
        "E_max": float(np.max(np.abs(E))),
        "x_range": [float(np.min(x)), float(np.max(x))],
        "y_range": [float(np.min(y)), float(np.max(y))]
    }
}

with open(r"E:\Ph.D_Folder\PECVD-Ge\02_simulations\new_model\analysis_summary.json", "w") as f:
    json.dump(summary, f, indent=2)

print("\nSummary saved to analysis_summary.json")

fdtd.close()
