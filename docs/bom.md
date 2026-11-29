# Bill of materials

| Ref | Qty | Part | Footprint / note |
|---|---|---|---|
| — | 1 | ESP32 DOIT DevKit V1, 30-pin | two 1×15 female sockets, 2.54 mm |
| — | 1 | BTS7960 module (HW-039) | wired by jumpers from `JBTSLOGIC1` and `J_BTSPWR1` |
| — | 2 | INA219 module (0.1 Ω shunt) | 1×6 female sockets (`INA219_1`, `INA219_2`) |
| — | 2 | JGA25 gear motor | one with encoder; coupled shaft-to-shaft |
| `Q1`–`Q3` | 3 | IRLZ44N N-MOSFET | TO-220-3 vertical |
| `R1`–`R3` | 3 | 10 Ω power resistor, **≥ 5 W** | see note below |
| `R4`–`R6` | 3 | 100 Ω, ¼ W | axial, 10.16 mm pitch |
| `R7`–`R9` | 3 | 10 kΩ, ¼ W | axial, 10.16 mm pitch |
| `C2` | 1 | 470 µF electrolytic | radial, D10 mm, 5 mm pitch; choose a voltage rating well above 12 V |
| `POWERFUSE1` | 1 | 5×20 mm fuse clip + 3 A fuse | inline clip footprint |
| `POWER1` | 1 | DC-005 jack module with 4-pin header | 1×4 female socket on the PCB |
| `J_BTSPWR1`, `J_GEN1` | 2 | 2-pin screw terminal, 5.08 mm | |
| `JBTSLOGIC1` | 1 | 1×8 pin header | |
| `J_ENC1` | 1 | 1×4 pin header | |
| `JSTM32_A1`, `JSTM32_B1` | 2 | 1×7 pin header | only needed for the Nucleo option |
| `TP*` | 6 | test points | 1.5 mm pads |
| `H1`–`H4` | 4 | M3 mounting holes | 3.2 mm |
| — | 1 | 12 V DC adapter, centre-positive | check polarity before use |

## Note on `R1`–`R3`

The PCB footprints for `R1`–`R3` are small axial pads (10.16 mm pitch). The loads can dissipate V²/10 W each, which is far above ¼ W. Use power resistors (≥ 5 W), mount them off the board, and connect them to the pads with short wires, or change the footprints to screw terminals in the next board revision.

## Sourcing

Add supplier links and prices here as you order.
