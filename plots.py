import csv
import os
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

BLUE, ORANGE = "#2a78d6", "#eb6834"
INK, MUTED, GRID = "#1f1f1e", "#6b6a64", "#e4e3dd"

rows = list(csv.DictReader(open("results/simulation_results.csv")))
os.makedirs("figures", exist_ok=True)
p = [float(r["loss_p"]) * 100 for r in rows]
col = lambda k: [float(r[k]) for r in rows]

plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 11,
                     "axes.edgecolor": MUTED, "axes.labelcolor": INK,
                     "xtick.color": MUTED, "ytick.color": MUTED})


def style(ax, title, ylabel):
    ax.set_title(title, loc="left", color=INK, fontsize=13, pad=12)
    ax.set_xlabel("Frame loss seen by CoAP, p [%]")
    ax.set_ylabel(ylabel)
    ax.grid(True, color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    ax.axvspan(2, 4, color="#f1f0eb", zorder=0)
    ax.set_xlim(0, 31)


# 1. delivery ratio
fig, ax = plt.subplots(figsize=(8, 4.5), dpi=200)
ax.plot(p, [v * 100 for v in col("con_delivery")], color=BLUE, lw=2, marker="o", ms=5, label="CON (RFC 7252 defaults)")
ax.plot(p, [v * 100 for v in col("non_delivery")], color=ORANGE, lw=2, marker="s", ms=5, label="NON (no acknowledgement)")
style(ax, "Delivered readings vs. frame loss", "Delivered readings [%]")
ax.set_ylim(65, 102)
ax.text(31, 99.0, "CON", color=INK, ha="right", va="top", fontsize=11)
ax.text(31, 71.5, "NON", color=INK, ha="right", va="bottom", fontsize=11)
ax.text(3, 84, "BLE\nadvertising\nloss 2–4 %\n(reference)", color=MUTED, ha="center", va="center", fontsize=8.5)
ax.legend(frameon=False, loc="lower left", bbox_to_anchor=(0.08, 0.02))
fig.tight_layout()
fig.savefig("figures/fig_delivery.png")

# 2. radio cost
fig, ax = plt.subplots(figsize=(8, 4.5), dpi=200)
ax.plot(p, col("con_frames_per_reading"), color=BLUE, lw=2, marker="o", ms=5, label="CON: requests sent + ACKs received")
ax.plot(p, col("con_tx_per_reading"), color=BLUE, lw=2, ls="--", marker="o", ms=4, mfc="white", label="CON: requests sent only")
ax.plot(p, col("non_frames_per_reading"), color=ORANGE, lw=2, marker="s", ms=5, label="NON: one request")
style(ax, "Radio frames per reading at the sensor node", "Frames per reading")
ax.set_ylim(0, 3.3)
ax.legend(frameon=False, loc="upper left", fontsize=9.5)
ax.text(3, 0.08, "2–4 %", color=MUTED, ha="center", va="bottom", fontsize=8.5)
fig.tight_layout()
fig.savefig("figures/fig_cost.png")
print("ok")
