# Assembly guide

How to go from a bare board to a wired bench. Everything is through-hole.
Parts are in [bom.md](bom.md), nets in [pinout.md](pinout.md), and the reasons
behind the circuits in [pcb.md](pcb.md).

![Assembled board, 3D render](images/render-3d.png)

## Tools

Soldering iron (a chisel tip helps on the screw terminals and fuse clips),
solder, flush cutters, a multimeter, and a current-limited bench supply for
bring-up.

## Before you solder

1. **Set the I²C address of the generator INA219.** Bridge the A0 pad on the
   module that goes in `INA219_2` (0x41). Leave the other module at its
   default (0x40). Mark the 0x41 module so you can't mix them up later.
2. **Check the board against the 1:1 print.** Print
   [`board-layout-1to1-drill.pdf`](../hardware/prints/board-layout-1to1-drill.pdf)
   at 100 % and confirm the sockets and fuse clips fit, if you haven't
   already.

## Solder order

Go from the lowest parts to the tallest, so the board sits flat on the bench
for each step.

| Step | Parts | Notes |
|---|---|---|
| 1 | `R4`–`R6` (100 Ω), `R7`–`R9` (10 kΩ) | No polarity. `R4`/`R7` belong to channel 1 (`Q1`), `R5`/`R8` to `Q2`, `R6`/`R9` to `Q3`. |
| 2 | `R1`–`R3` pads | Do **not** fit ¼ W resistors here. Solder short leads (≥ 0.5 mm² wire) to the pads for the off-board power resistors. |
| 3 | Test points `TP*` | Or leave the pads bare and probe them directly. |
| 4 | `Q1`–`Q3` (IRLZ44N) | Metal tab towards `R4`–`R9` (left in the top view), printed face towards `R1`–`R3`, as in the 3D render. Keep the tabs from touching: each tab is that channel's drain. |
| 5 | `ESP32_LEFT1`, `ESP32_RIGHT1` (1×15 sockets) | Plug the ESP32 into both sockets while you solder, so the rows end up parallel. Remove it afterwards. |
| 6 | `INA219_1`, `INA219_2` (1×6), `POWER1` (1×4) sockets | |
| 7 | `JBTSLOGIC1` (1×8), `J_ENC1` (1×4) headers | |
| 8 | `JSTM32_A1`, `JSTM32_B1` (1×7) | Only if you will use the Nucleo. |
| 9 | `POWERFUSE1` fuse clips | The clip tabs face outwards so the fuse snaps in between them. |
| 10 | `J_BTSPWR1`, `J_GEN1` screw terminals | Wire openings towards the board edge. |
| 11 | `C2` (470 µF) | **Polarised.** The `+` lead (longer) goes to the pad marked `+`, which is `12V_FUSED`. The stripe on the can is the `−` side. |

Then clean off the flux and check every joint under a light, especially the
fine socket pins next to the wide power tracks.

## Fitting the modules

- **ESP32:** antenna end over the copper keep-out (towards H1–H2), USB
  connector towards the middle of the board. Pin 1 of both sockets is at the
  antenna end. See [pinout.md](pinout.md#esp32-doit-devkit-v1-30-pin-sockets).
- **INA219:** the 0x40 module goes in `INA219_1`, next to `C2` on the bottom
  edge. The 0x41 module goes in `INA219_2`, the 1×6 socket on the top edge (it
  has no silkscreen label; see [pcb.md](pcb.md#known-limitations)). Header
  order is VCC, GND, SCL, SDA, VIN−, VIN+, and the module's pin labels should
  line up with that.
- **DC jack module:** into `POWER1`. Check with a meter that the centre pin
  reaches header pins 1–2 before you plug in an adapter.

## Off-board wiring

```
                 ┌─────────── PCB ───────────┐
 12 V adapter ─► │ POWER1 (DC jack module)   │
                 │                           │
 BTS7960 B+/B− ◄─│ J_BTSPWR1   JBTSLOGIC1    │─► BTS7960 logic header (8 jumpers, by label)
                 │                           │
 encoder ───────►│ J_ENC1                    │
                 │                           │
 generator +/− ─►│ J_GEN1      R1–R3 pads    │─► 3 × 10 Ω power resistors (in free air)
                 └───────────────────────────┘
 BTS7960 M+/M− ─► drive motor          drive motor shaft ═ coupling ═ generator shaft
```

| From | To | Wire |
|---|---|---|
| `J_BTSPWR1` 1 (B+) / 2 (B−) | BTS7960 `B+` / `B−` | ≥ 0.5 mm² (20 AWG), short, twisted |
| BTS7960 `M+` / `M−` | drive motor | ≥ 0.5 mm² |
| `JBTSLOGIC1` 1–8 | BTS7960 logic header, **by label**: RPWM, LPWM, R_EN, L_EN, R_IS, L_IS, VCC, GND | female–female jumpers. The module header is 2×4, so its pin order differs from the PCB's 1×8. |
| `J_ENC1` 1 GND, 2 3V3, 3 A, 4 B | motor encoder | check your motor's colour code |
| `J_GEN1` 1 (`GEN_P`) / 2 (GND) | generator motor terminals | polarity: see below |
| each `R1`–`R3` pad pair | one 10 Ω power resistor | ≥ 0.5 mm²; mount the resistors on a metal bracket or in free air, away from the board and wires |

**Generator polarity.** `INA219_2` cannot take a negative voltage on its
inputs (see [pcb.md](pcb.md#generator-side-ina219-2-0x41-and-the-load-bank)).
Before you connect `J_GEN1`, spin the drive in the direction you will use and
measure the generator's open-circuit voltage. Connect its positive terminal to
`J_GEN1` pin 1.

**Mechanics.** Use a flexible coupling (jaw or bellows type) between the two
shafts, not a rigid one. Small misalignment then won't load the gearbox
bearings. Mount both motors on one rigid plate.

## Next

Go through [bringup.md](bringup.md) before applying 12 V.
