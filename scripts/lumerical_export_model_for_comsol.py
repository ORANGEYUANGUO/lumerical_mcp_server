#!/usr/bin/env python
"""Read-only Lumerical model export for COMSOL electrical reconstruction.

This script opens an existing FDTD .fsp or DEVICE/CHARGE .ldev file, inspects
objects without running a solve, and writes a JSON description that can be used
by the COMSOL MCP bridge.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import sys
from typing import Any


LUMAPI_PYTHON = r"E:\software\ANSYS Inc\v251\Lumerical\api\python"
if LUMAPI_PYTHON not in sys.path:
    sys.path.insert(0, LUMAPI_PYTHON)

os.environ.setdefault("ANSYSLMD_LICENSE_FILE", "1055@localhost")
os.environ.setdefault("LM_LICENSE_FILE", "1055@localhost")

import lumapi  # type: ignore  # noqa: E402


COMMON_PROPS = [
    "name",
    "type",
    "enabled",
    "material",
    "geometry",
    "dimension",
    "x",
    "x min",
    "x max",
    "x span",
    "y",
    "y min",
    "y max",
    "y span",
    "z",
    "z min",
    "z max",
    "z span",
    "vertices",
    "mesh order",
    "override mesh order from material database",
    "dx",
    "dy",
    "dz",
    "override x mesh",
    "override y mesh",
    "override z mesh",
    "bc mode",
    "sweep type",
    "range start",
    "range stop",
    "range num points",
    "voltage",
    "apply ac small signal",
    "contact type",
    "work function",
    "barrier height",
    "name",
]


DEVICE_TREE_NAMES = [
    "CHARGE",
    "CHARGE::geometry",
    "CHARGE::boundary conditions",
    "CHARGE::mesh",
    "CHARGE::materials",
]


def clean(value: Any) -> Any:
    if hasattr(value, "item"):
        try:
            value = value.item()
        except Exception:
            pass
    if isinstance(value, complex):
        if abs(value.imag) < 1e-15:
            return float(value.real)
        return {"real": float(value.real), "imag": float(value.imag)}
    if isinstance(value, float):
        if math.isnan(value) or math.isinf(value):
            return str(value)
        return value
    if isinstance(value, (str, int, bool)) or value is None:
        return value
    if hasattr(value, "tolist"):
        try:
            return clean(value.tolist())
        except Exception:
            pass
    if isinstance(value, (list, tuple)):
        return [clean(v) for v in value]
    return str(value)


def get_obj_prop(obj: Any, prop: str) -> Any:
    try:
        return clean(getattr(obj, prop))
    except Exception:
        return None


def object_summary(obj: Any) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for prop in COMMON_PROPS:
        value = get_obj_prop(obj, prop)
        if value is not None:
            out[prop.replace(" ", "_")] = value
    return out


def selected_objects(session: Any) -> list[dict[str, Any]]:
    session.selectall()
    objects = []
    try:
        raw_objects = session.getAllSelectedObjects()
    except Exception:
        raw_objects = []
    for obj in raw_objects:
        objects.append(object_summary(obj))
    return objects


def try_eval(session: Any, script: str) -> str | None:
    try:
        return clean(session.eval(script))
    except Exception as exc:
        return f"ERROR: {exc}"


def inspect_project(path: str) -> dict[str, Any]:
    ext = os.path.splitext(path)[1].lower()
    if ext == ".fsp":
        solver_type = "FDTD"
        session = lumapi.FDTD(hide=True)
    elif ext == ".ldev":
        solver_type = "DEVICE"
        session = lumapi.DEVICE(hide=True)
    else:
        raise ValueError(f"Unsupported Lumerical file extension: {ext}")

    try:
        session.load(path)
        report: dict[str, Any] = {
            "source_file": path,
            "solver_type": solver_type,
            "objects": selected_objects(session),
            "tree_probe": {},
        }
        for tree_name in DEVICE_TREE_NAMES:
            report["tree_probe"][tree_name] = try_eval(session, f"select('{tree_name}'); ?get;")
        return report
    finally:
        try:
            session.close()
        except Exception:
            pass


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--fsp", help="Path to FDTD .fsp model")
    parser.add_argument("--ldev", help="Path to DEVICE/CHARGE .ldev model")
    parser.add_argument("--output", required=True, help="Output JSON path")
    args = parser.parse_args()

    out: dict[str, Any] = {"exports": []}
    for path in [args.fsp, args.ldev]:
        if not path:
            continue
        out["exports"].append(inspect_project(os.path.abspath(path)))

    os.makedirs(os.path.dirname(os.path.abspath(args.output)), exist_ok=True)
    with open(args.output, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)
    print(args.output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
