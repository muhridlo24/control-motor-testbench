"""Digital twin (weekend 7): fit the bench parameters to logged runs.

Each run is replayed open-loop with its logged u and L. The residual compares the
simulated speed with the 20 ms average of the encoder speed, and the simulated
supply and generator currents with the INA219 readings.
"""
import math

import numpy as np
from scipy.optimize import least_squares

from .plant import full_params, replay

W_SCALE, A_SCALE = 1.0, 0.05     # 1 rad/s of speed error weighs as much as 50 mA


def _smooth(w, k=4):
    return np.convolve(w, np.ones(k) / k, mode="full")[:len(w)]


def _prepare(run):
    u, L = np.asarray(run["u"], float), np.asarray(run["L"], float)
    w = _smooth(np.asarray(run["omega"], float))
    return u, L, w, np.asarray(run["A"], float), np.asarray(run["Ig"], float)


def _residual(params, data):
    res = []
    for u, L, w, A, Ig in data:
        ws, amps, igs = replay(params, u, L, w0=float(np.mean(w[:4])))
        # the smoothed measurement lags by 1.5 samples; smooth the replay the same way
        res.append((_smooth(np.array(ws)) - w) / W_SCALE)
        res.append((np.array(amps) - A) / A_SCALE)
        res.append((np.array(igs) - Ig) / A_SCALE)
    return np.concatenate(res)


def fit(runs, start_params, names):
    """runs: list of dicts with u, omega, A, Ig, L arrays. Returns fitted params and errors."""
    base = full_params(start_params)
    data = [_prepare(r) for r in runs]
    x0 = np.zeros(len(names))

    def params_of(x):
        p = dict(base)
        for n, xi in zip(names, x):
            p[n] = base[n] * math.exp(xi)
        p["ETA"] = min(p["ETA"], 1.0)
        return p

    before = _residual(base, data)
    sol = least_squares(lambda x: _residual(params_of(x), data), x0,
                        bounds=(np.full(len(names), -math.log(10)), np.full(len(names), math.log(10))),
                        x_scale=1.0, diff_step=1e-3, ftol=1e-5, xtol=1e-5, max_nfev=300)
    fitted = params_of(sol.x)
    after = sol.fun
    traces = []
    for u, L, w, A, Ig in data:
        ws, amps, igs = replay(fitted, u, L, w0=float(np.mean(w[:4])))
        traces.append({"w_sim": ws, "w_meas": w.tolist(), "A_sim": amps, "Ig_sim": igs})
    return {
        "params": fitted,
        "fitted": {n: fitted[n] for n in names},
        "cost_before": float(np.sqrt(np.mean(before ** 2))),
        "cost_after": float(np.sqrt(np.mean(after ** 2))),
        "nfev": int(sol.nfev), "success": bool(sol.success), "message": sol.message,
        "traces": traces,
    }
