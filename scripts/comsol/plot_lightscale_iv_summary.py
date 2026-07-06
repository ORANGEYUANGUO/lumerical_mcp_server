"""Plot light-scale IV comparisons from completed COMSOL run folders."""

import argparse
import csv
import os
from glob import glob


def _require_matplotlib():
    try:
        import matplotlib

        matplotlib.use("Agg")
        import matplotlib.pyplot as plt  # type: ignore
    except Exception as exc:
        raise RuntimeError(
            "matplotlib is required to generate PNG figures. No dependency was "
            "installed automatically."
        ) from exc
    return plt


def _read_xy_csv(path, x_key, y_key):
    rows = []
    with open(path, "r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            rows.append((float(row[x_key]), float(row[y_key])))
    rows.sort(key=lambda item: item[0])
    return rows


def _find_one(run_dir, pattern):
    matches = sorted(glob(os.path.join(run_dir, pattern)))
    if not matches:
        raise FileNotFoundError(f"No file matching {pattern!r} in {run_dir}")
    if len(matches) > 1:
        raise RuntimeError(f"Multiple files matching {pattern!r} in {run_dir}: {matches}")
    return matches[0]


def _load_run(scale, run_dir):
    dark_path = os.path.join(run_dir, "dark_iv.csv")
    light_path = _find_one(run_dir, "light_iv_*.csv")
    photo_path = _find_one(run_dir, "photo_iv_*.csv")
    if not os.path.isfile(dark_path):
        raise FileNotFoundError(dark_path)
    return {
        "scale": scale,
        "run_dir": run_dir,
        "dark": _read_xy_csv(dark_path, "Vbias_V", "current_A"),
        "light": _read_xy_csv(light_path, "Vbias_V", "current_A"),
        "photo": _read_xy_csv(photo_path, "Vbias_V", "I_photo_A"),
    }


def _write_summary_csv(path, runs):
    with open(path, "w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["lightScale", "Vbias_V", "I_dark_A", "I_light_A", "I_photo_A"])
        for run in runs:
            dark = dict(run["dark"])
            light = dict(run["light"])
            photo = dict(run["photo"])
            for voltage in sorted(dark.keys()):
                writer.writerow([run["scale"], voltage, dark[voltage], light[voltage], photo[voltage]])


def _plot_family(ax, runs, key, ylabel, title):
    for run in runs:
        points = run[key]
        voltages = [p[0] for p in points]
        currents = [p[1] for p in points]
        ax.plot(voltages, currents, marker="o", linewidth=1.5, markersize=3.2, label=f"{run['scale']:g}")
    ax.set_xlabel("R_Metal bias (V)")
    ax.set_ylabel(ylabel)
    ax.set_title(title)
    ax.grid(True, alpha=0.28)


def plot_summary(runs, out_png):
    plt = _require_matplotlib()
    fig, axes = plt.subplots(1, 3, figsize=(15.6, 4.6), dpi=160)
    _plot_family(axes[0], runs, "light", "Current (A)", "Light IV")
    _plot_family(axes[1], runs, "photo", "Photocurrent (A)", "Photo IV")
    _plot_family(axes[2], runs, "dark", "Current (A)", "Dark IV")
    axes[0].legend(title="lightScale", fontsize=8)
    axes[1].legend(title="lightScale", fontsize=8)
    axes[2].legend(title="lightScale", fontsize=8)
    fig.suptitle("COMSOL FDTD Au-Ge low-bias IV by lightScale")
    fig.tight_layout()
    fig.savefig(out_png)
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", required=True)
    parser.add_argument(
        "--run",
        action="append",
        required=True,
        help="One run spec, formatted as <lightScale>=<run_dir>",
    )
    args = parser.parse_args()
    os.makedirs(args.output_dir, exist_ok=True)

    runs = []
    for spec in args.run:
        if "=" not in spec:
            raise ValueError(f"Invalid --run spec: {spec!r}")
        scale_text, run_dir = spec.split("=", 1)
        runs.append(_load_run(float(scale_text), os.path.abspath(run_dir)))
    runs.sort(key=lambda item: item["scale"])

    out_png = os.path.join(args.output_dir, "lightscale_lowbias_iv_summary.png")
    out_csv = os.path.join(args.output_dir, "lightscale_lowbias_iv_summary.csv")
    _write_summary_csv(out_csv, runs)
    plot_summary(runs, out_png)
    print(out_png)
    print(out_csv)


if __name__ == "__main__":
    main()
