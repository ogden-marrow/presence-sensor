#!/usr/bin/env python3
"""Pick the pi match (C11 shunt at the chip, L2 series, C12 shunt at the antenna) from stocked JLC parts.

Input: the openEMS result for the antenna as it will live (radars plugged in, case on): rf/out/<tag>.json.
Goal: the chip's LNA_IN pin should see 35 + j0 ohm (Espressif's ESP32-C3 hardware design guidelines) across
2.400-2.4835 GHz. Every combination of stocked values is tried with simple parasitic models; the winner
minimises the worst in-band mismatch. Parts not needed come out as 0R (L2) or DNP (shunts), keeping their
pads for tuning on a VNA.

Writes rf/match.json, which gen_board.py reads for the BOM.
  python3 rf/match.py [rf/out/<tag>.json]
"""
import itertools, json, os, sys
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
src = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "out", "ant_xe34.2_xs20.6_ye4.6_xk32.0_radars_case.json")
d = json.load(open(src))
F = np.array(d["f"]) * 1e9
ZA = np.array(d["zr"]) + 1j * np.array(d["zi"])
Z0 = 35.0
band = (F >= 2.400e9) & (F <= 2.4835e9)

# Stocked 0402 values (JLC part numbers in gen_board.LCSC_RF). Parasitics: caps 0.4 nH ESL, inductors
# 0.1 pF across, Q 30 at 2.4 GHz for the inductor; every pad adds 0.05 pF to ground.
CAPS = [None, 1.0, 1.2, 1.5, 1.8, 2.0, 2.2, 2.4, 2.7]          # pF, None = DNP
INDS = [0.0, 2.0, 2.2, 2.4, 2.7, 3.0]                           # nH, 0 = 0R link
w = 2 * np.pi * F

def y_shunt(c):
    y = 1j * w * 0.05e-12
    if c is not None:
        y = y + 1 / (1 / (1j * w * c * 1e-12) + 1j * w * 0.4e-9)
    return y

def z_series(l):
    if l == 0:
        return 1j * w * 0.3e-9 + 0.02                               # 0R link + its pads, as a short line
    zl = 1j * w * l * 1e-9 + w * l * 1e-9 / 30
    return 1 / (1 / zl + 1j * w * 0.1e-12)

def chip_side(c11, l2, c12, za=ZA):
    z = 1 / (1 / za + y_shunt(c12))
    z = z + z_series(l2)
    return 1 / (1 / z + y_shunt(c11))

def gamma(z): return (z - Z0) / (z + Z0)

best = None
for c11, l2, c12 in itertools.product(CAPS, INDS, CAPS):
    g = np.abs(gamma(chip_side(c11, l2, c12)))[band]
    score = g.max()
    nparts = (c11 is not None) + (l2 != 0) + (c12 is not None)
    key = (round(score, 3), nparts)
    if best is None or key < best[0]:
        best = (key, c11, l2, c12)
(_, c11, l2, c12) = best
zc = chip_side(c11, l2, c12)
none = chip_side(None, 0.0, None)
fmt = lambda c: "DNP" if c is None else (f"{c:g}pF")
parts = {"C11": fmt(c11), "L2": "0R" if l2 == 0 else f"{l2:.1f}nH", "C12": fmt(c12)}
k = int(np.argmin(np.abs(F - 2.44e9)))
def db(x): return float(20 * np.log10(x))
res = {
    "source": os.path.basename(src), "target_ohm": Z0, "parts": parts,
    "z_chip_2440": [float(zc[k].real), float(zc[k].imag)],
    "worst_return_loss_dB_in_band": -db(np.abs(gamma(zc))[band].max()),
    "unmatched_worst_return_loss_dB_in_band": -db(np.abs(gamma(none))[band].max()),
    "mismatch_loss_dB_worst": float(-10 * np.log10(1 - np.abs(gamma(zc))[band].max() ** 2)),
}
# Harmonics: with the wideband run, how much of the PA's 2nd/3rd harmonic reaches the antenna, relative to
# the fundamental, with this network vs with no network (0R). A 35 ohm source drives the ladder into Z_ant.
wide = src.replace(".json", "_wide.json")
if os.path.exists(wide):
    dw = json.load(open(wide)); Fw = np.array(dw["f"]) * 1e9; Zw = np.array(dw["zr"]) + 1j * np.array(dw["zi"])
    def delivered(fq, c11_, l2_, c12_):
        global w
        i = int(np.argmin(np.abs(Fw - fq))); za = Zw[i]; w_save = w; w = np.array([2 * np.pi * fq])
        # ABCD of shunt C11, series L2, shunt C12 into za; source 35 ohm
        ys1, zs, ys2 = y_shunt(c11_)[0], z_series(l2_)[0], y_shunt(c12_)[0]
        w = w_save
        M = np.array([[1, 0], [ys1, 1]]) @ np.array([[1, zs], [0, 1]]) @ np.array([[1, 0], [ys2, 1]])
        A_, B_, C_, D_ = M[0, 0], M[0, 1], M[1, 0], M[1, 1]
        vs = 1.0; zin = (A_ * za + B_) / (C_ * za + D_); i1 = vs / (Z0 + zin); v1 = i1 * zin
        v2 = v1 / (A_ + B_ / za)            # voltage across the antenna
        return float(np.real(abs(v2) ** 2 / np.conj(za)) / 2)
    out = {}
    for h in (2, 3):
        fq = 2.44e9 * h
        m = 10 * np.log10(delivered(fq, c11, l2, c12) / delivered(2.44e9, c11, l2, c12))
        n = 10 * np.log10(delivered(fq, None, 0.0, None) / delivered(2.44e9, None, 0.0, None))
        out[f"H{h}_{fq/1e9:.2f}GHz"] = {"matched_dB": round(m, 1), "no_network_dB": round(n, 1),
                                        "z_ant": [round(float(Zw[int(np.argmin(np.abs(Fw - fq)))].real), 1),
                                                  round(float(Zw[int(np.argmin(np.abs(Fw - fq)))].imag), 1)]}
    res["harmonics_to_antenna_rel_fundamental"] = out
json.dump(res, open(os.path.join(HERE, "match.json"), "w"), indent=1)
print(json.dumps(res, indent=1))
