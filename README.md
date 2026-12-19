# mmWave room presence sensors

One per room: our own all-SMD board (bare ESP32-C3 with a printed antenna, assembled by JLCPCB) in a printed case, plus an HLK-LD2450 and an HLK-LD2410C-P. Runs ESPHome with Home Assistant's native API.

> **Status: v0.5 is designed, simulated (openEMS) and DRC-clean, but not fabricated yet.** The first build is a test build. See [hardware/README.md](hardware/README.md#first-build-what-to-check).

![board](hardware/render/v0.5-iso.png)

Board, RF simulation, BOM and JLC order settings: [hardware/](hardware/). Radar notes and the order sheet: [HARDWARE.md](HARDWARE.md). The LD2450 idea comes from [FeatureNAB/mmWave-Sensor](https://github.com/FeatureNAB/mmWave-Sensor); we added a second radar and our own board.

- **LD2450**: tracks up to 3 people in 2D (x/y in mm) and counts people in up to 3 zones. Loses people who sit still for long.
- **LD2410C**: stationary presence; sees breathing-level motion. Covers the LD2450's blind spot.
- **`Occupied`**: the entity automations should use. On if either radar sees someone, with a 30 s off delay.

## Parts (per room, roughly $20)

| Part | Qty | Approx. |
|---|---|---|
| presence v0.5 board, assembled (JLCPCB Economic, 10 per order) | 1 | about $8–10 with shipping ($74.91 for 10 before shipping, quoted) |
| Printed case (shell + back plate, `hardware/case/`) | 1 | about 15 g of PLA or PETG |
| HLK-LD2450 (plugs in) | 1 | about $5 |
| HLK-LD2410C-P, the version with pins (plugs in) | 1 | about $5.50 |
| USB-C 5 V supply | 1 | – |

Rooms: office, bedroom, living, kitchen, bathroom.

## Wiring

None: both radars plug into the board. The pin map is in the header of [presence-common.yaml](presence-common.yaml) and in [hardware/README.md](hardware/README.md).

## Flashing

1. `cp secrets.yaml.example secrets.yaml` and fill it in (gitignored).
2. First flash over the board's USB-C: `esphome run presence-office.yaml`. Later updates go over the air.
   To check the configs without a board: `esphome config presence-office.yaml` (CI does this for every room).
3. Home Assistant discovers `presence-office`; adopt it with the API key.

## Mounting

- LD2450: wall-mounted at about 1.5–2 m, facing into the room (it sees a 120° fan ahead, up to about 6 m).
- LD2410C: aimed at where people sit or lie (desk, sofa, bed). Tune its gates and timeout in Home Assistant.

## License

Hardware (board, case) is CC BY-NC-SA 4.0, as printed on the board. Firmware configs and scripts may be reused under the same terms.
