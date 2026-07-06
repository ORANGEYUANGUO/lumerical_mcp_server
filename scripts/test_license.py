# -*- coding: utf-8 -*-
"""快速测试: 打开 FDTD 并关闭，验证 license 是否可用"""
import sys, os
sys.path.insert(0, r"E:\software\ANSYS Inc\v251\Lumerical\api\python")
os.environ["ANSYSLMD_LICENSE_FILE"] = "1055@localhost"

import lumapi
print("Trying to open FDTD (hide=True)...", flush=True)
fdtd = lumapi.FDTD(hide=True)
print("FDTD opened successfully!", flush=True)
fdtd.eval("addrect; set('name','test');")
print("Eval OK", flush=True)
name = fdtd.getnamed("test", "name")
print(f"Object name: {name}", flush=True)
fdtd.save(r"E:\Ph.D_Folder\PECVD-Ge\02_simulations\new_model\test_license.fsp")
print("Saved OK", flush=True)
fdtd.close()
print("Done!", flush=True)
