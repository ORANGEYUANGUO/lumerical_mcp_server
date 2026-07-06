# -*- coding: utf-8 -*-
"""
Ge-PD 新模型构建脚本 (v2)
- hide=True 无界面模式
- 每步打印 flush
"""
import sys, os

LUMAPI = r"E:\software\ANSYS Inc\v251\Lumerical\api\python"
sys.path.insert(0, LUMAPI)
os.environ["ANSYSLMD_LICENSE_FILE"] = "1055@localhost"

import lumapi

OUT = r"E:\Ph.D_Folder\PECVD-Ge\02_simulations\new_model"
os.makedirs(OUT, exist_ok=True)

def log(msg):
    print(msg, flush=True)

log("Opening FDTD (hide=True)...")
fdtd = lumapi.FDTD(hide=True)
log("FDTD opened!")

def do(script):
    fdtd.eval(script)

log("1/8 SiO2 substrate...")
do("addrect; set('name','SiO2_substrate'); set('x min',-5e-6); set('x max',25e-6); set('y',0); set('y span',10e-6); set('z min',-2e-6); set('z max',0); set('material','SiO2 (Glass) - Palik'); set('override mesh order from material database',1); set('mesh order',5);")

log("2/8 Si waveguide...")
do("addrect; set('name','Si_waveguide'); set('x min',-5e-6); set('x max',10e-6); set('y',0); set('y span',0.45e-6); set('z min',0); set('z max',0.22e-6); set('material','Si (Silicon) - Palik'); set('override mesh order from material database',1); set('mesh order',4);")

log("3/8 Ge PD region...")
do("addrect; set('name','Ge_PD'); set('x min',10e-6); set('x max',20e-6); set('y',0); set('y span',1.5e-6); set('z min',0); set('z max',0.35e-6); set('material','Ge_CBand'); set('override mesh order from material database',1); set('mesh order',3);")

log("4/8 FDTD region...")
do("addfdtd; set('x min',-2e-6); set('x max',22e-6); set('y',0); set('y span',5e-6); set('z',0); set('z span',3e-6); set('mesh accuracy',3); set('simulation time',1000e-15);")

log("5/8 Mode source...")
do("addmode; set('name','mode_source'); set('injection axis','x-axis'); set('direction','forward'); set('x',0); set('y',0); set('y span',2e-6); set('z',0.11e-6); set('z span',1e-6); set('wavelength start',1.55e-6); set('wavelength stop',1.55e-6);")

log("6/8 Monitors...")
do("addpower; set('name','monitor_input'); set('monitor type','Linear X'); set('x',10e-6); set('y',0); set('y span',3e-6); set('z',0.1e-6); set('z span',1e-6);")
do("addpower; set('name','monitor_output'); set('monitor type','Linear X'); set('x',20e-6); set('y',0); set('y span',3e-6); set('z',0.1e-6); set('z span',1e-6);")
do("addpower; set('name','monitor_field'); set('monitor type','2D Z-normal'); set('x min',10e-6); set('x max',20e-6); set('y',0); set('y span',3e-6); set('z',0.175e-6);")

log("7/8 Generation monitor...")
do("addpower; set('name','generation_monitor'); set('monitor type','3D'); set('x min',10e-6); set('x max',20e-6); set('y',0); set('y span',1.5e-6); set('z min',0); set('z max',0.35e-6);")

log("8/8 Mesh override...")
do("addmesh; set('name','mesh_Ge'); set('x min',9.5e-6); set('x max',20.5e-6); set('y',0); set('y span',2e-6); set('z min',-0.1e-6); set('z max',0.5e-6); set('override x mesh',1); set('override y mesh',1); set('override z mesh',1); set('dx',20e-9); set('dy',20e-9); set('dz',10e-9);")

fsp = os.path.join(OUT, "Ge_PD_new.fsp")
log(f"Saving to {fsp}...")
fdtd.save(fsp)
log("Saved!")

log("=== Structure verification ===")
names = fdtd.getnamed("name")
if hasattr(names, '__iter__') and not isinstance(names, str):
    for n in names:
        log(f"  - {n}")
else:
    log(f"  - {names}")

fdtd.close()
log("Done! Model created successfully.")
