"""One chart, sized for a phone: next-day prediction against what happened."""
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.patches import Patch

INK, MUTED, GRID = "#191919", "#666666", "#e4e4e4"
RANGE, PREDICTED, ACTUAL = "#9dc8f7", "#257de0", "#f47230"


def draw(table, actual, info, path):
    change = lambda price, close: (price / close - 1) * 100
    fig, ax = plt.subplots(figsize=(6.4, 1.9 + 0.5 * len(table)), dpi=200)
    fig.patch.set_facecolor("white")
    seen = 0
    for y, row in enumerate(table.itertuples()):
        low, high = change(row.day_low, row.close), change(row.day_high, row.close)
        ax.plot([low, high], [y, y], color=RANGE, lw=9, solid_capstyle="round", zorder=2)
        ax.plot(change(row.day_mid, row.close), y, "o", ms=9, color=PREDICTED,
                mec="white", mew=1.5, zorder=3)
        real = actual[row.ticker]["day"]
        if not isinstance(real, str):
            seen += 1
            ax.plot(change(real, row.close), y, "D", ms=8, color=ACTUAL,
                    mec="white", mew=1.5, zorder=4)
    ax.set_yticks(range(len(table)), [f"{r.ticker}\n{r.odds:.1%} to double" for r in table.itertuples()],
                  fontsize=9.5, color=INK, linespacing=1.15)
    ax.set_ylim(len(table) - 0.5, -0.5)
    ax.axvline(0, color=MUTED, lw=1, zorder=1)
    ax.xaxis.set_major_formatter(lambda v, _: f"{v:+.0f}%" if v else "0%")
    ax.tick_params(axis="x", colors=MUTED, labelsize=9, length=0)
    ax.tick_params(axis="y", length=0)
    ax.grid(axis="x", color=GRID, lw=0.8, zorder=0)
    ax.set_axisbelow(True)
    for side in ax.spines.values():
        side.set_visible(False)
    ax.set_xlabel(f"Change from the {info['close_date']} close", color=MUTED, fontsize=9.5)
    keys = [Patch(color=RANGE, label="Predicted range"),
            Line2D([], [], marker="o", ls="", ms=8, color=PREDICTED, label="Predicted middle")]
    if seen:
        keys.append(Line2D([], [], marker="D", ls="", ms=7, color=ACTUAL, label="Actual close"))
    title = "Next day: predicted and actual close" if seen else "Next day: predicted close"
    fig.suptitle(title, x=0.02, ha="left", fontsize=13, fontweight="bold", color=INK)
    fig.legend(handles=keys, loc="upper left", bbox_to_anchor=(0.01, 1 - 0.36 / fig.get_figheight()),
               ncols=3, frameon=False, fontsize=9.5, labelcolor=MUTED, handletextpad=0.4,
               columnspacing=1.4)
    fig.tight_layout(rect=(0, 0, 1, 1 - 0.62 / fig.get_figheight()))
    fig.savefig(path, facecolor="white")
    plt.close(fig)
