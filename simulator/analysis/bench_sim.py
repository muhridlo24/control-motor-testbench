"""Drop-in replacement for the guide's bench_sim.py, backed by the same engine as the app.

    from bench_sim import simulate
    log = simulate(controller, load_profile, T=8.0, seed=0)

controller(t, counts, omega_raw) -> u in [-1, 1]; load_profile(t) -> 0..3.
Returns a DataFrame with the firmware columns ms, u, omega, V, A, Ig, L.
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from benchsim.plant import DEFAULT_PARAMS, Bench  # noqa: E402

FIRMWARE_COLUMNS = ["ms", "u", "omega", "V", "A", "Ig", "L"]


def simulate(controller, load_profile, T=8.0, seed=0, params=None):
    b = Bench(params or DEFAULT_PARAMS, seed)
    rows = []
    for k in range(int(round(T / b.p["DT_CTRL"]))):
        t = b.t
        cnt, omega = b.read_encoder()
        b.u = float(np.clip(controller(t, cnt, omega), -1, 1))
        b.n_load = int(load_profile(t))
        V, A, Ig, _ = b.read_power()
        rows.append([round(t * 1000, 1), b.u, omega, V, A, Ig, b.n_load])
        b.advance()
    return pd.DataFrame(rows, columns=FIRMWARE_COLUMNS)


if __name__ == "__main__":
    # Open-loop step, like weekend 6 on the real bench
    simulate(lambda t, c, w: 0.5 if t > 1 else 0.0, lambda t: 0, T=4).to_csv("sim_step_u050.csv", index=False)
    # Constant command with load steps: 0 -> 1 -> 3 resistors
    simulate(lambda t, c, w: 0.5, lambda t: 0 if t < 3 else (1 if t < 5 else 3)).to_csv("sim_load_steps.csv", index=False)
    print("wrote sim_step_u050.csv and sim_load_steps.csv")
