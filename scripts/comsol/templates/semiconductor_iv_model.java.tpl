import java.io.FileWriter;
import java.io.PrintWriter;

import com.comsol.model.*;
import com.comsol.model.util.*;

public class {{CLASS_NAME}} {
  private static String joinVoltages(double[] voltages) {
    StringBuilder sb = new StringBuilder();
    for (int i = 0; i < voltages.length; i++) {
      if (i > 0) { sb.append(" "); }
      sb.append(Double.toString(voltages[i]));
    }
    return sb.toString();
  }

  private static double evalCurrent(Model model) {
    double[] values = evalCurrentSeries(model, 1);
    if (values.length > 0) {
      return values[0];
    }
    return Double.NaN;
  }

  private static double[] evalCurrentSeries(Model model, int expectedCount) {
    String[] candidates = new String[]{
      "intRight(semi.JnX+semi.JpX)",
      "intRight(JnX+JpX)",
      "-intRight(semi.JnX+semi.JpX)",
      "-intRight(JnX+JpX)",
      "intRight(semi.JnX)",
      "intRight(semi.JpX)",
      "intRight(JnX)",
      "intRight(JpX)",
      "semi.I0_2",
      "semi.I0_1",
      "semi.mc_right.I0",
      "semi.mc_left.I0",
      "semi.I0",
      "semi.I_terminal_2",
      "semi.I_terminal_1"
    };
    for (String expr : candidates) {
      try {
        model.result().numerical("evalI").set("data", "dset1");
        model.result().numerical("evalI").set("expr", new String[]{expr});
        model.result().numerical("evalI").set("unit", new String[]{"A"});
        model.result().numerical("evalI").setResult();
        double[][] real = model.result().numerical("evalI").getReal();
        if (real.length > 0 && real[0].length > 0 && Double.isFinite(real[0][0])) {
          System.out.println("CURRENT_EXPR_SELECTED," + expr);
          double[] values = new double[expectedCount];
          for (int i = 0; i < expectedCount; i++) {
            values[i] = i < real[0].length ? real[0][i] : Double.NaN;
          }
          return values;
        }
        if (real.length > 0 && real[0].length > 0) {
          System.out.println("CURRENT_EXPR_NONFINITE," + expr + "," + real[0][0]);
        } else {
          System.out.println("CURRENT_EXPR_EMPTY," + expr);
        }
      } catch (Exception ex) {
        System.out.println("CURRENT_EXPR_FAILED," + expr + "," + ex.getMessage());
      }
    }
    double[] values = new double[expectedCount];
    for (int i = 0; i < expectedCount; i++) { values[i] = Double.NaN; }
    return values;
  }

  public static void main(String[] args) throws Exception {
    ModelUtil.initStandalone(true);

    String outDir = "{{OUT_DIR}}";
    String gFile = "{{GENERATION_TABLE}}";
    boolean runSolve = {{RUN_SOLVE}};

    Model model = ModelUtil.create("Model");
    model.modelPath(outDir);
    model.label("{{MODEL_LABEL}}");

    model.param().set("T", "{{TEMPERATURE_K}}[K]");
    model.param().set("lightScale", "0");
    model.param().set("Vbias", "0[V]");
    model.param().set("contactBarrier_eV", "{{CONTACT_BARRIER_EV}}[V]");
    model.param().set("x0", "{{X_MIN}}[m]");
    model.param().set("Lx", "{{X_SPAN}}[m]");
    model.param().set("y0", "{{Y_MIN}}[m]");
    model.param().set("Ly", "{{Y_SPAN}}[m]");
    model.param().set("z0", "{{Z_MIN}}[m]");
    model.param().set("Lz", "{{Z_SPAN}}[m]");
    model.param().set("Nd0", "{{DONOR_DENSITY}}[1/m^3]");
    model.param().set("Na0", "{{ACCEPTOR_DENSITY}}[1/m^3]");
    model.param().set("mun0", "{{ELECTRON_MOBILITY}}[m^2/(V*s)]");
    model.param().set("mup0", "{{HOLE_MOBILITY}}[m^2/(V*s)]");
    model.param().set("Eg0_ge", "{{BANDGAP_V}}[V]");
    model.param().set("chi0_ge", "{{ELECTRON_AFFINITY_V}}[V]");
    model.param().set("epsr_ge", "{{RELATIVE_PERMITTIVITY}}");
    model.param().set("Nc_ge", "{{CONDUCTION_BAND_DENSITY}}[1/m^3]");
    model.param().set("Nv_ge", "{{VALENCE_BAND_DENSITY}}[1/m^3]");
    model.param().set("taun0", "{{ELECTRON_LIFETIME}}[s]");
    model.param().set("taup0", "{{HOLE_LIFETIME}}[s]");

    model.func().create("Gint", "Interpolation");
    model.func("Gint").set("funcname", "Gint");
    model.func("Gint").set("source", "file");
    model.func("Gint").set("filename", gFile);
    model.func("Gint").set("nargs", "3");
    model.func("Gint").set("interp", "linear");
    model.func("Gint").set("extrap", "const");
    model.func("Gint").set("argunit", new String[]{"m", "m", "m"});
    model.func("Gint").set("fununit", "1/(m^3*s)");

    model.component().create("comp1", true);
    model.component("comp1").geom().create("geom1", 3);
    model.component("comp1").geom("geom1").lengthUnit("m");
    model.component("comp1").geom("geom1").create("blk1", "Block");
    model.component("comp1").geom("geom1").feature("blk1").set("base", "corner");
    model.component("comp1").geom("geom1").feature("blk1").set("pos", new String[]{"x0", "y0", "z0"});
    model.component("comp1").geom("geom1").feature("blk1").set("size", new String[]{"Lx", "Ly", "Lz"});
    model.component("comp1").geom("geom1").run();

    model.component("comp1").material().create("mat1", "Common");
    model.component("comp1").material("mat1").label("Germanium defaults - review before publication");
    model.component("comp1").material("mat1").propertyGroup("def").set("relpermittivity", new String[]{"16.2", "0", "0", "0", "16.2", "0", "0", "0", "16.2"});
    model.component("comp1").material("mat1").propertyGroup("def").set("bandgap", "0.66[V]");
    model.component("comp1").material("mat1").selection().all();

    model.component("comp1").selection().create("left_contact", "Box");
    model.component("comp1").selection("left_contact").geom("geom1", 2);
    model.component("comp1").selection("left_contact").set("entitydim", 2);
    model.component("comp1").selection("left_contact").set("condition", "inside");
    model.component("comp1").selection("left_contact").set("xmin", {{X_MIN}} - 1e-12);
    model.component("comp1").selection("left_contact").set("xmax", {{X_MIN}} + 1e-12);
    model.component("comp1").selection("left_contact").set("ymin", {{Y_MIN}} - 1e-12);
    model.component("comp1").selection("left_contact").set("ymax", {{Y_MAX}} + 1e-12);
    model.component("comp1").selection("left_contact").set("zmin", {{Z_MIN}} - 1e-12);
    model.component("comp1").selection("left_contact").set("zmax", {{Z_MAX}} + 1e-12);

    model.component("comp1").selection().create("right_contact", "Box");
    model.component("comp1").selection("right_contact").geom("geom1", 2);
    model.component("comp1").selection("right_contact").set("entitydim", 2);
    model.component("comp1").selection("right_contact").set("condition", "inside");
    model.component("comp1").selection("right_contact").set("xmin", {{X_MAX}} - 1e-12);
    model.component("comp1").selection("right_contact").set("xmax", {{X_MAX}} + 1e-12);
    model.component("comp1").selection("right_contact").set("ymin", {{Y_MIN}} - 1e-12);
    model.component("comp1").selection("right_contact").set("ymax", {{Y_MAX}} + 1e-12);
    model.component("comp1").selection("right_contact").set("zmin", {{Z_MIN}} - 1e-12);
    model.component("comp1").selection("right_contact").set("zmax", {{Z_MAX}} + 1e-12);

    int[] leftContact = model.component("comp1").selection("left_contact").entities(2);
    int[] rightContact = model.component("comp1").selection("right_contact").entities(2);
    System.out.print("COMSOL_CONTACT_LEFT");
    for (int v : leftContact) { System.out.print("," + v); }
    System.out.println();
    System.out.print("COMSOL_CONTACT_RIGHT");
    for (int v : rightContact) { System.out.print("," + v); }
    System.out.println();

    model.component("comp1").physics().create("semi", "Semiconductor", "geom1");

    model.component("comp1").physics("semi").feature("smm1").set("mun_mat", "userdef");
    model.component("comp1").physics("semi").feature("smm1").set("mun", "mun0");
    model.component("comp1").physics("semi").feature("smm1").set("mup_mat", "userdef");
    model.component("comp1").physics("semi").feature("smm1").set("mup", "mup0");
    model.component("comp1").physics("semi").feature("smm1").set("epsilonr_mat", "userdef");
    model.component("comp1").physics("semi").feature("smm1").set("epsilonr", new String[]{"epsr_ge", "0", "0", "0", "epsr_ge", "0", "0", "0", "epsr_ge"});
    model.component("comp1").physics("semi").feature("smm1").set("Eg0_mat", "userdef");
    model.component("comp1").physics("semi").feature("smm1").set("Eg0", "Eg0_ge");
    model.component("comp1").physics("semi").feature("smm1").set("chi0_mat", "userdef");
    model.component("comp1").physics("semi").feature("smm1").set("chi0", "chi0_ge");
    model.component("comp1").physics("semi").feature("smm1").set("Nc_mat", "userdef");
    model.component("comp1").physics("semi").feature("smm1").set("Nc", "Nc_ge");
    model.component("comp1").physics("semi").feature("smm1").set("Nv_mat", "userdef");
    model.component("comp1").physics("semi").feature("smm1").set("Nv", "Nv_ge");

    model.component("comp1").physics("semi").create("adm1", "AnalyticDopingModel", 3);
    model.component("comp1").physics("semi").feature("adm1").selection().all();
    model.component("comp1").physics("semi").feature("adm1").set("NDc", "Nd0");
    model.component("comp1").physics("semi").feature("adm1").set("NAc", "Na0");
    try {
      String[] admProps = model.component("comp1").physics("semi").feature("adm1").properties();
      System.out.print("ADM1_PROPERTIES");
      for (String p : admProps) { System.out.print("," + p); }
      System.out.println();
    } catch (Exception ex) {
      System.out.println("ADM1_PROPERTIES_FAILED," + ex.getMessage());
    }

    model.component("comp1").physics("semi").create("tar1", "TrapAssistedRecombination", 3);
    model.component("comp1").physics("semi").feature("tar1").selection().all();
    model.component("comp1").physics("semi").feature("tar1").set("taun_mat", "userdef");
    model.component("comp1").physics("semi").feature("tar1").set("taun", "taun0");
    model.component("comp1").physics("semi").feature("tar1").set("taup_mat", "userdef");
    model.component("comp1").physics("semi").feature("tar1").set("taup", "taup0");

    model.component("comp1").physics("semi").create("udg1", "UDGeneration", 3);
    model.component("comp1").physics("semi").feature("udg1").label("Optical generation from FDTD");
    model.component("comp1").physics("semi").feature("udg1").selection().all();
    model.component("comp1").physics("semi").feature("udg1").set("Gn", "lightScale*Gint(x,y,z)");
    model.component("comp1").physics("semi").feature("udg1").set("Gp", "lightScale*Gint(x,y,z)");

    model.component("comp1").physics("semi").create("mc_left", "MetalContact", 2);
    model.component("comp1").physics("semi").feature("mc_left").selection().set(leftContact);
    model.component("comp1").physics("semi").feature("mc_left").set("V0", "0[V]");
{{LEFT_CONTACT_MODEL}}
    try {
      String[] mcLeftProps = model.component("comp1").physics("semi").feature("mc_left").properties();
      System.out.print("MC_LEFT_PROPERTIES");
      for (String p : mcLeftProps) { System.out.print("," + p); }
      System.out.println();
    } catch (Exception ex) {
      System.out.println("MC_LEFT_PROPERTIES_FAILED," + ex.getMessage());
    }
    model.component("comp1").physics("semi").create("mc_right", "MetalContact", 2);
    model.component("comp1").physics("semi").feature("mc_right").selection().set(rightContact);
    model.component("comp1").physics("semi").feature("mc_right").set("V0", "Vbias");
{{RIGHT_CONTACT_MODEL}}
    try {
      String[] mcRightProps = model.component("comp1").physics("semi").feature("mc_right").properties();
      System.out.print("MC_RIGHT_PROPERTIES");
      for (String p : mcRightProps) { System.out.print("," + p); }
      System.out.println();
    } catch (Exception ex) {
      System.out.println("MC_RIGHT_PROPERTIES_FAILED," + ex.getMessage());
    }

    model.component("comp1").mesh().create("mesh1");
    model.component("comp1").mesh("mesh1").autoMeshSize({{MESH_SIZE}});
    model.component("comp1").mesh("mesh1").run();

    model.study().create("std1");
    model.study("std1").create("stat", "Stationary");

    if (!runSolve) {
      model.save(outDir + "/model.mph");
      System.out.println("COMSOL_BUILD_ONLY,model.mph");
      return;
    }

    model.component("comp1").cpl().create("intRight", "Integration");
    model.component("comp1").cpl("intRight").selection().geom("geom1", 2);
    model.component("comp1").cpl("intRight").selection().set(rightContact);

    model.result().numerical().create("evalI", "EvalGlobal");
    model.result().numerical("evalI").set("unit", "A");

    double[] voltages = new double[]{ {{VOLTAGES}} };
    double[] lights = new double[]{ {{LIGHT_SCALES}} };
    String[] labels = new String[]{ {{LIGHT_LABELS}} };
    boolean useParametricSweep = {{USE_PARAMETRIC_SWEEP}};
    if (useParametricSweep) {
      model.study("std1").feature("stat").setIndex("pname", "Vbias", 0);
      model.study("std1").feature("stat").setIndex("plistarr", joinVoltages(voltages), 0);
      model.study("std1").feature("stat").setIndex("punit", "V", 0);
    }
    System.out.println("IV_RESULT_HEADER,case,lightScale,Vbias_V,current_A");
    for (int li = 0; li < lights.length; li++) {
      model.param().set("lightScale", Double.toString(lights[li]));
      if (useParametricSweep) {
        double[] currents = new double[voltages.length];
        for (int i = 0; i < currents.length; i++) { currents[i] = Double.NaN; }
        try {
          model.study("std1").run();
          currents = evalCurrentSeries(model, voltages.length);
        } catch (Exception ex) {
          System.out.println("IV_SOLVE_FAILED," + labels[li] + "," + lights[li] + ",all," + ex.getMessage());
        }
        for (int vi = 0; vi < voltages.length; vi++) {
          System.out.println("IV_RESULT," + labels[li] + "," + lights[li] + "," + voltages[vi] + "," + currents[vi]);
        }
      } else {
        for (int vi = 0; vi < voltages.length; vi++) {
          double current = Double.NaN;
          model.param().set("Vbias", Double.toString(voltages[vi]) + "[V]");
          try {
            model.study("std1").run();
            current = evalCurrent(model);
          } catch (Exception ex) {
            System.out.println("IV_SOLVE_FAILED," + labels[li] + "," + lights[li] + "," + voltages[vi] + "," + ex.getMessage());
          }
          System.out.println("IV_RESULT," + labels[li] + "," + lights[li] + "," + voltages[vi] + "," + current);
        }
      }
    }

    model.save(outDir + "/model.mph");
  }
}
