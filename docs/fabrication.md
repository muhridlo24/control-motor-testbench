# Fabrication

How to order the bare PCB and how to regenerate the files.

## What to upload

Upload [`hardware/fab/motor-generator-testbench-gerbers.zip`](../hardware/fab/motor-generator-testbench-gerbers.zip).
It holds the same files as [`hardware/fab/gerbers/`](../hardware/fab/gerbers/):

| File | Layer |
|---|---|
| `*-F_Cu.gbr`, `*-B_Cu.gbr` | top / bottom copper |
| `*-F_Mask.gbr`, `*-B_Mask.gbr` | solder mask |
| `*-F_Silkscreen.gbr`, `*-B_Silkscreen.gbr` | silkscreen (the bottom one is empty) |
| `*-F_Paste.gbr`, `*-B_Paste.gbr` | paste (empty: through-hole board, no stencil needed) |
| `*-Edge_Cuts.gbr` | board outline, 109 × 119 mm |
| `*-PTH.drl`, `*-NPTH.drl` | plated and non-plated drill files (Excellon, mm) |
| `*-job.gbrjob` | Gerber job file (stack-up and layer list) |

## Order settings

These are the usual options on low-cost board-house order forms:

| Option | Value |
|---|---|
| Layers | 2 |
| Dimensions | 109 × 119 mm |
| Thickness | 1.6 mm |
| Copper | 1 oz (35 µm) outer layers. The `Power` tracks are sized for this. |
| Min track / spacing | 0.3 mm / 0.2 mm (well within standard capability) |
| Min hole | 0.3 mm (vias) |
| Surface finish | HASL (lead-free if you prefer) |
| Solder mask / silkscreen | any colours; green / white is cheapest |
| Stencil | not needed |
| Assembly | not needed (through-hole, hand-soldered) |

The board is just over 100 × 100 mm, so many board houses charge their next
price tier. If the price jump matters, see "Ideas for revision B" in
[pcb.md](pcb.md#ideas-for-revision-b).

## Before you press order

- Open the zip in a Gerber viewer (KiCad's GerbView, or the board house's
  online viewer) and check that:
  - the outline is one closed rectangle;
  - both copper layers show the GND pours;
  - the drill holes line up with the pads.
- Check that the `INA219_2` label, which sits outside the board outline, was
  not turned into a separate item by the board house's tooling. It is just
  silkscreen and will usually be clipped.
- Make sure the files match the board you mean to order. They were exported
  from the committed `.kicad_pcb`; if you edited the board, re-export first.

## Regenerating

**KiCad GUI.** PCB Editor → File → Fabrication Outputs → Gerbers, with output
folder `hardware/fab/gerbers/`. Then click Generate Drill Files: Excellon,
millimetres, decimal format, separate PTH and NPTH files.

**Command line** (KiCad 10), from the repository root:

```bash
P=hardware/kicad/motor-generator-testbench.kicad_pcb
OUT=hardware/fab/gerbers/
kicad-cli pcb export gerbers --board-plot-params -o "$OUT" "$P"
kicad-cli pcb export drill --format excellon --drill-origin absolute \
  --excellon-units mm --excellon-separate-th -o "$OUT" "$P"
(cd "$OUT" && zip -j ../motor-generator-testbench-gerbers.zip *)
```

`--board-plot-params` reuses the layer selection saved in the board file, so
the command-line output matches the GUI's. Commit the loose files and the zip
together, so they never disagree.
