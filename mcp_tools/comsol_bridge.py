"""COMSOL bridge helpers for optical generation data.

The functions here only format already-available generation data. They do not
start Lumerical or COMSOL simulations.
"""

import csv
import json
import math
import os


COMSOL_GENERATION_TOOL_NAMES = {"export_generation_for_comsol"}


COMSOL_GENERATION_TOOLS = [
    {
        "name": "export_generation_for_comsol",
        "description": (
            "Export optical generation data from a loaded Lumerical monitor "
            "as a COMSOL interpolation table."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "monitor_name": {"type": "string", "default": "generation rate"},
                "result_name": {"type": "string", "default": "G"},
                "data_name": {"type": "string", "default": "G"},
                "filename": {"type": "string", "default": "comsol_generation.txt"},
                "coordinate_unit": {
                    "type": "string",
                    "enum": ["m", "um", "nm"],
                    "default": "um",
                },
                "scale": {"type": "number", "default": 1.0},
                "max_points": {"type": "integer", "default": 250000},
                "include_zero_coordinates": {"type": "boolean", "default": True},
            },
            "required": [],
        },
    }
]


_UNIT_SCALE = {
    "m": 1.0,
    "um": 1e6,
    "nm": 1e9,
}


def clean_scalar(value):
    if hasattr(value, "item"):
        try:
            value = value.item()
        except Exception:
            pass
    if isinstance(value, complex):
        if abs(value.imag) < 1e-15:
            return float(value.real)
        return abs(value)
    if isinstance(value, (int, float)):
        return float(value)
    return value


def iter_values(value):
    if hasattr(value, "flat"):
        try:
            for item in value.flat:
                yield item
            return
        except Exception:
            pass
    if isinstance(value, (list, tuple)):
        for item in value:
            yield from iter_values(item)
    else:
        yield value


def shape_of(value):
    if hasattr(value, "shape"):
        try:
            return [int(v) for v in value.shape]
        except Exception:
            pass
    if isinstance(value, (list, tuple)):
        shape = []
        cur = value
        while isinstance(cur, (list, tuple)):
            shape.append(len(cur))
            cur = cur[0] if cur else []
        return shape
    return []


def as_float_vector(value):
    vals = []
    for raw in iter_values(value):
        scalar = clean_scalar(raw)
        if isinstance(scalar, (int, float)) and not math.isnan(float(scalar)):
            vals.append(float(scalar))
    return vals


def get_dataset_value(dataset, key):
    if not isinstance(dataset, dict):
        return None
    for candidate in (key, key.lower(), key.upper()):
        if candidate in dataset:
            return dataset[candidate]
    return None


def pick_generation_array(dataset, fallback, result_name, data_name):
    for key in (data_name, result_name, "G", "g", "generation", "Generation"):
        value = get_dataset_value(dataset, key)
        if value is not None:
            return value, key
    if fallback is not None:
        return fallback, data_name
    if isinstance(dataset, dict):
        numeric = []
        for key, value in dataset.items():
            if key == "Lumerical_dataset":
                continue
            shape = shape_of(value)
            if len(shape) >= 2:
                numeric.append((key, value))
        if numeric:
            return numeric[0][1], numeric[0][0]
    return None, None


def extract_generation_from_session(ses, monitor_name, result_name, data_name):
    dataset = None
    errors = []
    try:
        dataset = ses.getresult(monitor_name, result_name)
    except Exception as exc:
        errors.append(f"getresult({monitor_name!r}, {result_name!r}) failed: {exc}")

    coords = {}
    for axis in ("x", "y", "z"):
        value = get_dataset_value(dataset, axis)
        if value is None:
            try:
                value = ses.getdata(monitor_name, axis)
            except Exception:
                value = None
        coords[axis] = as_float_vector(value) if value is not None else []

    fallback = None
    try:
        fallback = ses.getdata(monitor_name, data_name)
    except Exception as exc:
        errors.append(f"getdata({monitor_name!r}, {data_name!r}) failed: {exc}")

    generation, generation_key = pick_generation_array(
        dataset, fallback, result_name, data_name
    )
    if generation is None:
        detail = "; ".join(errors) if errors else "no numeric generation array found"
        raise ValueError(f"Could not find generation data. {detail}")

    return coords["x"], coords["y"], coords["z"], generation, generation_key


def write_comsol_interpolation_table(
    filename,
    x,
    y,
    z,
    generation,
    coordinate_unit="um",
    scale=1.0,
    max_points=250000,
    include_zero_coordinates=True,
):
    unit_scale = _UNIT_SCALE[coordinate_unit]
    x = list(x) or ([0.0] if include_zero_coordinates else [])
    y = list(y) or ([0.0] if include_zero_coordinates else [])
    z = list(z) or ([0.0] if include_zero_coordinates else [])
    values = as_float_vector(generation)
    shape = shape_of(generation)

    nx, ny, nz = len(x), len(y), len(z)
    expected = nx * ny * nz
    if expected == 0:
        raise ValueError("coordinate vectors are empty")
    if len(values) < expected:
        raise ValueError(
            f"generation array has {len(values)} values, but coordinates need {expected}"
        )
    if expected > max_points:
        raise ValueError(
            f"table would contain {expected} rows; increase max_points if intentional"
        )

    os.makedirs(os.path.dirname(os.path.abspath(filename)), exist_ok=True)
    min_g = None
    max_g = None
    with open(filename, "w", newline="", encoding="utf-8") as f:
        f.write("% COMSOL interpolation table generated by PECVD-Ge Codex Agent\n")
        f.write(f"% Coordinate unit: {coordinate_unit}\n")
        f.write("% Columns: x y z G\n")
        writer = csv.writer(f, delimiter=" ")
        writer.writerow(["x", "y", "z", "G"])
        rows = 0
        for i, xv in enumerate(x):
            for j, yv in enumerate(y):
                for k, zv in enumerate(z):
                    idx = i * ny * nz + j * nz + k
                    g = values[idx] * scale
                    min_g = g if min_g is None else min(min_g, g)
                    max_g = g if max_g is None else max(max_g, g)
                    writer.writerow([xv * unit_scale, yv * unit_scale, zv * unit_scale, g])
                    rows += 1

    return {
        "filename": os.path.abspath(filename),
        "format": "COMSOL interpolation table",
        "columns": ["x", "y", "z", "G"],
        "coordinate_unit": coordinate_unit,
        "scale": scale,
        "rows": rows,
        "coordinate_points": {"x": nx, "y": ny, "z": nz},
        "generation_shape": shape,
        "generation_min": min_g,
        "generation_max": max_g,
        "comsol_use": (
            "In COMSOL, add Definitions > Functions > Interpolation, import this "
            "file, set 3 arguments (x,y,z) with the same coordinate unit, and use "
            "the last column as the generation-rate source term."
        ),
    }


def convert_json_generation_file(input_file, output_file, coordinate_unit="um", scale=1.0):
    with open(input_file, "r", encoding="utf-8-sig") as f:
        data = json.load(f)
    x = data.get("x") or data.get("x_m") or []
    y = data.get("y") or data.get("y_m") or []
    z = data.get("z") or data.get("z_m") or []
    generation = data.get("G") or data.get("generation") or data.get("data")
    if generation is None:
        raise ValueError("JSON must contain G, generation, or data")
    return write_comsol_interpolation_table(
        output_file, x, y, z, generation, coordinate_unit=coordinate_unit, scale=scale
    )
