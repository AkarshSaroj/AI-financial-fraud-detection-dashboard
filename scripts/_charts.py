"""One simple chart style for the whole project."""

import matplotlib.pyplot as plt

BLUE, ORANGE, AQUA = "#257de0", "#f47230", "#00b894"
GREY, INK, MUTED = "#c9c9c9", "#191919", "#666666"

plt.rcParams.update({
    "figure.dpi": 110, "savefig.dpi": 200, "savefig.bbox": "tight", "font.size": 10,
    "axes.spines.top": False, "axes.spines.right": False, "axes.spines.left": False,
    "axes.edgecolor": GREY, "axes.labelcolor": MUTED, "xtick.color": MUTED, "ytick.color": MUTED,
    "axes.titlesize": 12, "axes.titleweight": "bold", "axes.titlelocation": "left", "axes.titlecolor": INK,
    "axes.titlepad": 14, "axes.grid": True, "axes.grid.axis": "y", "grid.color": "#ececec", "axes.axisbelow": True,
    "ytick.left": False, "xtick.bottom": False, "legend.frameon": False, "lines.linewidth": 2,
})


def bars(ax, labels, values, title, fmt="{:.1f}%", average=None, color=BLUE):
    """Horizontal bars with the value written at the end of each bar."""
    labels = [str(x) for x in labels]
    ax.barh(labels, values, color=color, height=0.62)
    ax.invert_yaxis()
    ax.grid(False)
    ax.set_xticks([])
    ax.spines["bottom"].set_visible(False)
    for i, v in enumerate(values):
        ax.annotate(fmt.format(v), (v, i), xytext=(5, 0), textcoords="offset points", va="center", color=INK)
    if average is not None:
        ax.axvline(average, color=MUTED, lw=1, ls="--")
        ax.annotate("average " + fmt.format(average), (average, len(labels) - 0.45), xytext=(4, -8),
                    textcoords="offset points", color=MUTED, fontsize=9, annotation_clip=False)
    ax.set_title(title)
    ax.margins(x=0.12)
