#!/usr/bin/env python3
"""Check that the board, its parts, both radars and the printed case fit together without overlapping.

Builds every solid in the case frame and tests each pair that must not touch:
  - shell and back plate vs the board body and every part's 3D model (top and bottom side)
  - shell and back plate vs both radars (the .scad stand-ins: board, pin header, antennas)
  - each radar vs the board and every part except its own socket (its header sits on the socket)
  - shell vs back plate (assembled), and the two radars vs each other
  - a typical overmoulded USB-C plug (12.0 x 6.5 mm) pushed home vs the shell and back plate
and reports any overlap, plus the closest approach of every pair that comes within 0.3 mm.

Parts are KiCad's own 3D models (kicad-cli), each tested as its convex hull: a little conservative,
never optimistic. Bottom-side pads (the test points) are included, so posts cannot land on them.

Needs kicad-cli, openscad, and:  pip install trimesh manifold3d numpy scipy rtree networkx
Run:  python3 hardware/case/check_fit.py         (exit code 1 on any overlap)
"""
import os, re, shutil, subprocess, sys, tempfile
import numpy as np
import trimesh
import manifold3d as mf

HERE = os.path.dirname(os.path.abspath(__file__))
PCB = os.path.join(HERE, "..", "presence-hat.kicad_pcb")
SCAD = os.path.join(HERE, "presence-case.scad")
NEAR = 0.3        # report any pair closer than this (mm)
TMP = tempfile.mkdtemp(prefix="fit-")
EPS_VOL = 1e-3    # mm^3: anything above this counts as an overlap (coplanar contact gives ~0)


def run(cmd):
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode:
        sys.exit(f"failed: {' '.join(cmd)}\n{r.stdout}{r.stderr}")
    return r.stdout + r.stderr


def to_manifold(m):
    if not m.is_watertight:
        m = m.convex_hull
    return mf.Manifold(mf.Mesh(vert_properties=np.asarray(m.vertices, np.float32),
                               tri_verts=np.asarray(m.faces, np.uint32)))


def main():
    tmp = TMP
    # --- case geometry and the frame constants, from the .scad (the single source) ---
    run(["openscad", "-o", os.path.join(tmp, "x.echo"), SCAD])
    log = open(os.path.join(tmp, "x.echo")).read()
    zb = float(re.search(r"ZB=([\d.]+)", log).group(1))
    half_w, half_h = (float(v) for v in re.search(r"BOARD=([\d.]+)x([\d.]+)", log).groups())
    solids = {}
    for part in ("shell", "back", "ld2450", "ld2410c", "usb_plug"):
        f = os.path.join(tmp, part + ".stl")
        run(["openscad", "-D", f'part="{part}"', "-o", f, SCAD])
        solids[part] = trimesh.load(f)

    # --- board and parts, from KiCad. STL frame: x = KiCad x, y = -KiCad y, z = 0 at the bottom of the
    # FR4 core; kicad-cli seats top-side parts at z = 1.595, so z + ZB puts them on the case's ZT. ---
    import pcbnew
    pcb = pcbnew.LoadBoard(PCB)
    t_pcb = pcbnew.ToMM(pcb.GetDesignSettings().GetBoardThickness())
    refs = sorted(fp.GetReference() for fp in pcb.GetFootprints() if not fp.IsDNP() and len(fp.Models()))
    to_case = trimesh.transformations.translation_matrix([-half_w, half_h, zb])
    f = os.path.join(tmp, "board.stl")
    run(["kicad-cli", "pcb", "export", "stl", "-f", "--board-only", "--user-origin", "0x0mm", "-o", f, PCB])
    body = trimesh.load(f)                     # the export is the bare core: stretch it to the finished board
    body.apply_scale([1, 1, t_pcb / body.bounds[1][2]])
    board = {"board": body}
    for ref in refs:
        f = os.path.join(tmp, ref + ".stl")
        run(["kicad-cli", "pcb", "export", "stl", "-f", "--no-board-body", "--no-dnp", "--component-filter", ref,
             "--user-origin", "0x0mm", "-o", f, PCB])
        m = trimesh.load(f)
        if len(m.faces):
            board[ref] = m
    # Under the board: keep-outs for every bottom-side pad. Through-hole legs (the USB-C shell) poke out
    # about 0.8 mm with their solder fillet, so they get 1.0 mm deep and 0.3 mm wider; SMD test pads 0.1 mm.
    n_bottom = 0
    for fp in pcb.GetFootprints():
        for p in fp.Pads():
            if not p.IsOnLayer(pcbnew.B_Cu) and p.GetAttribute() != pcbnew.PAD_ATTRIB_NPTH:
                continue
            tht = p.GetAttribute() in (pcbnew.PAD_ATTRIB_PTH, pcbnew.PAD_ATTRIB_NPTH)
            sz = p.GetSize(pcbnew.B_Cu)
            grow, depth = (0.3, 1.0) if tht else (0.0, 0.1)
            x, y = pcbnew.ToMM(p.GetPosition().x), pcbnew.ToMM(p.GetPosition().y)
            box = trimesh.creation.box([pcbnew.ToMM(sz.x) + 2 * grow, pcbnew.ToMM(sz.y) + 2 * grow, depth + 0.05])
            box.apply_transform(trimesh.transformations.rotation_matrix(np.radians(p.GetOrientationDegrees()), [0, 0, 1]))
            box.apply_translation([x, -y, -(depth + 0.05) / 2 + 0.05])
            board[f"{fp.GetReference()} pad {p.GetNumber() or 'peg'} (under)"] = box
            n_bottom += 1
    for m in board.values():
        m.apply_transform(to_case)

    def mesh(k): return solids[k] if k in solids else board[k]

    man = {k: to_manifold(v) for k, v in {**solids, **board}.items()}
    pq = {}

    def gap(a, b):
        """Closest approach, sampled from the smaller mesh's surface to the larger one."""
        A, B = mesh(a), mesh(b)
        if len(A.vertices) > len(B.vertices):
            A, B, a, b = B, A, b, a
        if b not in pq:
            pq[b] = trimesh.proximity.ProximityQuery(B)
        pts = np.vstack([A.vertices, A.sample(2000)])
        return float(np.min(np.abs(pq[b].signed_distance(pts))))

    pairs = [(c, p) for c in ("shell", "back") for p in board]
    pairs += [(c, r) for c in ("shell", "back") for r in ("ld2450", "ld2410c")]
    own = {"ld2450": "J1", "ld2410c": "J2"}
    pairs += [(r, p) for r in ("ld2450", "ld2410c") for p in board if p != own[r]]
    pairs += [("shell", "back"), ("ld2450", "ld2410c"), ("usb_plug", "shell"), ("usb_plug", "back")]

    bad, near = [], []
    for a, b in pairs:
        ba, bb = mesh(a).bounds, mesh(b).bounds
        if np.any(ba[0] > bb[1] + NEAR) or np.any(bb[0] > ba[1] + NEAR):
            continue                                   # boxes apart: cannot touch
        vol = (man[a] ^ man[b]).volume()
        if vol > EPS_VOL:
            bad.append((a, b, vol))
        elif {a, b} & {"shell", "back"} and {a, b} & {"board", "ld2450", "ld2410c", "back"}:
            continue                                   # pressers, posts and the snap lip touch by design
        else:
            g = gap(a, b)
            if g < NEAR:
                near.append((a, b, g))

    print(f"checked {len(pairs)} pairs: board, {len(refs)} parts, {n_bottom} under-board keep-outs, "
          f"both radars, USB-C plug, shell, back plate")
    for a, b, g in sorted(near, key=lambda t: t[2]):
        print(f"  close   {a:>8} - {b:<18} {g:.2f} mm")
    for a, b, v in bad:
        print(f"  OVERLAP {a:>8} - {b:<18} {v:.3f} mm^3")
    print("FAIL" if bad else "OK: nothing overlaps")
    return 1 if bad else 0


if __name__ == "__main__":
    code = main()
    shutil.rmtree(TMP, ignore_errors=True)
    sys.exit(code)
