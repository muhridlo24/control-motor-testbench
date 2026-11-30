# Pinout and net map

For what each circuit does, see [pcb.md](pcb.md#how-each-circuit-works). The full schematic is [`hardware/prints/schematic.pdf`](../hardware/prints/schematic.pdf).

Reference designators match the KiCad schematic.

## ESP32 DOIT DevKit V1 (30-pin) sockets

Rows are 25.4 mm apart (module about 28.5 × 51.4 mm). **Pin 1 of each socket is at the antenna end** (the end next to the copper keep-out, towards H1–H2), so pin 15 (VIN / 3V3) is at the USB end. Fit the ESP32 with its antenna over the keep-out and the USB connector towards the middle of the board. Unused pins carry no-connect flags.

Counted from the antenna end, the DOIT DevKit V1 pins are:

- Left row: EN, VP, VN, D34, D35, D32, D33, D25, D26, D27, D14, D12, D13, GND, VIN.
- Right row: D23, D22, TX0, RX0, D21, D19, D18, D5, TX2, RX2, D4, D2, D15, GND, 3V3.

These match the table below.

| `ESP32_LEFT1` pin | Net | `ESP32_RIGHT1` pin | Net |
|---|---|---|---|
| 6 | `ENC_A` (GPIO32) | 1 | `LOAD3` (GPIO23) |
| 7 | `ENC_B` (GPIO33) | 2 | `SCL` (GPIO22) |
| 8 | `RPWM` (GPIO25) | 5 | `SDA` (GPIO21) |
| 9 | `LPWM` (GPIO26) | 6 | `LOAD2` (GPIO19) |
| 10 | `EN` (GPIO27) | 7 | `LOAD1` (GPIO18) |
| 14 | GND | 14 | GND |
| 15 | +5V (VIN) | 15 | +3V3 |

The ESP32's own "EN" (reset) pin is not used. The `EN` net is the BTS7960 enable line.

## Nucleo-G474RE alternative

Use one controller at a time, with female–male jumper wires.

| `JSTM32_A1` | Net | Nucleo pin | `JSTM32_B1` | Net | Nucleo pin |
|---|---|---|---|---|---|
| 1 | `ENC_A` | PA0 / A0 | 1 | `LOAD3` | PB10 / D6 |
| 2 | `ENC_B` | PA1 / A1 | 2 | `SCL` | PB8 / D15 |
| 3 | `RPWM` | PA8 / D7 | 3 | `SDA` | PB9 / D14 |
| 4 | `LPWM` | PA9 / D8 | 4 | `LOAD2` | PB4 / D5 |
| 5 | `EN` | PA10 / D2 | 5 | `LOAD1` | PB5 / D4 |
| 6 | GND | GND | 6 | GND | GND |
| 7 | +5V | 5V | 7 | +3V3 | 3V3 |

## BTS7960 module (HW-039)

Logic header (`JBTSLOGIC1`, 1×8 on the PCB; the module has a 2×4 header, wire by label):

| Pin | Signal | Net |
|---|---|---|
| 1 | RPWM | `RPWM` |
| 2 | LPWM | `LPWM` |
| 3 | R_EN | `EN` |
| 4 | L_EN | `EN` |
| 5 | R_IS | not connected |
| 6 | L_IS | not connected |
| 7 | VCC | +5V |
| 8 | GND | GND |

Power (`J_BTSPWR1`): 1 = B+ (`BTS_VM`), 2 = B− (GND). The motor connects to M+ / M− on the module itself, not to the PCB.

## INA219 modules

Header order, verified against the module silkscreen: **VCC, GND, SCL, SDA, VIN−, VIN+**.

| Pin | `INA219_1` (drive, 0x40) | `INA219_2` (generator, 0x41) |
|---|---|---|
| 1 VCC | +3V3 | +3V3 |
| 2 GND | GND | GND |
| 3 SCL | `SCL` | `SCL` |
| 4 SDA | `SDA` | `SDA` |
| 5 VIN− | `BTS_VM` | `GEN_LOAD` |
| 6 VIN+ | `12V_FUSED` | `GEN_P` |

Current flows from VIN+ to VIN−. Set the I²C address with the module's A0/A1 solder pads (0x41: bridge A0 on the second module only).

## Power path

`POWER1` (DC jack module, 1×4): pins 1–2 = `+12V_IN`, pins 3–4 = GND → `POWERFUSE1` (3 A) → `12V_FUSED` → `INA219_1` → `BTS_VM` → `J_BTSPWR1`. `C2` (470 µF) sits on `12V_FUSED`.

## Generator side

`J_GEN1`: 1 = `GEN_P`, 2 = GND. The generator output passes through `INA219_2` to `GEN_LOAD`.

Each load channel n = 1..3: `GEN_LOAD` → R(n) 10 Ω → `DRAINn` → IRLZ44N drain; source to GND; gate `GATEn`. `LOADn` (GPIO) → 100 Ω → `GATEn`; 10 kΩ pull-down from `GATEn` to GND.

IRLZ44N (TO-220): pin 1 = Gate, 2 = Drain, 3 = Source; the metal tab is the drain.

## Encoder header

`J_ENC1`: 1 = GND, 2 = +3V3, 3 = `ENC_A`, 4 = `ENC_B`.

## Test points

`TPGND1`, `TPGEN_LOAD1`, `TPBTS_VM1`, `TP12V_FUSED1`, `TP3V3`, `TP5V1`.
