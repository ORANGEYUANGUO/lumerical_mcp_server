import sys, os, time
sys.path.insert(0, r"E:\software\ANSYS Inc\v251\Lumerical\api\python")
os.environ["ANSYSLMD_LICENSE_FILE"] = "1055@localhost"
import lumapi, numpy as np
p = lambda s: print(s, flush=True)

FSP = r"E:\Ph.D_Folder\PECVD-Ge\02_simulations\new_model\Ge_PD_model_A_fine.fsp"
OUT = r"E:\Ph.D_Folder\PECVD-Ge\02_simulations\new_model"

p(f"Loading {FSP}...")
fdtd = lumapi.FDTD(hide=True)
fdtd.load(FSP)
p("Loaded!")

# Check mesh
dx = fdtd.getnamed("mesh_Ge", "dx")
dy = fdtd.getnamed("mesh_Ge", "dy")
p(f"Mesh: dx={dx*1e9:.0f}nm, dy={dy*1e9:.0f}nm")

# Estimate grid points
n_x = int((fdtd.getnamed("mesh_Ge","x max") - fdtd.getnamed("mesh_Ge","x min")) / dx)
n_y = int(fdtd.getnamed("mesh_Ge","y span") / dy)
p(f"Grid estimate: {n_x}x{n_y} = {n_x*n_y/1e6:.1f}M points (2D slice)")

p("\nRunning simulation...")
t0 = time.time()
fdtd.run()
dt = time.time() - t0
p(f"Simulation completed in {dt:.0f}s ({dt/60:.1f}min)")

# Save results
fdtd.save(FSP)
p("Saved!")

# ============================================================
# Quick analysis
# ============================================================
T_data = fdtd.getresult("field_Ge", "T")
T_val = float(np.squeeze(T_data["T"]))
wl = float(np.squeeze(T_data["lambda"]))
p(f"\nTransmission: {T_val:.4f} ({T_val*100:.1f}%)")
p(f"Absorption: {1-T_val:.4f} ({(1-T_val)*100:.1f}%)")

# Field data
E_data = fdtd.getresult("field_Ge", "E")
E_all = np.squeeze(E_data["E"])
x = np.squeeze(E_data["x"])
y = np.squeeze(E_data["y"])
p(f"\nField points: {len(x)}x{len(y)} = {len(x)*len(y):,}")

Ez = E_all[:,:,2]
I = np.abs(Ez)**2
p(f"|E|^2: min={I.min():.3e}, max={I.max():.3e}")

idx = np.unravel_index(np.argmax(I), I.shape)
p(f"Peak: x={x[idx[0]]*1e6:.2f}um, y={y[idx[1]]*1e6:.3f}um")

# Generate heatmap
I_norm = I.T / I.max()
I_norm = np.clip(I_norm, 0, 1)
rows, cols = I_norm.shape

svg = ['<svg xmlns="http://www.w3.org/2000/svg" width="800" height="500">']
svg.append('<rect width="800" height="500" fill="white"/>')
svg.append('<text x="400" y="25" text-anchor="middle" font-size="16" font-weight="bold">|E|^2 Field Distribution (Fine Mesh: 5nm)</text>')

# Colorbar
for c in range(256):
    r = int(255*c/255); g = int(100*(1-abs(2*c/255-1))); b = int(255*(1-c/255))
    svg.append(f'<rect x="18" y="{40+int(c*400/255)}" width="10" height="3" fill="#{r:02x}{g:02x}{b:02x}"/>')

# Field
cw = 720 / cols; ch = 420 / rows
for i in range(rows):
    for j in range(cols):
        val = float(I_norm[i,j])
        r = int(255*val); g = int(100*(1-abs(2*val-1))); b = int(255*(1-val))
        svg.append(f'<rect x="{40+j*cw:.1f}" y="{45+i*ch:.1f}" width="{cw+0.5:.1f}" height="{ch+0.5:.1f}" fill="#{r:02x}{g:02x}{b:02x}"/>')

# Labels
svg.append(f'<text x="400" y="490" text-anchor="middle" font-size="13">X: {x[0]*1e6:.1f}~{x[-1]*1e6:.1f}um | Absorption: {100*(1-T_val):.1f}% | Grid: 5nm | Time: {dt:.0f}s</text>')
svg.append('</svg>')

heatmap_path = os.path.join(OUT, "field_heatmap_A_fine.svg")
with open(heatmap_path, "w", encoding="utf-8") as f:
    f.write("\n".join(svg))
p(f"\nHeatmap saved: {heatmap_path}")

fdtd.close()
p("\nDONE!")
