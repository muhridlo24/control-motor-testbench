# PCB design notes

Tool: KiCad 10. Board: 2 layers, 1.6 mm, through-hole only, 109 × 119 mm, four M3 mounting holes.

Source: [`hardware/kicad/`](../hardware/kicad/). Prints: [`hardware/prints/`](../hardware/prints/).

## Design decisions

- **Controller choice.** The board is laid out for the ESP32 DOIT DevKit V1 (30-pin). The ESP32-C3-DevKitM-1 is a different board (22.86 mm row spacing, 15 pins per row) and is not supported. A Nucleo-G474RE option uses two 1×7 headers beside the ESP32 sockets.
- **Net classes.** `Power` (1.5 mm tracks) for `+12V_IN`, `12V_FUSED`, `BTS_VM`, `GEN_P`, `GEN_LOAD`. `Rail` (0.5 mm) for `+3V3` and `+5V`. `Default` (0.3 mm tracks, 0.2 mm clearance, 0.8/0.3 mm vias) for signals.
- **Ground.** GND copper pours on both layers (0.5 mm clearance, thermal reliefs, islands removed), joined with about 25–35 stitching vias.
- **Antenna.** A rule area at the antenna end of the ESP32 outline blocks copper, tracks and vias on both layers.
- **Routing.** Power on the top layer; the 12 V chain loops around the bulk capacitor `C2`; signals use both layers.
- **Modules.** All modules plug into sockets or headers. The BTS7960 and the motors connect by wire, not through the PCB.

## Checks performed

- ERC: 0 errors.
- DRC with schematic parity: 0 violations, 0 unconnected items, 0 parity issues.
- 3D viewer review; 1:1 paper print to check footprint fit (hole sizes reviewed; fuse clip and `C2` leads left flexible).
- Module pin orders checked against the real modules: BTS7960 logic header and INA219 header (the INA219 header order is VCC, GND, SCL, SDA, VIN−, VIN+).

## Known limitations

- `R1`–`R3` footprints are for small resistors; use external power resistors (see `bom.md`).
- At 109 × 119 mm the board is slightly above the common 100 × 100 mm price tier of low-cost board houses.
- No silkscreen cleanup was done (some duplicate or overlapping labels).
- Not yet fabricated or tested.

## Manufacturing files

Generated from KiCad (File → Fabrication Outputs): Gerbers for `F.Cu`, `B.Cu`, `F.Silkscreen`, `B.Silkscreen`, `F.Mask`, `B.Mask`, `F.Paste`, `B.Paste`, `Edge.Cuts` and a Gerber job file, plus Excellon drill files (PTH and NPTH, millimetres, decimal).

- [`hardware/fab/gerbers/`](../hardware/fab/gerbers/) holds the individual files, so changes show up in diffs.
- [`hardware/fab/motor-generator-testbench-gerbers.zip`](../hardware/fab/motor-generator-testbench-gerbers.zip) is the same set zipped for upload to the board house.

After any board change, re-export both from KiCad so they stay in step, and check them in a Gerber viewer before ordering.

## Prints

| File | What it shows |
|---|---|
| `board-layout.pdf` | Tracks on both layers with the pours hidden; easiest view for following a net |
| `board-layout-1to1-drill.pdf` | Same view with drill holes, for printing at 100 % and checking module footprints on paper |
| `board-copper-gnd-pour.pdf` | Board with the GND pours filled |
