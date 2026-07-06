"""Run staged COMSOL replacements from the CHARGE-matched EC baseline.

Stages are intentionally small. The script stops before larger voltage or
generation tests if the Semiconductor dark solve already fails at a tiny bias.
"""

import argparse
import json
import math
import os
import sys


ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import comsol_mcp_server as comsol


DEFAULT_GEN_MAT = r"E:\Ph.D_Folder\PECVD-Ge\02_simulations\Opt\charge_v1_work\gen_2d.mat"
DEFAULT_RUN_GROUP = "opt_progressive_replacement_v1"
DEFAULT_BASELINE_RUN = "opt_charge_matched_ec_v1"

CHARGE_MATCHED_GEOMETRY = {
    "geometry_x_min_m": 1.9e-6,
    "geometry_x_max_m": 13.9e-6,
    "geometry_y_min_m": -50e-9,
    "geometry_y_max_m": 50e-9,
    "geometry_z_min_m": 0.0,
    "geometry_z_max_m": 220e-9,
}


def _run_dir(name):
    return os.path.join(comsol.RUNS_ROOT, name)


def _load_json(path, default=None):
    try:
        with open(path, "r", encoding="utf-8") as handle:
            return json.load(handle)
    except FileNotFoundError:
        return default


def _write_json(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2)


def _finite_count(rows):
    return sum(1 for row in rows if math.isfinite(float(row.get("current_A", math.nan))))


def _first_bad_row(rows):
    for row in rows:
        if not math.isfinite(float(row.get("current_A", math.nan))):
            return row
    return None


def _stage_params(run_name, voltages, light_scales, contact_type="ohmic"):
    payload = {
        "run_name": run_name,
        "contact_type": contact_type,
        "contact_barrier_eV": 0.0,
        "voltages_V": voltages,
        "light_scales": light_scales,
        "use_parametric_sweep": False,
        "mesh_size": 8,
        "electron_mobility_m2_Vs": 5e-4,
        "hole_mobility_m2_Vs": 5e-4,
        "electron_lifetime_s": 1e-10,
        "hole_lifetime_s": 1e-10,
    }
    payload.update(CHARGE_MATCHED_GEOMETRY)
    return payload


def _prepare_stage(stage, mat_file):
    comsol.prepare_table(mat_file, stage["run_name"], scale=1.0)
    comsol.set_params(_stage_params(
        stage["run_name"],
        stage["voltages_V"],
        stage["light_scales"],
        stage.get("contact_type", "ohmic"),
    ))


def _run_semiconductor_stage(stage, mat_file):
    _prepare_stage(stage, mat_file)
    result = comsol.run_iv(stage["run_name"])
    rows = result.get("iv_summary", {}).get("rows", [])
    finite_count = _finite_count(rows)
    bad_row = _first_bad_row(rows)
    passed = bool(rows) and finite_count == len(rows) and bool(result.get("ok"))
    return {
        "stage": stage["name"],
        "run_name": stage["run_name"],
        "replacement": stage["replacement"],
        "status": "passed" if passed else "failed",
        "passed": passed,
        "run_dir": _run_dir(stage["run_name"]),
        "voltages_V": stage["voltages_V"],
        "light_scales": stage["light_scales"],
        "finite_count": finite_count,
        "row_count": len(rows),
        "first_bad_row": bad_row,
        "iv_summary": result.get("iv_summary", {}),
        "log_file": result.get("log_file"),
        "stdout_tail": result.get("stdout_tail", ""),
        "stderr_tail": result.get("stderr_tail", ""),
    }


def _baseline_status(run_name):
    manifest = _load_json(os.path.join(_run_dir(run_name), "manifest.json"), {})
    rows = manifest.get("iv_rows", [])
    finite = [
        row for row in rows
        if math.isfinite(float(row.get("I_ec_dark_A", math.nan)))
    ]
    return {
        "stage": "00_ec_baseline",
        "run_name": run_name,
        "replacement": "reference: COMSOL Electric Currents calibrated to CHARGE ohmic dark IV",
        "status": "passed" if rows and len(finite) == len(rows) else "missing_or_failed",
        "passed": bool(rows) and len(finite) == len(rows),
        "run_dir": _run_dir(run_name),
        "finite_count": len(finite),
        "row_count": len(rows),
        "dark_iv_csv": manifest.get("dark_iv_csv"),
        "dark_iv_mat": manifest.get("dark_iv_mat"),
        "dark_iv_plot": manifest.get("dark_iv_plot"),
        "model_file": manifest.get("model_file"),
        "notes": manifest.get("notes"),
    }


def _make_markdown(report):
    lines = [
        "# COMSOL progressive replacement report",
        "",
        f"Run group: `{report['run_group']}`",
        f"Generation source: `{report['generation_mat']}`",
        "",
        "## Result",
        "",
        report["decision"],
        "",
        "## Stages",
        "",
    ]
    for stage in report["stages"]:
        lines.extend([
            f"### {stage['stage']}",
            "",
            f"- Replacement: {stage['replacement']}",
            f"- Status: `{stage['status']}`",
            f"- Run dir: `{stage.get('run_dir')}`",
            f"- Finite rows: `{stage.get('finite_count')}/{stage.get('row_count')}`",
        ])
        if stage.get("first_bad_row"):
            lines.append(f"- First bad row: `{stage['first_bad_row']}`")
        if stage.get("log_file"):
            lines.append(f"- Log: `{stage['log_file']}`")
        lines.append("")
    return "\n".join(lines)


def run(args):
    stages = []
    baseline = _baseline_status(args.baseline_run)
    stages.append(baseline)

    semiconductor_stages = [
        {
            "name": "10_replace_solver_semiconductor_0v",
            "run_name": f"{args.run_group}_semi_0v",
            "replacement": "replace Electric Currents with Semiconductor Module; keep ohmic contacts; dark only; V=0",
            "voltages_V": [0.0],
            "light_scales": [0.0],
        },
        {
            "name": "20_add_tiny_dark_bias",
            "run_name": f"{args.run_group}_semi_tiny_bias",
            "replacement": "same Semiconductor model; add tiny dark bias points to find first convergence break",
            "voltages_V": [0.0, -1e-6, -1e-5, -1e-4, -1e-3],
            "light_scales": [0.0],
        },
        {
            "name": "30_add_low_dark_bias",
            "run_name": f"{args.run_group}_semi_low_bias",
            "replacement": "same Semiconductor model; extend dark bias to -0.1 V only if tiny-bias stage passes",
            "voltages_V": [0.0, -0.01, -0.02, -0.05, -0.1],
            "light_scales": [0.0],
        },
        {
            "name": "40_enable_fdtd_generation_at_0v",
            "run_name": f"{args.run_group}_semi_gen_0v",
            "replacement": "enable FDTD generation through Gint with lightScale=2e-4 after dark bias is stable",
            "voltages_V": [0.0],
            "light_scales": [0.0, 2e-4],
        },
    ]

    allow_next = baseline["passed"] or args.ignore_missing_baseline
    for stage in semiconductor_stages:
        if not allow_next:
            stages.append({
                "stage": stage["name"],
                "run_name": stage["run_name"],
                "replacement": stage["replacement"],
                "status": "skipped",
                "passed": False,
                "reason": "previous stage failed",
            })
            continue
        result = _run_semiconductor_stage(stage, args.generation_mat)
        stages.append(result)
        allow_next = result["passed"]

    failed = next((stage for stage in stages if stage["status"] in ("failed", "missing_or_failed")), None)
    if failed:
        decision = (
            "Stop here. The first failing stage is "
            f"`{failed['stage']}`. Do not scan contact barriers until this replacement "
            "stage is corrected."
        )
    else:
        decision = (
            "All staged replacements passed. It is reasonable to continue to the "
            "contact-barrier scan."
        )

    report = {
        "run_group": args.run_group,
        "generation_mat": args.generation_mat,
        "baseline_run": args.baseline_run,
        "decision": decision,
        "stages": stages,
    }
    group_dir = _run_dir(args.run_group)
    _write_json(os.path.join(group_dir, "progressive_replacement_report.json"), report)
    with open(os.path.join(group_dir, "progressive_replacement_report.md"), "w", encoding="utf-8") as handle:
        handle.write(_make_markdown(report))
    return report


def parse_args(argv):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-group", default=DEFAULT_RUN_GROUP)
    parser.add_argument("--generation-mat", default=DEFAULT_GEN_MAT)
    parser.add_argument("--baseline-run", default=DEFAULT_BASELINE_RUN)
    parser.add_argument("--ignore-missing-baseline", action="store_true")
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv or sys.argv[1:])
    report = run(args)
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
