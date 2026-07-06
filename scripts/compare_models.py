import sys, os
sys.path.insert(0, r"E:\software\ANSYS Inc\v251\Lumerical\api\python")
os.environ["ANSYSLMD_LICENSE_FILE"] = "1055@localhost"
import lumapi, numpy as np
p = lambda s: print(s, flush=True)

def inspect(fsp_path, label):
    p(f"\n{'='*60}")
    p(f"  {label}")
    p(f"  {fsp_path}")
    p(f"{'='*60}")

    fdtd = lumapi.FDTD(hide=True)
    fdtd.load(fsp_path)

    # === Monitor Info ===
    p("\n--- Monitors ---")
    monitor_names = ["field_Ge","gen_rate","P_in","P_out","profile","monitor","generation","field"]
    for m in monitor_names:
        try:
            # Get monitor type
            mtype = fdtd.getnamed(m, "monitor type")
            p(f"  [{m}] type={mtype}")
        except: pass
    
    # Get results for each monitor
    result_types = ["T","E","H","power","generation"]
    for m in monitor_names:
        found = False
        for r in result_types:
            try:
                data = fdtd.getresult(m, r)
                if hasattr(data, "keys"):
                    for k in data:
                        if not k.startswith("_"):
                            v = data[k]
                            if hasattr(v, "shape"):
                                p(f"  [{m}] {r}.{k}: shape={v.shape}")
                            else:
                                p(f"  [{m}] {r}.{k}: {v}")
                    found = True
                    break
                elif hasattr(data, "shape"):
                    p(f"  [{m}] {r}: shape={data.shape}")
                    found = True
                    break
            except: pass

    # === Mesh Info ===
    p("\n--- Mesh ---")
    mesh_names = ["mesh_Ge","mesh","mesh_override"]
    for mn in mesh_names:
        try:
            dx = fdtd.getnamed(mn, "dx")
            dy = fdtd.getnamed(mn, "dy")
            dz = fdtd.getnamed(mn, "dz")
            xmin = fdtd.getnamed(mn, "x min")
            xmax = fdtd.getnamed(mn, "x max")
            n_x = int((xmax - xmin) / dx)
            n_y = int((fdtd.getnamed(mn, "y span")) / dy)
            n_z = int((fdtd.getnamed(mn, "z max") - fdtd.getnamed(mn, "z min")) / dz)
            p(f"  [{mn}] dx={dx*1e9:.0f}nm dy={dy*1e9:.0f}nm dz={dz*1e9:.0f}nm")
            p(f"         grid points: {n_x}x{n_y}x{n_z} = {n_x*n_y*n_z:,} total")
        except: pass

    # FDTD global mesh
    try:
        acc = fdtd.getnamed("FDTD", "mesh accuracy")
        p(f"\n  FDTD mesh accuracy: {acc}")
    except: pass

    # === Structure dimensions ===
    p("\n--- Structure Dimensions ---")
    # Get Ge and monitor field shapes to compare resolution
    try:
        E_data = fdtd.getresult("field_Ge", "E")
        x_f = np.squeeze(E_data["x"])
        y_f = np.squeeze(E_data["y"])
        p(f"  Field monitor spatial points: {len(x_f)}x{len(y_f)} = {len(x_f)*len(y_f):,}")

        # Estimate actual spatial step from field data
        if len(x_f) > 1:
            dx_field = (x_f[-1]-x_f[0])/(len(x_f)-1)
            p(f"  Field x step: {dx_field*1e9:.1f}nm")
        if len(y_f) > 1:
            dy_field = (y_f[-1]-y_f[0])/(len(y_f)-1)
            p(f"  Field y step: {dy_field*1e9:.1f}nm")
    except:
        p("  (no field_Ge monitor)")

    # Try alternative monitor names
    alt_monitors = ["profile","monitor","generation"]
    for am in alt_monitors:
        try:
            E_data = fdtd.getresult(am, "E")
            x_f = np.squeeze(E_data["x"])
            y_f = np.squeeze(E_data["y"])
            p(f"  [{am}] Field points: {len(x_f)}x{len(y_f)} = {len(x_f)*len(y_f):,}")
            if len(x_f) > 1:
                p(f"  [{am}] x step: {(x_f[-1]-x_f[0])/(len(x_f)-1)*1e9:.1f}nm")
            if len(y_f) > 1:
                p(f"  [{am}] y step: {(y_f[-1]-y_f[0])/(len(y_f)-1)*1e9:.1f}nm")
            break
        except:
            pass

    # === Transmission results ===
    p("\n--- Optical Results ---")
    for m in monitor_names:
        try:
            T_data = fdtd.getresult(m, "T")
            wl = float(np.squeeze(T_data["lambda"]))
            T_val = float(np.squeeze(T_data["T"]))
            p(f"  [{m}] Transmission T: {T_val:.4f} ({T_val*100:.1f}%) @ {wl*1e9:.0f}nm")
            p(f"           Absorption: {1-T_val:.4f} ({(1-T_val)*100:.1f}%)")
        except: pass

    fdtd.close()

# Inspect both models
inspect(r"E:\Ph.D_Folder\PECVD-Ge\02_simulations\new_model\Ge_PD_model_A.fsp", "MODEL A (New)")
inspect(r"E:\Ph.D_Folder\PECVD-Ge\02_simulations\Opt\Opt\Opt.fsp", "MODEL Opt.fsp (Original)")
