# Hardware

![Top view](../docs/images/render-top.png)

| Folder | Contents |
| --- | --- |
| [`kicad/`](kicad/) | KiCad 10 project: `motor-generator-testbench.kicad_pro`, `.kicad_sch`, `.kicad_pcb` |
| [`fab/`](fab/) | Gerber and drill files, loose in `gerbers/` and zipped for the board house |
| [`prints/`](prints/) | [Schematic PDF](prints/schematic.pdf) and layout prints, including a 1:1 print for checking footprints |

Status: designed. ERC 0 errors (1 harmless warning), DRC 0 violations, 0
schematic parity issues. **Not fabricated or tested.**

| Doc | For |
| --- | --- |
| [pcb.md](../docs/pcb.md) | How each circuit works, design decisions, checks, limitations, rev B ideas |
| [pinout.md](../docs/pinout.md) | Every net and header |
| [bom.md](../docs/bom.md) | Parts list and power-resistor sizing |
| [fabrication.md](../docs/fabrication.md) | Ordering the PCB, regenerating Gerbers |
| [assembly.md](../docs/assembly.md) | Solder order, module orientation, off-board wiring |
| [bringup.md](../docs/bringup.md) | First power-on checklist |

Licensed under the CERN Open Hardware Licence Version 2 – Permissive
(CERN-OHL-P-2.0); see [LICENSE](LICENSE).
