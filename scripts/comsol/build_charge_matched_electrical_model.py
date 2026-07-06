"""Build a CHARGE/Opt-matched COMSOL electrical baseline model.

This script intentionally builds an Electric Currents baseline, not a
Semiconductor replacement. It is used to verify that the COMSOL geometry,
terminal placement, and dark-IV scale match the Lumerical CHARGE ohmic model
before debugging the harder Semiconductor contact/generation model.
"""

import argparse
import csv
import json
import math
import os
import subprocess
import sys


SIMULATION_ROOT = r"E:\Ph.D_Folder\PECVD-Ge\02_simulations"
RUNS_ROOT = os.path.join(SIMULATION_ROOT, "comsol_runs")
COMSOL_COMPILE = r"E:\software\COMSOL\COMSOL64\Multiphysics\bin\win64\comsolcompile.exe"
COMSOL_BATCH = r"E:\software\COMSOL\COMSOL64\Multiphysics\bin\win64\comsolbatch.exe"

DEFAULT_RUN_NAME = "opt_charge_matched_ec_v1"

# Geometry evidence from CHARGE v1 notes and generation extent:
# generation x is 1.9-11.9 um, while the electrical Ge region extends to ~13.9 um.
DEFAULT_GEOMETRY_M = {
    "x_min": 1.9e-6,
    "x_max": 13.9e-6,
    "y_min": -50e-9,
    "y_max": 50e-9,
    "z_min": 0.0,
    "z_max": 220e-9,
}

DEFAULT_VOLTAGES_V = [round(-0.1 * i, 10) for i in range(11)]
DEFAULT_CHARGE_I_AT_MINUS_1V_A = 1.1362853645635652e-5
DEFAULT_CHARGE_REFERENCE = (
    r"E:\Ph.D_Folder\PECVD-Ge\02_simulations\Opt\charge_contact_compare_v1"
    r"\ohmic_dark_IV_scale_1e-4.csv"
)


def _run_dir(run_name):
    safe = "".join(ch if ch.isalnum() or ch in "._-" else "_" for ch in run_name)
    return os.path.join(RUNS_ROOT, safe)


def _geometry_numbers(geometry):
    length = geometry["x_max"] - geometry["x_min"]
    area = (geometry["y_max"] - geometry["y_min"]) * (geometry["z_max"] - geometry["z_min"])
    if length <= 0 or area <= 0:
        raise ValueError("Invalid geometry; x length and contact area must be positive.")
    return length, area


def _write_java(java_path, run_dir, geometry, voltages, sigma, charge_i_at_minus_1v):
    length, _area = _geometry_numbers(geometry)
    x_min = geometry["x_min"]
    x_max = geometry["x_max"]
    y_min = geometry["y_min"]
    y_max = geometry["y_max"]
    z_min = geometry["z_min"]
    z_max = geometry["z_max"]
    ly = y_max - y_min
    lz = z_max - z_min
    voltages_java = ", ".join(f"{v:.12e}" for v in voltages)
    mph_path = os.path.join(run_dir, "model.mph").replace("\\", "/")
    run_dir_java = run_dir.replace("\\", "/")
    java = f"""
import com.comsol.model.*;
import com.comsol.model.util.*;

public class ChargeMatchedElectricCurrents {{
  private static double evalCurrent(Model model) {{
    String[] candidates = new String[] {{
      "intRight(ec.Jx)",
      "-intRight(ec.Jx)",
      "intRight(Jx)",
      "-intRight(Jx)",
      "intRight(ec.normJ)",
      "intRight(normJ)"
    }};
    for (String expr : candidates) {{
      try {{
        model.result().numerical("evalI").set("data", "dset1");
        model.result().numerical("evalI").set("expr", new String[]{{expr}});
        model.result().numerical("evalI").set("unit", new String[]{{"A"}});
        model.result().numerical("evalI").computeResult();
        double[][] real = model.result().numerical("evalI").getReal();
        if (real.length > 0 && real[0].length > 0 && Double.isFinite(real[0][0])) {{
          System.out.println("EC_CURRENT_EXPR_SELECTED," + expr);
          return real[0][0];
        }}
      }} catch (Exception ex) {{
        System.out.println("EC_CURRENT_EXPR_FAILED," + expr + "," + ex.getMessage());
      }}
    }}
    return Double.NaN;
  }}

  public static void main(String[] args) throws Exception {{
    ModelUtil.initStandalone(true);
    Model model = ModelUtil.create("Model");
    model.modelPath("{run_dir_java}");
    model.label("charge_matched_ec_baseline.mph");

    model.param().set("x0", "{x_min:.12e}[m]");
    model.param().set("Lx", "{length:.12e}[m]");
    model.param().set("y0", "{y_min:.12e}[m]");
    model.param().set("Ly", "{ly:.12e}[m]");
    model.param().set("z0", "{z_min:.12e}[m]");
    model.param().set("Lz", "{lz:.12e}[m]");
    model.param().set("sigmaGe", "{sigma:.12e}[S/m]");
    model.param().set("Vbias", "0[V]");

    model.component().create("comp1", true);
    model.component("comp1").geom().create("geom1", 3);
    model.component("comp1").geom("geom1").lengthUnit("m");
    model.component("comp1").geom("geom1").create("blk1", "Block");
    model.component("comp1").geom("geom1").feature("blk1").set("base", "corner");
    model.component("comp1").geom("geom1").feature("blk1").set("pos", new String[]{{"x0", "y0", "z0"}});
    model.component("comp1").geom("geom1").feature("blk1").set("size", new String[]{{"Lx", "Ly", "Lz"}});
    model.component("comp1").geom("geom1").run();

    model.component("comp1").selection().create("left_contact", "Box");
    model.component("comp1").selection("left_contact").geom("geom1", 2);
    model.component("comp1").selection("left_contact").set("entitydim", 2);
    model.component("comp1").selection("left_contact").set("condition", "inside");
    model.component("comp1").selection("left_contact").set("xmin", {x_min:.12e} - 1e-12);
    model.component("comp1").selection("left_contact").set("xmax", {x_min:.12e} + 1e-12);
    model.component("comp1").selection("left_contact").set("ymin", {y_min:.12e} - 1e-12);
    model.component("comp1").selection("left_contact").set("ymax", {y_max:.12e} + 1e-12);
    model.component("comp1").selection("left_contact").set("zmin", {z_min:.12e} - 1e-12);
    model.component("comp1").selection("left_contact").set("zmax", {z_max:.12e} + 1e-12);

    model.component("comp1").selection().create("right_contact", "Box");
    model.component("comp1").selection("right_contact").geom("geom1", 2);
    model.component("comp1").selection("right_contact").set("entitydim", 2);
    model.component("comp1").selection("right_contact").set("condition", "inside");
    model.component("comp1").selection("right_contact").set("xmin", {x_max:.12e} - 1e-12);
    model.component("comp1").selection("right_contact").set("xmax", {x_max:.12e} + 1e-12);
    model.component("comp1").selection("right_contact").set("ymin", {y_min:.12e} - 1e-12);
    model.component("comp1").selection("right_contact").set("ymax", {y_max:.12e} + 1e-12);
    model.component("comp1").selection("right_contact").set("zmin", {z_min:.12e} - 1e-12);
    model.component("comp1").selection("right_contact").set("zmax", {z_max:.12e} + 1e-12);

    int[] leftContact = model.component("comp1").selection("left_contact").entities(2);
    int[] rightContact = model.component("comp1").selection("right_contact").entities(2);
    System.out.print("EC_CONTACT_LEFT");
    for (int v : leftContact) {{ System.out.print("," + v); }}
    System.out.println();
    System.out.print("EC_CONTACT_RIGHT");
    for (int v : rightContact) {{ System.out.print("," + v); }}
    System.out.println();

    model.component("comp1").material().create("mat1", "Common");
    model.component("comp1").material("mat1").propertyGroup("def").set("electricconductivity",
      new String[]{{"sigmaGe", "0", "0", "0", "sigmaGe", "0", "0", "0", "sigmaGe"}});
    model.component("comp1").material("mat1").selection().all();

    model.component("comp1").physics().create("ec", "ConductiveMedia", "geom1");
    model.component("comp1").physics("ec").create("pot1", "ElectricPotential", 2);
    model.component("comp1").physics("ec").feature("pot1").selection().set(leftContact);
    model.component("comp1").physics("ec").feature("pot1").set("V0", "Vbias");
    model.component("comp1").physics("ec").create("gnd1", "Ground", 2);
    model.component("comp1").physics("ec").feature("gnd1").selection().set(rightContact);

    model.component("comp1").mesh().create("mesh1");
    model.component("comp1").mesh("mesh1").autoMeshSize(8);
    model.component("comp1").mesh("mesh1").run();

    model.study().create("std1");
    model.study("std1").create("stat", "Stationary");
    model.component("comp1").cpl().create("intRight", "Integration");
    model.component("comp1").cpl("intRight").selection().geom("geom1", 2);
    model.component("comp1").cpl("intRight").selection().set(rightContact);
    model.result().numerical().create("evalI", "EvalGlobal");

    double[] voltages = new double[]{{ {voltages_java} }};
    for (double v : voltages) {{
      model.param().set("Vbias", Double.toString(v) + "[V]");
      model.study("std1").run();
      double current = evalCurrent(model);
      double ref = -v * {charge_i_at_minus_1v:.16e};
      System.out.println("EC_IV_RESULT," + v + "," + current + "," + ref);
    }}
    model.save("{mph_path}");
  }}
}}
"""
    with open(java_path, "w", encoding="utf-8") as handle:
        handle.write(java)


def _parse_rows(stdout, sigma):
    rows = []
    for line in stdout.splitlines():
        if not line.startswith("EC_IV_RESULT,"):
            continue
        _tag, v, current, ref = line.split(",", 3)
        rows.append(
            {
                "V_anode_V": float(v),
                "I_ec_dark_A": float(current),
                "I_charge_ref_A": float(ref),
                "I_ec_dark_abs_A": abs(float(current)),
                "sigma_S_per_m": sigma,
            }
        )
    return rows


def _write_csv(path, rows):
    fields = ["V_anode_V", "I_ec_dark_A", "I_ec_dark_abs_A", "I_charge_ref_A", "sigma_S_per_m"]
    with open(path, "w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        for row in rows:
            writer.writerow(row)


def _write_mat(path, rows, geometry, sigma, notes):
    try:
        from scipy.io import savemat
    except Exception as exc:
        return {"status": "skipped", "reason": f"scipy.io.savemat unavailable: {exc}"}
    savemat(
        path,
        {
            "V": [row["V_anode_V"] for row in rows],
            "I_dark": [row["I_ec_dark_A"] for row in rows],
            "I_dark_abs": [row["I_ec_dark_abs_A"] for row in rows],
            "I_charge_ref": [row["I_charge_ref_A"] for row in rows],
            "sigma_S_per_m": sigma,
            "geometry_x_min_m": geometry["x_min"],
            "geometry_x_max_m": geometry["x_max"],
            "geometry_y_min_m": geometry["y_min"],
            "geometry_y_max_m": geometry["y_max"],
            "geometry_z_min_m": geometry["z_min"],
            "geometry_z_max_m": geometry["z_max"],
            "notes": notes,
        },
    )
    return {"status": "ok", "path": path}


def _plot_iv(path, rows):
    try:
        import matplotlib

        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except Exception as exc:
        return {"status": "skipped", "reason": f"matplotlib unavailable: {exc}"}
    v = [row["V_anode_V"] for row in rows]
    i_ec = [row["I_ec_dark_abs_A"] for row in rows]
    i_ref = [row["I_charge_ref_A"] for row in rows]
    fig, ax = plt.subplots(figsize=(6.2, 4.2), dpi=180)
    ax.plot(v, i_ec, "o-", label="COMSOL EC |I|")
    ax.plot(v, i_ref, "s--", label="CHARGE ohmic dark reference")
    ax.set_xlabel("Anode voltage (V)")
    ax.set_ylabel("Dark current (A)")
    ax.set_title("CHARGE-matched COMSOL electrical baseline")
    ax.grid(True, alpha=0.3)
    ax.legend()
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)
    return {"status": "ok", "path": path}


def build(args):
    run_dir = _run_dir(args.run_name)
    os.makedirs(run_dir, exist_ok=True)
    geometry = dict(DEFAULT_GEOMETRY_M)
    length, area = _geometry_numbers(geometry)
    sigma = args.charge_i_at_minus_1v_a * length / area

    java_path = os.path.join(run_dir, "ChargeMatchedElectricCurrents.java")
    _write_java(java_path, run_dir, geometry, args.voltages, sigma, args.charge_i_at_minus_1v_a)

    compile_result = subprocess.run(
        [COMSOL_COMPILE, java_path],
        cwd=run_dir,
        text=True,
        encoding="utf-8",
        errors="replace",
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        timeout=args.compile_timeout_s,
    )
    batch_result = None
    if compile_result.returncode == 0:
        batch_result = subprocess.run(
            [COMSOL_BATCH, "-inputfile", os.path.join(run_dir, "ChargeMatchedElectricCurrents.class")],
            cwd=run_dir,
            text=True,
            encoding="utf-8",
            errors="replace",
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=args.batch_timeout_s,
        )

    log_path = os.path.join(run_dir, "ec_run.log")
    with open(log_path, "w", encoding="utf-8") as handle:
        handle.write("===== COMPILE =====\n")
        handle.write(compile_result.stdout)
        handle.write(compile_result.stderr)
        if batch_result:
            handle.write("\n===== BATCH =====\n")
            handle.write(batch_result.stdout)
            handle.write(batch_result.stderr)

    rows = _parse_rows(batch_result.stdout if batch_result else "", sigma)
    csv_path = os.path.join(run_dir, "dark_iv.csv")
    if rows:
        _write_csv(csv_path, rows)
    notes = (
        "Electric Currents baseline matched to Lumerical CHARGE ohmic dark IV. "
        "Use this to validate COMSOL geometry/contacts/dark-IV scale before "
        "treating Semiconductor contact-barrier results as physical."
    )
    mat_path = os.path.join(run_dir, "dark_iv.mat")
    fig_path = os.path.join(run_dir, "dark_iv_compare.png")
    mat_status = _write_mat(mat_path, rows, geometry, sigma, notes) if rows else {"status": "skipped", "reason": "no rows"}
    fig_status = _plot_iv(fig_path, rows) if rows else {"status": "skipped", "reason": "no rows"}

    finite = [row for row in rows if math.isfinite(row["I_ec_dark_A"])]
    manifest = {
        "run_name": args.run_name,
        "run_dir": run_dir,
        "java_file": java_path,
        "model_file": os.path.join(run_dir, "model.mph"),
        "dark_iv_csv": csv_path,
        "dark_iv_mat": mat_path,
        "dark_iv_plot": fig_path,
        "mat_status": mat_status,
        "plot_status": fig_status,
        "iv_rows": rows,
        "finite_point_count": len(finite),
        "sigma_S_per_m": sigma,
        "geometry_m": geometry,
        "charge_reference_csv": args.charge_reference_csv,
        "charge_reference_I_at_minus_1V_A": args.charge_i_at_minus_1v_a,
        "compile_returncode": compile_result.returncode,
        "batch_returncode": batch_result.returncode if batch_result else None,
        "notes": notes,
    }
    manifest_path = os.path.join(run_dir, "manifest.json")
    with open(manifest_path, "w", encoding="utf-8") as handle:
        json.dump(manifest, handle, indent=2)
    return manifest


def parse_args(argv):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-name", default=DEFAULT_RUN_NAME)
    parser.add_argument("--charge-reference-csv", default=DEFAULT_CHARGE_REFERENCE)
    parser.add_argument("--charge-i-at-minus-1v-a", type=float, default=DEFAULT_CHARGE_I_AT_MINUS_1V_A)
    parser.add_argument("--voltages", type=float, nargs="*", default=DEFAULT_VOLTAGES_V)
    parser.add_argument("--compile-timeout-s", type=int, default=180)
    parser.add_argument("--batch-timeout-s", type=int, default=600)
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv or sys.argv[1:])
    manifest = build(args)
    print(json.dumps(manifest, indent=2))
    if manifest["compile_returncode"] != 0 or manifest["batch_returncode"] != 0:
        return 1
    if manifest["finite_point_count"] != len(args.voltages):
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
