#!/usr/bin/env python3
"""Plot the antenna's S11 (50 ohm) for the bare board, with the radars plugged in, and in the case.

Runs in the openEMS container (it has matplotlib):
  docker run --rm -v $PWD:/work -w /work/rf openems:local python3 plot.py
Writes ../render/v0.5-antenna-s11.png.
"""
import json, os
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

HERE = os.path.dirname(os.path.abspath(__file__))
base = "ant_xe34.2_xs20.6_ye4.6_xk32.0"
runs = [("", "Bare board", "#257de0"), ("_radars", "Radars plugged in", "#f47230"),
        ("_radars_case", "Radars + case (as built)", "#00b894")]
fig, ax = plt.subplots(figsize=(7.2, 3.8), dpi=150)
ax.axvspan(2.400, 2.4835, color="#000000", alpha=0.06, lw=0)
ax.text(2.442, -1.5, "Wi-Fi / BLE", ha="center", va="top", fontsize=8, color="#666666")
for suf, label, col in runs:
    p = os.path.join(HERE, "out", base + suf + ".json")
    if not os.path.exists(p): continue
    d = json.load(open(p))
    ax.plot(d["f"], d["s11_dB"], color=col, lw=2, label=label)
ax.axhline(-10, color="#999999", lw=0.8, ls=(0, (4, 3)))
ax.set_xlim(1.8, 3.2); ax.set_ylim(-35, 0)
ax.set_xlabel("Frequency (GHz)", color="#444444"); ax.set_ylabel("S11, 50 Ω (dB)", color="#444444")
for s in ("top", "right"): ax.spines[s].set_visible(False)
for s in ("left", "bottom"): ax.spines[s].set_color("#bbbbbb")
ax.tick_params(colors="#666666", labelsize=8)
ax.grid(axis="y", color="#eeeeee", lw=0.8); ax.set_axisbelow(True)
ax.legend(frameon=False, fontsize=8, loc="lower right")
ax.set_title("v0.5 printed IFA, openEMS", loc="left", fontsize=10, color="#222222")
fig.tight_layout()
out = os.path.join(HERE, "..", "render", "v0.5-antenna-s11.png")
fig.savefig(out); print("wrote", out)
