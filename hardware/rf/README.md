# RF: the printed antenna and its match

v0.5 puts the ESP32-C3's antenna on the board, so it has to be designed and checked here instead of trusting a module vendor. This folder holds the geometry, an openEMS FDTD model of the board with the radars and the case, the matching solver, and the plot.

![S11](../render/v0.5-antenna-s11.png)

| File | What it does |
|---|---|
| [antenna.py](antenna.py) | The antenna geometry. `gen_board.py` draws it from here and `sim_antenna.py` simulates the same numbers, so the two can't drift apart. |
| [sim_antenna.py](sim_antenna.py) | openEMS model. `--radars`, `--case`, `--nf2ff` (efficiency, directivity), `--wide` (1.5–8 GHz, for harmonics), `--xk/--xs/--xe/--ye` for sweeps. Writes `out/<tag>.json`. |
| [match.py](match.py) | Picks the match network values from stocked JLC parts. Writes `match.json`, which `gen_board.py` reads for the BOM. |
| [plot.py](plot.py) | The figure above. |
| [docker/Dockerfile](docker/Dockerfile) | openEMS built from source, with its Python bindings and matplotlib. |

## Running it

```bash
docker build -t openems:local hardware/rf/docker      # once; about 15 minutes
cd hardware
docker run --rm -u $(id -u):$(id -g) -v $PWD:/work -w /work/rf openems:local \
  /opt/openEMS/venv/bin/python sim_antenna.py --xk 32 --radars --case --nf2ff
python3 rf/match.py
docker run --rm -u $(id -u):$(id -g) -v $PWD:/work -w /work/rf openems:local python3 plot.py
./make_fab.sh
```

A run takes about 5–15 minutes on 8 cores. **Run one at a time:** two at once each slowed about 15×.

## The antenna

An inverted-F on the 19.5 × 6.5 mm tab at the top right. The short to ground is at x = 20.6 mm, the feed at x = 23.25 mm straight above the chip's LNA_IN pin. The arm runs along y = 1.4 mm to x = 34.2 mm, down to y = 4.6 mm, and folds back to x = 32 mm. The arm and fold are 0.8 mm wide.

The fold length (`XK`) is the tuning knob. Without the fold the antenna resonated near 3.0 GHz, too short for the tab. A sweep with the radars and case in place:

| Fold end `XK` | Deepest dip | S11 at 2.44 GHz, 50 Ω | Z at 2.44 GHz |
|---|---|---|---|
| 31 mm | 2.485 GHz | −7.0 dB | 28 + j30 Ω |
| **32 mm (chosen)** | 2.50 GHz | −11.0 dB | 40 + j24 Ω |
| 33 mm | 2.415 GHz | −13.7 dB | 59 + j21 Ω |

All three are radars-plus-case runs on the current mesh. The in-case response has two shallow dips close together, so "deepest dip" jumps between them; the value at 2.44 GHz is the fairer comparison. At 1 mm steps these differences are about the size of the model's own uncertainty (see below), so 32 and 33 mm were both put through the full robust match (two meshes, all tolerance corners):

| Fold | Mesh disagreement at 2.44 GHz | No network, worst | Best robust match | Cost |
|---|---|---|---|---|
| **32 mm** | about 25 Ω reactance | 8.1 dB | **9.1 dB** with 2 parts | no extra fees |
| 33 mm | about 46 Ω reactance | 5.6 dB | 9.9 dB with 3 parts | 2 extra fees ($6) |

32 mm stays. It's the more forgiving geometry: the model is surer about it, and it still works with no network at all if the match turns out wrong.

## The model

- FR4 1.51 mm, εr 4.5, tan δ 0.02 (loss pinned at 2.44 GHz). Copper as zero-thickness perfect conductors. Ground on both layers below the ground edge (y ≥ 6.5 mm).
- A 50 Ω lumped port across a 0.6 mm gap at the feed.
- **Radars:** each module's ground plane as a metal plate at its plug-in height (LD2450 5.8 mm, LD2410C 9.6 mm above the board), tied to board ground through its socket's GND and 5 V pins.
- **Case:** the PLA shell (εr 2.7, tan δ 0.01) from `case/presence-case.scad`'s dimensions: 1.2 mm front, 1.6 mm walls, 2 mm back plate.
- Mesh: a uniform 0.2 mm grid over the antenna tab, with every edge snapped to it, so a sweep moves the geometry and never the mesh. Smooth grading elsewhere, at most λ/25. 32 mm of air on every side, Mur absorbing boundaries, run until the energy is down 50 dB.

## Results

| Run | Resonance | S11 at 2.44 GHz, 50 Ω | Z at 2.44 GHz |
|---|---|---|---|
| Bare board | 2.57 GHz | −10.4 dB | 70 − j32 Ω |
| Radars plugged in | 2.58 GHz | −11.6 dB | 56 − j28 Ω |
| Radars + case | 2.50 GHz | −11.0 dB | 40 + j24 Ω |
| Radars + case, wideband mesh | 2.50 GHz | −16.3 dB | 37 − j4 Ω |

- **Radar detuning: small.** Plugging both radars in moves the resonance by 10 MHz. v0.4's layout change (a notch so the LD2450 sits below and beside the antenna, not next to it) is what buys this.
- **The case** loads it with plastic and lowers the resonance by about 80 MHz, into the band. The antenna is tuned with the case on, since that's how it's used. A bare board on the bench will run a little high.
- **Efficiency:** 48 % radiated / accepted at 2.44 GHz in the case (−3.2 dB). Directivity 7.6 dBi in the model, which seems high for an antenna this small; treat the radiation pattern with suspicion until measured.

### How far to trust it

The two in-case runs use different meshes (the wideband run grades to λ/25 at 8 GHz, so it's finer away from the tab). They agree on where the antenna resonates but differ by about 25 Ω of reactance at 2.44 GHz. That's the model's real error bar, and it's large enough to change which match is best.

So `match.py` doesn't trust either run alone. It stacks the frequency points of both into one problem and picks the network whose **worst** in-band return loss, over both runs and over all 27 ±0.1 pF / ±0.1 nH tolerance corners, is best. Among networks within 1 dB of that, it takes the one with the fewest new JLC Extended-part fees, then the fewest parts.

What this caught: the first pick, tuned to the narrowband run alone (1 pF / 2.7 nH / 1.5 pF), looked like 12.6 dB but fell to 7.8 dB against the other mesh.

## The match

The chip wants to see 35 + j0 Ω (Espressif's ESP32-C3 hardware design guidelines). The footprint is a pi: C11 shunt at the chip, L2 in series, C12 shunt at the antenna. The solver tries every stocked 0402 value with parasitics: 0.4 nH in each capacitor, 0.1 pF across and Q 30 for each inductor, and 0.05 pF for every pad.

**Result:** C11 not fitted, L2 2.2 nH, C12 1 pF.
- At least 10.1 dB return loss across 2.400–2.4835 GHz on both meshes; 9.1 dB at the worst tolerance corner; 0.5 dB mismatch loss at worst.
- No new fees: 2.2 nH is already on the board as L1, and 1 pF is a JLC Preferred part.
- **Harmonics:** relative to the fundamental, the PA's 2nd harmonic reaching the antenna is −22.7 dB with the match against −12.8 dB with a 0 Ω link, and the 3rd is −35.8 dB against −2.6 dB. Wi-Fi certification needs harmonics far below the carrier, and the chip's own output filter does most of that. This is extra margin, not the whole budget.

## Interference notes

- **The radars:** both run at 24 GHz, far from 2.4 GHz. Their modules carry their own ground planes, which the model includes as metal. They sit outside the antenna's near field.
- **The radars' 5 V supply:** each has 10 µF right at its socket pin, so their burst current doesn't ride the 3.3 V rail.
- **The crystal:** 40 MHz harmonics land at 2.40 GHz (60th) and 2.44 GHz (61st). It sits on the side of the chip away from the antenna, with ground vias next to both load caps and a solid ground pour under it.
- **USB:** full speed (12 Mb/s) on the bottom-right, behind the ESD diodes, well away from the antenna tab.
- **Plastic:** PLA or PETG only. Carbon-fibre, metal-filled and "silk" filaments are conductive or lossy at these frequencies.

## Not done (needs hardware)

- A VNA measurement of the real antenna in the case. A NanoVNA at C12's pad, with L2 lifted, gives the antenna's real impedance; run `match.py` on it to get the final values.
- Over-the-air: RSSI against a module board in the same spot, and a radiated harmonics check if this ever goes beyond personal use.
- Mesh convergence. A third, finer mesh would show which of the two runs is closer to the truth.
