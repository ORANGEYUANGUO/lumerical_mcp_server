"""Plot COMSOL contact-barrier IV sweeps stored in a MATLAB .mat file."""

import os
import sys


FIGURE_NAMES = {
    "dark": "dark_iv_by_barrier.png",
    "light": "light_iv_by_barrier.png",
    "photo": "photo_iv_by_barrier.png",
    "photo_m1": "photocurrent_at_minus1V_vs_barrier.png",
    "dark_m1": "dark_current_at_minus1V_vs_barrier.png",
}


def _require_numpy():
    try:
        import numpy as np  # type: ignore
    except Exception as exc:
        raise RuntimeError("numpy is required to read and plot .mat IV files.") from exc
    return np


def _load_mat(path):
    np = _require_numpy()
    try:
        from scipy.io import loadmat  # type: ignore
        raw = loadmat(path, squeeze_me=True)
        return {k: v for k, v in raw.items() if not k.startswith("__")}
    except Exception:
        try:
            import h5py  # type: ignore
            out = {}
            with h5py.File(path, "r") as f:
                for key in f.keys():
                    value = f[key][()]
                    if isinstance(value, bytes):
                        value = value.decode("utf-8", errors="replace")
                    out[key] = value
            return out
        except Exception as exc:
            raise RuntimeError(
                "Could not read the .mat file. Install scipy, or use the HDF5 "
                "fallback writer/reader with h5py available."
            ) from exc


def _as_1d(data, key):
    np = _require_numpy()
    value = np.asarray(data[key], dtype=float)
    return value.reshape(-1)


def _as_2d(data, key):
    np = _require_numpy()
    value = np.asarray(data[key], dtype=float)
    if value.ndim == 1:
        value = value.reshape(1, -1)
    return value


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


def _plot_iv_family(plt, voltages, barriers, currents, ylabel, title, out_path):
    fig, ax = plt.subplots(figsize=(7.2, 4.8), dpi=160)
    for idx, barrier in enumerate(barriers):
        row = currents[idx, :] if currents.shape[0] == len(barriers) else currents[:, idx]
        ax.plot(voltages, row, marker="o", linewidth=1.5, markersize=3.5, label=f"{barrier:g} eV")
    ax.set_xlabel("Voltage (V)")
    ax.set_ylabel(ylabel)
    ax.set_title(title)
    ax.grid(True, alpha=0.28)
    ax.legend(title="Barrier", fontsize=8, ncols=2)
    fig.tight_layout()
    fig.savefig(out_path)
    plt.close(fig)


def _plot_at_minus_one(plt, voltages, barriers, currents, ylabel, title, out_path, use_abs=False):
    np = _require_numpy()
    idx = int(np.argmin(np.abs(voltages - (-1.0))))
    values = currents[:, idx] if currents.shape[0] == len(barriers) else currents[idx, :]
    if use_abs:
        values = np.abs(values)
    fig, ax = plt.subplots(figsize=(6.4, 4.4), dpi=160)
    ax.plot(barriers, values, marker="o", linewidth=1.6)
    ax.set_xlabel("Contact barrier height (eV)")
    ax.set_ylabel(ylabel)
    ax.set_title(title + f" at V={voltages[idx]:g} V")
    ax.grid(True, alpha=0.28)
    fig.tight_layout()
    fig.savefig(out_path)
    plt.close(fig)


def main(argv):
    if len(argv) != 3:
        raise SystemExit("Usage: python plot_barrier_sweep_iv.py <barrier_sweep_summary.mat> <figures_dir>")
    mat_path = os.path.abspath(argv[1])
    figures_dir = os.path.abspath(argv[2])
    if not os.path.isfile(mat_path):
        raise FileNotFoundError(mat_path)
    os.makedirs(figures_dir, exist_ok=True)

    plt = _require_matplotlib()
    data = _load_mat(mat_path)
    required = ["barrier_eV", "V", "I_dark", "I_light", "I_photo"]
    missing = [key for key in required if key not in data]
    if missing:
        raise ValueError(f"MAT file is missing required fields: {missing}")

    barriers = _as_1d(data, "barrier_eV")
    voltages = _as_1d(data, "V")
    dark = _as_2d(data, "I_dark")
    light = _as_2d(data, "I_light")
    photo = _as_2d(data, "I_photo")

    _plot_iv_family(
        plt, voltages, barriers, dark, "Current (A)", "Dark IV by barrier",
        os.path.join(figures_dir, FIGURE_NAMES["dark"]),
    )
    _plot_iv_family(
        plt, voltages, barriers, light, "Current (A)", "Light IV by barrier",
        os.path.join(figures_dir, FIGURE_NAMES["light"]),
    )
    _plot_iv_family(
        plt, voltages, barriers, photo, "Photocurrent (A)", "Photo IV by barrier",
        os.path.join(figures_dir, FIGURE_NAMES["photo"]),
    )
    _plot_at_minus_one(
        plt, voltages, barriers, photo, "Photocurrent (A)",
        "Photocurrent versus barrier", os.path.join(figures_dir, FIGURE_NAMES["photo_m1"]),
    )
    _plot_at_minus_one(
        plt, voltages, barriers, dark, "|Dark current| (A)",
        "Dark current versus barrier", os.path.join(figures_dir, FIGURE_NAMES["dark_m1"]),
        use_abs=True,
    )

    for name in FIGURE_NAMES.values():
        print(os.path.join(figures_dir, name))


if __name__ == "__main__":
    main(sys.argv)
