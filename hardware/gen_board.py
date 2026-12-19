#!/usr/bin/env python3
"""Generate presence-hat.kicad_pcb (v0.5): an all-SMD presence sensor, assembled by JLCPCB on one side.

Run with KiCad 10's Python:  python3 gen_board.py
Also writes the JLCPCB assembly files: fab/bom.csv and fab/cpl.csv.

Coordinates in mm, top view, origin top-left, y down. Board 36 x 53, green mask, lead-free HASL.

v0.5 drops the ESP32 module for the bare chip, so every part qualifies for JLCPCB's Economic assembly
(modules are Standard-only and need X-ray). That means doing the module's job on the board: the chip, its
40 MHz crystal, the RF matching network and a printed antenna. The antenna is an inverted-F on the top-right
tab, designed and checked in openEMS with the radars plugged in and the case on (rf/sim_antenna.py).

  U1  ESP32-C3FH4 (QFN32, 4 MB flash in package)                         C2858491
  Y1  40 MHz 3225 crystal, 10 ppm, CL 15 pF; C19 C20 22 pF; L3 24 nH      C9010, C1555, C139271
  AE1 IFA trace antenna; C11 L2 C12 the pi match at pin 1 (rf/match.py)
  L1 C13 C14  CLC filter on VDD3P3 (pins 2, 3); C15 C16 C18 100 nF on RTC, CPU, VDDA; C17 1 uF VDD_SPI
  U2  AMS1117-3.3, 5 V -> 3.3 V (JLC Basic); C1 10 uF in, C2 22 uF out    C6186, C19702, C45783
  J1  2x4 2.0 mm SMD socket: the LD2450 plugs in, antennas up            C157345
  J2  1x5 2.54 mm SMD socket: the LD2410C-P plugs in, antenna up         C2979990
  J3  USB-C 16-pin receptacle: power + native USB (flashing, logs)       C2765186; R1 R2 5.1k CC; R9 R10 22R
  D1 D2  H5VSD3B 1.5 pF ESD diodes on D-/D+, right behind the connector    C20615806
  R3 R6 R7  10k pull-ups on the strapping pins GPIO2, GPIO8, GPIO9; R4 C6 EN 10k + 1 uF
  R5 R8  1k in series with each ESP TX; C4 C5 10 uF at each radar's 5 V
  TP1 GPIO9 (BOOT) pad: short to GND while plugging in to force download mode (rarely needed: the
      USB-Serial-JTAG resets into the bootloader by itself)
  TP2 TP3  bare 3V3 / GND pads on the back, for a meter

LD2450 header (Hi-Link manual, module back): inner row 5V 3V3 PA9 GND, outer row RX TX DP DM.
Plugged face-down, seen from the top that order is mirrored: x0-3 is 5V/RX ... x0+3 is GND/DM.
LD2410C pins: 1 TX, 2 RX, 3 OUT, 4 GND, 5 VCC (OUT is not used: the UART carries presence).

ESP32-C3 pins:
  GPIO4  <- LD2450 TX     GPIO5  -> 1k -> LD2450 RX
  GPIO20 <- LD2410C TX    GPIO21 -> 1k -> LD2410C RX     (UART0 pins; logs go to USB-Serial-JTAG)
  GPIO18/19 = USB D-/D+   GPIO9 = BOOT (TP1)
"""
import csv, math, os
import numpy as np
import pcbnew, sys
# KiCad 10's SWIG wrappers call it.next(), which this Python's SwigPyIterator lacks: alias it
if not hasattr(pcbnew.SwigPyIterator, "next"): pcbnew.SwigPyIterator.next = pcbnew.SwigPyIterator.__next__
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "rf"))
import antenna as ANT

DY = 6.0                 # how far the LD2450 and the bottom cluster sit below their v0.3 spot
W, H = 36.0, 47.0 + DY
NX, NY = 17.5, DY         # the top-left notch beside the antenna tab
R_CORNER = 3.0
HERE = os.path.dirname(os.path.abspath(__file__))
LIB = os.path.join(HERE, "lib.pretty")
OUT = os.path.join(HERE, "presence-hat.kicad_pcb")
FONT = "IBM Plex Sans"

b = pcbnew.BOARD()
mm = pcbnew.FromMM
def V(x, y): return pcbnew.VECTOR2I(mm(x), mm(y))
b.GetDesignSettings().SetCopperLayerCount(2)
_nc = b.GetDesignSettings().m_NetSettings.GetDefaultNetclass()   # JLCPCB 2-layer capability, with margin
_nc.SetClearance(mm(0.15)); _nc.SetTrackWidth(mm(0.2)); _nc.SetViaDiameter(mm(0.5)); _nc.SetViaDrill(mm(0.3))
_ds = b.GetDesignSettings()
_ds.m_CopperEdgeClearance = mm(0.3)                  # JLC: copper >= 0.3 mm from a routed edge
_ds.m_TentViasFront = True; _ds.m_TentViasBack = True  # mask over every via (the pad openings still expose EP vias)
F, B = pcbnew.F_Cu, pcbnew.B_Cu

nets = {}
def net(name):
    if name not in nets:
        n = pcbnew.NETINFO_ITEM(b, name); b.Add(n); nets[name] = n
    return nets[name]

# ---------- outline: rounded rectangle ----------
def edge_seg(a, c):
    s = pcbnew.PCB_SHAPE(b); s.SetShape(pcbnew.SHAPE_T_SEGMENT); s.SetStart(V(*a)); s.SetEnd(V(*c))
    s.SetLayer(pcbnew.Edge_Cuts); s.SetWidth(mm(0.05)); b.Add(s)
def edge_arc(start, mid, end):
    s = pcbnew.PCB_SHAPE(b); s.SetShape(pcbnew.SHAPE_T_ARC); s.SetArcGeometry(V(*start), V(*mid), V(*end))
    s.SetLayer(pcbnew.Edge_Cuts); s.SetWidth(mm(0.05)); b.Add(s)
def edge_poly(corners):
    """Closed outline through (x, y, radius) corners, every corner filleted (convex or concave)."""
    n = len(corners); cuts = []
    for i in range(n):
        (ax, ay, _), (px, py_, rr), (cx, cy, _) = corners[i - 1], corners[i], corners[(i + 1) % n]
        u1 = ((ax - px), (ay - py_)); l1 = math.hypot(*u1); u1 = (u1[0] / l1, u1[1] / l1)
        u2 = ((cx - px), (cy - py_)); l2 = math.hypot(*u2); u2 = (u2[0] / l2, u2[1] / l2)
        th = math.acos(max(-1, min(1, u1[0] * u2[0] + u1[1] * u2[1])))
        t = rr / math.tan(th / 2)
        bis = (u1[0] + u2[0], u1[1] + u2[1]); bl = math.hypot(*bis); dm = rr / math.sin(th / 2) - rr
        cuts.append(((px + u1[0] * t, py_ + u1[1] * t), (px + bis[0] / bl * dm, py_ + bis[1] / bl * dm),
                     (px + u2[0] * t, py_ + u2[1] * t)))
    for i in range(n):
        edge_arc(*cuts[i]); edge_seg(cuts[i][2], cuts[(i + 1) % n][0])
r = R_CORNER
edge_poly([(NX, 0, r), (W, 0, r), (W, H, r), (0, H, r), (0, NY, r), (NX, NY, 2.0)])

# ---------- helpers ----------
STROKE_TEXTS = set()       # labels drawn in KiCad's stroke font (the TrueType face is injected for the rest)
def text(s, x, y, h=0.8, angle=0, layer=pcbnew.F_SilkS, bold=False, mirror=False):
    """Large type (>= 1.5 mm) in IBM Plex Sans; small labels in KiCad's stroke font at JLC's 1.0 mm / 0.15 mm
    minimum, because Plex's hairline strokes at that size are thinner than the silkscreen process can print."""
    t = pcbnew.PCB_TEXT(b); t.SetText(s); t.SetPosition(V(x, y)); t.SetLayer(layer)
    if h < 1.5:
        h = max(h, 1.0); STROKE_TEXTS.add(s)
        t.SetTextSize(pcbnew.VECTOR2I(mm(h), mm(h))); t.SetTextThickness(mm(0.15))
    else:
        t.SetTextSize(pcbnew.VECTOR2I(mm(h), mm(h))); t.SetTextThickness(mm(h * 0.18))
        try:
            t.SetUnresolvedFontName(FONT); t.ResolveFont([])
        except Exception:
            pass
        t.SetBold(bold)
    if mirror: t.SetMirrored(True)
    if angle: t.SetTextAngleDegrees(angle)
    b.Add(t)

def rrect(x0, y0, x1, y1, rad=0.8, layer=pcbnew.F_SilkS, w=0.1):
    """Hairline rounded rectangle (silkscreen keylines for the plug-in radars)."""
    kk = rad * (1 - math.sqrt(0.5))
    segs = [((x0 + rad, y0), (x1 - rad, y0)), ((x1, y0 + rad), (x1, y1 - rad)),
            ((x1 - rad, y1), (x0 + rad, y1)), ((x0, y1 - rad), (x0, y0 + rad))]
    arcs = [((x1 - rad, y0), (x1 - kk, y0 + kk), (x1, y0 + rad)), ((x1, y1 - rad), (x1 - kk, y1 - kk), (x1 - rad, y1)),
            ((x0 + rad, y1), (x0 + kk, y1 - kk), (x0, y1 - rad)), ((x0, y0 + rad), (x0 + kk, y0 + kk), (x0 + rad, y0))]
    for a, c in segs:
        s = pcbnew.PCB_SHAPE(b); s.SetShape(pcbnew.SHAPE_T_SEGMENT); s.SetStart(V(*a)); s.SetEnd(V(*c))
        s.SetLayer(layer); s.SetWidth(mm(w)); b.Add(s)
    for a, m_, c in arcs:
        s = pcbnew.PCB_SHAPE(b); s.SetShape(pcbnew.SHAPE_T_ARC); s.SetArcGeometry(V(*a), V(*m_), V(*c))
        s.SetLayer(layer); s.SetWidth(mm(w)); b.Add(s)

parts = []  # (ref, value, footprint, lcsc, fp)

def load(name, ref, value, x, y, rot=0, lcsc=None):
    fp = pcbnew.FootprintLoad(LIB, name)
    fp.SetReference(ref); fp.SetValue(value); fp.SetPosition(V(x, y))
    if rot: fp.SetOrientationDegrees(rot)
    b.Add(fp)
    fp.Reference().SetVisible(False); fp.Value().SetVisible(False)
    # the top silkscreen carries only what we draw: drop any outline a stock KiCad footprint brings along
    # lib.pretty footprints carry no silk: the top silkscreen holds only what this script draws
    if lcsc: parts.append((ref, value, name, lcsc, fp))
    return fp

def pos(p):
    q = p.GetPosition(); return (pcbnew.ToMM(q.x), pcbnew.ToMM(q.y))

def pad(fp, num):
    for p in fp.Pads():
        if p.GetNumber() == str(num): return p
    raise KeyError(num)
P = lambda fp, n: pos(pad(fp, n))

def setnets(fp, m):
    for n, nn in m.items():
        for p in fp.Pads():
            if p.GetNumber() == str(n): p.SetNet(net(nn))

def via(x, y, n, size=0.5, drill=0.3):
    v = pcbnew.PCB_VIA(b); v.SetPosition(V(x, y)); v.SetWidth(mm(size)); v.SetDrill(mm(drill)); v.SetNet(net(n)); b.Add(v)

def track(pts, n, w=0.2, layer=F, rad=None):
    """Polyline with every corner filleted by an arc: the 'drawn' look instead of hard 90-degree bends."""
    if rad is None: rad = max(0.6, 3 * w)
    pts = [tuple(p) for p in pts]
    out = [pts[0]]  # points where straight runs start
    items = []
    for i in range(1, len(pts) - 1):
        a, p, c = pts[i - 1], pts[i], pts[i + 1]
        d1 = (a[0] - p[0], a[1] - p[1]); d2 = (c[0] - p[0], c[1] - p[1])
        l1 = math.hypot(*d1); l2 = math.hypot(*d2)
        if l1 < 1e-6 or l2 < 1e-6: continue
        u1 = (d1[0] / l1, d1[1] / l1); u2 = (d2[0] / l2, d2[1] / l2)
        cos = max(-1, min(1, u1[0] * u2[0] + u1[1] * u2[1]))
        theta = math.acos(cos)
        if abs(math.pi - theta) < 1e-3:  # straight through
            continue
        rr = rad
        t = rr / math.tan(theta / 2)
        lim = min(l1 if i == 1 else l1 / 2, l2 if i == len(pts) - 2 else l2 / 2)
        if t > lim:
            t = lim; rr = t * math.tan(theta / 2)
        t1 = (p[0] + u1[0] * t, p[1] + u1[1] * t); t2 = (p[0] + u2[0] * t, p[1] + u2[1] * t)
        bis = (u1[0] + u2[0], u1[1] + u2[1]); bl = math.hypot(*bis)
        dm = rr / math.sin(theta / 2) - rr
        mid = (p[0] + bis[0] / bl * dm, p[1] + bis[1] / bl * dm)
        items.append(("seg", out[-1], t1)); items.append(("arc", t1, mid, t2)); out.append(t2)
    items.append(("seg", out[-1], pts[-1]))
    for it in items:
        if it[0] == "seg":
            if math.hypot(it[2][0] - it[1][0], it[2][1] - it[1][1]) < 1e-4: continue
            t = pcbnew.PCB_TRACK(b); t.SetStart(V(*it[1])); t.SetEnd(V(*it[2]))
        else:
            t = pcbnew.PCB_ARC(b); t.SetStart(V(*it[1])); t.SetMid(V(*it[2])); t.SetEnd(V(*it[3]))
        t.SetWidth(mm(w)); t.SetLayer(layer); t.SetNet(net(n)); b.Add(t)

# =====================================================================================
# RF matching network: a CLC pi between U1's LNA_IN pin and the antenna feed.
# Values from rf/match.py on the in-case openEMS result; "DNP" leaves the pads empty for tuning on a VNA.
# =====================================================================================
MATCH = {"C11": "DNP", "L2": "0R", "C12": "DNP"}      # overwritten below by rf/match.json when present
_mj = os.path.join(HERE, "rf", "match.json")
if os.path.exists(_mj):
    import json as _json
    MATCH.update(_json.load(open(_mj))["parts"])
LCSC_RF = {"0R": "C17168", "1pF": "C1550", "1.2pF": "C1551", "1.5pF": "C1552", "1.8pF": "C1553", "2pF": "C1558",
           "2.2pF": "C1559", "2.4pF": "C48346", "2.7pF": "C1561", "2.0nH": "C43365", "2.2nH": "C395061",
           "2.4nH": "C3032806", "2.7nH": "C77108", "3.0nH": "C19898"}

# =====================================================================================
# U1: ESP32-C3FH4, bare QFN32 with 4 MB flash inside. Rotated so pin 1 (LNA_IN) sits top-right and points
# straight up at the antenna feed. Pin rows after rotation:
#   top    (y = CY-2.48), x right->left: 1 LNA_IN, 2 3 VDD3P3, 4 GPIO0, 5 GPIO1, 6 GPIO2, 7 CHIP_EN, 8 GPIO3
#   left   (x = CX-2.48), y top->bottom: 9 GPIO4, 10 GPIO5, 11 VDD3P3_RTC, 12 GPIO6, 13 GPIO7, 14 GPIO8, 15 GPIO9, 16 GPIO10
#   bottom (y = CY+2.48), x left->right: 17 VDD3P3_CPU, 18 VDD_SPI, 19-24 in-package flash (no connect)
#   right  (x = CX+2.48), y top->bottom: 32 31 VDDA, 30 XTAL_P, 29 XTAL_N, 28 U0TXD, 27 U0RXD, 26 GPIO19 D+, 25 GPIO18 D-
# =====================================================================================
CX, CY = ANT.XF - 1.75, 14.2
u1 = load("QFN-32_L5.0-W5.0-P0.50-TL-EP3.7", "U1", "ESP32-C3FH4", CX, CY, rot=-90, lcsc="C2858491")
assert abs(P(u1, 1)[0] - ANT.XF) < 1e-3 and P(u1, 1)[1] < CY
setnets(u1, {1: "RF_CHIP", 2: "VDD_PA", 3: "VDD_PA", 6: "GPIO2", 7: "EN", 9: "LD2450_TX", 10: "LD2450_RX_U",
             11: "+3V3", 14: "GPIO8", 15: "BOOT", 17: "+3V3", 18: "VDD_SPI", 25: "USB_DN_U", 26: "USB_DP_U",
             27: "LD2410_TX", 28: "LD2410_RX_U", 29: "XTAL_N", 30: "XTAL_P_U", 31: "+3V3", 32: "+3V3", 33: "GND"})
# exposed pad: paste cut to ~60 % (ratio -0.22 per side) so the chip doesn't float on a solder pillow and
# less solder wicks down the 9 open vias
pad(u1, 33).SetLocalSolderPasteMarginRatio(-0.22)
for dx in (-1.2, 0.0, 1.2):                       # 9 ground vias in the exposed pad (Espressif: >= 9)
    for dy in (-1.2, 0.0, 1.2):
        via(CX + dx, CY + dy, "GND", 0.5, 0.3)
YT = CY - 2.48            # top pin row
XR, XL = CX + 2.48, CX - 2.48

# ---------- antenna: an IFA drawn as one net-tie footprint (feed pad 1, ground pad 2) ----------
ae = pcbnew.FOOTPRINT(b); ae.SetReference("AE1"); ae.SetValue("IFA 2.4 GHz"); ae.SetPosition(V(0, 0))
b.Add(ae); ae.Reference().SetVisible(False); ae.Value().SetVisible(False)
ae.SetAttributes(pcbnew.FP_EXCLUDE_FROM_BOM | pcbnew.FP_EXCLUDE_FROM_POS_FILES | pcbnew.FP_BOARD_ONLY)
for (x0, y0), (x1, y1) in ANT.segments():
    sh = pcbnew.PCB_SHAPE(ae, pcbnew.SHAPE_T_SEGMENT); sh.SetStart(V(x0, y0)); sh.SetEnd(V(x1, y1))
    sh.SetWidth(mm(ANT.W)); sh.SetLayer(F); ae.Add(sh)
def ae_pad(num, x, y, n):
    p = pcbnew.PAD(ae); p.SetNumber(num); p.SetShape(pcbnew.PAD_SHAPE_RECT); p.SetAttribute(pcbnew.PAD_ATTRIB_SMD)
    _ls = pcbnew.LSET(); _ls.AddLayer(pcbnew.F_Cu); p.SetLayerSet(_ls); p.SetSize(pcbnew.VECTOR2I(mm(ANT.W), mm(ANT.W))); p.SetPosition(V(x, y))
    ae.Add(p); p.SetNet(net(n))
ae_pad("1", ANT.XF, ANT.YG - ANT.W / 2, "RF_ANT")
ae_pad("2", ANT.XS, ANT.YG + ANT.W / 2, "GND")
ae.AddNetTiePadGroup("1, 2")

# keep-out over the tab: no pour and no vias on either layer (tracks allowed: the antenna is one)
ka = pcbnew.ZONE(b); ka.SetIsRuleArea(True)
ka.SetDoNotAllowZoneFills(True); ka.SetDoNotAllowTracks(False); ka.SetDoNotAllowVias(True)
ka.SetDoNotAllowPads(False); ka.SetDoNotAllowFootprints(False)
ka.SetLayerSet(pcbnew.LSET.AllCuMask())
o = ka.Outline(); o.NewOutline()
for x, y in [(ANT.TAB_X0, -1), (W + 1, -1), (W + 1, ANT.YG), (ANT.TAB_X0, ANT.YG)]: o.Append(mm(x), mm(y))
b.Add(ka)

def passive(kind, ref, value, lcsc, x, y, rot, n1, n2):
    name = {"R0402": "R0402", "C0402": "C0402", "C0603": "C0603"}[kind]
    fp = load(name, ref, value, x, y, rot, lcsc=lcsc)
    setnets(fp, {1: n1, 2: n2})
    return fp
def gnd_via(p, dx=0.0, dy=0.0, w=0.3):
    q = (p[0] + dx, p[1] + dy); via(*q, "GND"); track([p, q], "GND", w)

# ---------- RF: pin 1 straight up through the pi network to the feed ----------
RFW = 0.4
def rfpart(ref, kind, y, n1, n2, series=False):
    v = MATCH[ref]; lc = LCSC_RF.get(v)
    if series:
        return passive(kind, ref, v if v != "DNP" else "DNP", lc, ANT.XF, y, 90, n1, n2)
    return passive(kind, ref, v, lc if v != "DNP" else None, ANT.XF + 0.42, y, 0, n1, n2)
c11 = rfpart("C11", "C0402", YT - 1.27, "RF_CHIP", "GND")
l2 = rfpart("L2", "C0402", YT - 2.37, "RF_CHIP", "RF_ANT", series=True)   # rot 90: pad 1 at the bottom
c12 = rfpart("C12", "C0402", YT - 3.57, "RF_ANT", "GND")
track([P(u1, 1), P(c11, 1), P(l2, 1)], "RF_CHIP", RFW)
track([P(l2, 2), P(c12, 1), (ANT.XF, ANT.YG - ANT.W / 2)], "RF_ANT", RFW)
gnd_via(P(c11, 2), dx=0.76, dy=-0.3); gnd_via(P(c12, 2), dx=0.76)

# ---------- VDD3P3 (pins 2, 3): 3V3 -> 10 uF -> L1 -> 100 nF at the pins (Espressif's CLC filter) ----------
cpa = passive("C0402", "C13", "100nF", "C1525", CX + 0.6, YT - 0.9, 180, "VDD_PA", "GND")    # pad 1 right, over pins 2/3
track([P(u1, 3), (P(u1, 3)[0], YT - 0.5), (P(u1, 2)[0], YT - 0.5), P(u1, 2)], "VDD_PA", 0.3, rad=0.1)
track([(CX + 1.0, YT - 0.5), P(cpa, 1)], "VDD_PA", 0.3)
gnd_via(P(cpa, 2), dy=-0.8)
l1 = passive("C0402", "L1", "2.2nH", "C395061", CX + 1.0, YT - 2.0, 90, "VDD_PA", "+3V3")     # pad 1 bottom
track([P(l1, 1), P(cpa, 1)], "VDD_PA", 0.3)
c14 = passive("C0603", "C14", "10uF", "C19702", CX + 0.15, YT - 3.4, 180, "+3V3", "GND")
track([P(l1, 2), (P(c14, 1)[0], P(l1, 2)[1]), P(c14, 1)], "+3V3", 0.3, rad=0.15)
gnd_via(P(c14, 2), dx=-0.7)
V3T = (CX - 0.05, YT - 2.45)                         # 3V3 arrives from the bottom layer here
via(*V3T, "+3V3", 0.5, 0.3); track([V3T, (P(l1, 2)[0], V3T[1])], "+3V3", 0.3)

# ---------- straps and enable (top-left): EN 10k + 1 uF, GPIO2 10k pull-up ----------
io2, en = P(u1, 6), P(u1, 7)
r3 = passive("R0402", "R3", "10k", "C25744", CX - 2.9, YT - 2.0, 90, "GPIO2", "+3V3")
r4 = passive("R0402", "R4", "10k", "C25744", CX - 3.9, YT - 1.44, 90, "EN", "+3V3")
c6 = passive("C0402", "C6", "1uF", "C52923", CX - 4.9, YT - 1.0, 180, "EN", "GND")
track([io2, (io2[0], P(r3, 1)[1]), P(r3, 1)], "GPIO2", rad=0.3)
track([en, (en[0], P(r4, 1)[1]), P(r4, 1), P(c6, 1)], "EN", rad=0.3)
gnd_via(P(c6, 2), dx=-0.7)
y3 = V3T[1]
track([V3T, (P(r3, 2)[0], y3), P(r3, 2)], "+3V3", 0.3, rad=0.2)
track([(P(r3, 2)[0], y3), (P(r4, 2)[0], y3), P(r4, 2)], "+3V3", 0.3, rad=0.2)

# ---------- left pins: LD2450 UART, RTC supply, GPIO8/GPIO9 pull-ups, BOOT pad ----------
XA, XB = 14.6, 15.1                                  # the LD2450 lines run down under the LD2450 to its socket
p9, p10 = P(u1, 9), P(u1, 10)
track([p9, (XL - 1.3, p9[1]), (XL - 1.3, YT - 0.3), (XA, YT - 0.3)], "LD2450_TX", rad=0.3)
r5 = passive("R0402", "R5", "1k", "C11702", XL - 2.65, YT + 0.4, 0, "LD2450_RX", "LD2450_RX_U")   # ESP TX series R
track([p10, (XL - 1.7, p10[1]), (XL - 1.7, P(r5, 2)[1]), P(r5, 2)], "LD2450_RX_U", rad=0.2)
track([P(r5, 1), (XB, P(r5, 1)[1])], "LD2450_RX")
XSP = XL - 1.25                                      # the 3V3 spine on the bottom layer runs down here
p11 = P(u1, 11)
vr = (XSP, p11[1] + 0.15); via(*vr, "+3V3")
c15 = passive("C0402", "C15", "100nF", "C1525", XL - 2.4, p11[1] + 0.3, 0, "GND", "+3V3")
track([p11, (vr[0] + 0.3, p11[1]), vr], "+3V3", 0.25, rad=0.1)
track([vr, P(c15, 2)], "+3V3", 0.25)
gnd_via(P(c15, 1), dx=-0.45, dy=0.7)
p14, p15 = P(u1, 14), P(u1, 15)
r6 = passive("R0402", "R6", "10k", "C25744", XL - 2.4, CY + 3.6, -90, "GPIO8", "+3V3")
r7 = passive("R0402", "R7", "10k", "C25744", XL - 1.0, CY + 5.0, -90, "BOOT", "+3V3")
track([p14, (P(r6, 1)[0], p14[1]), P(r6, 1)], "GPIO8", rad=0.3)
track([p15, (P(r7, 1)[0], p15[1]), P(r7, 1)], "BOOT", rad=0.3)
tp = pcbnew.FootprintLoad(LIB, "TestPoint_Pad_D1.0mm")
tp.SetReference("TP1"); tp.SetPosition(V(P(r7, 1)[0], CY + 2.8)); b.Add(tp)
tp.Reference().SetVisible(False); tp.Value().SetVisible(False); pad(tp, 1).SetNet(net("BOOT"))
v6 = (P(r6, 2)[0], P(r6, 2)[1] + 0.75); via(*v6, "+3V3"); track([P(r6, 2), v6], "+3V3", 0.25)
track([v6, (XSP, v6[1])], "+3V3", 0.3, layer=B)
v7 = (XSP, P(r7, 2)[1] + 0.75); via(*v7, "+3V3"); track([P(r7, 2), (P(r7, 2)[0], v7[1]), v7], "+3V3", 0.25, rad=0.2)

# ---------- bottom pins: VDD3P3_CPU 100 nF, VDD_SPI 1 uF ----------
p17, p18 = P(u1, 17), P(u1, 18)
c16 = passive("C0402", "C16", "100nF", "C1525", p17[0], CY + 4.1, 90, "GND", "+3V3")
c17 = passive("C0402", "C17", "1uF", "C52923", p18[0] + 0.35, CY + 4.1, 90, "GND", "VDD_SPI")
track([p17, P(c16, 2)], "+3V3", 0.3); track([p18, (p18[0], CY + 3.2), (P(c17, 2)[0], CY + 3.5), P(c17, 2)], "VDD_SPI", 0.25, rad=0.1)
vc = (p17[0] - 0.85, P(c16, 2)[1] + 0.35); via(*vc, "+3V3"); track([P(c16, 2), vc], "+3V3", 0.25)
track([vc, (XSP, vc[1])], "+3V3", 0.3, layer=B)
gnd_via(P(c16, 1), dy=0.7); gnd_via(P(c17, 1), dy=0.7)

# ---------- right pins: VDDA, crystal, LD2410C UART, USB ----------
p31, p32 = P(u1, 31), P(u1, 32)
xv = XR + 0.62
c18 = passive("C0402", "C18", "100nF", "C1525", XR + 1.52, YT + 0.0, 0, "+3V3", "GND")
track([p31, (xv, p31[1]), (xv, P(c18, 1)[1]), P(c18, 1)], "+3V3", 0.25, rad=0.15)
track([p32, (xv, p32[1])], "+3V3", 0.25)
gnd_via(P(c18, 2), dx=0.68)
va3 = (P(c18, 1)[0], P(c18, 1)[1] - 0.75); via(*va3, "+3V3"); track([P(c18, 1), va3], "+3V3", 0.25)
XRS = 31.0                                          # right-hand 3V3 spine (bottom layer)

# crystal: 40 MHz, 10 ppm, CL 15 pF; 22 pF load caps; 24 nH in series with XTAL_P at the chip (Espressif)
YC = (28.5, CY + 2.8)
y1 = load("XTAL-SMD_4P-L3.2-W2.5", "Y1", "40MHz 10ppm 15pF", *YC, lcsc="C9010")
setnets(y1, {1: "XTAL_N", 2: "GND", 3: "XTAL_P", 4: "GND"})
p30, p29 = P(u1, 30), P(u1, 29)
l3 = passive("C0603", "L3", "24nH", "C139271", XR + 2.0, p30[1] - 0.5, 0, "XTAL_P_U", "XTAL_P")
track([p30, (P(l3, 1)[0] - 0.6, p30[1]), P(l3, 1)], "XTAL_P_U", 0.2, rad=0.2)
yp3 = P(y1, 3)
track([P(l3, 2), (yp3[0] + 1.0, P(l3, 2)[1]), (yp3[0] + 1.0, yp3[1]), yp3], "XTAL_P", 0.2, rad=0.4)
XN = XR + 2.3
track([p29, (XN, p29[1]), (XN, P(y1, 1)[1]), P(y1, 1)], "XTAL_N", 0.2, rad=0.4)
c19 = passive("C0402", "C19", "22pF", "C1555", yp3[0] + 2.5, yp3[1], 0, "XTAL_P", "GND")
track([yp3, P(c19, 1)], "XTAL_P", 0.2)
gnd_via(P(c19, 2), dx=0.68)
c20 = passive("C0402", "C20", "22pF", "C1555", P(y1, 1)[0], P(y1, 1)[1] + 1.6, -90, "XTAL_N", "GND")
track([P(y1, 1), P(c20, 1)], "XTAL_N", 0.2)
gnd_via(P(c20, 2), dx=0.8, dy=0.2)
for gp in (P(y1, 2), P(y1, 4)):
    gnd_via(gp, dy=(1.05 if gp[1] > YC[1] else -1.05))

# LD2410C on UART0 (GPIO20 RX, GPIO21 TX through 1k) to J2
J2C = (32.0, 28.0)
j2 = load("HDR-SMD_5P-P2.54-V-F-S4.5", "J2", "1x5P 2.54mm female SMD", *J2C, rot=-90, lcsc="C2979990")
setnets(j2, {1: "LD2410_TX", 2: "LD2410_RX", 4: "GND", 5: "+5V"})   # 3 = OUT, unused
p27, p28 = P(u1, 27), P(u1, 28)
XU1, XU2 = XR + 1.52, XR + 1.92
q1, q2 = P(j2, 1), P(j2, 2)
yt1, yt2 = 21.6, 21.0
track([p27, (XU1, p27[1]), (XU1, yt1), (q1[0], yt1), q1], "LD2410_TX", rad=0.4)
r8 = passive("R0402", "R8", "1k", "C11702", 31.8, yt2, 0, "LD2410_RX_U", "LD2410_RX")
track([p28, (XU2, p28[1]), (XU2, yt2), P(r8, 1)], "LD2410_RX_U", rad=0.4)
track([P(r8, 2), (q2[0], yt2), q2], "LD2410_RX", rad=0.4)

# =====================================================================================
# J1: LD2450 socket (module 15 x 44 spans x 1..16, y 7..51, header near the bottom end)
# =====================================================================================
JC = (8.5, 41.0 + DY)
j1 = load("HDR-SMD_8P-P2.00-V-F-R2-C4-LS6.0", "J1", "2x4P 2.0mm female SMD", *JC, lcsc="C157345")
want = {  # (dx, row) -> net; row -1 = inner (toward the module body), +1 = outer (toward the module end)
    (-3, -1): "+5V", (3, -1): "GND", (-3, +1): "LD2450_RX", (-1, +1): "LD2450_TX"}
for p in j1.Pads():
    x, y = pos(p); key = (round(x - JC[0]), 1 if y > JC[1] else -1)
    if key in want: p.SetNet(net(want[key]))
def j1pad(nn): return pos([p for p in j1.Pads() if p.GetNetname() == nn][0])
jtx, jrx = j1pad("LD2450_TX"), j1pad("LD2450_RX")
track([(XA, YT - 0.3), (XA, 45.0 + DY), (jtx[0], 45.0 + DY), jtx], "LD2450_TX", rad=1.0)
track([(XB, P(r5, 1)[1]), (XB, 45.8 + DY), (jrx[0], 45.8 + DY), jrx], "LD2450_RX", rad=1.0)

# =====================================================================================
# J3: USB-C, opening on the bottom edge
# =====================================================================================
UCX, UCY = 26.5, H - 4.6
j3 = load("USB-C-SMD_TYPE-C-16PIN-2MD-073", "J3", "USB-C 16P", UCX, UCY, lcsc="C2765186")
setnets(j3, {"A1B12": "GND", "B1A12": "GND", "A4B9": "+5V", "B4A9": "+5V", "A5": "CC1", "B5": "CC2",
             "A6": "USB_DP", "B6": "USB_DP", "A7": "USB_DN", "B7": "USB_DN", "13": "GND", "14": "GND"})
dn_b7, dp_a6, dn_a7, dp_b6 = P(j3, "B7"), P(j3, "A6"), P(j3, "A7"), P(j3, "B6")
py = dn_b7[1]
# The two D+ pins straddle a D- pin. A6 dives to the bottom layer right above its pad and comes back up on
# B6's line; the D- pair joins on top. One 1.4 mm bridge is the only USB copper on the bottom layer.
va = (dp_a6[0], py - 0.95); vb = (dp_b6[0], py - 2.4)
via(*va, "USB_DP"); via(*vb, "USB_DP")
track([dp_a6, va], "USB_DP"); track([dp_b6, vb], "USB_DP")
track([va, vb], "USB_DP", layer=B)
dn_join = py - 1.75; xdn = (dn_b7[0] + dn_a7[0]) / 2
track([dn_b7, (dn_b7[0], dn_join), (dn_a7[0], dn_join), dn_a7], "USB_DN", rad=0.25)
# 22 ohm series resistors, then up to the chip's D-/D+ (pins 25/26) on the right of the crystal's lines
YR = 25.0
r9 = passive("R0402", "R9", "22R", "C25092", xdn, YR, -90, "USB_DN_U", "USB_DN")
r10 = passive("R0402", "R10", "22R", "C25092", vb[0], YR, -90, "USB_DP_U", "USB_DP")
track([(xdn, dn_join), P(r9, 2)], "USB_DN"); track([vb, P(r10, 2)], "USB_DP")
p25, p26 = P(u1, 25), P(u1, 26)
XD1, XD2 = XR + 0.42, XR + 0.82
track([p25, (XD1, p25[1]), (XD1, 22.4), (xdn, 23.4), P(r9, 1)], "USB_DN_U", rad=0.3)
track([p26, (XD2, p26[1]), (XD2, 22.0), (vb[0], 23.0), P(r10, 1)], "USB_DP_U", rad=0.3)

# ESD: one 1.5 pF bidirectional TVS on each data line, right behind the connector (JLC Preferred: no fee)
YE_ = 40.0
for ref, xl, side, nn, ye in (("D1", xdn, -1, "USB_DN", YE_ - 3.0), ("D2", vb[0], +1, "USB_DP", YE_)):
    d = load("D_SOD-323", ref, "H5VSD3B", xl + side * 1.05, ye, 0, lcsc="C20615806")
    near, far = (2, 1) if side < 0 else (1, 2)
    setnets(d, {near: nn, far: "GND"})
    gnd_via(P(d, far), dy=-0.8)

# CC pull-downs straight above their pins
cc1, cc2 = P(j3, "A5"), P(j3, "B5")
r1 = passive("R0402", "R1", "5.1k", "C25905", cc1[0], py - 3.0, 90, "CC1", "GND")
r2 = passive("R0402", "R2", "5.1k", "C25905", cc2[0], py - 3.0, 90, "CC2", "GND")
track([cc1, P(r1, 1)], "CC1"); track([cc2, P(r2, 1)], "CC2")
for r_ in (r1, r2): gnd_via(P(r_, 2), dy=-0.7)

# =====================================================================================
# Power: AMS1117-3.3 (JLC Basic) left of the USB-C, tab up; 3V3 leaves on two bottom-layer spines
# =====================================================================================
vb_l, vb_r = P(j3, "A4B9"), P(j3, "B4A9")
v5y = py - 1.05
via(vb_l[0], v5y, "+5V", 0.6, 0.3); via(vb_r[0], v5y, "+5V", 0.6, 0.3)
track([vb_l, (vb_l[0], v5y)], "+5V", 0.4); track([vb_r, (vb_r[0], v5y)], "+5V", 0.4)
track([(vb_l[0], v5y), (vb_l[0], 34.4 + DY), (vb_r[0], 34.4 + DY), (vb_r[0], v5y)], "+5V", 0.5, layer=B, rad=1.0)
U2C = (18.6, 42.6)
u2 = load("SOT-223-3_L6.5-W3.4-P2.30-LS7.0-BR", "U2", "AMS1117-3.3", *U2C, rot=-90, lcsc="C6186")
setnets(u2, {1: "GND", 2: "+3V3", 3: "+5V", 4: "+3V3"})
vin, vout, vgnd, tab = P(u2, 3), P(u2, 2), P(u2, 1), P(u2, 4)
track([(vb_l[0], v5y), (vin[0], v5y)], "+5V", 0.5)
c1 = passive("C0603", "C1", "10uF", "C19702", vin[0] + 1.4, vin[1] - 2.9, 90, "+5V", "GND")
track([(vin[0] + 1.4, v5y), P(c1, 1)], "+5V", 0.4)
gnd_via(P(c1, 2), dy=-0.75, w=0.4)
gnd_via(vgnd, dy=-1.9, w=0.6)
c2 = load("C_0805_2012Metric", "C2", "22uF", tab[0] + 3.5, tab[1], 0, lcsc="C45783")
setnets(c2, {1: "+3V3", 2: "GND"})
track([tab, P(c2, 1)], "+3V3", 0.6)
gnd_via(P(c2, 2), dx=0.95, w=0.5)
vt = (tab[0], tab[1] - 2.0); via(*vt, "+3V3", 0.6, 0.3); track([tab, vt], "+3V3", 0.6)
track([tab, vout], "+3V3", 0.6)                    # tab and pin 2 are the same node
YS = vt[1]
track([(XSP, V3T[1]), (XSP, YS), vt], "+3V3", 0.4, layer=B, rad=1.0)          # left spine
track([V3T, (XSP, V3T[1])], "+3V3", 0.4, layer=B)
track([vt, (XRS, YS), (XRS, va3[1]), va3], "+3V3", 0.4, layer=B, rad=1.0)      # right spine

# +5V up the right side to the LD2410C socket, bulk cap below it
j2v = P(j2, 5)
X5 = 30.3                                           # clear of the D+ ESD diode
track([(vb_r[0], v5y), (X5, v5y - 0.9), (X5, j2v[1] + 0.5)], "+5V", 0.4, rad=0.6)
track([(X5, j2v[1] + 0.5), j2v], "+5V", 0.4)
c4 = passive("C0603", "C4", "10uF", "C19702", X5 + 0.7, 35.6 + DY, 0, "+5V", "GND")
gnd_via(P(c4, 2), dx=0.9, w=0.4)

# +5V to the LD2450 socket: bottom layer west from the left VBUS via, up through a via to the 5V pin
j1v = j1pad("+5V")
xv5, yv = j1v[0], j1v[1] - 2.1
track([(vb_l[0], v5y), (14.0, v5y), (14.0, yv), (xv5, yv)], "+5V", 0.5, layer=B, rad=1.2)
via(xv5, yv, "+5V", 0.6, 0.3)
track([(xv5, yv), j1v], "+5V", 0.5)
c5 = passive("C0603", "C5", "10uF", "C19702", xv5 - 2.1, yv, 180, "+5V", "GND")
track([(xv5, yv), P(c5, 1)], "+5V", 0.4)
gnd_via(P(c5, 2), dy=-1.0, w=0.4)

# ---------- bottom test pads: 3V3 on the right spine, GND beside it ----------
# Bare copper on the back (no part to place, so assembly stays one-sided); reachable with the back plate off.
for ref, y_, x_, nn in (("TP2", 30.0, XRS, "+3V3"), ("TP3", 30.0, XRS + 3.4, "GND")):
    t_ = pcbnew.FootprintLoad(LIB, "TestPoint_Pad_D1.0mm"); t_.SetReference(ref)
    t_.SetPosition(V(x_, y_)); b.Add(t_); t_.Flip(t_.GetPosition(), pcbnew.FLIP_DIRECTION_LEFT_RIGHT)
    t_.Reference().SetVisible(False); t_.Value().SetVisible(False); pad(t_, 1).SetNet(net(nn))
text("3V3", XRS, 28.4, h=1.0, layer=pcbnew.B_SilkS, mirror=True)
text("GND", XRS + 3.4, 31.6, h=1.0, layer=pcbnew.B_SilkS, mirror=True)

# ---------- ground pours + stitching ----------
for layer in (F, B):
    z = pcbnew.ZONE(b); z.SetLayer(layer); z.SetNet(net("GND"))
    oo = z.Outline(); oo.NewOutline()
    for x, y in [(0, 0), (W, 0), (W, H), (0, H)]: oo.Append(mm(x), mm(y))
    z.SetLocalClearance(mm(0.2)); z.SetMinThickness(mm(0.2)); z.SetPadConnection(pcbnew.ZONE_CONNECTION_FULL)
    b.Add(z)

# ---------- automatic stitching: tie the two ground planes together wherever there's room ----------
# A 3.5 mm grid over the whole board, plus a dense row beside the RF line, the ground edge and both 3V3 spines
# (which cut the bottom plane). A candidate is kept only if it clears every other copper item.
def _seg_d(px, py, ax, ay, bx, by):
    dx, dy = bx - ax, by - ay; L = dx * dx + dy * dy
    t = 0 if L == 0 else max(0, min(1, ((px - ax) * dx + (py - ay) * dy) / L))
    return math.hypot(px - (ax + t * dx), py - (ay + t * dy))
def _mmv(v): return (pcbnew.ToMM(v.x), pcbnew.ToMM(v.y))
_obst = []      # (kind, geometry, half-width, net)
for t in b.GetTracks():
    nn = t.GetNetname()
    if t.GetClass() == "PCB_VIA":
        _obst.append(("pt", _mmv(t.GetPosition()), pcbnew.ToMM(t.GetWidth(F)) / 2, nn))
    elif t.GetClass() == "PCB_ARC":
        a_, m_, c_ = _mmv(t.GetStart()), _mmv(t.GetMid()), _mmv(t.GetEnd())
        for u, v in ((a_, m_), (m_, c_)): _obst.append(("seg", (u, v), pcbnew.ToMM(t.GetWidth()) / 2, nn))
    else:
        _obst.append(("seg", (_mmv(t.GetStart()), _mmv(t.GetEnd())), pcbnew.ToMM(t.GetWidth()) / 2, nn))
for fp in b.GetFootprints():
    for pd in fp.Pads():
        bb = pd.GetBoundingBox()
        _obst.append(("box", (pcbnew.ToMM(bb.GetLeft()), pcbnew.ToMM(bb.GetTop()), pcbnew.ToMM(bb.GetRight()),
                              pcbnew.ToMM(bb.GetBottom())), 0, pd.GetNetname()))
    for g in fp.GraphicalItems():                      # the antenna's copper
        if g.GetLayer() == F and g.GetShape() == pcbnew.SHAPE_T_SEGMENT:
            _obst.append(("seg", (_mmv(g.GetStart()), _mmv(g.GetEnd())), pcbnew.ToMM(g.GetWidth()) / 2, "ANT"))
def _inside_board(x, y, m=0.9):
    if not (m <= x <= W - m and m <= y <= H - m): return False
    if x < NX + m and y < NY + m: return False                     # the notch
    if x >= ANT.TAB_X0 - 0.3 and y < ANT.YG + 0.35: return False   # the antenna tab
    for cx_, cy_, dx_, dy_ in ((R_CORNER, NY + R_CORNER, -1, -1), (NX + R_CORNER, R_CORNER, -1, -1),
                               (W - R_CORNER, R_CORNER, 1, -1), (W - R_CORNER, H - R_CORNER, 1, 1),
                               (R_CORNER, H - R_CORNER, -1, 1)):
        if (x - cx_) * dx_ > 0 and (y - cy_) * dy_ > 0 and math.hypot(x - cx_, y - cy_) > R_CORNER - m:
            return False
    return True
def _clear(x, y, r=0.25):
    for kind, g, hw, nn in _obst:
        gnd = nn == "GND"
        need = r + (0.35 if gnd and kind == "pt" else 0.2 if not gnd else 0.3) + hw
        if kind == "pt": d = math.hypot(x - g[0], y - g[1])
        elif kind == "seg":
            if gnd and kind == "seg": continue                      # touching a ground track is harmless
            d = _seg_d(x, y, *g[0], *g[1])
        else:
            dx = max(g[0] - x, 0, x - g[2]); dy = max(g[1] - y, 0, y - g[3]); d = math.hypot(dx, dy)
            need = r + 0.3
        if d < need: return False
    return True
cands = [(x, y) for x in np.arange(2.0, W, 3.5) for y in np.arange(2.0, H, 3.5)]
cands += [(x, ANT.YG + 0.5) for x in np.arange(ANT.TAB_X0, W, 1.0)]                      # ground-edge fence
cands += [(ANT.XF + sgn * 1.0, y) for sgn in (-1, 1) for y in np.arange(ANT.YG + 0.5, YT, 0.6)]   # RF line
cands += [(XSP + sgn * 0.9, y) for sgn in (-1, 1) for y in np.arange(V3T[1], YS, 1.5)]          # spines
cands += [(XRS + sgn * 0.9, y) for sgn in (-1, 1) for y in np.arange(va3[1], YS, 1.5)]
cands += [(x, YS + sgn * 0.9) for sgn in (-1, 1) for x in np.arange(XSP, XRS, 1.5)]
nst = 0
for x, y in cands:
    x, y = round(float(x), 2), round(float(y), 2)
    if _inside_board(x, y) and _clear(x, y):
        via(x, y, "GND", 0.5, 0.3); _obst.append(("pt", (x, y), 0.25, "GND")); nst += 1
print("stitching vias:", nst)

# ---------- silkscreen: hairline keylines for the radars, one quiet wordmark ----------
def _silk_ok(a_, c_):
    """A silk segment must stay 0.15 mm off every pad (JLC would clip it anyway; this keeps the art clean)."""
    for kind, g, hw, nn in _obst:
        if kind != "box": continue
        for t_ in np.linspace(0, 1, 25):
            x_, y_ = a_[0] + (c_[0] - a_[0]) * t_, a_[1] + (c_[1] - a_[1]) * t_
            if math.hypot(max(g[0] - x_, 0, x_ - g[2]), max(g[1] - y_, 0, y_ - g[3])) < 0.2: return False
    return True
def brackets(x0, y0, x1, y1, leg=2.2, w=0.12):
    """Corner marks where each radar sits: four L's instead of a full outline that would cross pads."""
    for cx_, cy_, sx, sy in ((x0, y0, 1, 1), (x1, y0, -1, 1), (x1, y1, -1, -1), (x0, y1, 1, -1)):
        for a_, c_ in (((cx_, cy_), (cx_ + sx * leg, cy_)), ((cx_, cy_), (cx_, cy_ + sy * leg))):
            if not _silk_ok(a_, c_): continue
            sh = pcbnew.PCB_SHAPE(b); sh.SetShape(pcbnew.SHAPE_T_SEGMENT); sh.SetStart(V(*a_)); sh.SetEnd(V(*c_))
            sh.SetLayer(pcbnew.F_SilkS); sh.SetWidth(mm(w)); b.Add(sh)
brackets(1.0, 1.0 + DY, 16.0, 45.0 + DY)
brackets(J2C[0] - 13.46, J2C[1] - 11.0, J2C[0] + 2.54, J2C[1] + 11.0)
text("LD2450", 8.5, 4.0 + DY, h=0.9)
text("LD2410C", J2C[0] - 10.4, J2C[1], h=0.9)
text("presence", 8.5, 24.0 + DY, h=2.2, angle=90, bold=True)
text("BOOT", P(r7, 1)[0], CY + 7.3, h=0.6)        # TP1 is the round pad 4 mm above
# back: the signature side
text("presence", W / 2, H / 2 - 2.0, h=3.0, layer=pcbnew.B_SilkS, mirror=True, bold=True)
text("v0.5  ·  presence-sensor", W / 2, H / 2 + 1.6, h=1.0, layer=pcbnew.B_SilkS, mirror=True)
text("CC BY-NC-SA 4.0", W / 2, H / 2 + 3.4, h=0.8, layer=pcbnew.B_SilkS, mirror=True)

pcbnew.ZONE_FILLER(b).Fill(b.Zones())
b.Save(OUT)

# Stackup: green solder mask, white silk, lead-free HASL: the cheapest, most standard options. JLC reads these from the order form, not the
# file; this is for the 3D renders and as the record of what to pick on the form.
MASK, FINISH = "Green", "HAL lead-free"
STACKUP = f"""		(stackup
			(layer "F.SilkS" (type "Top Silk Screen") (color "White"))
			(layer "F.Paste" (type "Top Solder Paste"))
			(layer "F.Mask" (type "Top Solder Mask") (color "{MASK}") (thickness 0.01))
			(layer "F.Cu" (type "copper") (thickness 0.035))
			(layer "dielectric 1" (type "core") (color "FR4 natural") (thickness 1.51) (material "FR4") (epsilon_r 4.5) (loss_tangent 0.02))
			(layer "B.Cu" (type "copper") (thickness 0.035))
			(layer "B.Mask" (type "Bottom Solder Mask") (color "{MASK}") (thickness 0.01))
			(layer "B.Paste" (type "Bottom Solder Paste"))
			(layer "B.SilkS" (type "Bottom Silk Screen") (color "White"))
			(copper_finish "{FINISH}")
			(dielectric_constraints no)
		)
"""
txt = open(OUT).read()
# Board text in IBM Plex Sans (an outline font; gerber export bakes it to polygons).
import re as _re
txt = _re.sub(r'(\(gr_text "([^"]*)"(?:(?!\(gr_text).)*?\(font\n)',
              lambda m: m.group(1) + ("" if m.group(2) in STROKE_TEXTS else f'\t\t\t\t(face "{FONT}")\n'),
              txt, flags=_re.S)
if "(stackup" not in txt:
    txt = txt.replace("\t(setup\n", "\t(setup\n" + STACKUP, 1)
open(OUT, "w").write(txt)

# ---------- JLCPCB BOM + CPL ----------
os.makedirs(os.path.join(HERE, "fab"), exist_ok=True)
groups = {}
for ref, value, footprint, lcsc, fp in parts:
    groups.setdefault((value, footprint, lcsc), []).append(ref)
with open(os.path.join(HERE, "fab", "bom.csv"), "w", newline="") as f:
    w = csv.writer(f); w.writerow(["Comment", "Designator", "Footprint", "JLCPCB Part #"])
    for (value, footprint, lcsc), refs in groups.items(): w.writerow([value, ",".join(refs), footprint, lcsc])
with open(os.path.join(HERE, "fab", "cpl.csv"), "w", newline="") as f:
    w = csv.writer(f); w.writerow(["Designator", "Mid X", "Mid Y", "Layer", "Rotation"])
    for ref, value, footprint, lcsc, fp in parts:
        x, y = pos(fp)
        # Same coordinates as the gerbers: KiCad's y axis points down, gerber y points up.
        w.writerow([ref, f"{x:.3f}mm", f"{-y:.3f}mm", "Top", f"{fp.GetOrientationDegrees() % 360:.0f}"])
print("wrote", OUT, "and fab/bom.csv, fab/cpl.csv")
