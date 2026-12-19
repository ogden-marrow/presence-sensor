"""The v0.5 on-board 2.4 GHz antenna: one source of truth for gen_board.py and the openEMS model.

An inverted-F antenna (IFA) printed on the top copper of the board's antenna tab. Board coordinates in mm,
origin top-left, y down (KiCad's frame). The ground pour on both layers stops at y = YG; above it the tab is bare.

        y=YA  +------------------------------------------+  arm
              |              |                            ...--------+ y=YE, folded back to XK (open)
              | short        | feed
        y=YG  +==============+====  ground edge  ====================
             XS             XF  (= U1 pin 1, LNA_IN, straight below)

The arm length (out to XE, down to YE, back to XK) sets the resonance; the short-to-feed spacing (XF - XS) sets the impedance level.
Values here are the ones the openEMS sweep in rf/sim_antenna.py settled on.
"""
YG = 6.5      # ground edge (both layers)
W = 0.8       # trace width
XS = 20.6     # shorting leg
XF = 23.25    # feed leg
YA = 1.4      # arm centreline
XE = 34.2     # arm end: the arm turns down here...
YE = 4.6      # ...runs down to YE...
XK = 32.0     # ...and folds back toward the feed, ending open at XK
TAB_X0 = 16.5  # the copper keep-out (no pour, no vias) covers x >= TAB_X0, y < YG


def segments(xs=None, xf=None, xe=None, ya=None, ye=None, xk=None):
    """Centre-line segments ((x0, y0), (x1, y1)) of the antenna trace, legs from the ground edge up."""
    xs = XS if xs is None else xs
    xf = XF if xf is None else xf
    xe = XE if xe is None else xe
    ya = YA if ya is None else ya
    ye = YE if ye is None else ye
    xk = XK if xk is None else xk
    segs = [((xs, YG), (xs, ya)), ((xs, ya), (xe, ya)), ((xf, YG), (xf, ya))]
    if ye > ya: segs.append(((xe, ya), (xe, ye)))
    if ye > ya and xk < xe: segs.append(((xe, ye), (xk, ye)))
    return segs
