"""Plot current response versus lightScale at fixed COMSOL bias voltages."""

import argparse
import csv
import os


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


def _read_csv(path):
    with open(path, "r", encoding="utf-8", newline="") as handle:
        return [
            {key: float(value) for key, value in row.items()}
            for row in csv.DictReader(handle)
        ]


def _select_voltages(rows, requested):
    available = sorted({row["Vbias_V"] for row in rows})
    if requested:
        selected = []
        for voltage in requested:
            closest = min(available, key=lambda item: abs(item - voltage))
            if closest not in selected:
                selected.append(closest)
        return selected
    return available


def _by_voltage(rows, voltage, y_key):
    points = [
        (row["lightScale"], row[y_key])
        for row in rows
        if abs(row["Vbias_V"] - voltage) < 1e-12
    ]
    points.sort(key=lambda item: item[0])
    return points


def _plot_panel(ax, rows, voltages, y_key, ylabel, title):
    try:
        import numpy as np  # type: ignore
    except Exception:
        np = None
    for voltage in voltages:
        points = _by_voltage(rows, voltage, y_key)
        if not points:
            continue
        x_values = [item[0] for item in points]
        y_values = [abs(item[1]) for item in points]
        slope_text = ""
        if len(points) >= 2:
            if np is not None:
                slope = float(np.polyfit(x_values, y_values, 1)[0])
            else:
                dx = x_values[-1] - x_values[0]
                slope = (y_values[-1] - y_values[0]) / dx if dx else 0.0
            slope_text = f", slope~{slope:.3g} A/W"
        ax.plot(
            x_values,
            y_values,
            marker="o",
            linewidth=1.5,
            markersize=3.2,
            label=f"{voltage:g} V{slope_text}",
        )
    ax.set_xlabel("lightScale")
    ax.set_ylabel(ylabel)
    ax.set_title(title)
    ax.grid(True, alpha=0.28)
    ax.legend(title="Bias", fontsize=8)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-dir", required=True)
    parser.add_argument(
        "--bias-csv",
        default="",
        help="Optional comma-separated fixed-bias list. Defaults to all available voltages.",
    )
    parser.add_argument(
        "--output-name",
        default="lightscale_power_response_by_bias.png",
        help="Output PNG filename written inside run-dir.",
    )
    parser.add_argument(
        "--photo-only",
        action="store_true",
        help="Plot all selected fixed-bias photocurrent curves in one panel.",
    )
    args = parser.parse_args()

    run_dir = os.path.abspath(args.run_dir)
    light_csv = os.path.join(run_dir, "lightscale_sweep_light_iv.csv")
    photo_csv = os.path.join(run_dir, "lightscale_sweep_photo_iv.csv")
    light_rows = _read_csv(light_csv)
    photo_rows = _read_csv(photo_csv)
    requested_biases = [
        float(item.strip())
        for item in args.bias_csv.split(",")
        if item.strip()
    ]
    voltages = _select_voltages(light_rows, requested_biases)

    plt = _require_matplotlib()
    if args.photo_only:
        fig, ax = plt.subplots(figsize=(8.8, 5.4), dpi=180)
        _plot_panel(
            ax,
            photo_rows,
            voltages,
            "I_photo_A",
            "|Photocurrent| (A)",
            "Photocurrent vs optical power",
        )
        fig.suptitle("Fixed-bias photocurrent response, slopes in A/W")
    else:
        fig, axes = plt.subplots(1, 2, figsize=(11.6, 4.6), dpi=160)
        _plot_panel(axes[0], light_rows, voltages, "current_A", "|Light current| (A)", "Light current vs lightScale")
        _plot_panel(axes[1], photo_rows, voltages, "I_photo_A", "|Photocurrent| (A)", "Photocurrent vs lightScale")
        fig.suptitle("FDTD Au-Ge COMSOL fixed-bias response to lightScale")
    fig.tight_layout()
    out_png = os.path.join(run_dir, args.output_name)
    fig.savefig(out_png)
    plt.close(fig)

    out_csv = os.path.join(run_dir, "lightscale_power_response_selected.csv")
    with open(out_csv, "w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["Vbias_V", "lightScale", "I_light_A", "I_photo_A"])
        photo_lookup = {
            (row["Vbias_V"], row["lightScale"]): row["I_photo_A"]
            for row in photo_rows
        }
        for voltage in voltages:
            for scale, current in _by_voltage(light_rows, voltage, "current_A"):
                writer.writerow([voltage, scale, current, photo_lookup.get((voltage, scale), "")])

    print(out_png)
    print(out_csv)


if __name__ == "__main__":
    main()
