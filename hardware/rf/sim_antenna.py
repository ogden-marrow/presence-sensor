#!/usr/bin/env python3
"""openEMS FDTD model of the v0.5 board antenna, with and without the radars and the printed case.

Runs inside the openEMS container (see rf/README.md):
  docker run --rm -u $(id -u):$(id -g) -v $PWD:/work -w /work/rf openems:local /opt/openEMS/venv/bin/python sim_antenna.py --radars --case

Model (board coordinates in mm, y down, board bottom copper at z = 0):
  FR4 1.51 mm, er 4.5, tan d 0.02; copper as PEC sheets; ground on both layers for y >= YG;
  the IFA from rf/antenna.py on the top layer; a 50 ohm lumped port across a 0.6 mm gap at the feed.
  --radars  LD2450 and LD2410C as PEC plates (their ground planes) at their plug-in heights,
            tied to the board ground through their socket GND pins.
  --case    the PLA shell (er 2.7, tan d 0.01) around it, from case/presence-case.scad's dimensions.
Writes out/<tag>.json: frequency, S11, input impedance, and with --nf2ff the radiation efficiency at 2.44 GHz.
"""
import argparse, json, os, sys
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import antenna as A
from CSXCAD import ContinuousStructure
from openEMS import openEMS
from openEMS.physical_constants import C0, EPS0

ap = argparse.ArgumentParser()
ap.add_argument("--radars", action="store_true")
ap.add_argument("--case", action="store_true")
ap.add_argument("--xe", type=float, default=A.XE)
ap.add_argument("--xs", type=float, default=A.XS)
ap.add_argument("--xk", type=float, default=A.XK)
ap.add_argument("--ye", type=float, default=A.YE)
ap.add_argument("--nf2ff", action="store_true")
ap.add_argument("--wide", action="store_true", help="1.5-8 GHz, for the harmonics")
ap.add_argument("--tag", default=None)
a = ap.parse_args()
tag = a.tag or f"ant_xe{a.xe:.1f}_xs{a.xs:.1f}_ye{a.ye:.1f}_xk{a.xk:.1f}{'_radars' if a.radars else ''}{'_case' if a.case else ''}{'_wide' if a.wide else ''}"
sim_path = os.path.join("/tmp", tag)
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "out")
os.makedirs(OUT, exist_ok=True)

W, H, NX, NY = 36.0, 53.0, 17.5, 6.0
T = 1.51                      # FR4 core
f0, fc = 2.45e9, 1.2e9        # excitation 1.25 .. 3.65 GHz
F = np.linspace(1.8e9, 3.2e9, 281)
if a.wide:
    f0, fc = 4.75e9, 3.25e9    # 1.5 .. 8 GHz
    F = np.linspace(1.6e9, 7.9e9, 631)
unit = 1e-3

fdtd = openEMS(NrTS=120000, EndCriteria=1e-5)
fdtd.SetGaussExcite(f0, fc)
fdtd.SetBoundaryCond(["MUR"] * 6)
csx = ContinuousStructure()
fdtd.SetCSX(csx)
mesh = csx.GetGrid(); mesh.SetDeltaUnit(unit)

# ---------------- board ----------------
# Loss as a conductivity, which gives tan(d) = kappa / (w eps): exact at F_LOSS, falling as 1/f elsewhere.
# Pinned to the band (not the excitation centre) so the narrow and the wideband runs agree at 2.44 GHz.
F_LOSS = 2.44e9
fr4 = csx.AddMaterial("FR4", epsilon=4.5, kappa=2 * np.pi * F_LOSS * EPS0 * 4.5 * 0.02)
fr4.AddBox([0, NY, 0], [W, H, T], priority=0)          # left column below the notch
fr4.AddBox([NX, 0, 0], [W, NY, T], priority=0)          # antenna tab
pec = csx.AddMetal("PEC")
S = lambda v: round(v / 0.2) * 0.2                       # snap to the fine grid below
for z in (0, T):                                         # ground, both layers
    pec.AddBox([0, S(A.YG), z], [W, H, z], priority=10)
gap = 0.6                                                # port gap at the feed
hw = A.W / 2
for (x0, y0), (x1, y1) in A.segments(xs=a.xs, xe=a.xe, ye=a.ye, xk=a.xk):
    if abs(x0 - A.XF) < 1e-6 and abs(x1 - A.XF) < 1e-6:  # feed leg starts above the port gap
        y0 = A.YG - gap
    xa, xb = sorted((x0, x1)); ya, yb = sorted((y0, y1))
    pec.AddBox([S(xa - hw), S(ya - hw), T], [S(xb + hw), S(yb + hw), T], priority=10)
port = fdtd.AddLumpedPort(1, 50, [S(A.XF - hw), S(A.YG - gap), T], [S(A.XF + hw), S(A.YG), T], "y", 1.0, priority=5)

# ---------------- radars ----------------
fixed = []
if a.radars:
    top = T + 0.035
    z2450 = top + 4.3 + 1.5            # socket + header plastic: LD2450 board underside
    z2410 = top + 7.1 + 2.5            # LD2410C-P
    pec.AddBox([1.0, 7.0, z2450], [16.0, 51.0, z2450], priority=10)
    pec.AddBox([18.54, 17.0, z2410], [34.54, 39.0, z2410], priority=10)
    pins = csx.AddMetal("pins")
    for x, y, zt in [(11.5, 46.0, z2450), (5.5, 46.0, z2450), (32.0, 30.54, z2410), (32.0, 33.08, z2410)]:
        pins.AddBox([x - 0.3, y - 0.3, T], [x + 0.3, y + 0.3, zt], priority=10)   # GND and 5 V pins
    fixed += [z2450, z2410]

# ---------------- case ----------------
if a.case:
    pla = csx.AddMaterial("PLA", epsilon=2.7, kappa=2 * np.pi * F_LOSS * EPS0 * 2.7 * 0.01)
    cl, wall, front, back = 0.3, 1.6, 1.2, 2.0
    x0, y0, x1, y1 = -cl - wall, -cl - wall, W + cl + wall, H + cl + wall
    zb, zo = -5.0, 15.4
    pla.AddBox([x0, y0, zb], [x1, y1, zb + back], priority=1)          # back plate
    pla.AddBox([x0, y0, zo - front], [x1, y1, zo], priority=1)         # front
    pla.AddBox([x0, y0, zb], [x0 + wall, y1, zo], priority=1)          # walls
    pla.AddBox([x1 - wall, y0, zb], [x1, y1, zo], priority=1)
    pla.AddBox([x0, y0, zb], [x1, y0 + wall, zo], priority=1)
    pla.AddBox([x0, y1 - wall, zb], [x1, y1, zo], priority=1)
    fixed += [zb, zb + back, zo - front, zo]

# ---------------- mesh ----------------
lam = C0 / (8.0e9 if a.wide else 3.6e9) / unit
air = 32.0
xs_ = [0, NX, W, A.XF - hw, A.XF + hw, a.xs - hw, a.xs + hw, a.xe + hw, a.xk - hw, -air, W + air]
ys_ = [0, NY, A.YG, A.YG - gap, H, A.YA - hw, A.YA + hw, a.ye - hw, a.ye + hw, -air, H + air]
zs_ = [0, T, -air, T + air] + fixed + list(np.linspace(0, T, 4))
# a uniform 0.2 mm grid over the antenna tab: geometry edges are snapped to it, so a sweep moves the
# antenna by whole cells instead of re-meshing (which made earlier sweeps non-monotonic)
fine = 0.2
snap = lambda v: round(v / fine) * fine
xs_ = [snap(v) for v in xs_]; ys_ = [snap(v) for v in ys_]
xs_ += list(np.arange(A.TAB_X0 - 1.0, W + 1.0 + 1e-9, fine)); ys_ += list(np.arange(-1.0, A.YG + 2.0 + 1e-9, fine))
mesh.AddLine("x", xs_); mesh.AddLine("y", ys_); mesh.AddLine("z", zs_)
mesh.SmoothMeshLines("all", lam / 25, 1.3)

nf2ff = fdtd.CreateNF2FFBox() if a.nf2ff else None

fdtd.Run(sim_path, cleanup=True, verbose=0, numThreads=os.cpu_count())
port.CalcPort(sim_path, F)
s11 = port.uf_ref / port.uf_inc
zin = port.uf_tot / port.if_tot
i0 = int(np.argmin(np.abs(s11)))
k = int(np.argmin(np.abs(F - 2.44e9)))
res = {"tag": tag, "xe": a.xe, "xs": a.xs, "ye": a.ye, "xk": a.xk, "radars": a.radars, "case": a.case,
       "f_min_s11_GHz": F[i0] / 1e9, "s11_min_dB": 20 * np.log10(abs(s11[i0])),
       "z_2440": [float(zin[k].real), float(zin[k].imag)], "s11_2440_dB": float(20 * np.log10(abs(s11[k]))),
       "f": (F / 1e9).tolist(), "s11_dB": (20 * np.log10(np.abs(s11))).tolist(),
       "zr": zin.real.tolist(), "zi": zin.imag.tolist()}
if nf2ff:
    # Prad comes from the NF2FF box itself; the sphere of angles is for the directivity
    th, ph = np.arange(0, 181, 3.0), np.arange(0, 361, 3.0)
    r = nf2ff.CalcNF2FF(sim_path, 2.44e9, th, ph, center=[W / 2, H / 2, 0])
    res["directivity_dBi"] = float(10 * np.log10(r.Dmax[0]))
    p_acc = 0.5 * np.real(port.uf_tot[k] * np.conj(port.if_tot[k]))
    res["p_rad_W"] = float(r.Prad[0]); res["p_acc_W"] = float(p_acc)
    res["efficiency"] = float(r.Prad[0] / p_acc)
json.dump(res, open(os.path.join(OUT, f"{tag}.json"), "w"))
print(json.dumps({k_: v for k_, v in res.items() if k_ not in ("f", "s11_dB", "zr", "zi")}))
