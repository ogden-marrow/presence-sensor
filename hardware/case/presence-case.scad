// Case for the presence board v0.5: a front shell (the radome) and a back plate that snaps in.
//
// Export each part:  openscad -D 'part="shell"' -o shell.stl presence-case.scad   (also "back")
// "assembly" and "exploded" show everything, with stand-in radars, for checking fit.
//
// Frame: x right, y up (front view), z out into the room. The board sits face-up (radars toward +z),
// centred, its bottom face at z = ZB. Board coordinates are KiCad's (origin top-left, y down): see kx/ky().
//
// Print: shell face-down (front on the bed), back plate flat, 0.2 mm layers, PLA or PETG.
// Do not use carbon-fibre, metal-fill or "silk" filaments: they block or detune the 24 GHz radars.

part = "assembly";      // shell | back | assembly | exploded | ld2450 | ld2410c | usb_plug
$fn = 48;

// ---------- board (from gen_board.py) ----------
W = 36; H = 53;          // board outline
T_PCB = 1.6;
NX = 17.5; NY = 6;       // top-left notch beside the antenna tab

// ---------- radar stack heights above the board's top face ----------
// Socket heights come from the LCSC parts; the plastic of each radar's own pin header and the module
// thickness are typical values. Measure the real radars with calipers and adjust these two lines.
LD2450_TOP  = 4.3 + 1.5 + 1.0;    // J1 socket + LD2450 header plastic + LD2450 board  = 6.8
LD2410C_TOP = 7.1 + 2.5 + 1.0;    // J2 socket + LD2410C-P header plastic + board      = 10.6

// ---------- case ----------
CL    = 0.3;     // board-to-wall clearance
WALL  = 1.6;     // side walls
FRONT = 1.2;     // front wall over the radars: thin and even, nothing else in the beam
GAP   = 2.0;     // air between the taller radar (LD2410C) and the front wall
TP    = 2.0;     // back plate
STAND = 3.0;     // back plate to board: room for a wall-screw head in the keyhole
R_OUT = 5.0;     // corner radius, plan view
R_EDGE = 3.0;    // roundover where the front meets the sides
FIT   = 0.15;    // lip clearance per side

IW = W + 2 * CL;  IH = H + 2 * CL;          // inside
OW = IW + 2 * WALL; OH = IH + 2 * WALL;      // outside
ZB = TP + STAND;                             // board bottom
ZT = ZB + T_PCB;                             // board top
ZF = ZT + LD2410C_TOP + GAP;                 // inside face of the front wall
ZO = ZF + FRONT;                             // outside of the front
echo(str("case outside: ", OW, " x ", OH, " x ", ZO, " mm"));
echo(str("fit: ZB=", ZB, " BOARD=", W / 2, "x", H / 2));   // read by check_fit.py

function kx(x) = x - W / 2;                  // KiCad -> case frame
function ky(y) = H / 2 - y;

// ---------- shapes ----------
module rrect(w, h, r) { offset(r) square([w - 2 * r, h - 2 * r], center = true); }

// Rounded block: plan radius r, top edges rounded by e, flat bottom at z = 0.
module pebble(w, h, d, r, e) {
    hull() {
        linear_extrude(d - e) rrect(w, h, r);
        for (sx = [-1, 1], sy = [-1, 1])
            translate([sx * (w / 2 - r), sy * (h / 2 - r), d - e])
                rotate_extrude() translate([r - e, 0]) intersection() { circle(e); translate([0, -e]) square(2 * e); }
    }
}

// ---------- front shell ----------
USB_X = kx(26.5);               // USB-C centre
USB_Z = ZT + 1.6;
module shell() {
    difference() {
        translate([0, 0, TP]) pebble(OW, OH, ZO - TP, R_OUT, R_EDGE);
        // cavity
        translate([0, 0, TP - 1]) pebble(IW, IH, ZF - TP + 1, R_OUT - WALL, max(R_EDGE - FRONT, 0.6));
        // USB-C opening, sized for an overmoulded plug
        translate([USB_X, -OH / 2, USB_Z]) rotate([90, 0, 0]) linear_extrude(10, center = true) rrect(12.8, 7.4, 3.6);
        // snap groove for the back plate's beads
        translate([0, 0, TP + 1.0]) linear_extrude(1.0) difference() {
            rrect(IW + 0.8, IH + 0.8, R_OUT - WALL + 0.4); rrect(IW - 1, IH - 1, 1);
        }
        // vents: a row of small holes in the top and bottom walls, near the front where the radars warm the air
        for (side = [-1, 1]) for (i = [-3 : 3]) {
            x = side > 0 ? i * 3.0 : -8 + i * 2.4;
            if (side > 0 || abs(i) <= 2)
                translate([x, side * OH / 2, ZF - 4]) rotate([90, 0, 0]) cylinder(d = 1.4, h = 8, center = true, $fn = 20);
        }
        // the one mark on the front: a small debossed wordmark, clear of both radars
        translate([kx(27), ky(48.5), ZO - 0.3]) linear_extrude(1)
            text("presence", size = 2.4, font = "IBM Plex Sans:style=Light", halign = "center", valign = "center");
    }
    // pressers: hold each radar down in its socket, and the board down onto the posts
    presser(LD2450_TOP, [[2.5, 8.5], [14.5, 8.5], [2.5, 49.5], [14.5, 49.5]]);
    presser(LD2410C_TOP, [[20, 18.5], [33, 18.5], [20, 37.5], [33, 37.5]]);
    presser(0, [[35.0, 8.6], [34.5, 50.5]], d = 2.0);   // nothing touches the antenna tab (y < 6.5)
}
module presser(top, pts, d = 2.6) {
    for (p = pts) translate([kx(p[0]), ky(p[1]), ZT + top]) cylinder(d = d, h = ZF - ZT - top + 0.01);
}

// ---------- back plate ----------
LIP = 1.2; LIP_H = 2.5;
module back() {
    difference() {
        union() {
            // plate, with a small chamfer on the wall side
            hull() {
                translate([0, 0, 0.6]) linear_extrude(TP - 0.6) rrect(OW, OH, R_OUT);
                linear_extrude(0.6) rrect(OW - 1.2, OH - 1.2, R_OUT - 0.6);
            }
            // lip that slides inside the shell, with snap beads in the middle of each side
            translate([0, 0, TP]) linear_extrude(LIP_H) difference() {
                rrect(IW - 2 * FIT, IH - 2 * FIT, R_OUT - WALL - FIT);
                rrect(IW - 2 * FIT - 2 * LIP, IH - 2 * FIT - 2 * LIP, max(R_OUT - WALL - FIT - LIP, 0.5));
            }
            for (b = [[0, IH / 2 - FIT, 0], [kx(9), -IH / 2 + FIT, 0], [IW / 2 - FIT, 0, 90], [-IW / 2 + FIT, 0, 90]])
                translate([b[0], b[1], TP + 1.5]) rotate([0, 0, b[2]])
                    scale([1, 0.6, 1]) rotate([0, 90, 0]) cylinder(d = 1.0, h = 12, center = true);
            // posts under the board: clear of the USB-C shell legs and of the 3V3/GND test pads (y = 30, on the back)
            for (p = [[3, 9], [3, 50], [15, 30], [20.5, 10], [33, 10], [33, 34], [34, 50], [14, 50]])
                translate([kx(p[0]), ky(p[1]), TP]) cylinder(d = 3.2, h = STAND);
        }
        // under the USB-C the lip stops 1.5 mm below the board, clear of the shell legs and their solder
        translate([USB_X - 5.5, -OH / 2 - 1, ZB - 1.5]) cube([11, WALL + LIP + 2, 5]);
        // keyhole for one wall screw (head up to 7.5 mm across, 3 mm tall); the case hangs on it
        translate([kx(18), ky(24), -1]) linear_extrude(TP + 2) hull() { circle(d = 4.2); translate([0, -6]) circle(d = 4.2); }
        translate([kx(18), ky(24) - 6, -1]) cylinder(d = 7.8, h = TP + 2);
        // the wall side says what it is
        translate([kx(18), ky(40), -0.01]) mirror([1, 0, 0]) linear_extrude(0.4)
            text("presence v0.5", size = 2.6, font = "IBM Plex Sans", halign = "center", valign = "center");
    }
}

// ---------- stand-in radars and board, for the assembly view ----------
module ld2450() {   // 15 x 44 board, 2x4 2.0 mm header underneath at the J1 end
    color("#20324a") translate([kx(1), ky(51), ZT + LD2450_TOP - 1.0]) cube([15, 44, 1.0]);
    color("#111") translate([kx(8.5) - 4.1, ky(47) - 2.1, ZT + 4.3]) cube([8.2, 4.2, LD2450_TOP - 1.0 - 4.3]);
    color("#c9a54a") for (i = [0:3], j = [0:1])   // the four antenna patches, front side
        translate([kx(4.5 + j * 7) - 1.6, ky(14 + i * 7.5) - 1.6, ZT + LD2450_TOP]) cube([3.2, 3.2, 0.05]);
}
module ld2410c() {  // 16 x 22 board, 1x5 2.54 mm header underneath along its right edge
    color("#20324a") translate([kx(18.54), ky(39), ZT + LD2410C_TOP - 1.0]) cube([16, 22, 1.0]);
    color("#111") translate([kx(32) - 1.25, ky(34.4), ZT + 7.1]) cube([2.5, 12.8, LD2410C_TOP - 1.0 - 7.1]);
    color("#c9a54a") for (i = [0:1]) translate([kx(22 + i * 6) - 1.5, ky(26) - 3, ZT + LD2410C_TOP]) cube([3, 6, 0.05]);
}
// A typical overmoulded USB-C plug (12.0 x 6.5 mm body) pushed home: it must pass the opening untouched.
module usb_plug() {
    color("#444") translate([USB_X, -H / 2 - 0.4, USB_Z]) rotate([90, 0, 0]) linear_extrude(15) rrect(12.0, 6.5, 3.0);
}
module board_outline() {
    color("#1a1a1a") translate([0, 0, ZB]) linear_extrude(T_PCB) difference() {
        rrect(W, H, 3);
        translate([kx(NX / 2) - NX / 2 - 1, ky(0) - NY, 0]) square([NX + 1, NY + 1]);
    }
}

module assembly(ex = 0) {
    color("#e8e6e1") back();
    translate([0, 0, ex * 0.6]) { board_outline(); }
    translate([0, 0, ex * 1.1]) { ld2450(); ld2410c(); }
    translate([0, 0, ex * 2.0]) color("#f4f3ef", 0.55) shell();
}

if (part == "shell") shell();
else if (part == "back") back();
else if (part == "ld2450") ld2450();
else if (part == "ld2410c") ld2410c();
else if (part == "usb_plug") usb_plug();
else if (part == "exploded") assembly(18);
else assembly();
