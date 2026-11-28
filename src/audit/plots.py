"""Calibration plots (static PNGs for the Markdown report)."""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")  # file output only; no display needed
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402
from sklearn.calibration import calibration_curve  # noqa: E402

from audit import config  # noqa: E402
from audit.models import APACHE_FOR_LABEL, LABELS  # noqa: E402

N_BINS = 10
INK, INK_2, GRID, AXIS = "#191919", "#666666", "#e7e7e7", "#c2c2c2"
# Categorical slots 1-3 of the dataviz reference palette (validated; legend + markers
# give the secondary encoding the contrast check asks for).
STYLE = {
    "logistic": ("Logistic regression", "#257de0", "o"),
    "hgb": ("Gradient boosting", "#f47230", "s"),
    "apache_iva": ("APACHE IVa (stays with a score)", "#00b894", "^"),
}


def calibration_figure(df: pd.DataFrame, path: Path) -> None:
    """Save one reliability-diagram panel per label: observed vs predicted risk by decile."""
    fig, axes = plt.subplots(1, 2, figsize=(10, 4.8), dpi=150, facecolor="white")
    for ax, (label, title) in zip(axes, LABELS.items(), strict=True):
        series = {name: f"pred_{label}_{name}" for name in ["logistic", "hgb"]}
        series["apache_iva"] = APACHE_FOR_LABEL[label]
        top = 0.0
        for name, col in series.items():
            sub = df[df[col].notna()]
            obs, pred = calibration_curve(sub[label], sub[col], n_bins=N_BINS, strategy="quantile")
            text, color, marker = STYLE[name]
            ax.plot(
                pred,
                obs,
                color=color,
                marker=marker,
                lw=2,
                ms=6,
                label=text,
                markeredgecolor="white",
                markeredgewidth=1,
            )
            top = max(top, obs.max(), pred.max())
        top = min(1.0, top * 1.1)
        ax.plot([0, top], [0, top], color=AXIS, lw=1, ls="--", label="Perfect calibration")
        ax.set(xlim=(0, top), ylim=(0, top), aspect="equal")
        ax.set_title(f"Label {title}", color=INK, fontsize=11, loc="left")
        ax.set_xlabel("Mean predicted risk (decile of predictions)", color=INK_2)
        ax.set_ylabel("Observed mortality", color=INK_2)
        ax.grid(color=GRID, lw=0.6)
        ax.tick_params(colors=INK_2, labelsize=8)
        for side in ["top", "right"]:
            ax.spines[side].set_visible(False)
        for side in ["left", "bottom"]:
            ax.spines[side].set_color(AXIS)
    axes[0].legend(frameon=False, fontsize=8, labelcolor=INK, loc="upper left")
    fig.suptitle(
        "Calibration on pooled out-of-fold predictions (hospital-grouped 5-fold CV)",
        color=INK,
        fontsize=12,
        x=0.01,
        ha="left",
    )
    fig.tight_layout()
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, facecolor="white")
    plt.close(fig)


def run(df: pd.DataFrame) -> Path:
    """Write reports/figures/calibration.png and return its path."""
    path = config.FIGURES_DIR / "calibration.png"
    calibration_figure(df, path)
    return path
