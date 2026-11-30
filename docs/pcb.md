# PCB design notes

![Top view of the carrier board](images/render-top.png)

| | |
|---|---|
| Tool | KiCad 10 |
| Board | 2 layers, 1.6 mm FR-4, 109 × 119 mm, through-hole only |
| Mounting | 4 × M3 (3.2 mm holes) at the corners |
| Source | [`hardware/kicad/`](../hardware/kicad/) |
| Schematic | [`hardware/prints/schematic.pdf`](../hardware/prints/schematic.pdf) |
| Fab files | [`hardware/fab/`](../hardware/fab/) (see [fabrication.md](fabrication.md)) |
| Status | Designed and checked; **not fabricated or tested** |

Related: [pinout.md](pinout.md) (every net) · [bom.md](bom.md) ·
[assembly.md](assembly.md) · [bringup.md](bringup.md).

## Board tour

Orientation as in the top view above: mounting hole H1 top left, H2 top
right, H3 bottom left, H4 bottom right.

| Area | What is there |
|---|---|
| Top left | Controller: `ESP32_LEFT1` / `ESP32_RIGHT1` sockets, with the Nucleo headers `JSTM32_A1` (left) and `JSTM32_B1` (right of the ESP32). The dark rectangle above the sockets is the antenna keep-out. |
| Top right | Generator input: `J_GEN1` screw terminal and the `INA219_2` socket (the 1×6 socket along the top edge). |
| Centre right | Load bank: three identical channels in rows, `R4`/`R7` + `Q1` + `R1` (top), `R5`/`R8` + `Q2` + `R2`, `R6`/`R9` + `Q3` + `R3` (bottom). |
| Right edge | `JBTSLOGIC1` (wires to the BTS7960 logic header) and `J_BTSPWR1` (wires to the BTS7960 B+ / B−). |
| Bottom | Power chain, left to right: `POWER1` (DC jack module), `POWERFUSE1`, `C2`, `INA219_1`, `J_BTSPWR1`. |
| Bottom left | `J_ENC1` encoder header. |
| Scattered | Test points `TPGND1`, `TP12V_FUSED1`, `TPBTS_VM1`, `TPGEN_LOAD1`, `TP3V3`, `TP5V1`. |

![KiCad PCB editor, both copper layers and pours](images/pcb-editor.png)

## How each circuit works

### Power path

```
POWER1 (+12V_IN) ─► POWERFUSE1 3 A ─► 12V_FUSED ─┬─► INA219_1 VIN+ ─► VIN− = BTS_VM ─► J_BTSPWR1 ─► BTS7960 B+
                                                 └─ C2 470 µF to GND
```

- The fuse protects the adapter and wiring from a stalled motor or a wiring
  short. 3 A matches the INA219 range (below) and the `Power` track width.
- `C2` sits right after the fuse and supplies the PWM current pulses the
  BTS7960 draws, so the adapter and the long jack wires see a smoother current.
- Drive current returns from BTS7960 B− through `J_BTSPWR1` pin 2 to the board
  GND and back to the jack.
- `+5V` comes from outside the board (ESP32 USB, or a supply on the Nucleo).
  The ESP32's VIN pin and its on-module regulator make `+3V3`, which feeds the
  INA219s and the encoder. There is no regulator on this PCB.

### Drive-side measurement (INA219 #1, 0x40)

`INA219_1` is a high-side shunt between `12V_FUSED` and `BTS_VM`, so it reads
the H-bridge supply voltage `V` and supply current `A`. Their product is the
electrical input power to the drive. This is **supply** current, not motor
current: with PWM duty d < 1 the motor current is roughly A / d. If the motor
regenerates (braking or a fast speed drop), `A` goes negative and the energy
goes into `C2`, because the adapter cannot take current back.

With the 0.1 Ω shunt and the INA219's ±320 mV shunt range, full scale is
±3.2 A, just above the 3 A fuse.

### Generator side (INA219 #2, 0x41, and the load bank)

```
J_GEN1 pin 1 = GEN_P ─► INA219_2 VIN+ ─► VIN− = GEN_LOAD ─┬─ R1 10 Ω ─ DRAIN1 ─ Q1 ─ GND
                                                          ├─ R2 10 Ω ─ DRAIN2 ─ Q2 ─ GND
                                                          └─ R3 10 Ω ─ DRAIN3 ─ Q3 ─ GND
```

- Each channel is a low-side switch: the IRLZ44N connects its 10 Ω resistor to
  GND when its gate is high. With n channels on, the load is 10 / n Ω.
- `INA219_2` reads the generator current `Ig` and the voltage at `GEN_LOAD`.
  With all loads off (L = 0) no current flows, so the bus voltage is the
  generator's open-circuit EMF. That gives you the back-EMF constant directly
  from EMF / speed.
- **The generator side works in one direction only.** If the shaft turns the
  other way, `GEN_P` goes negative. The INA219 inputs are rated for −0.3 V
  minimum, and the MOSFET body diodes start conducting. Run the drive in the
  direction that makes `GEN_P` positive (check with a meter first; see
  [bringup.md](bringup.md)).

### Load gate drive

```
GPIO 18/19/23 (LOADn) ─ 100 Ω (R4–R6) ─ GATEn ─┬─ IRLZ44N gate
                                               └─ 10 kΩ (R7–R9) to GND
```

- The 100 Ω resistor limits the gate-charging current pulse from the GPIO and
  damps ringing on the gate trace.
- The 10 kΩ pull-down keeps every load off while the ESP32 is in reset or
  booting, when the GPIOs float.
- The IRLZ44N is a logic-level MOSFET (threshold 1–2 V). Its datasheet
  specifies on-resistance at 4 V and above, not at 3.3 V. At the currents here
  (about 1 A per channel at 10 V) the extra on-resistance at 3.3 V still means
  only a fraction of a watt, so no heatsink is needed. The TO-220 tab is the
  drain: keep the three tabs from touching each other.

### Motor driver connection

The BTS7960 module is not on the PCB. `JBTSLOGIC1` (1×8) and `J_BTSPWR1`
(screw terminal) are wired to it, and the motor connects to the module's
M+ / M− terminals. `R_EN` and `L_EN` are tied together on the `EN` net (GPIO
27), so one pin enables the bridge. The module's current-sense outputs
`R_IS` / `L_IS` are not connected; the INA219 does that job.

The module's logic `VCC` is wired to `+5V`. On most HW-039 boards the inputs go
through a 74HC-series buffer powered from `VCC`. At 5 V, that buffer's
guaranteed input-high level (3.5 V) is above the ESP32's 3.3 V output. It
usually works anyway, but if PWM or enable behaves erratically, power the
module's `VCC` from `+3V3` (`TP3V3`) instead.

### Encoder and I²C

- `J_ENC1` powers the encoder from `+3V3`, so the A/B outputs stay at levels
  the ESP32 accepts. Most Hall encoders on these motors run at 3.3–5 V; check
  yours.
- Both INA219 modules share SDA (GPIO 21) and SCL (GPIO 22). Each module has
  its own pull-up resistors, so with two fitted the bus has two pull-ups in
  parallel. That is fine at 100–400 kHz.

### ESP32 pin choice

None of the GPIOs used (18, 19, 21, 22, 23, 25, 26, 27, 32, 33) is an ESP32
strapping pin (0, 2, 5, 12, 15), so the board cannot stop the ESP32 from
booting. GPIOs 34–39 (input-only) are not used.

## Design decisions

- **Controller choice.** The board is laid out for the ESP32 DOIT DevKit V1
  (30-pin, 25.4 mm row spacing). The ESP32-C3-DevKitM-1 is a different board
  (22.86 mm row spacing) and is not supported. The Nucleo-G474RE option uses
  two 1×7 headers and jumper wires; fit only one controller at a time.
- **Net classes.**

  | Class | Track | Clearance | Nets |
  |---|---|---|---|
  | `Power` | 1.5 mm | 0.3 mm | `+12V_IN`, `12V_FUSED`, `BTS_VM`, `GEN_P`, `GEN_LOAD` |
  | `Rail` | 0.5 mm | 0.3 mm | `+3V3`, `+5V` |
  | `Default` | 0.3 mm | 0.2 mm | signals; vias 0.8 mm pad / 0.3 mm drill |

  The IPC-2221 estimate for outer-layer 1 oz copper is about 3.2 A for a 1.5 mm
  track and 1.4 A for 0.5 mm, both at a 10 °C temperature rise. That covers
  the 3 A fuse and the logic rails.
- **Ground.** GND pours on both layers (0.5 mm clearance, thermal reliefs,
  islands removed), joined by 72 stitching vias. Every via on the board is a
  GND via; signals change layer at through-hole pads.
- **Antenna.** A rule area at the antenna end of the ESP32 blocks copper,
  tracks and vias on both layers, so the PCB antenna is not detuned.
- **Routing.** Power runs on the top layer. The 12 V chain runs along the
  bottom edge past `C2`. Signals use both layers.
- **Modules.** Everything plugs into sockets or headers, so a damaged module
  is a swap, not a rework.

## Checks performed

Re-run on 2026-11-30 with `kicad-cli` on the committed files:

- **ERC:** 0 errors, 1 warning. The warning (`same_local_global_label`) is a
  local `GND` label with the same name as the GND power symbol. It connects
  the same net and is harmless.
- **DRC with schematic parity:** 0 violations, 0 unconnected pads, 0 footprint
  errors, 0 parity issues.

Also checked by hand during design:

- 3D viewer review, and a 1:1 paper print to check footprint fit (hole sizes
  reviewed; fuse clip and `C2` leads left flexible).
- Module pin orders checked against the real modules: BTS7960 logic header,
  and INA219 header (VCC, GND, SCL, SDA, VIN−, VIN+).
- Load channels traced pad by pad: `R4`–`R6` are the 100 Ω gate resistors
  (`LOADn` → `GATEn`), `R7`–`R9` the 10 kΩ pull-downs, `R1`–`R3` the 10 Ω
  loads, and `Q1`–`Q3` are G-D-S as the IRLZ44N.

## Known limitations

- **`R1`–`R3` footprints are for ¼ W axial resistors.** The loads dissipate
  up to V²/10 W each. Use external power resistors (see [bom.md](bom.md)).
- **Generator polarity.** Reverse rotation drives the `INA219_2` inputs below
  their −0.3 V limit (see above).
- **Silkscreen.**
  - The `INA219_2` reference is placed outside the board outline, so the
    generator INA219 socket (top edge) has no label on the fabricated board.
  - `J_GEN1` shows its value (`Screw_Terminal_01x02`) instead of a useful
    label.
  - Some reference/value texts overlap.
  - There is no pin-1 or polarity text for the modules, and nothing on the
    bottom layer.
- **Schematic values are generic** (`R`, `C_Polarized`, `Q_NMOS_GDS`), so a
  BOM exported from KiCad lists no part values. [bom.md](bom.md) is the
  reference.
- **Size.** At 109 × 119 mm the board is just above the 100 × 100 mm price
  tier of low-cost board houses.
- **No on-board 5 V supply.** The logic is powered from USB or a separate
  5 V source.

## Ideas for revision B

- Screw terminals (or larger pads with strain relief) for off-board power
  resistors, instead of the ¼ W axial footprints.
- Protect `INA219_2` against reverse generator voltage, for example with a
  Schottky clamp from `GEN_P` to GND, or by rectifying the generator output.
- A buck regulator from 12 V to 5 V, so the bench runs without USB power.
- Fix the silkscreen: move `INA219_2` onto the board, label `J_GEN1` as
  `GEN + / −`, add module orientation outlines and a board name/revision.
- Fill in schematic values and manufacturer part numbers.
- Bring BTS7960 `R_IS` / `L_IS` to ADC pins as a second current measurement.
- Shrink to 100 × 100 mm if the layout allows.

## Regenerating the outputs

From the repository root, with KiCad 10's `kicad-cli` on the PATH:

```bash
P=hardware/kicad/motor-generator-testbench
kicad-cli sch erc --severity-all "$P.kicad_sch"
kicad-cli pcb drc --schematic-parity "$P.kicad_pcb"
kicad-cli sch export pdf -o hardware/prints/schematic.pdf "$P.kicad_sch"
kicad-cli pcb render --side top --quality high --width 1600 --height 1600 -o docs/images/render-top.png "$P.kicad_pcb"
kicad-cli pcb render --side bottom --quality high --width 1600 --height 1600 -o docs/images/render-bottom.png "$P.kicad_pcb"
```

Gerbers and drill files: see [fabrication.md](fabrication.md).

## Prints

All in [`hardware/prints/`](../hardware/prints/).

| File | What it shows |
|---|---|
| `schematic.pdf` | Full schematic |
| `board-layout.pdf` | Tracks on both layers with the pours hidden; the easiest view for following a net |
| `board-layout-1to1-drill.pdf` | The same view with drill holes, for printing at 100 % and checking module footprints on paper |
| `board-copper-gnd-pour.pdf` | Board with the GND pours filled |

Bottom side (no components, no silkscreen):

![Bottom view](images/render-bottom.png)
