#!/usr/bin/env bash
# Regenerate everything JLCPCB needs from gen_board.py, check it, and zip the gerbers.
#   ./make_fab.sh            -> fab/presence-v0.5-gerbers.zip, fab/bom.csv, fab/cpl.csv
# Fails if KiCad's DRC finds anything beyond the 4 known hole-clearance notes inside the USB-C footprint
# (LCSC's own land pattern, 0.18 mm from the plastic pegs), or any unconnected item.
set -euo pipefail
cd "$(dirname "$0")"
VER=v0.5
python3 gen_board.py
kicad-cli pcb drc --format json --severity-all -o /tmp/presence-drc.json presence-hat.kicad_pcb >/dev/null
python3 - <<'PY'
import json, sys
d = json.load(open("/tmp/presence-drc.json"))
bad = [v for v in d["violations"]
       if not (v["type"] == "hole_clearance" and all("J3" in i["description"] for i in v["items"]))]
unc = d.get("unconnected_items", [])
for v in bad: print("DRC:", v["severity"], v["type"], "|", " / ".join(i["description"] for i in v["items"]))
for u in unc: print("UNCONNECTED:", " / ".join(i["description"] for i in u["items"]))
sys.exit(1 if bad or unc else 0)
PY
out=$(mktemp -d)
kicad-cli pcb export gerbers --layers F.Cu,B.Cu,F.Mask,B.Mask,F.Paste,B.Paste,F.Silkscreen,B.Silkscreen,Edge.Cuts \
  -o "$out/" presence-hat.kicad_pcb >/dev/null
kicad-cli pcb export drill --excellon-separate-th -o "$out/" presence-hat.kicad_pcb >/dev/null
rm -f fab/presence-v*-gerbers.zip
(cd "$out" && zip -q -X "$OLDPWD/fab/presence-$VER-gerbers.zip" ./*)
rm -rf "$out"
echo "fab/presence-$VER-gerbers.zip, fab/bom.csv, fab/cpl.csv"
