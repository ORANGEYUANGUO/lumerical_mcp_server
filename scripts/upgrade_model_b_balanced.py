import os
import sys
from pathlib import Path

sys.path.insert(0, r"E:\software\ANSYS Inc\v251\Lumerical\api\python")
os.environ.setdefault("ANSYSLMD_LICENSE_FILE", "1055@localhost")

import lumapi


IN_FSP = Path(r"E:\Ph.D_Folder\PECVD-Ge\02_simulations\new_model\Ge_PD_model_B_fine.fsp")
OUT_FSP = Path(r"E:\Ph.D_Folder\PECVD-Ge\02_simulations\new_model\Ge_PD_model_B_balanced.fsp")
OUT_LSF = Path(r"E:\Ph.D_Folder\PECVD-Ge\02_simulations\new_model\upgrade_model_B_balanced.lsf")


def log(message):
    print(message, flush=True)


def get_first_existing(fdtd, names):
    for name in names:
        try:
            fdtd.select(name)
            return name
        except Exception:
            continue
    raise RuntimeError("None of these objects exist: " + ", ".join(names))


def delete_if_exists(fdtd, name):
    try:
        fdtd.select(name)
        fdtd.delete()
        log(f"deleted existing object: {name}")
    except Exception:
        pass


def set_if_exists(fdtd, obj, prop, value):
    try:
        fdtd.setnamed(obj, prop, value)
    except Exception as exc:
        log(f"skip {obj}.{prop}: {exc}")


def add_power_monitor(fdtd, name, x, y_span, z_center, z_span):
    delete_if_exists(fdtd, name)
    fdtd.addpower()
    fdtd.set("name", name)
    fdtd.set("monitor type", "2D X-normal")
    fdtd.set("x", x)
    fdtd.set("y", 0)
    fdtd.set("y span", y_span)
    fdtd.set("z", z_center)
    fdtd.set("z span", z_span)
    fdtd.set("override global monitor settings", 1)
    fdtd.set("frequency points", 1)
    fdtd.set("output power", 1)
    for comp in ["Ex", "Ey", "Ez", "Hx", "Hy", "Hz"]:
        set_if_exists(fdtd, name, f"output {comp}", 0)
    log(f"added {name}: 2D X-normal at x={x:.3e}")


def add_mesh(fdtd, name, x_min, x_max, y_span, z_min, z_max, dx, dy, dz):
    delete_if_exists(fdtd, name)
    fdtd.addmesh()
    fdtd.set("name", name)
    fdtd.set("x min", x_min)
    fdtd.set("x max", x_max)
    fdtd.set("y", 0)
    fdtd.set("y span", y_span)
    fdtd.set("z min", z_min)
    fdtd.set("z max", z_max)
    fdtd.set("override x mesh", 1)
    fdtd.set("override y mesh", 1)
    fdtd.set("override z mesh", 1)
    fdtd.set("dx", dx)
    fdtd.set("dy", dy)
    fdtd.set("dz", dz)
    log(f"added {name}: dx/dy/dz={dx:.1e}/{dy:.1e}/{dz:.1e}")


def build_lsf(ge, monitor, fdtd_region):
    ge_x1, ge_x2, ge_w, ge_z1, ge_z2 = ge
    y_span, z_center, z_span = monitor
    fdtd_x1, fdtd_x2, fdtd_y_span, fdtd_z_center, fdtd_z_span = fdtd_region
    return f"""# Upgrade Ge_PD_model_B_fine.fsp to a memory-friendly balanced optical model.
# This script changes geometry/monitors only. It does not run FDTD.
load("{IN_FSP.as_posix()}");
switchtolayout;

# Remove old power-budget monitors and broad/fine mesh overrides before adding
# the balanced setup. getnamednumber keeps this safe for first-time use.
if (getnamednumber("T_in_Ge") > 0) {{ select("T_in_Ge"); delete; }}
if (getnamednumber("T_out_Ge") > 0) {{ select("T_out_Ge"); delete; }}
if (getnamednumber("R_in") > 0) {{ select("R_in"); delete; }}
if (getnamednumber("P_in") > 0) {{ select("P_in"); delete; }}
if (getnamednumber("P_out") > 0) {{ select("P_out"); delete; }}
if (getnamednumber("mesh") > 0) {{ select("mesh"); delete; }}
if (getnamednumber("mesh_Ge") > 0) {{ select("mesh_Ge"); delete; }}
if (getnamednumber("mesh_Ge_balanced") > 0) {{ select("mesh_Ge_balanced"); delete; }}
if (getnamednumber("mesh_Ge_coupling") > 0) {{ select("mesh_Ge_coupling"); delete; }}

# Reduce global domain cost while keeping the full Ge absorber and buffer.
setnamed("FDTD","x min",{fdtd_x1:.16e});
setnamed("FDTD","x max",{fdtd_x2:.16e});
setnamed("FDTD","y",0);
setnamed("FDTD","y span",{fdtd_y_span:.16e});
setnamed("FDTD","z",{fdtd_z_center:.16e});
setnamed("FDTD","z span",{fdtd_z_span:.16e});
setnamed("FDTD","mesh accuracy",2);
setnamed("FDTD","simulation time",1e-12);

# Keep single-wavelength monitors to reduce saved data size.
setnamed("field_Ge","monitor type","2D Z-normal");
setnamed("field_Ge","x min",{ge_x1:.16e});
setnamed("field_Ge","x max",{ge_x2:.16e});
setnamed("field_Ge","y",0);
setnamed("field_Ge","y span",{ge_w + 0.4e-6:.16e});
setnamed("field_Ge","z",{(ge_z1 + ge_z2) / 2:.16e});
setnamed("field_Ge","override global monitor settings",1);
setnamed("field_Ge","frequency points",1);
setnamed("field_Ge","output power",1);
setnamed("field_Ge","output Ex",1);
setnamed("field_Ge","output Ey",1);
setnamed("field_Ge","output Ez",1);
setnamed("field_Ge","output Hx",0);
setnamed("field_Ge","output Hy",0);
setnamed("field_Ge","output Hz",0);

setnamed("gen_rate","monitor type","3D");
setnamed("gen_rate","x min",{ge_x1:.16e});
setnamed("gen_rate","x max",{ge_x2:.16e});
setnamed("gen_rate","y",0);
setnamed("gen_rate","y span",{ge_w + 0.2e-6:.16e});
setnamed("gen_rate","z min",{max(ge_z1 - 0.02e-6, -0.05e-6):.16e});
setnamed("gen_rate","z max",{ge_z2 + 0.02e-6:.16e});
setnamed("gen_rate","override global monitor settings",1);
setnamed("gen_rate","frequency points",1);
setnamed("gen_rate","output power",1);
setnamed("gen_rate","output Ex",0);
setnamed("gen_rate","output Ey",1);
setnamed("gen_rate","output Ez",1);
setnamed("gen_rate","output Hx",0);
setnamed("gen_rate","output Hy",1);
setnamed("gen_rate","output Hz",1);

# X-normal power-budget monitors.
addpower; set("name","T_in_Ge"); set("monitor type","2D X-normal"); set("x",{ge_x1 - 0.2e-6:.16e}); set("y",0); set("y span",{y_span:.16e}); set("z",{z_center:.16e}); set("z span",{z_span:.16e}); set("override global monitor settings",1); set("frequency points",1); set("output power",1);
addpower; set("name","T_out_Ge"); set("monitor type","2D X-normal"); set("x",{ge_x2 + 0.2e-6:.16e}); set("y",0); set("y span",{y_span:.16e}); set("z",{z_center:.16e}); set("z span",{z_span:.16e}); set("override global monitor settings",1); set("frequency points",1); set("output power",1);
addpower; set("name","R_in"); set("monitor type","2D X-normal"); set("x",-1.5e-6); set("y",0); set("y span",{y_span:.16e}); set("z",{z_center:.16e}); set("z span",{z_span:.16e}); set("override global monitor settings",1); set("frequency points",1); set("output power",1);

# Local mesh only; avoid making the whole FDTD region fine.
addmesh; set("name","mesh_Ge_balanced"); set("x min",{ge_x1 - 0.2e-6:.16e}); set("x max",{ge_x2 + 0.2e-6:.16e}); set("y",0); set("y span",{ge_w + 0.4e-6:.16e}); set("z min",{max(ge_z1 - 0.03e-6, -0.05e-6):.16e}); set("z max",{ge_z2 + 0.03e-6:.16e}); set("override x mesh",1); set("override y mesh",1); set("override z mesh",1); set("dx",15e-9); set("dy",8e-9); set("dz",8e-9);
addmesh; set("name","mesh_Ge_coupling"); set("x min",{ge_x1 - 0.6e-6:.16e}); set("x max",{ge_x1 + 0.8e-6:.16e}); set("y",0); set("y span",{ge_w + 0.6e-6:.16e}); set("z min",{max(ge_z1 - 0.05e-6, -0.08e-6):.16e}); set("z max",{ge_z2 + 0.05e-6:.16e}); set("override x mesh",1); set("override y mesh",1); set("override z mesh",1); set("dx",10e-9); set("dy",8e-9); set("dz",8e-9);

save("{OUT_FSP.as_posix()}");
"""


def main():
    if not IN_FSP.exists():
        raise FileNotFoundError(IN_FSP)

    fdtd = lumapi.FDTD(filename=str(IN_FSP), hide=True)
    try:
        fdtd.switchtolayout()
        ge_name = get_first_existing(fdtd, ["Ge", "Ge_PD"])
        fdtd_name = get_first_existing(fdtd, ["FDTD"])

        ge_x1 = float(fdtd.getnamed(ge_name, "x min"))
        ge_x2 = float(fdtd.getnamed(ge_name, "x max"))
        ge_w = float(fdtd.getnamed(ge_name, "y span"))
        ge_z1 = float(fdtd.getnamed(ge_name, "z min"))
        ge_z2 = float(fdtd.getnamed(ge_name, "z max"))
        ge_h = ge_z2 - ge_z1

        fdtd_x1 = min(float(fdtd.getnamed(fdtd_name, "x min")), ge_x1 - 12e-6)
        fdtd_x2 = max(float(fdtd.getnamed(fdtd_name, "x max")), ge_x2 + 2e-6)
        fdtd_y_span = min(float(fdtd.getnamed(fdtd_name, "y span")), 3.0e-6)
        fdtd_z_center = -0.1e-6
        fdtd_z_span = 2.2e-6

        monitor_y_span = min(fdtd_y_span - 0.4e-6, max(ge_w + 1.0e-6, 2.0e-6))
        monitor_z_center = ge_z1 + ge_h / 2
        monitor_z_span = 1.2e-6

        log(f"loaded: {IN_FSP}")
        log(f"Ge: x={ge_x1:.3e}..{ge_x2:.3e}, y_span={ge_w:.3e}, z={ge_z1:.3e}..{ge_z2:.3e}")

        # FDTD: keep full absorber, shrink transverse domain, reduce global mesh pressure.
        set_if_exists(fdtd, fdtd_name, "x min", fdtd_x1)
        set_if_exists(fdtd, fdtd_name, "x max", fdtd_x2)
        set_if_exists(fdtd, fdtd_name, "y", 0)
        set_if_exists(fdtd, fdtd_name, "y span", fdtd_y_span)
        set_if_exists(fdtd, fdtd_name, "z", fdtd_z_center)
        set_if_exists(fdtd, fdtd_name, "z span", fdtd_z_span)
        set_if_exists(fdtd, fdtd_name, "mesh accuracy", 2)
        set_if_exists(fdtd, fdtd_name, "simulation time", 1e-12)

        # Source single wavelength if an expected source name is present.
        for src_name in ["src", "source", "mode_source"]:
            try:
                fdtd.select(src_name)
            except Exception:
                continue
            set_if_exists(fdtd, src_name, "wavelength start", 1.55e-6)
            set_if_exists(fdtd, src_name, "wavelength stop", 1.55e-6)
            set_if_exists(fdtd, src_name, "center wavelength", 1.55e-6)
            log(f"single-wavelength source settings applied to: {src_name}")
            break

        # Keep field_Ge as a qualitative z-normal field monitor, not x transmission.
        field_name = get_first_existing(fdtd, ["field_Ge"])
        set_if_exists(fdtd, field_name, "monitor type", "2D Z-normal")
        set_if_exists(fdtd, field_name, "x min", ge_x1)
        set_if_exists(fdtd, field_name, "x max", ge_x2)
        set_if_exists(fdtd, field_name, "y", 0)
        set_if_exists(fdtd, field_name, "y span", ge_w + 0.4e-6)
        set_if_exists(fdtd, field_name, "z", monitor_z_center)
        set_if_exists(fdtd, field_name, "override global monitor settings", 1)
        set_if_exists(fdtd, field_name, "frequency points", 1)
        set_if_exists(fdtd, field_name, "output power", 1)
        for comp in ["Ex", "Ey", "Ez"]:
            set_if_exists(fdtd, field_name, f"output {comp}", 1)
        for comp in ["Hx", "Hy", "Hz"]:
            set_if_exists(fdtd, field_name, f"output {comp}", 0)

        # Keep only the field components required for Sx on the 3D monitor.
        gen_name = get_first_existing(fdtd, ["gen_rate", "generation rate"])
        set_if_exists(fdtd, gen_name, "monitor type", "3D")
        set_if_exists(fdtd, gen_name, "x min", ge_x1)
        set_if_exists(fdtd, gen_name, "x max", ge_x2)
        set_if_exists(fdtd, gen_name, "y", 0)
        set_if_exists(fdtd, gen_name, "y span", ge_w + 0.2e-6)
        set_if_exists(fdtd, gen_name, "z min", max(ge_z1 - 0.02e-6, -0.05e-6))
        set_if_exists(fdtd, gen_name, "z max", ge_z2 + 0.02e-6)
        set_if_exists(fdtd, gen_name, "override global monitor settings", 1)
        set_if_exists(fdtd, gen_name, "frequency points", 1)
        set_if_exists(fdtd, gen_name, "output Ex", 0)
        set_if_exists(fdtd, gen_name, "output Ey", 1)
        set_if_exists(fdtd, gen_name, "output Ez", 1)
        set_if_exists(fdtd, gen_name, "output Hx", 0)
        set_if_exists(fdtd, gen_name, "output Hy", 1)
        set_if_exists(fdtd, gen_name, "output Hz", 1)
        set_if_exists(fdtd, gen_name, "output power", 1)

        # Replace old/generated monitor and mesh variants with the balanced setup.
        for name in ["T_in_Ge", "T_out_Ge", "R_in", "P_in", "P_out"]:
            delete_if_exists(fdtd, name)
        add_power_monitor(fdtd, "T_in_Ge", ge_x1 - 0.2e-6, monitor_y_span, monitor_z_center, monitor_z_span)
        add_power_monitor(fdtd, "T_out_Ge", ge_x2 + 0.2e-6, monitor_y_span, monitor_z_center, monitor_z_span)
        add_power_monitor(fdtd, "R_in", -1.5e-6, monitor_y_span, monitor_z_center, monitor_z_span)

        for name in ["mesh", "mesh_Ge", "mesh_Ge_balanced", "mesh_Ge_coupling"]:
            delete_if_exists(fdtd, name)
        add_mesh(fdtd, "mesh_Ge_balanced", ge_x1 - 0.2e-6, ge_x2 + 0.2e-6,
                 ge_w + 0.4e-6, max(ge_z1 - 0.03e-6, -0.05e-6), ge_z2 + 0.03e-6,
                 15e-9, 8e-9, 8e-9)
        add_mesh(fdtd, "mesh_Ge_coupling", ge_x1 - 0.6e-6, ge_x1 + 0.8e-6,
                 ge_w + 0.6e-6, max(ge_z1 - 0.05e-6, -0.08e-6), ge_z2 + 0.05e-6,
                 10e-9, 8e-9, 8e-9)

        lsf = build_lsf(
            (ge_x1, ge_x2, ge_w, ge_z1, ge_z2),
            (monitor_y_span, monitor_z_center, monitor_z_span),
            (fdtd_x1, fdtd_x2, fdtd_y_span, fdtd_z_center, fdtd_z_span),
        )
        OUT_LSF.write_text(lsf, encoding="utf-8")
        log(f"wrote Lumerical script: {OUT_LSF}")

        fdtd.save(str(OUT_FSP))
        log(f"saved upgraded project: {OUT_FSP}")
    finally:
        try:
            fdtd.close()
        except Exception:
            pass


if __name__ == "__main__":
    main()
