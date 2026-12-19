# mmWave room presence sensors

> **Work in progress: v0.5.** The board is being redesigned around the bare ESP32-C3 chip with a printed antenna (simulated in openEMS, see [hardware/rf/](hardware/rf/)) so JLCPCB can assemble it on its cheaper Economic line. The firmware config already targets the C3; some docs below still describe the v0.4 ESP32-C6 module board. Nothing has been fabricated yet.

One per room: our own all-SMD board (ESP32-C6-MINI-1, assembled by JLCPCB) in a printed case + HLK-LD2450 + HLK-LD2410C-P, ESPHome, native Home Assistant API.
Board, BOM and JLC order settings: [hardware/](hardware/). Order sheet and radar notes: [HARDWARE.md](HARDWARE.md). The LD2450 idea comes from [FeatureNAB/mmWave-Sensor](https://github.com/FeatureNAB/mmWave-Sensor); we added a second radar and our own board.

- **LD2450**: tracks up to 3 people in 2D (x/y in mm) and counts people in up to 3 zones. Loses people who sit still for long.
- **LD2410C**: stationary presence; sees breathing-level motion. Covers the LD2450's blind spot.
- **`Occupied`**: the entity automations should use. On if either radar sees someone, with a 30 s off delay.

## Parts (per room, roughly $25)

| Part | Qty | Approx. |
|---|---|---|
| presence v0.4 board, assembled (JLCPCB, 10 per order) | 1 | about $14.50 with shipping |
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
3. Home Assistant discovers `presence-office`; adopt it with the API key.

## Mounting

- LD2450: wall-mounted at about 1.5–2 m, facing into the room (it sees a 120° fan ahead, up to about 6 m).
- LD2410C: aimed at where people sit or lie (desk, sofa, bed). Tune its gates and timeout in Home Assistant.

## License

Hardware (board, case) is CC BY-NC-SA 4.0, as printed on the board. Firmware configs and scripts may be reused under the same terms.
