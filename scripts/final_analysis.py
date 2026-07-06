import sys, os
sys.path.insert(0, r"E:\software\ANSYS Inc\v251\Lumerical\api\python")
os.environ["ANSYSLMD_LICENSE_FILE"] = "1055@localhost"
import lumapi
p = lambda s: print(s, flush=True)
import numpy as np

OUT = r"E:\Ph.D_Folder\PECVD-Ge\02_simulations\new_model"
fdtd = lumapi.FDTD(hide=True)
fdtd.load(os.path.join(OUT, "Ge_PD_model_A.fsp"))

# ============================================================
# 1. Transmission
# ============================================================
T_data = fdtd.getresult("field_Ge", "T")
wl = float(np.squeeze(T_data["lambda"]))
T_val = float(np.squeeze(T_data["T"]))
p(f"=== Optical Results ===")
p(f"  Wavelength: {wl*1e9:.0f} nm")
p(f"  Transmission: {T_val:.4f} ({T_val*100:.1f}%)")
p(f"  Absorption in Ge: {1-T_val:.4f} ({(1-T_val)*100:.1f}%)")

# ============================================================
# 2. Field distribution (Ez component)
# ============================================================
E_data = fdtd.getresult("field_Ge", "E")
E_all = np.squeeze(E_data["E"])  # shape (251, 138, 3) or similar
x = np.squeeze(E_data["x"])
y = np.squeeze(E_data["y"])

p(f"\n=== Field Distribution ===")
p(f"  E shape: {E_all.shape}")
p(f"  x: {x[0]*1e6:.1f} ~ {x[-1]*1e6:.1f} um ({len(x)}pts)")
p(f"  y: {y[0]*1e6:.2f} ~ {y[-1]*1e6:.2f} um ({len(y)}pts)")

# Get the Ez component (last axis=2)
if E_all.ndim == 3:
    Ez = E_all[:,:,2]  # axis 2 = Ez
elif E_all.ndim == 2:
    Ez = E_all

Intensity = np.abs(Ez)**2
p(f"  |Ez|^2: min={Intensity.min():.3e}, max={Intensity.max():.3e}")

# Peak position
idx = np.unravel_index(np.argmax(Intensity), Intensity.shape)
p(f"  Peak at: x={x[idx[0]]*1e6:.2f}um, y={y[idx[1]]*1e6:.3f}um")

# ============================================================
# 3. Generation rate (3D)
# ============================================================
gen = fdtd.getresult("gen_rate", "E")
gen_E_all = np.squeeze(gen["E"])
gen_x = np.squeeze(gen["x"])
gen_y = np.squeeze(gen["y"])
gen_z = np.squeeze(gen["z"])

p(f"\n=== 3D Generation Rate ===")
p(f"  Shape: {gen_E_all.shape}")
p(f"  x: {gen_x[0]*1e6:.1f}~{gen_x[-1]*1e6:.1f}um ({len(gen_x)}pts)")
p(f"  y: {gen_y[0]*1e6:.2f}~{gen_y[-1]*1e6:.2f}um ({len(gen_y)}pts)")
p(f"  z: {gen_z[0]*1e9:.0f}~{gen_z[-1]*1e9:.0f}nm ({len(gen_z)}pts)")

# ============================================================
# 4. Generate SVG plots
# ============================================================
p(f"\n=== Generating SVGs ===")

# Heatmap of |Ez|^2
I_norm = Intensity.T / Intensity.max()  # Transpose for image display
I_norm = np.clip(I_norm, 0, 1)
rows, cols = I_norm.shape

svg = ['<svg xmlns="http://www.w3.org/2000/svg" width="800" height="500">']
svg.append('<rect width="800" height="500" fill="white"/>')
svg.append('<text x="400" y="25" text-anchor="middle" font-size="16" font-weight="bold">|E|^2 Field Distribution (2D Z-normal @ 180nm)</text>')

rng_x = f"{x[0]*1e6:.1f}~{x[-1]*1e6:.1f}um"
svg.append(f'<text x="400" y="490" text-anchor="middle" font-size="13">X: {rng_x}  |  Y: {y[0]*1e6:.2f}~{y[-1]*1e6:.2f}um  |  Absorption: {100*(1-T_val):.1f}%</text>')

# Colorbar
for c in range(256):
    r = int(255*c/255)
    g = int(100*(1-abs(2*c/255-1)))
    b = int(255*(1-c/255))
    svg.append(f'<rect x="18" y="{40+int(c*400/255)}" width="10" height="3" fill="#{r:02x}{g:02x}{b:02x}"/>')
svg.append('<text x="18" y="35" font-size="10">High</text>')
svg.append('<text x="18" y="455" font-size="10">Low</text>')

# Plot field
cw = 720 / cols
ch = 420 / rows
for i in range(rows):
    for j in range(cols):
        val = float(I_norm[i,j])
        r = int(255*val)
        g = int(100*(1-abs(2*val-1)))
        b = int(255*(1-val))
        color = f"#{r:02x}{g:02x}{b:02x}"
        svg.append(f'<rect x="{40+j*cw:.1f}" y="{45+i*ch:.1f}" width="{cw+0.5:.1f}" height="{ch+0.5:.1f}" fill="{color}"/>')

# Add Ge outline
svg.append(f'<rect x="40" y="45" width="720" height="420" fill="none" stroke="white" stroke-width="1" stroke-dasharray="4"/>')

svg.append('</svg>')
with open(os.path.join(OUT, "field_heatmap_A.svg"), "w", encoding="utf-8") as f:
    f.write("\n".join(svg))
p("  field_heatmap_A.svg saved")

# Line profile along X at y=0
y0_idx = len(y)//2
profile = Intensity[:, y0_idx]
p_max = float(profile.max())

svg2 = ['<svg xmlns="http://www.w3.org/2000/svg" width="800" height="350">']
svg2.append('<rect width="800" height="350" fill="#f8f8f8"/>')
svg2.append('<text x="400" y="30" text-anchor="middle" font-size="16" font-weight="bold">|E|^2 Profile along X (y=0)</text>')

# Grid
for gy in [80, 150, 220, 290]:
    svg2.append(f'<line x1="50" y1="{gy}" x2="750" y2="{gy}" stroke="#ddd" stroke-width="1"/>')

pts = []
for i in range(len(profile)):
    sx = 50 + int(700*i/(len(profile)-1))
    sy = 300 - int(220 * profile[i] / p_max)
    pts.append(f"{sx},{sy}")
svg2.append(f'<polyline points=\"{" ".join(pts)}\" fill="none" stroke="red" stroke-width="2"/>')

svg2.append(f'<text x="400" y="335" text-anchor="middle" font-size="13">X: {x[0]*1e6:.1f} ~ {x[-1]*1e6:.1f} um  |  Peak: {p_max:.3e}</text>')
svg2.append('</svg>')

with open(os.path.join(OUT, "field_profile_A.svg"), "w", encoding="utf-8") as f:
    f.write("\n".join(svg2))
p("  field_profile_A.svg saved")

# ============================================================
# 5. SUMMARY
# ============================================================
p(f"\n{'='*60}")
p(f"         SIMULATION RESULTS - Ge PD Model A (5um)")
p(f"{'='*60}")
p(f"  Design: Ge 5um x 1.5um x 0.35um @ 1550nm TE")
p(f"")
p(f"  Transmission (power out/power in): {T_val:.4f}")
p(f"  Optical absorption in Ge:          {1-T_val:.4f} ({(1-T_val)*100:.1f}%)")
p(f"")
p(f"  For 1mW input optical power:")
p(f"    Absorbed power in Ge: {(1-T_val)*1000:.2f} mW")
p(f"    Photocurrent estimate (@ 1.25 A/W): {(1-T_val)*1000*1.25:.2f} mA")
p(f"")
p(f"  Equivalent responsivity (R = I/P_in):")
p(f"    R = {(1-T_val)*1.25:.3f} A/W (assuming 100% IQE)")
p(f"    R ~ {(1-T_val)*0.8:.3f} A/W (realistic, 65% IQE for PECVD)")
p(f"")
p(f"  Field peak position: x={x[idx[0]]*1e6:.2f}um, y={y[idx[1]]*1e6:.3f}um")
p(f"{'='*60}")

fdtd.close()
