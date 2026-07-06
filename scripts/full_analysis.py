import sys, os
sys.path.insert(0, r"E:\software\ANSYS Inc\v251\Lumerical\api\python")
os.environ["ANSYSLMD_LICENSE_FILE"] = "1055@localhost"
import lumapi, json, math
p = lambda s: print(s, flush=True)

OUT = r"E:\Ph.D_Folder\PECVD-Ge\02_simulations\new_model"
fdtd = lumapi.FDTD(hide=True)
fdtd.load(os.path.join(OUT, "Ge_PD_model_A.fsp"))

# ============================================================
# 1. Transmission analysis
# ============================================================
T_data = fdtd.getresult("field_Ge", "T")
wl = float(T_data["lambda"])
f = float(T_data["f"])
T = float(T_data["T"])
p(f"=== Optical Transmission ===")
p(f"  Wavelength: {wl*1e9:.0f} nm")
p(f"  Frequency: {f*1e-12:.2f} THz")
p(f"  Transmission: {T:.4f}")
p(f"  Absorbed fraction in Ge: {1-T:.4f} ({100*(1-T):.1f}%)")

# ============================================================
# 2. Field distribution
# ============================================================
E_data = fdtd.getresult("field_Ge", "E")
x = E_data["x"]
y = E_data["y"]
z = E_data["z"]
E = E_data["E"]

p(f"\n=== Field Data ===")
p(f"  x range: {float(x.min())*1e6:.1f} ~ {float(x.max())*1e6:.1f} um ({x.shape})")
p(f"  y range: {float(y.min())*1e6:.1f} ~ {float(y.max())*1e6:.1f} um ({y.shape})")
p(f"  z range: {float(z.min())*1e9:.0f} ~ {float(z.max())*1e9:.0f} nm ({z.shape})")
p(f"  E components: {E.shape}")

# Get Ez at center
import numpy as np
Ez = E[:,:,0,2]  # Take z-component at z=0 index (2D Z-normal, so z is single slice)
Intensity = np.abs(Ez)**2
p(f"  |Ez|^2 range: {Intensity.min():.3e} ~ {Intensity.max():.3e}")

# Find max absorption position
idx_max = np.unravel_index(np.argmax(Intensity), Intensity.shape)
x_max = float(x[idx_max[0]]) * 1e6
y_max = float(y[idx_max[1]]) * 1e6
p(f"  Peak |E| field position: x={x_max:.2f}um, y={y_max:.3f}um")

# ============================================================
# 3. Generation rate
# ============================================================
gen = fdtd.getresult("gen_rate", "E")
p(f"\n=== Generation Rate (3D) ===")
gen_x = gen["x"]
gen_y = gen["y"]
gen_z = gen["z"]
gen_E = gen["E"]
p(f"  x range: {float(gen_x.min())*1e6:.1f}~{float(gen_x.max())*1e6:.1f}um ({gen_x.shape})")
p(f"  y range: {float(gen_y.min())*1e6:.1f}~{float(gen_y.max())*1e6:.1f}um ({gen_y.shape})")
p(f"  z range: {float(gen_z.min())*1e6:.3f}~{float(gen_z.max())*1e6:.3f}um ({gen_z.shape})")

# Total absorbed power in Ge
Gen_intensity = np.abs(np.sum(gen_E, axis=-1))  # Sum over E components
p(f"  Generation intensity range: {Gen_intensity.min():.3e} ~ {Gen_intensity.max():.3e}")

# ============================================================
# 4. Generate SVG plots
# ============================================================
p(f"\n=== Generating Plots ===")

# Plot 1: |E|^2 heatmap (field_Ge cross-section)
# Flatten 2D data for plotting
I_plot = Intensity.T  # Transpose so x=horizontal, y=vertical
# Normalize
I_norm = I_plot / I_plot.max()

# Create a simple 2D heatmap SVG
rows, cols = I_norm.shape
p(f"Creating field heatmap ({rows}x{cols})...")

svg = '<svg xmlns="http://www.w3.org/2000/svg" width="800" height="400">\n'
svg += '  <rect width="800" height="400" fill="white"/>\n'

cell_w = 780 / cols
cell_h = 350 / rows

for i in range(rows):
    for j in range(cols):
        val = max(0, min(1, float(I_norm[i, j])))
        # Blue (low) to Red (high) colormap
        r = int(255 * val)
        g = int(100 * (1 - abs(2*val - 1)))
        b = int(255 * (1 - val))
        color = f"#{r:02x}{g:02x}{b:02x}"
        svg += f'  <rect x="{10+j*cell_w:.1f}" y="{30+i*cell_h:.1f}" width="{cell_w+0.5:.1f}" height="{cell_h+0.5:.1f}" fill="{color}" stroke="none"/>\n'

# Labels
x_start = float(x.min())*1e6
x_end = float(x.max())*1e6
y_start = float(y.min())*1e6
y_end = float(y.max())*1e6
svg += f'  <text x="400" y="395" text-anchor="middle" font-size="14">X (um)</text>\n'
svg += f'  <text x="400" y="20" text-anchor="middle" font-size="14" font-weight="bold">|E|^2 Field Distribution in Ge PD</text>\n'
svg += f'  <text x="10" y="390" font-size="11">{x_start:.1f}</text>\n'
svg += f'  <text x="780" y="390" font-size="11">{x_end:.1f}</text>\n'
svg += f'  <text x="10" y="45" font-size="11">{y_end:.3f}um</text>\n'
svg += f'  <text x="10" y="385" font-size="11">{y_start:.3f}um</text>\n'
svg += '</svg>'

heatmap_path = os.path.join(OUT, "field_heatmap_A.svg")
with open(heatmap_path, "w", encoding="utf-8") as f:
    f.write(svg)
p(f"  Heatmap saved: {heatmap_path}")

# Plot 2: Line profile of field along x at y=0
y_center_idx = Intensity.shape[1] // 2
profile_x = Intensity[:, y_center_idx]
x_vals = [float(x[i]) * 1e6 for i in range(len(profile_x))]

profile_svg = '<svg xmlns="http://www.w3.org/2000/svg" width="800" height="300">\n'
profile_svg += '  <rect width="800" height="300" fill="white"/>\n'
profile_svg += '  <text x="400" y="25" text-anchor="middle" font-size="14" font-weight="bold">|E|^2 along X (y=0)</text>\n'

p_scale = 250 / max(profile_x)
pts = []
for i, (xv, pv) in enumerate(zip(x_vals, profile_x)):
    sx = 50 + int(700 * i / (len(x_vals)-1))
    sy = 280 - int(pv * p_scale)
    pts.append(f"{sx},{sy}")
    
polyline = " ".join(pts)
profile_svg += f'  <polyline points="{polyline}" fill="none" stroke="red" stroke-width="2"/>\n'
profile_svg += f'  <text x="400" y="295" text-anchor="middle" font-size="12">X (um): {x_vals[0]:.1f} ~ {x_vals[-1]:.1f}</text>\n'
profile_svg += '</svg>'

profile_path = os.path.join(OUT, "field_profile_A.svg")
with open(profile_path, "w", encoding="utf-8") as f:
    f.write(profile_svg)
p(f"  Profile saved: {profile_path}")

# Summary
p(f"\n=== SUMMARY ===")
p(f"  Optical transmission through Ge: {T:.4f} ({T*100:.1f}%)")
p(f"  Fraction absorbed in Ge: {1-T:.4f} ({(1-T)*100:.1f}%)")
p(f"  Peak field position: x={x_max:.2f}um, y={y_max:.3f}um")
p(f"  Monitor power: {float(fdtd.getresult('field_Ge','power')[0,0].real):.3e} W")

fdtd.close()
