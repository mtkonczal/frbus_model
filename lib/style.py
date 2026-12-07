"""Working Questions System 2 (Deep Teal & Amber) matplotlib styling helpers."""

from __future__ import annotations

import matplotlib.pyplot as plt

WQ_COLORS = {
    "teal": "#0f5c66",
    "amber": "#d55e00",
    "gold": "#e0a81e",
    "steel": "#2f7eb2",
    "violet": "#7c4d8b",
    "muted": "#8b95a0",
}

WQ_PALETTE = ["#0f5c66", "#d55e00", "#e0a81e", "#2f7eb2", "#7c4d8b"]

BG = "#ffffff"
WASH = "#f2f6f6"
TINT = "#e3f0f1"
INK = "#16191d"
MUTED = "#4e5c5e"
RULE = "#d2dfe0"
GRID = "#e6eeee"


def apply_wq_style(base_font_size: float = 9.5) -> None:
    """Configure matplotlib defaults matching the Working Questions light-mode graphics spec."""
    plt.rcParams.update(
        {
            "font.family": "sans-serif",
            "font.sans-serif": ["Jost", "Helvetica Neue", "Helvetica", "Arial", "DejaVu Sans"],
            "font.size": base_font_size,
            "text.parse_math": False,
            "axes.facecolor": BG,
            "figure.facecolor": BG,
            "savefig.facecolor": BG,
            "axes.edgecolor": RULE,
            "axes.linewidth": 0.8,
            "axes.labelcolor": MUTED,
            "axes.titlecolor": INK,
            "text.color": INK,
            "xtick.color": MUTED,
            "ytick.color": MUTED,
            "axes.grid": True,
            "axes.grid.axis": "y",
            "grid.color": GRID,
            "grid.linewidth": 0.7,
            "axes.spines.top": False,
            "axes.spines.right": False,
            "axes.axisbelow": True,
            "legend.frameon": False,
            "savefig.dpi": 220,
        }
    )


def style_axes(
    ax: plt.Axes,
    title: str | None = None,
    ylabel: str | None = None,
    zero_line: bool = True,
) -> None:
    """Apply crisp publication styling to a single Axes instance."""
    if title:
        ax.set_title(title, loc="left", fontweight="bold", fontsize=10.5, color=INK, pad=6)
    if ylabel:
        ax.set_ylabel(ylabel, fontsize=8.5, color=MUTED)
    ax.grid(axis="y", color=GRID, linewidth=0.7)
    ax.grid(axis="x", visible=False)
    if zero_line:
        ax.axhline(0, color=INK, linewidth=0.75, zorder=1)


def add_source_note(fig: plt.Figure, text: str, y: float = 0.01) -> None:
    """Place a muted left-aligned source/vintage note along the bottom margin."""
    fig.text(0.015, y, text, fontsize=7.5, color=MUTED, ha="left", va="bottom")
