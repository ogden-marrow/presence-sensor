# Presence sensor hardware notes

Teardown of [FeatureNAB/mmWave-Sensor](https://github.com/FeatureNAB/mmWave-Sensor) (v1.0, cloned 2026-12-18), and what changes for our two-radar build.
Upstream license: CC BY-NC-SA 4.0. Personal use is fine. Anything derived from it and shared must keep that license.

## What upstream ships

| File | What it is |
|---|---|
| `LD2450_HAT.zip` | Gerbers only, from KiCad 10.0.3. There is no KiCad source, no BOM and no pick-and-place file. |
| `FullAssembly.3mf` | PrusaSlicer project with 5 parts: box (28×28×50 mm), lid/back, ball joint, wall plate and tightening ring. Upstream says the ring must be printed at 0.12 mm layers. |
| `LD2450.yaml` | ESPHome config. It references `uart_ld2450` but never defines a `uart:` block, so it does not validate as published. |
| `SEN0609.yaml` | Config for the DFRobot alternative. It parses the `$DFHPD` text protocol through an external component. |

## The PCB ("HAT")

- **Board:** 20 × 42 mm, 2 layers, 4 corner mounting holes (2.2 mm).
- **Parts:** two 7-pin sockets take a XIAO. The other parts are an LD2450 socket (2×4, **2.0 mm pitch**), a SEN0609 socket (5-pin), a 5-pin I²C header, a STEMMA-QT footprint, and 0805 pads for a 100 nF and a 10 µF bulk capacitor on 3.3 V.

Netlist, recovered from the X2 net attributes in the copper gerbers:

| Net | Connects |
|---|---|
| +5V | XIAO 5V → LD2450 pin 8 |
| +3.3V | XIAO 3V3 → SEN0609 pin 5, I²C pin 1, STEMMA, both capacitors |
| GND | XIAO GND → LD2450 pin 2, SEN0609 pin 4, I²C, STEMMA, capacitors, mounting holes |
| TX | XIAO **D6 / GPIO16** → LD2450 pin 7, SEN0609 pin 3 |
| RX | XIAO **D7 / GPIO17** ← LD2450 pin 5, SEN0609 pin 2 |
| SDA / SCL | XIAO **D4 / D5** (GPIO22 / 23) → I²C header, STEMMA |
| unrouted | XIAO D0–D3 and **D8–D10** |

Takeaways:

- **One radar only.** The LD2450 and SEN0609 share a single UART, and there is no LD2410C footprint at all.
- **Our pins line up with upstream.** Our config puts the LD2450 on D6/D7 and the LD2410C on **D8/D9**. D8/D9 are exactly the pins upstream left unrouted. So their PCB plus 4 hand-soldered wires (5V, GND, D8 → LD2410C RX, D9 ← LD2410C TX) runs our firmware unchanged.

## Radars

| | LD2450 | LD2410C |
|---|---|---|
| Job | Tracks up to 3 people with X/Y and speed, plus 3 zones | Stationary presence; sees seated and breathing people |
| Static people | Weak beyond about 2 m. It is a tracker. | Yes, which is why we add it |
| Supply / logic | 5 V / 3.3 V UART, 256000 baud | 5 V / 3.3 V UART, 256000 baud, about 80 mA |
| Range | About 6 m, 120° fan | About 6 m. Needs gate tuning for fans and curtains. |
| Gotcha | A late-2025 firmware (v2.14.x) broke the ESPHome integration on some units. Don't update radar firmware over Bluetooth. | Has an OUT pin we don't need, since we use UART |

Two 24 GHz radars side by side is a common pairing, recommended by atomic14 for "seated coverage". I found no specific interference data. Test one room before building all five.

## Order sheet (5 rooms)

The board is our own, assembled by JLCPCB. Design, JLC files and order settings: [hardware/README.md](hardware/README.md).

| What | Where | Qty | Cost | Status |
|---|---|---|---|---|
| HLK-LD2450 | AliExpress, Hi-Link official stores | 5 | $24.87 | **Ordered 2026-12-18** |
| HLK-LD2410C-P (with pins fitted) | AliExpress, Hi-Link official store, about $5.50 each | 5 | about $28 | Owner buying |
| Assembled boards, v0.5 | JLCPCB Economic (see hardware/README.md) | 10 | $74.91 + shipping (quoted 2026-12-18) | Not ordered |
| USB-C 5 V supply, 1 A or more | any | 5 | about $5 each | Optional; any phone charger works |

LD2410C buying notes:
- Buy the **HLK-LD2410C-P**, the version with its 5 pins already fitted (2.54 mm: TX RX OUT GND VCC). It plugs into the board's socket, so there's no soldering. On AliExpress it's often a "with pins" variant of the LD2410C listing.
- Avoid the LD2410, LD2410B and LD2410S: they have different pinouts or sizes.
- Don't update the radar firmware over Bluetooth (the HLKRadarTool app). Some late-2025 firmware broke the ESPHome integration.
- LCSC also sells it (C19723500, about $3.14) but takes 15–17 days to ship.

## Buying

- **AliExpress** has an Open Platform. Its Affiliate API covers product search and prices. Its Dropshipping API (`aliexpress.ds.order.create`) covers orders, but it needs an approved developer app tied to an account. For a few line items the owner orders in the browser.
- **JLCPCB:** upload the gerbers, then the BOM and CPL from `hardware/fab/`. The settings that matter are in hardware/README.md. The owner places the order.
