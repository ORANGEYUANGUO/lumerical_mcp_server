"""Build a COMSOL Au-Ge electrical model from the FDTD optical geometry evidence.

This build-only model uses the FDTD generation bounds as the Ge active slot and
adds explicit left/right Au rails. It does not use the previous CHARGE DEVICE
model as geometry input.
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


DEFAULT_RUN_NAME = "fdtd_au_ge_full_model_v1"
DEFAULT_GEN_MAT = r"E:\Ph.D_Folder\PECVD-Ge\02_simulations\Opt\Opt\gen_2d.mat"
DEFAULT_DARK_VOLTAGES = [0.0, -1e-6, -1e-5, -1e-4, -1e-3, -1e-2, -2e-2, -5e-2, -1e-1]
COMSOL_COMPILE = r"E:\software\COMSOL\COMSOL64\Multiphysics\bin\win64\comsolcompile.exe"
COMSOL_BATCH = r"E:\software\COMSOL\COMSOL64\Multiphysics\bin\win64\comsolbatch.exe"

# FDTD evidence:
# - Opt_p0.log dispersive bounding box: x max 11.935 um, y +/-1.074468 um,
#   z 0..0.220 um.
# - gen_2d.mat active generation slot: x 1.9..11.9 um, y -50..50 nm,
#   z 0..220 nm.
GEOMETRY = {
    "x_min": 1.9e-6,
    "x_max": 11.935e-6,
    "ge_y_min": -50e-9,
    "ge_y_max": 50e-9,
    "metal_y_min": -1.074468e-6,
    "metal_y_max": 1.074468e-6,
    "z_min": 0.0,
    "z_max": 220e-9,
}


def _geometry_from_args(args):
    return {
        "x_min": args.x_min,
        "x_max": args.x_max,
        "ge_y_min": args.ge_y_min,
        "ge_y_max": args.ge_y_max,
        "metal_y_min": args.metal_y_min,
        "metal_y_max": args.metal_y_max,
        "z_min": args.z_min,
        "z_max": args.z_max,
    }


def _safe_run_name(name):
    return "".join(ch if ch.isalnum() or ch in "._-" else "_" for ch in name)


def _run_dir(run_name):
    return os.path.join(comsol.RUNS_ROOT, _safe_run_name(run_name))


def _j(path):
    return path.replace("\\", "/")


def _fmt(value):
    return f"{value:.12e}"


def _write_java(
    java_path,
    run_dir,
    generation_table,
    geometry,
    voltages,
    run_dark_iv,
    run_light_iv,
    light_scales,
    contact_mode,
    contact_barrier_ev,
    contact_barrier_evs,
    solve_mode,
    stop_on_failure,
    mesh_size,
    mesh_mode,
    nd0,
    na0,
    mun0,
    mup0,
    taun0,
    taup0,
    solver_profile,
    run_transient=False,
    transient_tlist="range(0,1e-13,1e-10)",
    transient_pulse_delay=1e-12,
    transient_bias=-1.0,
):
    x_min = geometry["x_min"]
    x_max = geometry["x_max"]
    ge_y_min = geometry["ge_y_min"]
    ge_y_max = geometry["ge_y_max"]
    metal_y_min = geometry["metal_y_min"]
    metal_y_max = geometry["metal_y_max"]
    z_min = geometry["z_min"]
    z_max = geometry["z_max"]
    x_span = x_max - x_min
    z_span = z_max - z_min
    use_ge_boundary_contact = contact_mode in ("ge_boundary_ohmic", "ge_boundary_schottky")
    contact_gap = 2e-9 if use_ge_boundary_contact else 0.0
    left_y_span = ge_y_min - metal_y_min - contact_gap
    right_y_span = metal_y_max - ge_y_max - contact_gap
    ge_y_span = ge_y_max - ge_y_min
    left_au_y0 = metal_y_min
    right_au_y0 = ge_y_max + contact_gap
    voltages_java = ", ".join(f"{value:.12e}" for value in voltages)
    light_scales_java = ", ".join(f"{value:.12e}" for value in light_scales)
    contact_barriers_java = ", ".join(f"{value:.12e}" for value in contact_barrier_evs)
    run_dark = "true" if run_dark_iv else "false"
    run_light = "true" if run_light_iv else "false"
    run_transient_java = "true" if run_transient else "false"
    transient_light_scale_java = f"{light_scales[0]:.12e}" if light_scales else "2.000000000000e-04"
    use_parametric = "true" if solve_mode == "parametric" else "false"
    stop_on_failure_java = "true" if stop_on_failure else "false"
    java = f"""
import com.comsol.model.*;
import com.comsol.model.util.*;

public class FdtdAuGeElectricalModel {{
  private static String joinVoltages(double[] voltages) {{
    StringBuilder sb = new StringBuilder();
    for (int i = 0; i < voltages.length; i++) {{
      if (i > 0) {{ sb.append(" "); }}
      sb.append(Double.toString(voltages[i]));
    }}
    return sb.toString();
  }}

  private static String joinInts(int[] values) {{
    StringBuilder sb = new StringBuilder();
    for (int i = 0; i < values.length; i++) {{
      if (i > 0) {{ sb.append(" "); }}
      sb.append(Integer.toString(values[i]));
    }}
    return sb.toString();
  }}

  private static double evalDarkCurrent(Model model) {{
    double[] values = evalDarkCurrentSeries(model, 1);
    if (values.length > 0) {{
      return values[0];
    }}
    return Double.NaN;
  }}

  private static double[] evalDarkCurrentSeries(Model model, int expectedCount) {{
    String[] candidates = new String[] {{
      "intRight(semi.JnY+semi.JpY)",
      "-intRight(semi.JnY+semi.JpY)",
      "intRight(JnY+JpY)",
      "-intRight(JnY+JpY)",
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
          System.out.println("FDTD_AU_GE_CURRENT_EXPR_SELECTED," + expr);
          double[] values = new double[expectedCount];
          for (int i = 0; i < expectedCount; i++) {{
            values[i] = i < real[0].length ? real[0][i] : Double.NaN;
          }}
          return values;
        }}
      }} catch (Exception ex) {{
        System.out.println("FDTD_AU_GE_CURRENT_EXPR_FAILED," + expr + "," + ex.getMessage());
      }}
    }}
    double[] values = new double[expectedCount];
    for (int i = 0; i < expectedCount; i++) {{ values[i] = Double.NaN; }}
    return values;
  }}

  public static void main(String[] args) throws Exception {{
    ModelUtil.initStandalone(true);
    Model model = ModelUtil.create("Model");
    model.modelPath("{_j(run_dir)}");
    model.label("fdtd_au_ge_electrical_model.mph");

    model.param().set("x0", "{_fmt(x_min)}[m]");
    model.param().set("Lx", "{_fmt(x_span)}[m]");
    model.param().set("z0", "{_fmt(z_min)}[m]");
    model.param().set("Lz", "{_fmt(z_span)}[m]");
    model.param().set("geY0", "{_fmt(ge_y_min)}[m]");
    model.param().set("geLy", "{_fmt(ge_y_span)}[m]");
    model.param().set("leftAuY0", "{_fmt(left_au_y0)}[m]");
    model.param().set("leftAuLy", "{_fmt(left_y_span)}[m]");
    model.param().set("rightAuY0", "{_fmt(right_au_y0)}[m]");
    model.param().set("rightAuLy", "{_fmt(right_y_span)}[m]");
    model.param().set("Vbias", "0[V]");
    model.param().set("lightScale", "0");
    model.param().set("contactGap", "{_fmt(contact_gap)}[m]");
    model.param().set("contactBarrier_eV", "{_fmt(contact_barrier_ev)}[V]");
    model.param().set("Nd0", "{_fmt(nd0)}[1/m^3]");
    model.param().set("Na0", "{_fmt(na0)}[1/m^3]");
    model.param().set("mun0", "{_fmt(mun0)}[m^2/(V*s)]");
    model.param().set("mup0", "{_fmt(mup0)}[m^2/(V*s)]");
    model.param().set("taun0", "{_fmt(taun0)}[s]");
    model.param().set("taup0", "{_fmt(taup0)}[s]");
    model.param().set("Eg0_ge", "0.66[V]");
    model.param().set("chi0_ge", "4.0[V]");
    model.param().set("epsr_ge", "16.2");
    model.param().set("Nc_ge", "1.04e25[1/m^3]");
    model.param().set("Nv_ge", "6.0e24[1/m^3]");

    model.func().create("Gint", "Interpolation");
    model.func("Gint").set("funcname", "Gint");
    model.func("Gint").set("source", "file");
    model.func("Gint").set("filename", "{_j(generation_table)}");
    model.func("Gint").set("nargs", "3");
    model.func("Gint").set("interp", "linear");
    model.func("Gint").set("extrap", "const");
    model.func("Gint").set("argunit", new String[]{{"m", "m", "m"}});
    model.func("Gint").set("fununit", "1/(m^3*s)");

    model.component().create("comp1", true);
    model.component("comp1").geom().create("geom1", 3);
    model.component("comp1").geom("geom1").lengthUnit("m");

    model.component("comp1").geom("geom1").create("ge", "Block");
    model.component("comp1").geom("geom1").feature("ge").label("Ge active slot from FDTD generation bounds");
    model.component("comp1").geom("geom1").feature("ge").set("base", "corner");
    model.component("comp1").geom("geom1").feature("ge").set("pos", new String[]{{"x0", "geY0", "z0"}});
    model.component("comp1").geom("geom1").feature("ge").set("size", new String[]{{"Lx", "geLy", "Lz"}});

    model.component("comp1").geom("geom1").create("lAu", "Block");
    model.component("comp1").geom("geom1").feature("lAu").label("L_Metal Au rail inferred from FDTD y extent");
    model.component("comp1").geom("geom1").feature("lAu").set("base", "corner");
    model.component("comp1").geom("geom1").feature("lAu").set("pos", new String[]{{"x0", "leftAuY0", "z0"}});
    model.component("comp1").geom("geom1").feature("lAu").set("size", new String[]{{"Lx", "leftAuLy", "Lz"}});

    model.component("comp1").geom("geom1").create("rAu", "Block");
    model.component("comp1").geom("geom1").feature("rAu").label("R_Metal Au rail inferred from FDTD y extent");
    model.component("comp1").geom("geom1").feature("rAu").set("base", "corner");
    model.component("comp1").geom("geom1").feature("rAu").set("pos", new String[]{{"x0", "rightAuY0", "z0"}});
    model.component("comp1").geom("geom1").feature("rAu").set("size", new String[]{{"Lx", "rightAuLy", "Lz"}});
    model.component("comp1").geom("geom1").run();

    model.component("comp1").selection().create("ge_domain", "Box");
    model.component("comp1").selection("ge_domain").geom("geom1", 3);
    model.component("comp1").selection("ge_domain").set("entitydim", 3);
    model.component("comp1").selection("ge_domain").set("condition", "inside");
    model.component("comp1").selection("ge_domain").set("xmin", {_fmt(x_min)} - 1e-12);
    model.component("comp1").selection("ge_domain").set("xmax", {_fmt(x_max)} + 1e-12);
    model.component("comp1").selection("ge_domain").set("ymin", {_fmt(ge_y_min)} - 1e-12);
    model.component("comp1").selection("ge_domain").set("ymax", {_fmt(ge_y_max)} + 1e-12);
    model.component("comp1").selection("ge_domain").set("zmin", {_fmt(z_min)} - 1e-12);
    model.component("comp1").selection("ge_domain").set("zmax", {_fmt(z_max)} + 1e-12);

    model.component("comp1").selection().create("left_au_domain", "Box");
    model.component("comp1").selection("left_au_domain").geom("geom1", 3);
    model.component("comp1").selection("left_au_domain").set("entitydim", 3);
    model.component("comp1").selection("left_au_domain").set("condition", "inside");
    model.component("comp1").selection("left_au_domain").set("xmin", {_fmt(x_min)} - 1e-12);
    model.component("comp1").selection("left_au_domain").set("xmax", {_fmt(x_max)} + 1e-12);
    model.component("comp1").selection("left_au_domain").set("ymin", {_fmt(left_au_y0)} - 1e-12);
    model.component("comp1").selection("left_au_domain").set("ymax", {_fmt(ge_y_min - contact_gap)} + 1e-12);
    model.component("comp1").selection("left_au_domain").set("zmin", {_fmt(z_min)} - 1e-12);
    model.component("comp1").selection("left_au_domain").set("zmax", {_fmt(z_max)} + 1e-12);

    model.component("comp1").selection().create("right_au_domain", "Box");
    model.component("comp1").selection("right_au_domain").geom("geom1", 3);
    model.component("comp1").selection("right_au_domain").set("entitydim", 3);
    model.component("comp1").selection("right_au_domain").set("condition", "inside");
    model.component("comp1").selection("right_au_domain").set("xmin", {_fmt(x_min)} - 1e-12);
    model.component("comp1").selection("right_au_domain").set("xmax", {_fmt(x_max)} + 1e-12);
    model.component("comp1").selection("right_au_domain").set("ymin", {_fmt(right_au_y0)} - 1e-12);
    model.component("comp1").selection("right_au_domain").set("ymax", {_fmt(metal_y_max)} + 1e-12);
    model.component("comp1").selection("right_au_domain").set("zmin", {_fmt(z_min)} - 1e-12);
    model.component("comp1").selection("right_au_domain").set("zmax", {_fmt(z_max)} + 1e-12);

    model.component("comp1").selection().create("left_au_ge_contact", "Box");
    model.component("comp1").selection("left_au_ge_contact").geom("geom1", 2);
    model.component("comp1").selection("left_au_ge_contact").set("entitydim", 2);
    model.component("comp1").selection("left_au_ge_contact").set("condition", "inside");
    model.component("comp1").selection("left_au_ge_contact").set("xmin", {_fmt(x_min)} - 1e-12);
    model.component("comp1").selection("left_au_ge_contact").set("xmax", {_fmt(x_max)} + 1e-12);
    model.component("comp1").selection("left_au_ge_contact").set("ymin", {_fmt(ge_y_min)} - 1e-12);
    model.component("comp1").selection("left_au_ge_contact").set("ymax", {_fmt(ge_y_min)} + 1e-12);
    model.component("comp1").selection("left_au_ge_contact").set("zmin", {_fmt(z_min)} - 1e-12);
    model.component("comp1").selection("left_au_ge_contact").set("zmax", {_fmt(z_max)} + 1e-12);

    model.component("comp1").selection().create("right_au_ge_contact", "Box");
    model.component("comp1").selection("right_au_ge_contact").geom("geom1", 2);
    model.component("comp1").selection("right_au_ge_contact").set("entitydim", 2);
    model.component("comp1").selection("right_au_ge_contact").set("condition", "inside");
    model.component("comp1").selection("right_au_ge_contact").set("xmin", {_fmt(x_min)} - 1e-12);
    model.component("comp1").selection("right_au_ge_contact").set("xmax", {_fmt(x_max)} + 1e-12);
    model.component("comp1").selection("right_au_ge_contact").set("ymin", {_fmt(ge_y_max)} - 1e-12);
    model.component("comp1").selection("right_au_ge_contact").set("ymax", {_fmt(ge_y_max)} + 1e-12);
    model.component("comp1").selection("right_au_ge_contact").set("zmin", {_fmt(z_min)} - 1e-12);
    model.component("comp1").selection("right_au_ge_contact").set("zmax", {_fmt(z_max)} + 1e-12);

    int[] geDomain = model.component("comp1").selection("ge_domain").entities(3);
    int[] leftAuDomain = model.component("comp1").selection("left_au_domain").entities(3);
    int[] rightAuDomain = model.component("comp1").selection("right_au_domain").entities(3);
    int[] leftContact = model.component("comp1").selection("left_au_ge_contact").entities(2);
    int[] rightContact = model.component("comp1").selection("right_au_ge_contact").entities(2);
    System.out.println("FDTD_AU_GE_GE_DOMAIN_COUNT," + geDomain.length);
    System.out.println("FDTD_AU_GE_LEFT_AU_DOMAIN_COUNT," + leftAuDomain.length);
    System.out.println("FDTD_AU_GE_RIGHT_AU_DOMAIN_COUNT," + rightAuDomain.length);
    System.out.println("FDTD_AU_GE_LEFT_CONTACT_COUNT," + leftContact.length);
    System.out.println("FDTD_AU_GE_RIGHT_CONTACT_COUNT," + rightContact.length);
    System.out.println("FDTD_AU_GE_GE_DOMAIN_IDS," + joinInts(geDomain));
    System.out.println("FDTD_AU_GE_LEFT_CONTACT_IDS," + joinInts(leftContact));
    System.out.println("FDTD_AU_GE_RIGHT_CONTACT_IDS," + joinInts(rightContact));
    System.out.println("FDTD_AU_GE_CONTACT_MODE,{contact_mode}");
    System.out.println("FDTD_AU_GE_CONTACT_GAP_M,{contact_gap:.12e}");

    model.component("comp1").material().create("mat_ge", "Common");
    model.component("comp1").material("mat_ge").label("Ge active region");
    model.component("comp1").material("mat_ge").selection().set(geDomain);
    model.component("comp1").material("mat_ge").propertyGroup("def").set("relpermittivity", new String[]{{"16.2", "0", "0", "0", "16.2", "0", "0", "0", "16.2"}});
    model.component("comp1").material("mat_ge").propertyGroup("def").set("bandgap", "0.66[V]");

    model.component("comp1").material().create("mat_au", "Common");
    model.component("comp1").material("mat_au").label("Au metal rails");
    model.component("comp1").material("mat_au").selection().set(leftAuDomain);
    model.component("comp1").material("mat_au").selection().add(rightAuDomain);
    model.component("comp1").material("mat_au").propertyGroup("def").set("electricconductivity",
      new String[]{{"4.1e7[S/m]", "0", "0", "0", "4.1e7[S/m]", "0", "0", "0", "4.1e7[S/m]"}});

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

    model.component("comp1").physics("semi").create("adm1", "AnalyticDopingModel", 3);
    model.component("comp1").physics("semi").feature("adm1").selection().set(geDomain);
    model.component("comp1").physics("semi").feature("adm1").set("NDc", "Nd0");
    model.component("comp1").physics("semi").feature("adm1").set("NAc", "Na0");

    model.component("comp1").physics("semi").create("tar1", "TrapAssistedRecombination", 3);
    model.component("comp1").physics("semi").feature("tar1").selection().set(geDomain);
    model.component("comp1").physics("semi").feature("tar1").set("taun_mat", "userdef");
    model.component("comp1").physics("semi").feature("tar1").set("taun", "taun0");
    model.component("comp1").physics("semi").feature("tar1").set("taup_mat", "userdef");
    model.component("comp1").physics("semi").feature("tar1").set("taup", "taup0");

    model.component("comp1").physics("semi").create("udg1", "UDGeneration", 3);
    model.component("comp1").physics("semi").feature("udg1").selection().set(geDomain);
    model.component("comp1").physics("semi").feature("udg1").set("Gn", "lightScale*Gint(x,y,z)");
    model.component("comp1").physics("semi").feature("udg1").set("Gp", "lightScale*Gint(x,y,z)");

    model.component("comp1").physics("semi").create("mc_left", "MetalContact", 2);
    model.component("comp1").physics("semi").feature("mc_left").label("Metal contact on left Ge boundary");
    model.component("comp1").physics("semi").feature("mc_left").selection().set(leftContact);
    if ("{contact_mode}".equals("ge_boundary_schottky")) {{
      model.component("comp1").physics("semi").feature("mc_left").set("ContactType", "Schottky");
      model.component("comp1").physics("semi").feature("mc_left").set("SpecifyBarrierHeight", "userdef");
      model.component("comp1").physics("semi").feature("mc_left").set("Phi_B", "contactBarrier_eV");
    }} else {{
      model.component("comp1").physics("semi").feature("mc_left").set("ContactType", "ohmic");
    }}
    model.component("comp1").physics("semi").feature("mc_left").set("V0", "0[V]");

    model.component("comp1").physics("semi").create("mc_right", "MetalContact", 2);
    model.component("comp1").physics("semi").feature("mc_right").label("Metal contact on right Ge boundary");
    model.component("comp1").physics("semi").feature("mc_right").selection().set(rightContact);
    if ("{contact_mode}".equals("ge_boundary_schottky")) {{
      model.component("comp1").physics("semi").feature("mc_right").set("ContactType", "Schottky");
      model.component("comp1").physics("semi").feature("mc_right").set("SpecifyBarrierHeight", "userdef");
      model.component("comp1").physics("semi").feature("mc_right").set("Phi_B", "contactBarrier_eV");
    }} else {{
      model.component("comp1").physics("semi").feature("mc_right").set("ContactType", "ohmic");
    }}
    model.component("comp1").physics("semi").feature("mc_right").set("V0", "Vbias");
    System.out.println("FDTD_AU_GE_SEMI_DOMAIN_IDS," + joinInts(model.component("comp1").physics("semi").selection().entities(3)));
    System.out.println("FDTD_AU_GE_MC_LEFT_BOUNDARY_IDS," + joinInts(model.component("comp1").physics("semi").feature("mc_left").selection().entities(2)));
    System.out.println("FDTD_AU_GE_MC_RIGHT_BOUNDARY_IDS," + joinInts(model.component("comp1").physics("semi").feature("mc_right").selection().entities(2)));

    model.component("comp1").mesh().create("mesh1");
    String meshMode = "{mesh_mode}";
    if (meshMode.equals("swept")) {{
      try {{
        model.component("comp1").mesh("mesh1").create("swe1", "Sweep");
        model.component("comp1").mesh("mesh1").feature("swe1").selection().geom("geom1", 3);
        model.component("comp1").mesh("mesh1").feature("swe1").selection().set(geDomain);
        model.component("comp1").mesh("mesh1").feature("swe1").selection().add(leftAuDomain);
        model.component("comp1").mesh("mesh1").feature("swe1").selection().add(rightAuDomain);
        try {{
          model.component("comp1").mesh("mesh1").feature("swe1").create("dis1", "Distribution");
          model.component("comp1").mesh("mesh1").feature("swe1").feature("dis1").set("numelem", 8);
          System.out.println("FDTD_AU_GE_MESH_SWEEP_DISTRIBUTION,ok");
        }} catch (Exception ex) {{
          System.out.println("FDTD_AU_GE_MESH_SWEEP_DISTRIBUTION,failed," + ex.toString().replace(',', ';'));
        }}
        model.component("comp1").mesh("mesh1").run();
        System.out.println("FDTD_AU_GE_MESH_MODE,swept");
      }} catch (Exception ex) {{
        System.out.println("FDTD_AU_GE_MESH_SWEEP_FAILED," + ex.toString().replace(',', ';'));
        throw ex;
      }}
    }} else {{
      model.component("comp1").mesh("mesh1").autoMeshSize({int(mesh_size)});
      model.component("comp1").mesh("mesh1").run();
      System.out.println("FDTD_AU_GE_MESH_MODE,auto");
    }}

    model.study().create("std1");
    model.study("std1").create("stat", "Stationary");
    boolean useManagedSolver = "{solver_profile}".equals("managed");
    if (useManagedSolver) {{
      try {{
        model.study("std1").createAutoSequences("all");
        System.out.println("FDTD_AU_GE_SOLVER_AUTO_SEQUENCE,ok");
      }} catch (Exception ex) {{
        System.out.println("FDTD_AU_GE_SOLVER_AUTO_SEQUENCE,failed," + ex.toString().replace(',', ';'));
      }}
      try {{
        model.sol("sol1").feature("s1").feature("fc1").set("maxiter", "200");
        System.out.println("FDTD_AU_GE_SOLVER_FC_MAXITER,ok");
      }} catch (Exception ex) {{
        System.out.println("FDTD_AU_GE_SOLVER_FC_MAXITER,failed," + ex.toString().replace(',', ';'));
      }}
      try {{
        model.sol("sol1").feature("s1").set("maxiter", "200");
        System.out.println("FDTD_AU_GE_SOLVER_S_MAXITER,ok");
      }} catch (Exception ex) {{
        System.out.println("FDTD_AU_GE_SOLVER_S_MAXITER,failed," + ex.toString().replace(',', ';'));
      }}
      try {{
        model.sol("sol1").feature("s1").feature("fc1").set("dtech", "auto");
        model.sol("sol1").feature("s1").feature("fc1").set("damp", "0.7");
        System.out.println("FDTD_AU_GE_SOLVER_DAMPING,ok");
      }} catch (Exception ex) {{
        System.out.println("FDTD_AU_GE_SOLVER_DAMPING,failed," + ex.toString().replace(',', ';'));
      }}
    }}
    model.component("comp1").cpl().create("intRight", "Integration");
    model.component("comp1").cpl("intRight").selection().geom("geom1", 2);
    model.component("comp1").cpl("intRight").selection().set(rightContact);
    model.result().numerical().create("evalI", "EvalGlobal");

    boolean runDarkIv = {run_dark};
    boolean runLightIv = {run_light};
    double[] lightScaleValues = new double[]{{ {light_scales_java} }};
    double[] contactBarrierValues = new double[]{{ {contact_barriers_java} }};
    double[] voltages = new double[]{{ {voltages_java} }};
    if (runDarkIv) {{
      model.param().set("lightScale", "0");
      System.out.println("FDTD_AU_GE_DARK_IV_HEADER,Vbias_V,current_A");
      boolean runBarrierDiagnostics = contactBarrierValues.length > 1;
      if (runBarrierDiagnostics) {{
        System.out.println("FDTD_AU_GE_BARRIER_DARK_IV_HEADER,barrier_eV,Vbias_V,current_A");
      }}
      boolean useParametric = {use_parametric};
      if (useParametric) {{
        model.study("std1").feature("stat").setIndex("pname", "Vbias", 0);
        model.study("std1").feature("stat").setIndex("plistarr", joinVoltages(voltages), 0);
        model.study("std1").feature("stat").setIndex("punit", "V", 0);
        double[] currents = new double[voltages.length];
        for (int i = 0; i < currents.length; i++) {{ currents[i] = Double.NaN; }}
        try {{
          model.study("std1").run();
          currents = evalDarkCurrentSeries(model, voltages.length);
        }} catch (Exception ex) {{
          System.out.println("FDTD_AU_GE_DARK_SOLVE_FAILED,parametric," + ex.toString());
          ex.printStackTrace(System.out);
        }}
        for (int i = 0; i < voltages.length; i++) {{
          System.out.println("FDTD_AU_GE_DARK_IV," + voltages[i] + "," + currents[i]);
        }}
      }} else {{
        boolean stopOnFailure = {stop_on_failure_java};
        for (double contactBarrierValue : contactBarrierValues) {{
          model.param().set("contactBarrier_eV", Double.toString(contactBarrierValue) + "[V]");
          for (double voltage : voltages) {{
            double current = Double.NaN;
            boolean failed = false;
            model.param().set("Vbias", Double.toString(voltage) + "[V]");
            try {{
              if (useManagedSolver) {{
                model.sol("sol1").runAll();
              }} else {{
                model.study("std1").run();
              }}
              current = evalDarkCurrent(model);
            }} catch (Exception ex) {{
              failed = true;
              String msg = ex.toString().replace('\\n', ' ').replace('\\r', ' ').replace(',', ';');
              System.out.println("FDTD_AU_GE_DARK_SOLVE_FAILED," + voltage + "," + msg);
              ex.printStackTrace(System.out);
            }}
            if (contactBarrierValues.length == 1) {{
              System.out.println("FDTD_AU_GE_DARK_IV," + voltage + "," + current);
            }}
            if (runBarrierDiagnostics) {{
              System.out.println("FDTD_AU_GE_BARRIER_DARK_IV," + contactBarrierValue + "," + voltage + "," + current);
            }}
            if (failed && stopOnFailure) {{
              System.out.println("FDTD_AU_GE_STOPPED_AFTER_FAILURE," + contactBarrierValue + "," + voltage);
              break;
            }}
          }}
        }}
      }}
    }}
    if (runLightIv) {{
      System.out.println("FDTD_AU_GE_LIGHT_IV_HEADER,lightScale,Vbias_V,current_A");
      boolean runBarrierDiagnostics = contactBarrierValues.length > 1;
      if (runBarrierDiagnostics) {{
        System.out.println("FDTD_AU_GE_BARRIER_LIGHT_IV_HEADER,barrier_eV,lightScale,Vbias_V,current_A");
      }}
      boolean stopOnFailure = {stop_on_failure_java};
      for (double contactBarrierValue : contactBarrierValues) {{
        model.param().set("contactBarrier_eV", Double.toString(contactBarrierValue) + "[V]");
        for (double lightScaleValue : lightScaleValues) {{
          model.param().set("lightScale", Double.toString(lightScaleValue));
          for (double voltage : voltages) {{
            double current = Double.NaN;
            boolean failed = false;
            model.param().set("Vbias", Double.toString(voltage) + "[V]");
            try {{
              if (useManagedSolver) {{
                model.sol("sol1").runAll();
              }} else {{
                model.study("std1").run();
              }}
              current = evalDarkCurrent(model);
            }} catch (Exception ex) {{
              failed = true;
              String msg = ex.toString().replace('\\n', ' ').replace('\\r', ' ').replace(',', ';');
              System.out.println("FDTD_AU_GE_LIGHT_SOLVE_FAILED," + lightScaleValue + "," + voltage + "," + msg);
              ex.printStackTrace(System.out);
            }}
            if (contactBarrierValues.length == 1) {{
              System.out.println("FDTD_AU_GE_LIGHT_IV," + lightScaleValue + "," + voltage + "," + current);
            }}
              if (runBarrierDiagnostics) {{
                System.out.println("FDTD_AU_GE_BARRIER_LIGHT_IV," + contactBarrierValue + "," + lightScaleValue + "," + voltage + "," + current);
              }}
            if (failed && stopOnFailure) {{
              System.out.println("FDTD_AU_GE_LIGHT_STOPPED_AFTER_FAILURE," + contactBarrierValue + "," + lightScaleValue + "," + voltage);
              break;
            }}
          }}
        }}
      }}
    }}
    boolean runTransient = {run_transient_java};
    if (runTransient) {{
      String lightScaleStr = "{transient_light_scale_java}";
      model.param().set("lightScale", lightScaleStr);
      model.param().set("Vbias", "{transient_bias:.12e}[V]");
      model.func().create("step1", "Step");
      model.func("step1").set("location", "{transient_pulse_delay:.6e}");
      model.func("step1").set("from", "0");
      model.func("step1").set("to", "1");
      model.func("step1").set("smooth", "2e-13");
      model.component("comp1").physics("semi").feature("udg1").set("Gn", "lightScale*step1(t)*Gint(x,y,z)");
      model.component("comp1").physics("semi").feature("udg1").set("Gp", "lightScale*step1(t)*Gint(x,y,z)");
      System.out.println("FDTD_AU_GE_TRANSIENT_PULSE_DELAY,{transient_pulse_delay:.6e}");
      System.out.println("FDTD_AU_GE_TRANSIENT_BIAS,{transient_bias:.12e}");
      model.study().create("std2");
      model.study("std2").create("time", "Transient");
      model.study("std2").feature("time").set("tlist", "{transient_tlist}");
      try {{
        model.study("std2").run();
        System.out.println("FDTD_AU_GE_TRANSIENT_SOLVE_OK");
      }} catch (Exception ex) {{
        String msg = ex.toString().replace('\\n', ' ').replace('\\r', ' ').replace(',', ';');
        System.out.println("FDTD_AU_GE_TRANSIENT_SOLVE_FAILED," + msg);
        ex.printStackTrace(System.out);
      }}
      String currentExpr = "intRight(semi.JnY+semi.JpY)";
      try {{
        // Parse tlist to get time values
        String tlistStr = "{transient_tlist}";
        double tStart = 0, tStep = 0, tEnd = 0;
        int nT = 0;
        try {{
          String nums = tlistStr.replace("range(", "").replace(")", "");
          String[] parts = nums.split(",");
          tStart = Double.parseDouble(parts[0].trim());
          tStep = Double.parseDouble(parts[1].trim());
          tEnd = Double.parseDouble(parts[2].trim());
          nT = (int) Math.round((tEnd - tStart) / tStep) + 1;
        }} catch (Exception ex) {{
          System.out.println("FDTD_AU_GE_TRANSIENT_TLIST_PARSE_FAILED," + tlistStr);
        }}
        model.result().numerical().create("evalI_t", "EvalGlobal");
        model.result().numerical("evalI_t").set("data", "dset2");
        model.result().numerical("evalI_t").set("expr", new String[]{{currentExpr}});
        model.result().numerical("evalI_t").set("unit", new String[]{{"A"}});
        System.out.println("FDTD_AU_GE_TRANSIENT_EXPR_SELECTED," + currentExpr);
        System.out.println("FDTD_AU_GE_TRANSIENT_TLIST_INFO," + tStart + "," + tStep + "," + tEnd + "," + nT);
        int nSteps = 0;
        double[] timeValues = new double[nT > 0 ? nT : 1000];
        double[] currentValues = new double[nT > 0 ? nT : 1000];
        int maxSteps = nT > 0 ? nT : 1000;
        for (int i = 1; i <= maxSteps; i++) {{
          try {{
            model.result().numerical("evalI_t").set("solnum", Integer.toString(i));
            model.result().numerical("evalI_t").setResult();
            double[][] real = model.result().numerical("evalI_t").getReal();
            if (real.length > 0 && real[0].length > 0 && Double.isFinite(real[0][0])) {{
              timeValues[i - 1] = tStart + (i - 1) * tStep;
              currentValues[i - 1] = real[0][0];
              nSteps = i;
            }} else {{
              break;
            }}
          }} catch (Exception ex) {{
            break;
          }}
        }}
        System.out.println("FDTD_AU_GE_TRANSIENT_HEADER,time_s,current_A");
        System.out.println("FDTD_AU_GE_TRANSIENT_POINTS," + nSteps);
        for (int i = 0; i < nSteps; i++) {{
          System.out.println("FDTD_AU_GE_TRANSIENT," + timeValues[i] + "," + currentValues[i]);
        }}
      }} catch (Exception ex) {{
        String msg = ex.toString().replace('\\n', ' ').replace('\\r', ' ').replace(',', ';');
        System.out.println("FDTD_AU_GE_TRANSIENT_EXTRACT_FAILED," + msg);
        ex.printStackTrace(System.out);
      }}
    }}
    model.save("{_j(os.path.join(run_dir, "model.mph"))}");
  }}
}}
"""
    with open(java_path, "w", encoding="utf-8") as handle:
        handle.write(java)


def _parse_dark_rows(text):
    rows = []
    for line in text.splitlines():
        if not line.startswith("FDTD_AU_GE_DARK_IV,"):
            continue
        _tag, voltage, current = line.split(",", 2)
        rows.append({
            "Vbias_V": float(voltage),
            "current_A": float(current) if current.lower() != "nan" else math.nan,
            "abs_current_A": abs(float(current)) if current.lower() != "nan" else math.nan,
        })
    return rows


def _parse_light_rows(text):
    rows = []
    for line in text.splitlines():
        if not line.startswith("FDTD_AU_GE_LIGHT_IV,"):
            continue
        _tag, light_scale, voltage, current = line.split(",", 3)
        rows.append({
            "lightScale": float(light_scale),
            "Vbias_V": float(voltage),
            "current_A": float(current) if current.lower() != "nan" else math.nan,
            "abs_current_A": abs(float(current)) if current.lower() != "nan" else math.nan,
        })
    return rows


def _parse_barrier_dark_rows(text):
    rows = []
    for line in text.splitlines():
        if not line.startswith("FDTD_AU_GE_BARRIER_DARK_IV,"):
            continue
        _tag, barrier, voltage, current = line.split(",", 3)
        rows.append({
            "barrier_eV": float(barrier),
            "Vbias_V": float(voltage),
            "current_A": float(current) if current.lower() != "nan" else math.nan,
            "abs_current_A": abs(float(current)) if current.lower() != "nan" else math.nan,
        })
    return rows


def _parse_barrier_light_rows(text):
    rows = []
    for line in text.splitlines():
        if not line.startswith("FDTD_AU_GE_BARRIER_LIGHT_IV,"):
            continue
        _tag, barrier, light_scale, voltage, current = line.split(",", 4)
        rows.append({
            "barrier_eV": float(barrier),
            "lightScale": float(light_scale),
            "Vbias_V": float(voltage),
            "current_A": float(current) if current.lower() != "nan" else math.nan,
            "abs_current_A": abs(float(current)) if current.lower() != "nan" else math.nan,
        })
    return rows


def _parse_transient_rows(text):
    rows = []
    for line in text.splitlines():
        if not line.startswith("FDTD_AU_GE_TRANSIENT,"):
            continue
        parts = line.split(",", 2)
        if len(parts) < 3:
            continue
        _tag, time_s, current = parts
        rows.append({
            "time_s": float(time_s) if time_s.lower() != "nan" else math.nan,
            "current_A": float(current) if current.lower() != "nan" else math.nan,
        })
    return rows


def _extract_bandwidth(transient_rows):
    finite = [r for r in transient_rows if math.isfinite(r["current_A"]) and math.isfinite(r["time_s"])]
    if len(finite) < 10:
        return {"status": "skipped", "reason": f"only {len(finite)} finite transient points"}
    times = [r["time_s"] for r in finite]
    currents = [r["current_A"] for r in finite]
    i_min = min(currents)
    i_max = max(currents)
    i_range = i_max - i_min
    if i_range <= 0:
        return {"status": "skipped", "reason": "no current variation in transient"}
    i_10 = i_min + 0.10 * i_range
    i_90 = i_min + 0.90 * i_range
    t10 = None
    t90 = None
    for i in range(1, len(finite)):
        if currents[i - 1] <= i_10 <= currents[i]:
            frac = (i_10 - currents[i - 1]) / (currents[i] - currents[i - 1]) if currents[i] != currents[i - 1] else 0
            t10 = times[i - 1] + frac * (times[i] - times[i - 1])
        if currents[i - 1] <= i_90 <= currents[i]:
            frac = (i_90 - currents[i - 1]) / (currents[i] - currents[i - 1]) if currents[i] != currents[i - 1] else 0
            t90 = times[i - 1] + frac * (times[i] - times[i - 1])
    if t10 is None or t90 is None:
        return {"status": "skipped", "reason": "cannot find 10%/90% rise times"}
    t_rise = t90 - t10
    if t_rise <= 0:
        return {"status": "skipped", "reason": f"invalid rise time {t_rise:.3e}s"}
    f_3dB = 0.35 / t_rise
    return {
        "status": "ok",
        "t10_s": t10,
        "t90_s": t90,
        "t_rise_s": t_rise,
        "f_3dB_Hz": f_3dB,
        "i_min_A": i_min,
        "i_max_A": i_max,
        "n_points": len(finite),
    }


def _write_transient_csv(path, rows):
    with open(path, "w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=["time_s", "current_A"])
        writer.writeheader()
        writer.writerows(rows)


def _plot_transient(path, rows, bandwidth):
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except Exception as exc:
        return {"status": "skipped", "reason": f"matplotlib unavailable: {exc}"}
    finite = [r for r in rows if math.isfinite(r["current_A"]) and math.isfinite(r["time_s"])]
    if not finite:
        return {"status": "skipped", "reason": "no finite transient points"}
    fig, ax = plt.subplots(figsize=(7, 4.5), dpi=180)
    times = [r["time_s"] * 1e12 for r in finite]
    currents = [abs(r["current_A"]) for r in finite]
    ax.plot(times, currents, ".-", markersize=2, linewidth=1.0)
    if bandwidth.get("status") == "ok":
        t10_ps = bandwidth["t10_s"] * 1e12
        t90_ps = bandwidth["t90_s"] * 1e12
        i_min = bandwidth["i_min_A"]
        i_range = bandwidth["i_max_A"] - i_min
        ax.axhline(y=abs(i_min + 0.10 * i_range), color="gray", linestyle="--", alpha=0.5)
        ax.axhline(y=abs(i_min + 0.90 * i_range), color="gray", linestyle="--", alpha=0.5)
        ax.axvline(x=t10_ps, color="C1", linestyle=":", alpha=0.6)
        ax.axvline(x=t90_ps, color="C1", linestyle=":", alpha=0.6)
        t_rise = (bandwidth["t90_s"] - bandwidth["t10_s"]) * 1e12
        f_3dB_ghz = bandwidth["f_3dB_Hz"] * 1e-9
        ax.set_title(f"Transient I(t) — t_rise={t_rise:.2f} ps, f_3dB≈{f_3dB_ghz:.1f} GHz")
    ax.set_xlabel("Time (ps)")
    ax.set_ylabel("|Current| (A)")
    ax.grid(True, alpha=0.3)
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)
    return {"status": "ok", "path": path}


def _write_dark_csv(path, rows):
    with open(path, "w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=["Vbias_V", "current_A", "abs_current_A"])
        writer.writeheader()
        writer.writerows(rows)


def _write_light_csv(path, rows):
    with open(path, "w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=["lightScale", "Vbias_V", "current_A", "abs_current_A"])
        writer.writeheader()
        writer.writerows(rows)


def _write_barrier_dark_csv(path, rows):
    with open(path, "w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=["barrier_eV", "Vbias_V", "current_A", "abs_current_A"])
        writer.writeheader()
        writer.writerows(rows)


def _write_barrier_light_csv(path, rows):
    with open(path, "w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=["barrier_eV", "lightScale", "Vbias_V", "current_A", "abs_current_A"],
        )
        writer.writeheader()
        writer.writerows(rows)


def _write_photo_csv(path, dark_rows, light_rows):
    dark_by_v = {row["Vbias_V"]: row for row in dark_rows if math.isfinite(row["current_A"])}
    rows = []
    for light in light_rows:
        dark = dark_by_v.get(light["Vbias_V"])
        if not dark or not math.isfinite(light["current_A"]):
            continue
        photo = light["current_A"] - dark["current_A"]
        rows.append({
            "lightScale": light["lightScale"],
            "Vbias_V": light["Vbias_V"],
            "I_dark_A": dark["current_A"],
            "I_light_A": light["current_A"],
            "I_photo_A": photo,
            "abs_I_photo_A": abs(photo),
        })
    with open(path, "w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=["lightScale", "Vbias_V", "I_dark_A", "I_light_A", "I_photo_A", "abs_I_photo_A"],
        )
        writer.writeheader()
        writer.writerows(rows)
    return rows


def _write_barrier_photo_csv(path, dark_rows, light_rows):
    dark_by_key = {
        (row["barrier_eV"], row["Vbias_V"]): row
        for row in dark_rows
        if math.isfinite(row["current_A"])
    }
    rows = []
    for light in light_rows:
        dark = dark_by_key.get((light["barrier_eV"], light["Vbias_V"]))
        if not dark or not math.isfinite(light["current_A"]):
            continue
        photo = light["current_A"] - dark["current_A"]
        rows.append({
            "barrier_eV": light["barrier_eV"],
            "lightScale": light["lightScale"],
            "Vbias_V": light["Vbias_V"],
            "I_dark_A": dark["current_A"],
            "I_light_A": light["current_A"],
            "I_photo_A": photo,
            "abs_I_photo_A": abs(photo),
        })
    with open(path, "w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=[
                "barrier_eV",
                "lightScale",
                "Vbias_V",
                "I_dark_A",
                "I_light_A",
                "I_photo_A",
                "abs_I_photo_A",
            ],
        )
        writer.writeheader()
        writer.writerows(rows)
    return rows


def _write_dark_mat(path, rows):
    try:
        from scipy.io import savemat
    except Exception as exc:
        return {"status": "skipped", "reason": f"scipy unavailable: {exc}"}
    savemat(path, {
        "V": [row["Vbias_V"] for row in rows],
        "I_dark": [row["current_A"] for row in rows],
        "I_dark_abs": [row["abs_current_A"] for row in rows],
    })
    return {"status": "ok", "path": path}


def _write_iv_mat(path, dark_rows, light_rows, photo_rows, light_scale):
    try:
        from scipy.io import savemat
    except Exception as exc:
        return {"status": "skipped", "reason": f"scipy unavailable: {exc}"}
    savemat(path, {
        "V_dark": [row["Vbias_V"] for row in dark_rows],
        "I_dark": [row["current_A"] for row in dark_rows],
        "V_light": [row["Vbias_V"] for row in light_rows],
        "I_light": [row["current_A"] for row in light_rows],
        "V_photo": [row["Vbias_V"] for row in photo_rows],
        "I_photo": [row["I_photo_A"] for row in photo_rows],
        "lightScale": light_scale,
        "notes": "3D swept COMSOL Semiconductor IV with Gint generation in Ge domain",
    })
    return {"status": "ok", "path": path}


def _plot_dark_iv(path, rows):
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
    ax.set_xlabel("R_Metal bias (V)")
    ax.set_ylabel("|Dark current| (A)")
    ax.set_title("FDTD Au-Ge COMSOL dark IV")
    ax.grid(True, alpha=0.3)
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)
    return {"status": "ok", "path": path}


def _plot_combined_iv(path, dark_rows, light_rows, photo_rows):
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except Exception as exc:
        return {"status": "skipped", "reason": f"matplotlib unavailable: {exc}"}
    fig, ax = plt.subplots(figsize=(6.4, 4.4), dpi=180)
    dark = [row for row in dark_rows if math.isfinite(row["abs_current_A"])]
    light = [row for row in light_rows if math.isfinite(row["abs_current_A"])]
    photo = [row for row in photo_rows if math.isfinite(row["abs_I_photo_A"])]
    if dark:
        ax.plot([row["Vbias_V"] for row in dark], [row["abs_current_A"] for row in dark], "o-", label="dark")
    if light:
        ax.plot([row["Vbias_V"] for row in light], [row["abs_current_A"] for row in light], "s-", label="light")
    if photo:
        ax.plot([row["Vbias_V"] for row in photo], [row["abs_I_photo_A"] for row in photo], "^-", label="photo")
    if not dark and not light and not photo:
        return {"status": "skipped", "reason": "no finite currents"}
    ax.set_xlabel("R_Metal bias (V)")
    ax.set_ylabel("|Current| (A)")
    ax.set_title("FDTD Au-Ge COMSOL swept IV")
    ax.grid(True, alpha=0.3)
    ax.legend()
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)
    return {"status": "ok", "path": path}


def _plot_lightscale_sweep_iv(path, dark_rows, light_rows, photo_rows):
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except Exception as exc:
        return {"status": "skipped", "reason": f"matplotlib unavailable: {exc}"}
    light_finite = [row for row in light_rows if math.isfinite(row["abs_current_A"])]
    photo_finite = [row for row in photo_rows if math.isfinite(row["abs_I_photo_A"])]
    dark_finite = [row for row in dark_rows if math.isfinite(row["abs_current_A"])]
    if not light_finite and not photo_finite and not dark_finite:
        return {"status": "skipped", "reason": "no finite currents"}

    fig, axes = plt.subplots(1, 3, figsize=(15.6, 4.6), dpi=160)
    scales = sorted({row["lightScale"] for row in light_rows})
    for scale in scales:
        light = [row for row in light_finite if row["lightScale"] == scale]
        photo = [row for row in photo_finite if row["lightScale"] == scale]
        light.sort(key=lambda row: row["Vbias_V"])
        photo.sort(key=lambda row: row["Vbias_V"])
        if light:
            axes[0].plot(
                [row["Vbias_V"] for row in light],
                [row["abs_current_A"] for row in light],
                marker="o",
                linewidth=1.4,
                markersize=3.0,
                label=f"{scale:g}",
            )
        if photo:
            axes[1].plot(
                [row["Vbias_V"] for row in photo],
                [row["abs_I_photo_A"] for row in photo],
                marker="o",
                linewidth=1.4,
                markersize=3.0,
                label=f"{scale:g}",
            )
    if dark_finite:
        dark_finite.sort(key=lambda row: row["Vbias_V"])
        axes[2].plot(
            [row["Vbias_V"] for row in dark_finite],
            [row["abs_current_A"] for row in dark_finite],
            marker="o",
            linewidth=1.5,
            markersize=3.2,
            label="dark",
        )

    axes[0].set_title("Light IV")
    axes[1].set_title("Photo IV")
    axes[2].set_title("Dark IV")
    axes[0].set_ylabel("|Current| (A)")
    axes[1].set_ylabel("|Photocurrent| (A)")
    axes[2].set_ylabel("|Current| (A)")
    for ax in axes:
        ax.set_xlabel("R_Metal bias (V)")
        ax.grid(True, alpha=0.28)
        ax.legend(title="lightScale", fontsize=8)
    fig.suptitle("FDTD Au-Ge COMSOL IV by lightScale")
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)
    return {"status": "ok", "path": path}


def _plot_barrier_sweep_iv(path, dark_rows, light_rows, photo_rows):
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except Exception as exc:
        return {"status": "skipped", "reason": f"matplotlib unavailable: {exc}"}
    dark_finite = [row for row in dark_rows if math.isfinite(row["abs_current_A"])]
    light_finite = [row for row in light_rows if math.isfinite(row["abs_current_A"])]
    photo_finite = [row for row in photo_rows if math.isfinite(row["abs_I_photo_A"])]
    if not dark_finite and not light_finite and not photo_finite:
        return {"status": "skipped", "reason": "no finite currents"}

    fig, axes = plt.subplots(1, 3, figsize=(15.8, 4.8), dpi=160)
    barriers = sorted({
        row["barrier_eV"]
        for row in dark_rows + light_rows + photo_rows
    })
    for barrier in barriers:
        dark = [row for row in dark_finite if row["barrier_eV"] == barrier]
        light = [row for row in light_finite if row["barrier_eV"] == barrier]
        photo = [row for row in photo_finite if row["barrier_eV"] == barrier]
        dark.sort(key=lambda row: row["Vbias_V"])
        light.sort(key=lambda row: row["Vbias_V"])
        photo.sort(key=lambda row: row["Vbias_V"])
        label = f"{barrier:g} eV"
        if dark:
            axes[0].plot(
                [row["Vbias_V"] for row in dark],
                [row["abs_current_A"] for row in dark],
                marker="o",
                linewidth=1.4,
                markersize=3.0,
                label=label,
            )
        if light:
            axes[1].plot(
                [row["Vbias_V"] for row in light],
                [row["abs_current_A"] for row in light],
                marker="o",
                linewidth=1.4,
                markersize=3.0,
                label=label,
            )
        if photo:
            axes[2].plot(
                [row["Vbias_V"] for row in photo],
                [row["abs_I_photo_A"] for row in photo],
                marker="o",
                linewidth=1.4,
                markersize=3.0,
                label=label,
            )

    axes[0].set_title("Dark IV")
    axes[1].set_title("Light IV")
    axes[2].set_title("Photo IV")
    axes[0].set_ylabel("|Dark current| (A)")
    axes[1].set_ylabel("|Light current| (A)")
    axes[2].set_ylabel("|Photocurrent| (A)")
    for ax in axes:
        ax.set_xlabel("R_Metal bias (V)")
        ax.grid(True, alpha=0.28)
        ax.legend(title="Barrier", fontsize=8)
    fig.suptitle("FDTD Au-Ge Schottky barrier sweep")
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)
    return {"status": "ok", "path": path}


def build(args):
    run_dir = _run_dir(args.run_name)
    os.makedirs(run_dir, exist_ok=True)
    table = comsol.prepare_table(args.generation_mat, args.run_name, scale=1.0)["generation_table"]
    geometry = _geometry_from_args(args)
    java_path = os.path.join(run_dir, "FdtdAuGeElectricalModel.java")
    class_path = os.path.join(run_dir, "FdtdAuGeElectricalModel.class")
    if os.path.exists(class_path):
        os.remove(class_path)
    _write_java(
        java_path,
        run_dir,
        table,
        geometry,
        args.voltages,
        args.run_dark_iv,
        args.run_light_iv,
        args.light_scales,
        args.contact_mode,
        args.contact_barrier_eV,
        args.contact_barrier_eVs,
        args.solve_mode,
        args.stop_on_failure,
        args.mesh_size,
        args.mesh_mode,
        args.nd0,
        args.na0,
        args.mun0,
        args.mup0,
        args.taun0,
        args.taup0,
        args.solver_profile,
        run_transient=args.run_transient,
        transient_tlist=args.transient_tlist,
        transient_pulse_delay=args.transient_pulse_delay,
        transient_bias=args.transient_bias,
    )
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
            timeout=300,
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
    dark_rows = _parse_dark_rows(text)
    light_rows = _parse_light_rows(text)
    barrier_dark_rows = _parse_barrier_dark_rows(text)
    barrier_light_rows = _parse_barrier_light_rows(text)
    transient_rows = _parse_transient_rows(text) if args.run_transient else []
    bandwidth = _extract_bandwidth(transient_rows) if transient_rows else {"status": "skipped", "reason": "no transient data"}
    lightscale_sweep = len(args.light_scales) > 1
    barrier_sweep = len(args.contact_barrier_eVs) > 1
    dark_csv = os.path.join(run_dir, "dark_iv.csv")
    light_csv = (
        os.path.join(run_dir, "lightscale_sweep_light_iv.csv")
        if lightscale_sweep
        else os.path.join(run_dir, f"light_iv_{args.light_scale:g}.csv")
    )
    photo_csv = (
        os.path.join(run_dir, "lightscale_sweep_photo_iv.csv")
        if lightscale_sweep
        else os.path.join(run_dir, f"photo_iv_{args.light_scale:g}.csv")
    )
    dark_mat = os.path.join(run_dir, "dark_iv.mat")
    iv_mat = (
        os.path.join(run_dir, "lightscale_sweep_iv.mat")
        if lightscale_sweep
        else os.path.join(run_dir, f"iv_light_{args.light_scale:g}.mat")
    )
    dark_png = os.path.join(run_dir, "dark_iv.png")
    iv_png = (
        os.path.join(run_dir, "barrier_sweep_iv_summary.png")
        if barrier_sweep
        else
        os.path.join(run_dir, "lightscale_sweep_iv_summary.png")
        if lightscale_sweep
        else os.path.join(run_dir, f"iv_light_{args.light_scale:g}.png")
    )
    barrier_dark_csv = os.path.join(run_dir, "barrier_sweep_dark_iv.csv")
    barrier_light_csv = os.path.join(run_dir, "barrier_sweep_light_iv.csv")
    barrier_photo_csv = os.path.join(run_dir, "barrier_sweep_photo_iv.csv")
    if dark_rows:
        _write_dark_csv(dark_csv, dark_rows)
    if light_rows:
        _write_light_csv(light_csv, light_rows)
    photo_rows = _write_photo_csv(photo_csv, dark_rows, light_rows) if dark_rows and light_rows else []
    barrier_photo_rows = []
    if barrier_dark_rows:
        _write_barrier_dark_csv(barrier_dark_csv, barrier_dark_rows)
    if barrier_light_rows:
        _write_barrier_light_csv(barrier_light_csv, barrier_light_rows)
    if barrier_dark_rows and barrier_light_rows:
        barrier_photo_rows = _write_barrier_photo_csv(barrier_photo_csv, barrier_dark_rows, barrier_light_rows)
    transient_csv = os.path.join(run_dir, "transient_I.csv")
    transient_png = os.path.join(run_dir, "transient_I.png")
    if transient_rows:
        _write_transient_csv(transient_csv, transient_rows)
    transient_plot_status = _plot_transient(transient_png, transient_rows, bandwidth) if transient_rows else {"status": "skipped", "reason": "no transient data"}
    mat_status = _write_dark_mat(dark_mat, dark_rows) if dark_rows else {"status": "skipped", "reason": "no dark rows"}
    iv_mat_status = (
        _write_iv_mat(iv_mat, dark_rows, light_rows, photo_rows, args.light_scale)
        if dark_rows or light_rows
        else {"status": "skipped", "reason": "no iv rows"}
    )
    plot_status = _plot_dark_iv(dark_png, dark_rows) if dark_rows else {"status": "skipped", "reason": "no dark rows"}
    iv_plot_status = (
        _plot_barrier_sweep_iv(iv_png, barrier_dark_rows, barrier_light_rows, barrier_photo_rows)
        if barrier_sweep
        else _plot_lightscale_sweep_iv(iv_png, dark_rows, light_rows, photo_rows)
        if lightscale_sweep
        else _plot_combined_iv(iv_png, dark_rows, light_rows, photo_rows)
        if dark_rows or light_rows or photo_rows or barrier_dark_rows or barrier_light_rows or barrier_photo_rows
        else {"status": "skipped", "reason": "no iv rows"}
    )
    finite_dark_rows = [row for row in dark_rows if math.isfinite(row["current_A"])]
    finite_light_rows = [row for row in light_rows if math.isfinite(row["current_A"])]
    manifest = {
        "run_name": args.run_name,
        "run_dir": run_dir,
        "source": {
            "opt_fsp": r"E:\Ph.D_Folder\PECVD-Ge\02_simulations\Opt\Opt\Opt.fsp",
            "generation_mat": args.generation_mat,
            "fdtd_log": r"E:\Ph.D_Folder\PECVD-Ge\02_simulations\Opt\Opt\Opt_p0.log",
        },
        "model_file": os.path.join(run_dir, "model.mph"),
        "java_file": java_path,
        "generation_table": table,
        "log_file": log_path,
        "geometry_m": geometry,
        "contact_mode": args.contact_mode,
        "contact_gap_m": 2e-9 if args.contact_mode in ("ge_boundary_ohmic", "ge_boundary_schottky") else 0.0,
        "contact_barrier_eV": args.contact_barrier_eV,
        "contact_barrier_eVs": args.contact_barrier_eVs,
        "barrier_sweep": barrier_sweep,
        "run_dark_iv": args.run_dark_iv,
        "run_light_iv": args.run_light_iv,
        "light_scale": args.light_scale,
        "light_scales": args.light_scales,
        "lightscale_sweep": lightscale_sweep,
        "solve_mode": args.solve_mode,
        "stop_on_failure": args.stop_on_failure,
        "mesh_size": args.mesh_size,
        "mesh_mode": args.mesh_mode,
        "solver_profile": args.solver_profile,
        "semiconductor_params": {
            "Nd0_1_per_m3": args.nd0,
            "Na0_1_per_m3": args.na0,
            "mun0_m2_per_Vs": args.mun0,
            "mup0_m2_per_Vs": args.mup0,
            "taun0_s": args.taun0,
            "taup0_s": args.taup0,
            "note": "explicit test parameters; calibrate against experiment/CHARGE before final use",
        },
        "dark_iv_csv": dark_csv,
        "light_iv_csv": light_csv,
        "photo_iv_csv": photo_csv,
        "barrier_dark_iv_csv": barrier_dark_csv,
        "barrier_light_iv_csv": barrier_light_csv,
        "barrier_photo_iv_csv": barrier_photo_csv,
        "dark_iv_mat": dark_mat,
        "iv_mat": iv_mat,
        "dark_iv_png": dark_png,
        "iv_png": iv_png,
        "dark_iv_rows": dark_rows,
        "light_iv_rows": light_rows,
        "photo_iv_rows": photo_rows,
        "barrier_dark_iv_rows": barrier_dark_rows,
        "barrier_light_iv_rows": barrier_light_rows,
        "barrier_photo_iv_rows": barrier_photo_rows,
        "dark_iv_finite_points": len(finite_dark_rows),
        "dark_iv_total_points": len(dark_rows),
        "light_iv_finite_points": len(finite_light_rows),
        "light_iv_total_points": len(light_rows),
        "dark_iv_status": (
            "success" if dark_rows and len(finite_dark_rows) == len(dark_rows)
            else "partial_failure" if finite_dark_rows
            else "no_finite_currents" if dark_rows
            else "not_run"
        ),
        "mat_status": mat_status,
        "iv_mat_status": iv_mat_status,
        "plot_status": plot_status,
        "iv_plot_status": iv_plot_status,
        "transient_csv": transient_csv if transient_rows else None,
        "transient_png": transient_png if transient_rows else None,
        "transient_rows": transient_rows,
        "transient_n_points": len(transient_rows),
        "transient_plot_status": transient_plot_status,
        "bandwidth": bandwidth,
        "transient_bias_V": args.transient_bias if args.run_transient else None,
        "transient_tlist": args.transient_tlist if args.run_transient else None,
        "transient_pulse_delay_s": args.transient_pulse_delay if args.run_transient else None,
        "contains_explicit_au": True,
        "contains_ge_active_slot": True,
        "semiconductor_domain": "Ge only",
        "doping": f"uniform test: Nd0={args.nd0:.6e}[1/m^3], Na0={args.na0:.6e}[1/m^3]",
        "contacts": (
            "Schottky MetalContact on Ge exterior boundaries with Phi_B=contactBarrier_eV"
            if args.contact_mode == "ge_boundary_schottky"
            else "MetalContact on Ge exterior boundaries with explicit Au rails offset by contact_gap"
            if args.contact_mode == "ge_boundary_ohmic"
            else "MetalContact boundaries on L_Metal/Ge and R_Metal/Ge interfaces"
        ),
        "compile_returncode": compile_result.returncode,
        "batch_returncode": batch_result.returncode if batch_result else None,
        "stdout_markers": [line for line in text.splitlines() if line.startswith("FDTD_AU_GE_")],
    }
    with open(os.path.join(run_dir, "build_manifest.json"), "w", encoding="utf-8") as handle:
        json.dump(manifest, handle, indent=2)
    return manifest


def parse_args(argv):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-name", default=DEFAULT_RUN_NAME)
    parser.add_argument("--generation-mat", default=DEFAULT_GEN_MAT)
    parser.add_argument("--run-dark-iv", action="store_true")
    parser.add_argument("--run-light-iv", action="store_true")
    parser.add_argument("--light-scale", type=float, default=2e-4)
    parser.add_argument(
        "--light-scale-csv",
        help="Comma-separated lightScale list. When set, all values run inside one COMSOL model/run folder.",
    )
    parser.add_argument("--voltages", type=float, nargs="*", default=DEFAULT_DARK_VOLTAGES)
    parser.add_argument(
        "--voltage-csv",
        help="Comma-separated voltage list, useful for negative values such as 0,-1e-6,-1e-5.",
    )
    parser.add_argument(
        "--contact-mode",
        choices=["au_ge_interface_ohmic", "ge_boundary_ohmic", "ge_boundary_schottky"],
        default="ge_boundary_ohmic",
        help="Use ge_boundary_ohmic to test robust Semiconductor contacts on Ge exterior faces first.",
    )
    parser.add_argument(
        "--contact-barrier-eV",
        type=float,
        default=0.2,
        help="Schottky barrier height in eV for ge_boundary_schottky contact mode.",
    )
    parser.add_argument(
        "--contact-barrier-csv",
        help="Comma-separated Schottky barrier list in eV. When set, all values run inside one COMSOL model/run folder.",
    )
    parser.add_argument(
        "--solve-mode",
        choices=["pointwise", "parametric"],
        default="pointwise",
        help="pointwise is more diagnostic; parametric tries COMSOL continuation.",
    )
    parser.add_argument("--continue-after-failure", dest="stop_on_failure", action="store_false")
    parser.set_defaults(stop_on_failure=True)
    parser.add_argument("--mesh-size", type=int, default=7, help="COMSOL auto mesh size, larger is coarser.")
    parser.add_argument("--x-min", type=float, default=GEOMETRY["x_min"], help="Ge active-region x min in m.")
    parser.add_argument("--x-max", type=float, default=GEOMETRY["x_max"], help="Ge active-region x max in m.")
    parser.add_argument("--ge-y-min", type=float, default=GEOMETRY["ge_y_min"], help="Ge lateral y min in m.")
    parser.add_argument("--ge-y-max", type=float, default=GEOMETRY["ge_y_max"], help="Ge lateral y max in m.")
    parser.add_argument("--metal-y-min", type=float, default=GEOMETRY["metal_y_min"], help="Au outer y min in m.")
    parser.add_argument("--metal-y-max", type=float, default=GEOMETRY["metal_y_max"], help="Au outer y max in m.")
    parser.add_argument("--z-min", type=float, default=GEOMETRY["z_min"], help="Ge z min in m.")
    parser.add_argument("--z-max", type=float, default=GEOMETRY["z_max"], help="Ge z max in m.")
    parser.add_argument(
        "--mesh-mode",
        choices=["auto", "swept"],
        default="auto",
        help="Use swept to try structured/swept mesh on the rectangular Au-Ge domains.",
    )
    parser.add_argument("--nd0", type=float, default=1e21, help="Uniform donor concentration in 1/m^3.")
    parser.add_argument("--na0", type=float, default=0.0, help="Uniform acceptor concentration in 1/m^3.")
    parser.add_argument("--mun0", type=float, default=5e-4, help="Electron mobility in m^2/(V*s).")
    parser.add_argument("--mup0", type=float, default=5e-4, help="Hole mobility in m^2/(V*s).")
    parser.add_argument("--taun0", type=float, default=1e-10, help="Electron lifetime in s.")
    parser.add_argument("--taup0", type=float, default=1e-10, help="Hole lifetime in s.")
    parser.add_argument(
        "--solver-profile",
        choices=["auto", "managed"],
        default="auto",
        help="managed creates an explicit COMSOL solver sequence and attempts higher Newton limits.",
    )
    parser.add_argument("--run-transient", action="store_true", help="Run a time-dependent transient study for bandwidth.")
    parser.add_argument("--transient-tlist", default="range(0,1e-13,1e-10)", help="COMSOL time list for transient study.")
    parser.add_argument("--transient-pulse-delay", type=float, default=1e-12, help="Optical pulse step delay in seconds.")
    parser.add_argument("--transient-bias", type=float, default=-1.0, help="Bias voltage for transient run.")
    args = parser.parse_args(argv)
    if args.voltage_csv:
        args.voltages = [float(item.strip()) for item in args.voltage_csv.split(",") if item.strip()]
    if args.light_scale_csv:
        args.light_scales = [float(item.strip()) for item in args.light_scale_csv.split(",") if item.strip()]
        if not args.light_scales:
            raise ValueError("--light-scale-csv did not contain any numeric values")
    else:
        args.light_scales = [args.light_scale]
    if args.contact_barrier_csv:
        args.contact_barrier_eVs = [
            float(item.strip()) for item in args.contact_barrier_csv.split(",") if item.strip()
        ]
        if not args.contact_barrier_eVs:
            raise ValueError("--contact-barrier-csv did not contain any numeric values")
    else:
        args.contact_barrier_eVs = [args.contact_barrier_eV]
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
