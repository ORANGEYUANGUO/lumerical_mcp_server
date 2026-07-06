# -*- coding: utf-8 -*-
"""
Ge-PD 双模型构建脚本
模型 A（保守）: Ge 5µm×1.5µm×0.35µm
模型 B（激进）: Ge 10µm×1.0µm×0.35µm
"""
import sys, os
sys.path.insert(0, r"E:\software\ANSYS Inc\v251\Lumerical\api\python")
os.environ["ANSYSLMD_LICENSE_FILE"] = "1055@localhost"
import lumapi

OUT = r"E:\Ph.D_Folder\PECVD-Ge\02_simulations\new_model"
os.makedirs(OUT, exist_ok=True)

def log(msg):
    print(msg, flush=True)

def do(fdtd, script):
    fdtd.eval(script)

def build_model(name, L_Ge, W_Ge, H_Ge, fsp_name):
    """构建单个模型，Ge 长度 L_Ge, 宽度 W_Ge, 厚度 H_Ge"""
    log(f"\n{'='*60}")
    log(f"Building {name}: Ge {L_Ge}µm x {W_Ge}µm x {H_Ge*1e9:.0f}nm")
    log(f"{'='*60}")

    log("Opening FDTD (hide=True)...")
    fdtd = lumapi.FDTD(hide=True)
    log("FDTD opened!")

    x_ge_start = 10e-6
    x_ge_end = 10e-6 + L_Ge * 1e-6

    # 1. SiO2 substrate
    log("1/8 SiO2 substrate...")
    do(fdtd, "addrect; set('name','SiO2_substrate'); set('x min',-5e-6); set('x max',%e); set('y',0); set('y span',10e-6); set('z min',-2e-6); set('z max',0); set('material','SiO2 (Glass) - Palik'); set('override mesh order from material database',1); set('mesh order',5);" % (x_ge_end + 5e-6))

    # 2. Si waveguide
    log("2/8 Si waveguide...")
    do(fdtd, "addrect; set('name','Si_waveguide'); set('x min',-5e-6); set('x max',10e-6); set('y',0); set('y span',0.45e-6); set('z min',0); set('z max',0.22e-6); set('material','Si (Silicon) - Palik'); set('override mesh order from material database',1); set('mesh order',4);")

    # 3. Ge PD
    log("3/8 Ge PD region...")
    do(fdtd, "addrect; set('name','Ge_PD'); set('x min',%e); set('x max',%e); set('y',0); set('y span',%e); set('z min',0); set('z max',%e); set('material','Ge_CBand'); set('override mesh order from material database',1); set('mesh order',3);" % (x_ge_start, x_ge_end, W_Ge * 1e-6, H_Ge * 1e-6))

    # 4. FDTD region
    log("4/8 FDTD region...")
    do(fdtd, "addfdtd; set('x min',-2e-6); set('x max',%e); set('y',0); set('y span',5e-6); set('z',0); set('z span',3e-6); set('mesh accuracy',3); set('simulation time',1000e-15);" % (x_ge_end + 2e-6))

    # 5. Mode source
    log("5/8 Mode source (TE, 1550nm)...")
    do(fdtd, "addmode; set('name','mode_source'); set('injection axis','x-axis'); set('direction','forward'); set('x',-1e-6); set('y',0); set('y span',2e-6); set('z',0.11e-6); set('z span',1e-6); set('wavelength start',1.55e-6); set('wavelength stop',1.55e-6);")

    # 6. Monitors
    log("6/8 Monitors...")
    # Input power at Ge entry
    do(fdtd, "addpower; set('name','P_in'); set('monitor type','Linear X'); set('x',%e); set('y',0); set('y span',2e-6); set('z',0.1e-6); set('z span',1e-6);" % (x_ge_start))
    # Output power at Ge exit
    do(fdtd, "addpower; set('name','P_out'); set('monitor type','Linear X'); set('x',%e); set('y',0); set('y span',2e-6); set('z',0.1e-6); set('z span',1e-6);" % (x_ge_end))
    # 2D field profile in Ge
    do(fdtd, "addpower; set('name','field_Ge'); set('monitor type','2D Z-normal'); set('x min',%e); set('x max',%e); set('y',0); set('y span',3e-6); set('z',%e);" % (x_ge_start, x_ge_end, H_Ge * 1e-6 / 2))

    # 7. Generation monitor
    log("7/8 Generation monitor...")
    do(fdtd, "addpower; set('name','gen_rate'); set('monitor type','3D'); set('x min',%e); set('x max',%e); set('y',0); set('y span',%e); set('z min',0); set('z max',%e);" % (x_ge_start, x_ge_end, W_Ge * 1e-6, H_Ge * 1e-6))

    # 8. Mesh override
    log("8/8 Mesh override...")
    do(fdtd, "addmesh; set('name','mesh_Ge'); set('x min',%e); set('x max',%e); set('y',0); set('y span',%e); set('z min',-0.1e-6); set('z max',%e); set('override x mesh',1); set('override y mesh',1); set('override z mesh',1); set('dx',20e-9); set('dy',20e-9); set('dz',10e-9);" % (x_ge_start - 0.5e-6, x_ge_end + 0.5e-6, W_Ge * 1e-6 + 1e-6, H_Ge * 1e-6 + 0.1e-6))

    # Save
    fsp = os.path.join(OUT, fsp_name)
    log(f"Saving to {fsp}...")
    fdtd.save(fsp)
    log("Saved!")

    # Verify
    log("=== Structure verification ===")
    names = fdtd.getnamed("name")
    for n in names:
        log(f"  - {n}")

    fdtd.close()
    log(f"{name} done!\n")

# ============================================================
# Build Model A
# ============================================================
build_model("Model A (Conservative)", L_Ge=5, W_Ge=1.5, H_Ge=0.35, fsp_name="Ge_PD_model_A.fsp")

# ============================================================
# Build Model B
# ============================================================
build_model("Model B (Ambitious)", L_Ge=10, W_Ge=1.0, H_Ge=0.35, fsp_name="Ge_PD_model_B.fsp")

log("=" * 60)
log("All models built successfully!")
log(f"Files saved to: {OUT}")
