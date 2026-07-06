import sys,os
sys.path.insert(0,r"E:\software\ANSYS Inc\v251\Lumerical\api\python")
os.environ["ANSYSLMD_LICENSE_FILE"]="1055@localhost"
import lumapi
OUT=r"E:\Ph.D_Folder\PECVD-Ge\02_simulations\new_model"
os.makedirs(OUT,exist_ok=True)
p=lambda s: print(s,flush=True)

def build(name, L_um, W_um, H_um, fname, mesh_nm):
    L=5e-6; W=1.5e-6; H=0.35e-6
    if L_um==10: L=10e-6; W=1.0e-6
    x1,x2 = 10e-6, 10e-6+L
    mesh = mesh_nm * 1e-9
    p(f"\n== {name} (mesh={mesh_nm}nm) ==")
    fdtd=lumapi.FDTD(hide=True)

    fdtd.eval("addrect; set('name','SiO2'); set('x min',-5e-6); set('x max',%e); set('y',0); set('y span',10e-6); set('z min',-2e-6); set('z max',0); set('material','SiO2 (Glass) - Palik');"%(x2+2e-6))
    fdtd.eval("addrect; set('name','Si'); set('x min',-5e-6); set('x max',10e-6); set('y',0); set('y span',0.45e-6); set('z min',0); set('z max',0.22e-6); set('material','Si (Silicon) - Palik');")
    fdtd.eval("addrect; set('name','Ge'); set('x min',%e); set('x max',%e); set('y',0); set('y span',%e); set('z min',0); set('z max',%e); set('material','Ge (Germanium) - Palik');"%(x1,x2,W,H))
    fdtd.eval("addpower;"); fdtd.eval("set('name','field_Ge'); set('monitor type','2D Z-normal'); set('x min',%e); set('x max',%e); set('y',0); set('y span',3e-6); set('z',%e);"%(x1,x2,H/2))
    fdtd.eval("addpower;"); fdtd.eval("set('name','gen_rate'); set('monitor type','3D'); set('x min',%e); set('x max',%e); set('y',0); set('y span',%e); set('z min',0); set('z max',%e);"%(x1,x2,W,H))

    fdtd.eval("addmesh;")
    fdtd.eval("set('name','mesh_Ge'); set('x min',%e); set('x max',%e); set('y',0); set('y span',%e); set('z min',%e); set('z max',%e); set('override x mesh',1); set('override y mesh',1); set('override z mesh',1); set('dx',%e); set('dy',%e); set('dz',%e);"%(x1-0.5e-6,x2+0.5e-6,W+1e-6,-0.1e-6,H+0.1e-6,mesh,mesh,mesh))

    n_x=int((fdtd.getnamed("mesh_Ge","x max")-fdtd.getnamed("mesh_Ge","x min"))/mesh)
    n_y=int(fdtd.getnamed("mesh_Ge","y span")/mesh)
    n_z=int((fdtd.getnamed("mesh_Ge","z max")-fdtd.getnamed("mesh_Ge","z min"))/mesh)
    p(f"Grid: {n_x}x{n_y}x{n_z} = {n_x*n_y*n_z/1e6:.1f}M pts")

    fdtd.eval("addmode;"); fdtd.eval("set('name','src'); set('injection axis','x-axis'); set('direction','forward'); set('x',-1e-6); set('y',0); set('y span',2e-6); set('z',0.11e-6); set('z span',1e-6); set('wavelength start',1.55e-6); set('wavelength stop',1.55e-6);")
    fdtd.eval("addfdtd; set('x min',-2e-6); set('x max',%e); set('y',0); set('y span',5e-6); set('z',0); set('z span',3e-6); set('mesh accuracy',3); set('simulation time',1000e-15);"%(x2+2e-6))
    f=os.path.join(OUT,fname); fdtd.save(f); p(f"saved: {f}"); fdtd.close()

build("Model A", 5, 1.5, 0.35, "Ge_PD_model_A_8nm.fsp", 8)
build("Model B", 10, 1.0, 0.35, "Ge_PD_model_B_8nm.fsp", 8)
p("\nDone!")
