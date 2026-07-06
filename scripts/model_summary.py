import sys, os, numpy as np
sys.path.insert(0, r"E:\software\ANSYS Inc\v251\Lumerical\api\python")
os.environ["ANSYSLMD_LICENSE_FILE"] = "1055@localhost"
import lumapi
p = lambda s: print(s, flush=True)

FSP = r"E:\Ph.D_Folder\PECVD-Ge\02_simulations\new_model\Ge_PD_model_A_8nm.fsp"
fdtd = lumapi.FDTD(hide=True)
fdtd.load(FSP)

def g(name, prop):
    try: return fdtd.getnamed(name, prop)
    except: return "-"

p("=== STRUCTURES ===")
for s in ["SiO2","Si","Ge"]:
    x1=g(s,"x min"); x2=g(s,"x max")
    y=g(s,"y"); ys=g(s,"y span")
    z1=g(s,"z min"); z2=g(s,"z max")
    m=g(s,"material")
    p(f"  [{s}] {m}")
    p(f"        X: {x1*1e6:.1f} ~ {x2*1e6:.1f} um ({(x2-x1)*1e6:.1f}um)")
    p(f"        Y: {y*1e6:.1f} um, span {ys*1e6:.2f} um")
    p(f"        Z: {z1*1e9:.0f} ~ {z2*1e9:.0f} nm")

p("\n=== FDTD REGION ===")
p(f"  X: {g('FDTD','x min')*1e6:.1f} ~ {g('FDTD','x max')*1e6:.1f} um")
p(f"  Y span: {g('FDTD','y span')*1e6:.1f} um")
p(f"  Z span: {g('FDTD','z span')*1e6:.1f} um")
p(f"  sim_time: {g('FDTD','simulation time')*1e15:.0f} fs")
p(f"  mesh_accuracy: {g('FDTD','mesh accuracy')}")

p("\n=== MESH OVERRIDE ===")
dx=g("mesh_Ge","dx"); dy=g("mesh_Ge","dy"); dz=g("mesh_Ge","dz")
p(f"  dx={dx*1e9:.0f}nm, dy={dy*1e9:.0f}nm, dz={dz*1e9:.0f}nm")
n_x=int((g("mesh_Ge","x max")-g("mesh_Ge","x min"))/dx)
n_y=int(g("mesh_Ge","y span")/dy)
n_z=int((g("mesh_Ge","z max")-g("mesh_Ge","z min"))/dz)
p(f"  grid: {n_x}x{n_y}x{n_z} = {n_x*n_y*n_z/1e6:.1f}M pts")

p("\n=== MONITORS ===")
p(f"  field_Ge: {g('field_Ge','monitor type')}, z={g('field_Ge','z')*1e9:.0f}nm")
p(f"  gen_rate: {g('gen_rate','monitor type')}")

p("\n=== SOURCE ===")
p(f"  type: mode source, TE, x-axis injection")
p(f"  position: x={g('src','x')*1e6:.1f}um")
p(f"  span: y={g('src','y span')*1e6:.1f}um, z={g('src','z span')*1e6:.1f}um")
p(f"  wavelength: {g('src','wavelength start')*1e9:.0f} nm")

# Check if simulation was run
try:
    Td = fdtd.getresult("field_Ge", "T")
    T = float(np.squeeze(Td["T"]))
    wl = float(np.squeeze(Td["lambda"]))
    p(f"\n=== SIMULATION STATUS ===")
    p(f"  RUN: Transmission={T:.4f} ({T*100:.1f}%), Absorption={(1-T)*100:.1f}% @ {wl*1e9:.0f}nm")
except:
    p(f"\n=== SIMULATION STATUS ===")
    p(f"  Not yet simulated (click Run in GUI)")

fdtd.close()
