# P1 Bench Simulator

Part of the [motor–generator test bench](../README.md). A local web app for
learning control on the bench before the hardware is built: two coupled gear
motors (drive + generator; default parameters are a JGB37-520 placeholder, see
[Model notes](#model-notes)), 0–3
switchable 10 Ω resistors as the load, a 200 Hz control loop and a 1,320-count
encoder. Every run is stored in SQLite (`bench.db`) and exports in the firmware
CSV format (`ms,u,omega,V,A,Ig,L`), so your analysis scripts work unchanged on
real data later.

## Run it

Windows (PowerShell, from the repository root):

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r simulator/requirements.txt
python simulator/run.py
```

Linux / macOS / WSL: same, with `source .venv/bin/activate`. Runs are stored in
`simulator/bench.db` unless you pass `--db`.

The browser opens at <http://127.0.0.1:5000>. Options: `--port 5001`,
`--db other.db`, `--no-browser`. Charts load Chart.js from a CDN, so the first
load needs internet.

Run the tests with `python -m pytest simulator/tests`.

## Documentation

[`docs/P1_Bench_Simulator_Explained.pdf`](../docs/P1_Bench_Simulator_Explained.pdf)
is a 21-page guide to how the simulator and the closed-loop controllers work:
the motor/generator physics, how the simulation is clocked, open vs closed loop,
model identification, PI by pole placement, the Kalman filter, LQR with
feedforward, the controller comparison, sensorless load measurement, energy,
the digital twin and the software architecture, with exercises and a glossary.
Every figure and number in it comes from running this simulator with its
default parameters.

Key results with the default (placeholder) parameters (load step 0 → 3 resistors at 10 rad/s):

| Controller | Speed dip | Recovery to ±2 % |
| --- | --- | --- |
| PI, raw encoder speed | 14.1 % | 0.325 s |
| PI, Kalman speed | 15.3 % | 0.36 s |
| LQR + Kalman load feedforward | 7.7 % | 0.095 s |

## What's in the app

| Tab | Guide step | What you do |
| --- | --- | --- |
| 1 · Live bench | feel the plant | Real-time bench: drag u or the set point, switch L 0–3 (keys `0`–`3`), switch open loop / PI / LQR and raw / averaged / Kalman speed while it runs. Save the session as a run. |
| 2 · Experiments | A1, A6, A7, energy | Scripted tests (step, dead-zone staircase, load steps, estimator check, 60 s steady running) for several controllers at once, with the A8 results table: dip, recovery to ±2 %, RMS error, rise/overshoot/settling, energy and efficiency, d̂ vs Ig R². |
| 3 · Design | A1, A3, A4, A5 | Fit K and τ from a step run, then PI by pole placement, the Kalman filter and LQR with integral action. Shows poles, gains and C++ constants for the firmware. "Preview" runs PI vs LQR on the bench. |
| 4 · Runs | — | Everything in `bench.db`: view, compare, notes, export CSV, import CSV from the real bench. |
| 5 · Digital twin | weekend 7 | Fit R, Ke, ETA, J, B_VISC, T_COUL to logged runs with `least_squares` and save the result as a new plant. |
| Plants | — | Edit parameters, or create a **mystery bench** with hidden random parameters to practise system identification as if it were real hardware, then reveal it to check your fit. |
| Guide | — | Suggested order of exercises. |

## Layout

```
run.py                 start the server
benchsim/plant.py      physics (same model as the guide's bench_sim.py)
benchsim/loop.py       200 Hz loop: estimators (raw, average, Kalman), controllers (open, PI, LQR)
benchsim/design.py     model fit, PI, Kalman, LQR design (scipy)
benchsim/metrics.py    test metrics and energy
benchsim/twin.py       digital-twin parameter fit
benchsim/db.py         SQLite schema and queries
benchsim/app.py        Flask API
static/                browser UI
analysis/bench_sim.py  the guide's simulate(controller, load_profile) API, on the same engine
tests/                 checks against the numbers in the guide
```

All paths are relative to `simulator/`. The explanation PDF is in
[`../docs/`](../docs/).

## Using it from your own Python scripts

`analysis/bench_sim.py` keeps the guide's interface, so the guide's PI example
runs as written (run it from `simulator/analysis/`, or put that folder on
`PYTHONPATH`):

```python
from bench_sim import simulate
Kp, Ki, r, state = 0.07, 0.9, 10.0, {"i": 0.0}
def pi(t, counts, omega):
    e = r - omega
    u = Kp * e + Ki * state["i"]
    if abs(u) < 1: state["i"] += e * 0.005
    return u
log = simulate(pi, lambda t: 0 if t < 3 else 3)
```

The database is plain SQLite; for example, average input power per run:

```sql
SELECT run_id, AVG(V * A) AS watts FROM samples GROUP BY run_id;
```

## Model notes

- Controllers and the Kalman filter use the first-order model
  τ·ω̇ = −ω + K·(u − d), with d the load in command units. The simulated bench
  is nonlinear (Coulomb friction, generator braking proportional to speed), as
  the hardware is.
- The Kalman gain is the filter gain M for the predict-then-correct loop.
  `control.dlqe` returns the predictor gain A·M; the Design tab shows both.
- PI and LQR stop integrating while u is saturated (anti-windup). Switching
  controllers mid-run in the live bench is bumpless.
- Metrics on simulated runs use the true speed; on imported runs they use a
  20 ms average of the encoder speed.
- Default parameters are the guide's placeholders for a 12 V JGB37 1:30 pair:
  u = 0.5 gives about 16 rad/s with no load, 12 with one resistor and 9.5 with
  three, and a step fit gives K ≈ 32.7 rad/s per u and τ ≈ 0.082 s.
- The PCB in [`../hardware/`](../hardware/) is built for JGA25 motors. Expect
  different parameters on the real bench: fit them from logged runs in the
  Digital twin tab, and set `CPR` to 4 × encoder PPR × gear ratio.
