"""Build a 2D COMSOL dark-IV check for the FDTD-derived Au-Ge MSM section.

The 3D FDTD geometry is long in x and very thin in y/z, which can make the
Semiconductor equations numerically stiff. This 2D dark model keeps the Ge/Au
cross-section and scales the terminal current by the FDTD x length. It is a
diagnostic model for contact/material/solver health, not the final light model.
"""

import argparse
import csv
import json
import math
import os
import subprocess
import sys


ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import comsol_mcp_server as comsol


COMSOL_COMPILE = r"E:\software\COMSOL\COMSOL64\Multiphysics\bin\win64\comsolcompile.exe"
COMSOL_BATCH = r"E:\software\COMSOL\COMSOL64\Multiphysics\bin\win64\comsolbatch.exe"

GEOMETRY = {
    "x_length": 11.935e-6 - 1.9e-6,
    "ge_y_min": -50e-9,
    "ge_y_max": 50e-9,
    "metal_y_min": -1.074468e-6,
    "metal_y_max": 1.074468e-6,
    "z_min": 0.0,
    "z_max": 220e-9,
}


def _safe_run_name(name):
    return "".join(ch if ch.isalnum() or ch in "._-" else "_" for ch in name)


def _run_dir(run_name):
    return os.path.join(comsol.RUNS_ROOT, _safe_run_name(run_name))


def _j(path):
    return path.replace("\\", "/")


def _fmt(value):
    return f"{value:.12e}"


def _geometry_from_args(args):
    return {
        "x_length": args.x_length,
        "ge_y_min": -args.ge_half_width,
        "ge_y_max": args.ge_half_width,
        "metal_y_min": -args.metal_half_width,
        "metal_y_max": args.metal_half_width,
        "z_min": 0.0,
        "z_max": args.ge_height,
    }


def _write_java(java_path, run_dir, geometry, voltages, mesh_size, nd0, na0, mun0, mup0):
    g = geometry
    ge_x0 = g["ge_y_min"]
    ge_w = g["ge_y_max"] - g["ge_y_min"]
    z0 = g["z_min"]
    h = g["z_max"] - g["z_min"]
    contact_gap = 2e-9
    left_x0 = g["metal_y_min"]
    left_w = g["ge_y_min"] - g["metal_y_min"] - contact_gap
    right_x0 = g["ge_y_max"] + contact_gap
    right_w = g["metal_y_max"] - g["ge_y_max"] - contact_gap
    voltage_list = ", ".join(f"{value:.12e}" for value in voltages)
    java = f"""
import com.comsol.model.*;
import com.comsol.model.util.*;

public class FdtdAuGe2dDarkModel {{
  private static double evalCurrent(Model model) {{
    String[] candidates = new String[] {{
      "Lx*intRight(semi.JnX+semi.JpX)",
      "-Lx*intRight(semi.JnX+semi.JpX)",
      "Lx*intRight(JnX+JpX)",
      "-Lx*intRight(JnX+JpX)",
      "semi.mc_right.I0",
      "semi.I0_2",
      "semi.I0_1"
    }};
    for (String expr : candidates) {{
      try {{
        model.result().numerical("evalI").set("data", "dset1");
        model.result().numerical("evalI").set("expr", new String[]{{expr}});
        model.result().numerical("evalI").set("unit", new String[]{{"A"}});
        model.result().numerical("evalI").setResult();
        double[][] real = model.result().numerical("evalI").getReal();
        if (real.length > 0 && real[0].length > 0 && Double.isFinite(real[0][0])) {{
          System.out.println("FDTD_AU_GE_2D_CURRENT_EXPR_SELECTED," + expr);
          return real[0][0];
        }}
      }} catch (Exception ex) {{
        System.out.println("FDTD_AU_GE_2D_CURRENT_EXPR_FAILED," + expr + "," + ex.getMessage());
      }}
    }}
    return Double.NaN;
  }}

  public static void main(String[] args) throws Exception {{
    ModelUtil.initStandalone(true);
    Model model = ModelUtil.create("Model");
    model.modelPath("{_j(run_dir)}");
    model.label("fdtd_au_ge_2d_dark_model.mph");

    model.param().set("Lx", "{_fmt(g['x_length'])}[m]");
    model.param().set("Vbias", "0[V]");
    model.param().set("Nd0", "{_fmt(nd0)}[1/m^3]");
    model.param().set("Na0", "{_fmt(na0)}[1/m^3]");
    model.param().set("mun0", "{_fmt(mun0)}[m^2/(V*s)]");
    model.param().set("mup0", "{_fmt(mup0)}[m^2/(V*s)]");
    model.param().set("taun0", "1e-10[s]");
    model.param().set("taup0", "1e-10[s]");
    model.param().set("Eg0_ge", "0.66[V]");
    model.param().set("chi0_ge", "4.0[V]");
    model.param().set("epsr_ge", "16.2");
    model.param().set("Nc_ge", "1.04e25[1/m^3]");
    model.param().set("Nv_ge", "6.0e24[1/m^3]");

    model.component().create("comp1", true);
    model.component("comp1").geom().create("geom1", 2);
    model.component("comp1").geom("geom1").lengthUnit("m");

    model.component("comp1").geom("geom1").create("ge", "Rectangle");
    model.component("comp1").geom("geom1").feature("ge").set("base", "corner");
    model.component("comp1").geom("geom1").feature("ge").set("pos", new String[]{{"{_fmt(ge_x0)}", "{_fmt(z0)}"}});
    model.component("comp1").geom("geom1").feature("ge").set("size", new String[]{{"{_fmt(ge_w)}", "{_fmt(h)}"}});

    model.component("comp1").geom("geom1").create("lAu", "Rectangle");
    model.component("comp1").geom("geom1").feature("lAu").set("base", "corner");
    model.component("comp1").geom("geom1").feature("lAu").set("pos", new String[]{{"{_fmt(left_x0)}", "{_fmt(z0)}"}});
    model.component("comp1").geom("geom1").feature("lAu").set("size", new String[]{{"{_fmt(left_w)}", "{_fmt(h)}"}});

    model.component("comp1").geom("geom1").create("rAu", "Rectangle");
    model.component("comp1").geom("geom1").feature("rAu").set("base", "corner");
    model.component("comp1").geom("geom1").feature("rAu").set("pos", new String[]{{"{_fmt(right_x0)}", "{_fmt(z0)}"}});
    model.component("comp1").geom("geom1").feature("rAu").set("size", new String[]{{"{_fmt(right_w)}", "{_fmt(h)}"}});
    model.component("comp1").geom("geom1").run();

    model.component("comp1").selection().create("ge_domain", "Box");
    model.component("comp1").selection("ge_domain").geom("geom1", 2);
    model.component("comp1").selection("ge_domain").set("entitydim", 2);
    model.component("comp1").selection("ge_domain").set("condition", "inside");
    model.component("comp1").selection("ge_domain").set("xmin", {_fmt(ge_x0)} - 1e-12);
    model.component("comp1").selection("ge_domain").set("xmax", {_fmt(g['ge_y_max'])} + 1e-12);
    model.component("comp1").selection("ge_domain").set("ymin", {_fmt(z0)} - 1e-12);
    model.component("comp1").selection("ge_domain").set("ymax", {_fmt(g['z_max'])} + 1e-12);

    model.component("comp1").selection().create("left_contact", "Box");
    model.component("comp1").selection("left_contact").geom("geom1", 1);
    model.component("comp1").selection("left_contact").set("entitydim", 1);
    model.component("comp1").selection("left_contact").set("condition", "inside");
    model.component("comp1").selection("left_contact").set("xmin", {_fmt(g['ge_y_min'])} - 1e-12);
    model.component("comp1").selection("left_contact").set("xmax", {_fmt(g['ge_y_min'])} + 1e-12);
    model.component("comp1").selection("left_contact").set("ymin", {_fmt(z0)} - 1e-12);
    model.component("comp1").selection("left_contact").set("ymax", {_fmt(g['z_max'])} + 1e-12);

    model.component("comp1").selection().create("right_contact", "Box");
    model.component("comp1").selection("right_contact").geom("geom1", 1);
    model.component("comp1").selection("right_contact").set("entitydim", 1);
    model.component("comp1").selection("right_contact").set("condition", "inside");
    model.component("comp1").selection("right_contact").set("xmin", {_fmt(g['ge_y_max'])} - 1e-12);
    model.component("comp1").selection("right_contact").set("xmax", {_fmt(g['ge_y_max'])} + 1e-12);
    model.component("comp1").selection("right_contact").set("ymin", {_fmt(z0)} - 1e-12);
    model.component("comp1").selection("right_contact").set("ymax", {_fmt(g['z_max'])} + 1e-12);

    int[] geDomain = model.component("comp1").selection("ge_domain").entities(2);
    int[] leftContact = model.component("comp1").selection("left_contact").entities(1);
    int[] rightContact = model.component("comp1").selection("right_contact").entities(1);
    System.out.println("FDTD_AU_GE_2D_GE_DOMAIN_COUNT," + geDomain.length);
    System.out.println("FDTD_AU_GE_2D_LEFT_CONTACT_COUNT," + leftContact.length);
    System.out.println("FDTD_AU_GE_2D_RIGHT_CONTACT_COUNT," + rightContact.length);

    model.component("comp1").physics().create("semi", "Semiconductor", "geom1");
    model.component("comp1").physics("semi").selection().set(geDomain);
    model.component("comp1").physics("semi").feature("smm1").set("mun_mat", "userdef");
    model.component("comp1").physics("semi").feature("smm1").set("mun", "mun0");
    model.component("comp1").physics("semi").feature("smm1").set("mup_mat", "userdef");
    model.component("comp1").physics("semi").feature("smm1").set("mup", "mup0");
    model.component("comp1").physics("semi").feature("smm1").set("epsilonr_mat", "userdef");
    model.component("comp1").physics("semi").feature("smm1").set("epsilonr", new String[]{{"epsr_ge", "0", "0", "0", "epsr_ge", "0", "0", "0", "epsr_ge"}});
    model.component("comp1").physics("semi").feature("smm1").set("Eg0_mat", "userdef");
    model.component("comp1").physics("semi").feature("smm1").set("Eg0", "Eg0_ge");
    model.component("comp1").physics("semi").feature("smm1").set("chi0_mat", "userdef");
    model.component("comp1").physics("semi").feature("smm1").set("chi0", "chi0_ge");
    model.component("comp1").physics("semi").feature("smm1").set("Nc_mat", "userdef");
    model.component("comp1").physics("semi").feature("smm1").set("Nc", "Nc_ge");
    model.component("comp1").physics("semi").feature("smm1").set("Nv_mat", "userdef");
    model.component("comp1").physics("semi").feature("smm1").set("Nv", "Nv_ge");

    model.component("comp1").physics("semi").create("adm1", "AnalyticDopingModel", 2);
    model.component("comp1").physics("semi").feature("adm1").selection().set(geDomain);
    model.component("comp1").physics("semi").feature("adm1").set("NDc", "Nd0");
    model.component("comp1").physics("semi").feature("adm1").set("NAc", "Na0");

    model.component("comp1").physics("semi").create("tar1", "TrapAssistedRecombination", 2);
    model.component("comp1").physics("semi").feature("tar1").selection().set(geDomain);
    model.component("comp1").physics("semi").feature("tar1").set("taun_mat", "userdef");
    model.component("comp1").physics("semi").feature("tar1").set("taun", "taun0");
    model.component("comp1").physics("semi").feature("tar1").set("taup_mat", "userdef");
    model.component("comp1").physics("semi").feature("tar1").set("taup", "taup0");

    model.component("comp1").physics("semi").create("mc_left", "MetalContact", 1);
    model.component("comp1").physics("semi").feature("mc_left").selection().set(leftContact);
    model.component("comp1").physics("semi").feature("mc_left").set("ContactType", "ohmic");
    model.component("comp1").physics("semi").feature("mc_left").set("V0", "0[V]");
    model.component("comp1").physics("semi").create("mc_right", "MetalContact", 1);
    model.component("comp1").physics("semi").feature("mc_right").selection().set(rightContact);
    model.component("comp1").physics("semi").feature("mc_right").set("ContactType", "ohmic");
    model.component("comp1").physics("semi").feature("mc_right").set("V0", "Vbias");

    model.component("comp1").mesh().create("mesh1");
    model.component("comp1").mesh("mesh1").autoMeshSize({int(mesh_size)});
    model.component("comp1").mesh("mesh1").run();

    model.study().create("std1");
    model.study("std1").create("stat", "Stationary");
    model.study("std1").createAutoSequences("all");
    try {{
      model.sol("sol1").feature("s1").feature("fc1").set("maxiter", "200");
      System.out.println("FDTD_AU_GE_2D_SOLVER_FC_MAXITER,ok");
    }} catch (Exception ex) {{
      System.out.println("FDTD_AU_GE_2D_SOLVER_FC_MAXITER,failed," + ex.toString().replace(',', ';'));
    }}
    model.component("comp1").cpl().create("intRight", "Integration");
    model.component("comp1").cpl("intRight").selection().geom("geom1", 1);
    model.component("comp1").cpl("intRight").selection().set(rightContact);
    model.result().numerical().create("evalI", "EvalGlobal");

    double[] voltages = new double[]{{ {voltage_list} }};
    System.out.println("FDTD_AU_GE_2D_DARK_IV_HEADER,Vbias_V,current_A");
    for (double voltage : voltages) {{
      double current = Double.NaN;
      boolean failed = false;
      model.param().set("Vbias", Double.toString(voltage) + "[V]");
      try {{
        model.sol("sol1").runAll();
        current = evalCurrent(model);
      }} catch (Exception ex) {{
        failed = true;
        String msg = ex.toString().replace('\\n', ' ').replace('\\r', ' ').replace(',', ';');
        System.out.println("FDTD_AU_GE_2D_DARK_SOLVE_FAILED," + voltage + "," + msg);
      }}
      System.out.println("FDTD_AU_GE_2D_DARK_IV," + voltage + "," + current);
      if (failed) {{
        System.out.println("FDTD_AU_GE_2D_STOPPED_AFTER_FAILURE," + voltage);
        break;
      }}
    }}
    model.save("{_j(os.path.join(run_dir, "model.mph"))}");
  }}
}}
"""
    with open(java_path, "w", encoding="utf-8") as handle:
        handle.write(java)


def _parse_rows(text):
    rows = []
    for line in text.splitlines():
        if not line.startswith("FDTD_AU_GE_2D_DARK_IV,"):
            continue
        _tag, voltage, current = line.split(",", 2)
        rows.append({
            "Vbias_V": float(voltage),
            "current_A": float(current) if current.lower() != "nan" else math.nan,
            "abs_current_A": abs(float(current)) if current.lower() != "nan" else math.nan,
        })
    return rows


def _write_csv(path, rows):
    with open(path, "w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=["Vbias_V", "current_A", "abs_current_A"])
        writer.writeheader()
        writer.writerows(rows)


def _write_mat(path, rows):
    try:
        from scipy.io import savemat
    except Exception as exc:
        return {"status": "skipped", "reason": f"scipy unavailable: {exc}"}
    savemat(path, {
        "V": [row["Vbias_V"] for row in rows],
        "I_dark": [row["current_A"] for row in rows],
        "I_dark_abs": [row["abs_current_A"] for row in rows],
        "notes": "2D dark-IV diagnostic scaled by FDTD x length",
    })
    return {"status": "ok", "path": path}


def _plot(path, rows):
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except Exception as exc:
        return {"status": "skipped", "reason": f"matplotlib unavailable: {exc}"}
    finite = [row for row in rows if math.isfinite(row["abs_current_A"])]
    if not finite:
        return {"status": "skipped", "reason": "no finite currents"}
    fig, ax = plt.subplots(figsize=(6.2, 4.2), dpi=180)
    ax.plot([row["Vbias_V"] for row in finite], [row["abs_current_A"] for row in finite], "o-")
    ax.set_xlabel("Right contact bias (V)")
    ax.set_ylabel("|Dark current| (A)")
    ax.set_title("FDTD Au-Ge 2D dark IV diagnostic")
    ax.grid(True, alpha=0.3)
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)
    return {"status": "ok", "path": path}


def build(args):
    run_dir = _run_dir(args.run_name)
    os.makedirs(run_dir, exist_ok=True)
    java_path = os.path.join(run_dir, "FdtdAuGe2dDarkModel.java")
    class_path = os.path.join(run_dir, "FdtdAuGe2dDarkModel.class")
    if os.path.exists(class_path):
        os.remove(class_path)
    geometry = _geometry_from_args(args)
    _write_java(java_path, run_dir, geometry, args.voltages, args.mesh_size, args.nd0, args.na0, args.mun0, args.mup0)
    compile_result = subprocess.run(
        [COMSOL_COMPILE, java_path],
        cwd=run_dir,
        text=True,
        encoding="utf-8",
        errors="replace",
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        timeout=180,
    )
    batch_result = None
    if compile_result.returncode == 0 and os.path.exists(class_path):
        batch_result = subprocess.run(
            [COMSOL_BATCH, "-inputfile", class_path],
            cwd=run_dir,
            text=True,
            encoding="utf-8",
            errors="replace",
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=600,
        )
    log_path = os.path.join(run_dir, "build.log")
    with open(log_path, "w", encoding="utf-8") as handle:
        handle.write("===== COMPILE =====\n")
        handle.write(compile_result.stdout)
        handle.write(compile_result.stderr)
        if batch_result:
            handle.write("\n===== BATCH =====\n")
            handle.write(batch_result.stdout)
            handle.write(batch_result.stderr)
    text = (batch_result.stdout if batch_result else "") + (batch_result.stderr if batch_result else "")
    rows = _parse_rows(text)
    csv_path = os.path.join(run_dir, "dark_iv.csv")
    mat_path = os.path.join(run_dir, "dark_iv.mat")
    png_path = os.path.join(run_dir, "dark_iv.png")
    if rows:
        _write_csv(csv_path, rows)
    mat_status = _write_mat(mat_path, rows) if rows else {"status": "skipped", "reason": "no rows"}
    plot_status = _plot(png_path, rows) if rows else {"status": "skipped", "reason": "no rows"}
    finite = [row for row in rows if math.isfinite(row["current_A"])]
    manifest = {
        "run_name": args.run_name,
        "run_dir": run_dir,
        "model_file": os.path.join(run_dir, "model.mph"),
        "java_file": java_path,
        "log_file": log_path,
        "dark_iv_csv": csv_path,
        "dark_iv_mat": mat_path,
        "dark_iv_png": png_path,
        "dark_iv_rows": rows,
        "dark_iv_finite_points": len(finite),
        "dark_iv_total_points": len(rows),
        "dark_iv_status": "success" if rows and len(finite) == len(rows) else "partial_or_failed",
        "geometry_m": geometry,
        "mesh_size": args.mesh_size,
        "semiconductor_params": {
            "Nd0_1_per_m3": args.nd0,
            "Na0_1_per_m3": args.na0,
            "mun0_m2_per_Vs": args.mun0,
            "mup0_m2_per_Vs": args.mup0,
        },
        "purpose": "2D dark-IV diagnostic; current scaled by FDTD x length",
        "mat_status": mat_status,
        "plot_status": plot_status,
        "compile_returncode": compile_result.returncode,
        "batch_returncode": batch_result.returncode if batch_result else None,
        "stdout_markers": [line for line in text.splitlines() if line.startswith("FDTD_AU_GE_2D_")],
    }
    with open(os.path.join(run_dir, "build_manifest.json"), "w", encoding="utf-8") as handle:
        json.dump(manifest, handle, indent=2)
    return manifest


def parse_args(argv):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-name", default="fdtd_au_ge_2d_dark_v1")
    parser.add_argument("--voltage-csv", default="0,-1e-3,-1e-2,-5e-2,-0.1,-0.3,-1")
    parser.add_argument("--mesh-size", type=int, default=5)
    parser.add_argument("--x-length", type=float, default=GEOMETRY["x_length"], help="Device length along FDTD x in m.")
    parser.add_argument("--ge-half-width", type=float, default=50e-9, help="Half Ge slot width along lateral y in m.")
    parser.add_argument("--metal-half-width", type=float, default=1.074468e-6, help="Half Au outer width along lateral y in m.")
    parser.add_argument("--ge-height", type=float, default=220e-9, help="Ge height in m.")
    parser.add_argument("--nd0", type=float, default=1e21)
    parser.add_argument("--na0", type=float, default=0.0)
    parser.add_argument("--mun0", type=float, default=5e-4)
    parser.add_argument("--mup0", type=float, default=5e-4)
    args = parser.parse_args(argv)
    args.voltages = [float(item.strip()) for item in args.voltage_csv.split(",") if item.strip()]
    return args


def main(argv=None):
    args = parse_args(argv or sys.argv[1:])
    manifest = build(args)
    print(json.dumps(manifest, indent=2))
    if manifest["compile_returncode"] != 0 or manifest["batch_returncode"] != 0:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
