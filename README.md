# Motor–Generator Test Bench

![Carrier PCB, 3D render](docs/images/render-3d.png)

A small, low-cost bench for learning DC-motor control and studying
electromechanical energy conversion. A gear motor driven by an H-bridge is
coupled shaft-to-shaft to a second gear motor that works as a generator. Three
switchable 10 Ω resistors load the generator in steps, so the drive sees a
load disturbance you control. Two INA219 sensors measure electrical power on
the drive side and the generator side.

The repository has three parts that share one data format:

| Part | What it is | State |
| --- | --- | --- |
| [`hardware/`](hardware/) | KiCad 10 carrier PCB for an ESP32 (or Nucleo-G474RE), BTS7960, 2 × INA219 and the switched loads | Designed, DRC clean, **not fabricated** |
| [`simulator/`](simulator/) | Browser-based bench simulator: physics model, 200 Hz control loop, PI / Kalman / LQR design, run database, digital-twin fit | Working, tested |
| [`firmware/`](firmware/) | ESP32 firmware for the real bench | **Not written yet** |

> **Status (Nov 2026):** the PCB passes DRC and schematic parity in KiCad but
> has not been fabricated or powered. No firmware has run on the hardware and
> there are no measured results. Every number in this repository comes from
> the simulator, not from the real bench.

## How the parts fit together

```
            ┌──────────── simulator/ ────────────┐
            │ plant model ─► 200 Hz loop ─► run DB│──► CSV  ms,u,omega,V,A,Ig,L
            └─────────────────▲──────────────────┘          │
                              │ import CSV, fit twin        ▼
            ┌──────────── real bench ─────────────┐   analysis scripts
            │ firmware/ on ESP32 + hardware/ PCB  │──► (same CSV)
            └─────────────────────────────────────┘
```

The simulator writes runs in the format the firmware will log, one row per
5 ms control tick:

| Column | Meaning | Real-bench source |
| --- | --- | --- |
| `ms` | time since run start (ms) | ESP32 `millis()` |
| `u` | drive command, −1 … 1 | PWM duty on RPWM / LPWM |
| `omega` | output-shaft speed (rad/s) | encoder A/B (GPIO 32 / 33) |
| `V`, `A` | drive bus voltage and current | INA219 #1 (0x40) |
| `Ig` | generator current | INA219 #2 (0x41) |
| `L` | number of load resistors switched on, 0–3 | load gates (GPIO 18 / 19 / 23) |

So you can design and test controllers on the simulator now, then import real
runs into the same database later, fit the model to them (Digital twin tab)
and compare.

## The hardware

```
 12 V adapter ── DC jack ── 3 A fuse ──┬── INA219 #1 (0x40) ── BTS7960 B+/B−
                                       │                          │
                                  470 µF cap                  M+/M− ──► drive motor (encoder)
                                                                              │ shaft coupling
                                       generator ◄────────────────────────────┘
                                             │
                          INA219 #2 (0x41) ──┴── 3 × (10 Ω + IRLZ44N) switchable loads

 ESP32 (or Nucleo-G474RE) ── PWM/EN ► BTS7960 · I²C ► both INA219 · GPIO ► 3 load gates · encoder A/B ◄ motor
```

| Block | Part |
| --- | --- |
| Controller | ESP32 DOIT DevKit V1 (30-pin); Nucleo-G474RE through alternate headers (one controller at a time) |
| Motor driver | BTS7960 module (HW-039) |
| Sensing | 2 × INA219 module (0.1 Ω shunt), 0x40 drive, 0x41 generator |
| Motor / generator | 2 × JGA25 gear motor, encoder on the drive motor |
| Generator loads | 3 × 10 Ω power resistor, each switched by an IRLZ44N low-side MOSFET |
| Protection | 3 A 5 × 20 mm fuse, 470 µF bulk capacitor |

The board is 2-layer, through-hole only, 109 × 119 mm. Every module plugs into
sockets or headers, so there is no SMD soldering. The
[schematic](hardware/prints/schematic.pdf) is in `hardware/prints/`.

Hardware docs, in the order you need them:

1. [docs/pcb.md](docs/pcb.md): how each circuit works, design decisions,
   checks, known limitations, ideas for revision B
2. [docs/pinout.md](docs/pinout.md): every net and header
3. [docs/bom.md](docs/bom.md): parts, power-resistor sizing
4. [docs/fabrication.md](docs/fabrication.md): ordering the PCB, regenerating
   Gerbers
5. [docs/assembly.md](docs/assembly.md): solder order, module orientation,
   off-board wiring
6. [docs/bringup.md](docs/bringup.md): first power-on checklist

Two things to know before building:

- The generator side works in **one rotation direction only**. Reverse
  rotation puts a negative voltage on `INA219_2`.
- The 10 Ω loads must be **off-board power resistors**.

Both are explained in [pcb.md](docs/pcb.md#known-limitations).

ESP32 pins used by the firmware:

| Function | GPIO |
| --- | --- |
| BTS7960 RPWM / LPWM | 25 / 26 |
| BTS7960 R_EN + L_EN (tied) | 27 |
| Encoder A / B | 32 / 33 |
| Load gates 1 / 2 / 3 | 18 / 19 / 23 |
| I²C SDA / SCL | 21 / 22 |

## The simulator

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r simulator/requirements.txt
python simulator/run.py            # opens http://127.0.0.1:5000
python -m pytest simulator/tests   # checks against the numbers in the guide
```

Tabs: live bench, scripted experiments with a metrics table, controller design
(model fit, PI by pole placement, Kalman filter, LQR with integral action,
C++ constants for the firmware), run database with CSV import/export, digital
twin, and a "mystery bench" with hidden parameters for practising system
identification. Details in [simulator/README.md](simulator/README.md).

Results with the default parameters (load step 0 → 3 resistors at 10 rad/s):

| Controller | Speed dip | Recovery to ±2 % |
| --- | --- | --- |
| PI, raw encoder speed | 14.1 % | 0.325 s |
| PI, Kalman speed | 15.3 % | 0.36 s |
| LQR + Kalman load feedforward | 7.7 % | 0.095 s |

> **Simulator parameters vs the built hardware.** The simulator's default
> plant is a placeholder for a 12 V **JGB37-520 1:30** pair (1,320 encoder
> counts per output turn). The PCB is built around **JGA25** motors. The model
> structure is the same, but R, Ke, J, friction, gear ratio and CPR will
> differ. Once real runs exist, fit them in the Digital twin tab and set `CPR`
> to 4 × encoder PPR × gear ratio for your motor. Until then, treat the table
> above as a property of the placeholder model, not a prediction for the
> JGA25 bench.

## Repository layout

```
.
├── README.md                this file
├── LICENSE                  MIT (software); hardware/LICENSE is CERN-OHL-P-2.0
├── docs/
│   ├── P1_Bench_Simulator_Explained.pdf   21-page guide to the simulator and controllers
│   ├── pcb.md               how the board works, design decisions, checks, limitations
│   ├── pinout.md            net map, header pinouts, module pin orders
│   ├── bom.md               bill of materials, power-resistor sizing
│   ├── fabrication.md       ordering the PCB, regenerating Gerbers
│   ├── assembly.md          solder order, orientation, off-board wiring
│   ├── bringup.md           power-on checklist
│   └── images/              renders and screenshots
├── hardware/
│   ├── kicad/               KiCad 10 project (schematic + board)
│   ├── fab/                 Gerbers + drill files, and the same set zipped for the board house
│   └── prints/              schematic PDF and layout prints (incl. a 1:1 print for footprint checks)
├── simulator/
│   ├── run.py               start the web app
│   ├── benchsim/            physics, control loop, design, metrics, twin, SQLite, Flask API
│   ├── static/              browser UI
│   ├── analysis/            simulate(controller, load_profile) API for your own scripts
│   └── tests/
└── firmware/                ESP32 firmware (planned; see firmware/README.md)
```

## Documentation

| Read this | For |
| --- | --- |
| [docs/P1_Bench_Simulator_Explained.pdf](docs/P1_Bench_Simulator_Explained.pdf) | Motor/generator physics, simulation clocking, model identification, PI, Kalman filter, LQR with feedforward, sensorless load estimation, energy, digital twin; exercises and glossary |
| [simulator/README.md](simulator/README.md) | Running and using the simulator, its tabs, model notes |
| [docs/pcb.md](docs/pcb.md) | How each circuit works and why the board is laid out the way it is |
| [docs/pinout.md](docs/pinout.md) | Wiring every module, ESP32 and Nucleo mappings |
| [docs/bom.md](docs/bom.md) | What to buy |
| [docs/fabrication.md](docs/fabrication.md) | Ordering the PCB |
| [docs/assembly.md](docs/assembly.md) | Building and wiring the bench |
| [docs/bringup.md](docs/bringup.md) | First power-on, step by step |

## Safety

- Each 10 Ω load dissipates V²/10 W (about 3.6 W at 6 V, 10 W at 10 V). Use
  power resistors rated for the test voltage and mount them off the board in
  free air; the PCB footprints for `R1`–`R3` are small axial pads.
- Do not connect ESP32 USB and an external 5 V source at the same time without
  checking the supply path.
- Check the DC jack and adapter polarity before the first power-on, and use a
  current-limited supply for the first run.

## Roadmap

- [x] Simulator with PI, Kalman and LQR design, run database, digital twin
- [x] PCB design (DRC and schematic parity clean)
- [ ] Fabricate and assemble the PCB
- [ ] Complete the bring-up checklist
- [ ] Firmware: 200 Hz loop, CSV logging in the simulator's format
- [ ] Identify the real JGA25 pair and fit the digital twin to it
- [ ] Run the simulator-designed PI and LQR on the hardware and compare
- [ ] Model predictive control (planned)

## License

| What | Licence |
| --- | --- |
| Software: `simulator/`, `firmware/`, the simulator guide | [MIT](LICENSE) |
| Hardware: `hardware/` (KiCad sources, Gerbers, prints) and the hardware docs (`docs/pcb.md`, `pinout.md`, `bom.md`, `fabrication.md`, `assembly.md`, `bringup.md`, `images/`) | [CERN-OHL-P-2.0](hardware/LICENSE) |

Copyright © 2026 Muhammad Ridlo.
