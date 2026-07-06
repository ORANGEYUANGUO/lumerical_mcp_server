"""Reusable Lumerical FDTD result extraction helper.

This module opens an existing .fsp file and reads saved monitor results only.
It does not run FDTD.

Example:

python codex_agent/mcp_tools/lumerical_fdtd_results.py \
  --folder E:\Ph.D_Folder\PECVD-Ge\02_simulations\MSM-EC\04_schematic_exact_short_ge \
  --fsp MSM_EC_schematic_exact_short_ge.fsp \
  --monitors P_in_reflect,P_out,"generation rate" \
  --mat gen_2d.mat
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import sys
import traceback
from typing import Any

import h5py
import numpy as np
import scipy.io


DEFAULT_LUMERICAL_API = r"E:\software\ANSYS Inc\v251\Lumerical\api\python"
DEFAULT_RESULTS = ("T", "power", "Pabs_total", "Jsc", "Pabs", "G")
DEFAULT_MONITORS = (
    "P_in_reflect",
    "P_before_Ge",
    "P_Ge_25pct",
    "P_Ge_mid",
    "P_Ge_75pct",
    "P_after_Ge",
    "P_out",
    "generation rate",
    "abs_Ge_3D",
    "abs_Au_3D",
)


def ensure_lumapi(api_path: str):
    if api_path and api_path not in sys.path:
        sys.path.insert(0, api_path)
    import lumapi  # noqa: PLC0415

    return lumapi


def clean_scalar(value: Any):
    arr = np.asarray(value)
    if arr.size == 0:
        return None
    item = arr.reshape(-1)[0]
    if isinstance(item, np.generic):
        item = item.item()
    if isinstance(item, complex):
        if abs(item.imag) < 1e-18:
            return float(item.real)
        return {"real": float(item.real), "imag": float(item.imag), "abs": float(abs(item))}
    try:
        return float(item)
    except Exception:
        return str(item)


def summarize_array(value: Any):
    arr = np.asarray(value)
    out: dict[str, Any] = {"shape": list(arr.shape), "dtype": str(arr.dtype)}
    if arr.size == 1:
        out["scalar"] = clean_scalar(arr)
    if arr.size and np.issubdtype(arr.dtype, np.number):
        vals = np.abs(arr) if np.iscomplexobj(arr) else arr
        out.update(
            {
                "min": float(np.nanmin(vals)),
                "max": float(np.nanmax(vals)),
                "mean": float(np.nanmean(vals)),
                "sum": float(np.nansum(vals)),
            }
        )
    return out


def try_get_result(fdtd, monitor: str, result_name: str):
    try:
        data = fdtd.getresult(monitor, result_name)
        if isinstance(data, dict):
            return {
                "ok": True,
                "keys": [key for key in data.keys() if key != "Lumerical_dataset"],
                "data": {
                    key: summarize_array(value)
                    for key, value in data.items()
                    if key != "Lumerical_dataset"
                },
            }
        return {"ok": True, "value": clean_scalar(data)}
    except Exception as exc:
        return {"ok": False, "error": str(exc).splitlines()[0]}


def read_log_summary(log_path: Path):
    if not log_path.exists():
        return {"exists": False, "path": str(log_path)}
    text = log_path.read_text(encoding="utf-8", errors="ignore")
    keep = []
    for line in text.splitlines():
        low = line.lower()
        if (
            "simulation completed successfully" in low
            or "auto shutoff" in low
            or "completed" in low
            or "peak memory" in low
            or "simulation time" in low
        ):
            keep.append(line.strip())
    return {"exists": True, "path": str(log_path), "matched_lines": keep[-50:]}


def summarize_mat_file(mat_path: Path):
    if not mat_path.exists():
        return {"exists": False, "path": str(mat_path)}
    out: dict[str, Any] = {"exists": True, "path": str(mat_path), "variables": {}}
    try:
        data = scipy.io.loadmat(mat_path, squeeze_me=False, struct_as_record=False)
        out["format"] = "matlab"
        for key, value in data.items():
            if not key.startswith("__"):
                out["variables"][key] = summarize_array(value)
    except NotImplementedError:
        out["format"] = "hdf5"
        with h5py.File(mat_path, "r") as h5:
            def visit(name, obj):
                if isinstance(obj, h5py.Dataset):
                    out["variables"][name] = summarize_array(obj[()])

            h5.visititems(visit)
    return out


def split_csv(value: str | None, defaults: tuple[str, ...]):
    if not value:
        return list(defaults)
    return [item.strip() for item in value.split(",") if item.strip()]


def extract_fdtd_results(
    folder: str | Path,
    fsp: str | Path,
    monitors: list[str] | None = None,
    results: list[str] | None = None,
    mat_files: list[str] | None = None,
    log: str | Path | None = None,
    output: str | Path | None = None,
    api_path: str = DEFAULT_LUMERICAL_API,
):
    folder = Path(folder)
    fsp_path = Path(fsp)
    if not fsp_path.is_absolute():
        fsp_path = folder / fsp_path
    if log is None:
        log_path = fsp_path.with_name(f"{fsp_path.stem}_p0.log")
    else:
        log_path = Path(log)
        if not log_path.is_absolute():
            log_path = folder / log_path
    output_path = Path(output) if output else folder / "FDTD_RESULT_SUMMARY.json"
    if not output_path.is_absolute():
        output_path = folder / output_path

    monitors = monitors or list(DEFAULT_MONITORS)
    results = results or list(DEFAULT_RESULTS)
    mat_files = mat_files or []

    lumapi = ensure_lumapi(api_path)
    fdtd = None
    try:
        fdtd = lumapi.FDTD(hide=True)
        fdtd.load(str(fsp_path))
        data: dict[str, Any] = {
            "folder": str(folder),
            "fsp": str(fsp_path),
            "log": read_log_summary(log_path),
            "monitors": {},
            "mat_files": {},
        }
        for monitor in monitors:
            entry: dict[str, Any] = {}
            try:
                entry["available"] = str(fdtd.getresult(monitor))
            except Exception as exc:
                entry["available_error"] = str(exc).splitlines()[0]
            for result_name in results:
                got = try_get_result(fdtd, monitor, result_name)
                if got["ok"]:
                    entry[result_name] = got
            data["monitors"][monitor] = entry
        for mat_file in mat_files:
            mat_path = Path(mat_file)
            if not mat_path.is_absolute():
                mat_path = folder / mat_path
            data["mat_files"][mat_path.name] = summarize_mat_file(mat_path)
        output_path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
        return data, output_path
    finally:
        if fdtd is not None:
            fdtd.close()


def build_parser():
    parser = argparse.ArgumentParser(description="Extract saved Lumerical FDTD results.")
    parser.add_argument("--folder", required=True, help="Model folder containing the .fsp file.")
    parser.add_argument("--fsp", required=True, help=".fsp file path or file name inside --folder.")
    parser.add_argument(
        "--monitors",
        default=",".join(DEFAULT_MONITORS),
        help="Comma-separated monitor names. Names containing spaces are allowed.",
    )
    parser.add_argument(
        "--results",
        default=",".join(DEFAULT_RESULTS),
        help="Comma-separated result names to try for each monitor.",
    )
    parser.add_argument("--mat", default="", help="Comma-separated .mat files to summarize.")
    parser.add_argument("--log", default="", help="Optional log file path or file name.")
    parser.add_argument("--output", default="FDTD_RESULT_SUMMARY.json", help="Output JSON path.")
    parser.add_argument("--api-path", default=DEFAULT_LUMERICAL_API, help="Lumerical Python API path.")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        data, output_path = extract_fdtd_results(
            folder=args.folder,
            fsp=args.fsp,
            monitors=split_csv(args.monitors, DEFAULT_MONITORS),
            results=split_csv(args.results, DEFAULT_RESULTS),
            mat_files=split_csv(args.mat, ()),
            log=args.log or None,
            output=args.output,
            api_path=args.api_path,
        )
        print(json.dumps({"ok": True, "output": str(output_path), "monitor_count": len(data["monitors"])}, indent=2))
        return 0
    except Exception:
        traceback.print_exc()
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
