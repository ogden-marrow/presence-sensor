#!/usr/bin/env python3
"""Two panels for the README:
  left  - the antenna's S11 at 50 ohm: bare board, radars plugged in, radars + case (openEMS)
  right - what the chip sees (re 35 ohm) through the chosen pi match, against no network at all (match.py)

Runs in the openEMS container (it has matplotlib):
  docker run --rm -u $(id -u):$(id -g) -v $PWD:/work -w /work/rf openems:local python3 plot.py
Writes ../render/v0.5-antenna-s11.png.
"""
import json, os
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

HERE = os.path.dirname(os.path.abspath(__file__))
BASE = "ant_xe34.2_xs20.6_ye4.6_xk32.0"
INK, MUTED, RULE = "#222222", "#666666", "#bbbbbb"
BLUE, ORANGE, AQUA = "#257de0", "#f47230", "#00b894"


def frame(ax, title, ylabel):
    ax.axvspan(2.400, 2.4835, color="#000000", alpha=0.06, lw=0)
    ax.text(2.442, -0.8, "2.4 GHz band", ha="center", va="top", fontsize=7.5, color=MUTED)
    ax.axhline(-10, color="#999999", lw=0.8, ls=(0, (4, 3)))
    ax.set_xlim(1.8, 3.2); ax.set_ylim(-35, 0)
    ax.set_xlabel("Frequency (GHz)", color=MUTED, fontsize=8.5); ax.set_ylabel(ylabel, color=MUTED, fontsize=8.5)
    for s in ("top", "right"): ax.spines[s].set_visible(False)
    for s in ("left", "bottom"): ax.spines[s].set_color(RULE)
    ax.tick_params(colors=MUTED, labelsize=8)
    ax.grid(axis="y", color="#eeeeee", lw=0.8); ax.set_axisbelow(True)
    ax.set_title(title, loc="left", fontsize=9.5, color=INK)


def line(ax, f, y, col, label, at):
    """A 2 px line, named directly beside its own feature at `at` = (x, y, ha). The colors sit below 3:1 on
    white, so the label in text ink carries identity; the legend backs it up."""
    ax.plot(f, y, color=col, lw=2, label=label, solid_capstyle="round")
    ax.text(at[0], at[1], label, fontsize=7.5, color=INK, ha=at[2], va="center")


fig, (a1, a2) = plt.subplots(1, 2, figsize=(10, 3.9), dpi=150, sharey=True)
frame(a1, "Antenna alone, 50 Ω (openEMS)", "Return loss, S11 (dB)")
for suf, label, col, at in (("", "bare board", BLUE, (2.61, -32.5, "left")),
                            ("_radars", "radars plugged in", ORANGE, (2.80, -8.6, "left")),
                            ("_radars_case", "radars + case (as built)", AQUA, (2.33, -15.8, "right"))):
    p = os.path.join(HERE, "out", BASE + suf + ".json")
    if os.path.exists(p):
        d = json.load(open(p)); line(a1, d["f"], d["s11_dB"], col, label, at)
a1.legend(frameon=False, fontsize=7.5, loc="lower right", bbox_to_anchor=(1, 0.3))

m = json.load(open(os.path.join(HERE, "match.json")))
c = m["curve"]; parts = m["parts"]
frame(a2, f"What the chip sees, 35 Ω: C11 {parts['C11']}, L2 {parts['L2']}, C12 {parts['C12']}", "")
a2.text(1.82, -33.5, "curves: narrowband run", fontsize=7.5, color=MUTED)
line(a2, c["f_GHz"], c["no_network_dB"], ORANGE, "no network (0R)", (2.57, -19.0, "left"))
line(a2, c["f_GHz"], c["matched_dB"], BLUE, "with the match", (2.45, -29.5, "right"))
a2.legend(frameon=False, fontsize=7.5, loc="lower right", bbox_to_anchor=(1, 0.3))
a2.text(3.2, -34, f"worst in band over both meshes: {m['worst_return_loss_dB_in_band']:.1f} dB\n"
                  f"{m['worst_return_loss_dB_tolerance_corners']:.1f} dB at ±0.1 pF / nH",
        ha="right", va="bottom", fontsize=7.5, color=MUTED)

fig.tight_layout()
out = os.path.join(HERE, "..", "render", "v0.5-antenna-s11.png")
fig.savefig(out, facecolor="white"); print("wrote", out)
