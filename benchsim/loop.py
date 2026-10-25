"""The 200 Hz control loop: encoder -> estimator -> controller -> driver.

Each tick follows the firmware order: read the encoder, update the speed estimate,
compute u, apply u and the load switches, read both INA219s, log one CSV row.
"""
import math
from collections import deque

import numpy as np

from .plant import Bench

COLUMNS = ["ms", "u", "omega", "V", "A", "Ig", "L", "r", "w_hat", "d_hat", "w_true", "Vg"]
FIRMWARE_COLUMNS = ["ms", "u", "omega", "V", "A", "Ig", "L"]


# ---------------------------------------------------------------- estimators

class RawSpeed:
    """Speed differentiated over one sample: about 0.95 rad/s resolution (A2)."""
    def __init__(self, design, cpr, dt): pass
    def reset(self, cnt, omega): pass
    def update(self, cnt, omega, u_prev): return omega, 0.0


class AverageSpeed:
    """Speed averaged over a window of samples: finer resolution, more delay."""
    def __init__(self, design, cpr, dt, window=4):
        self.cpr, self.dt, self.n = cpr, dt, max(1, int(window))
        self.hist = deque(maxlen=self.n + 1)

    def reset(self, cnt, omega):
        self.hist.clear()

    def update(self, cnt, omega, u_prev):
        self.hist.append(cnt)
        if len(self.hist) < 2:
            return omega, 0.0
        n = len(self.hist) - 1
        return (self.hist[-1] - self.hist[0]) / self.cpr * 2 * math.pi / (n * self.dt), 0.0


class KalmanSpeed:
    """A4: estimates [theta, omega, d] from the encoder angle, without differentiating."""
    def __init__(self, design, cpr, dt):
        kf = design["kf"]
        self.A = np.array(kf["A"])
        self.B = np.array(kf["B"])
        self.L = np.array(kf["L"])
        self.dth = 2 * math.pi / cpr
        self.x = np.zeros(3)

    def reset(self, cnt, omega):
        self.x = np.array([cnt * self.dth, omega, 0.0])

    def update(self, cnt, omega, u_prev):
        xp = self.A @ self.x + self.B * u_prev            # predict with the u just applied
        self.x = xp + self.L * (cnt * self.dth - xp[0])   # correct with the measured angle
        return float(self.x[1]), float(self.x[2])


ESTIMATORS = {"raw": RawSpeed, "avg": AverageSpeed, "kf": KalmanSpeed}


# --------------------------------------------------------------- controllers

class OpenLoop:
    def __init__(self, design, dt): pass
    def bumpless(self, u, r, w_hat, d_hat): pass
    def step(self, r, w_hat, d_hat, u_ol): return u_ol


class PI:
    """u = Kp*e + Ki*integral(e), integrating only while u is not saturated."""
    def __init__(self, design, dt):
        self.Kp, self.Ki, self.dt = design["pi"]["Kp"], design["pi"]["Ki"], dt
        self.i = 0.0

    def bumpless(self, u, r, w_hat, d_hat):
        self.i = (u - self.Kp * (r - w_hat)) / self.Ki if self.Ki else 0.0

    def step(self, r, w_hat, d_hat, u_ol):
        e = r - w_hat
        u = self.Kp * e + self.Ki * self.i
        if abs(u) < 1:
            self.i += e * self.dt
        return u


class LQR:
    """A5: u = r/K + d_hat - Kl0*(w_hat - r) - Kl1*z, with z the integral of the error."""
    def __init__(self, design, dt):
        self.K, self.dt = design["K"], dt
        self.k0, self.k1 = design["lqr"]["Kl"]
        self.z = 0.0

    def bumpless(self, u, r, w_hat, d_hat):
        ff = r / self.K + d_hat - self.k0 * (w_hat - r)
        self.z = (ff - u) / self.k1 if self.k1 else 0.0

    def step(self, r, w_hat, d_hat, u_ol):
        z_new = self.z + self.dt * (w_hat - r)
        u = r / self.K + d_hat - self.k0 * (w_hat - r) - self.k1 * z_new
        if abs(u) < 1:                                     # same anti-windup as PI
            self.z = z_new
        return u


CONTROLLERS = {"open": OpenLoop, "pi": PI, "lqr": LQR}


# ---------------------------------------------------------------- the loop

class ControlLoop:
    def __init__(self, plant_params, design, controller="open", estimator="raw",
                 avg_window=4, u_dz=0.0, seed=0):
        self.bench = Bench(plant_params, seed)
        self.design = design
        self.dt = self.bench.p["DT_CTRL"]
        self.cpr = self.bench.p["CPR"]
        self.u_dz = float(u_dz)
        self.avg_window = avg_window
        self.w_hat = self.d_hat = self.u_cmd = 0.0
        self.configure(controller, estimator)

    def configure(self, controller, estimator, avg_window=None, u_dz=None):
        """Swap controller or estimator mid-run without a bump in u."""
        if controller not in CONTROLLERS or estimator not in ESTIMATORS:
            raise ValueError(f"unknown controller {controller!r} or estimator {estimator!r}")
        new_est = (estimator != getattr(self, "estimator_name", None)
                   or (avg_window is not None and avg_window != self.avg_window))
        if avg_window is not None:
            self.avg_window = avg_window
        if u_dz is not None:
            self.u_dz = float(u_dz)
        self.controller_name, self.estimator_name = controller, estimator
        if new_est:                 # keep a running Kalman filter (and its d_hat) if unchanged
            if estimator == "avg":
                self.est = AverageSpeed(self.design, self.cpr, self.dt, self.avg_window)
            else:
                self.est = ESTIMATORS[estimator](self.design, self.cpr, self.dt)
            self.est.reset(self.bench.last_cnt, self.w_hat)
            self.d_hat = 0.0
        self.ctrl = CONTROLLERS[controller](self.design, self.dt)
        self.ctrl.bumpless(self.u_cmd, getattr(self, "r", 0.0), self.w_hat, self.d_hat)

    def tick(self, r=0.0, n_load=0, u_ol=0.0):
        """One 200 Hz sample. Returns the logged row (see COLUMNS)."""
        b = self.bench
        self.r = r
        t = b.t
        cnt, omega = b.read_encoder()
        self.w_hat, self.d_hat = self.est.update(cnt, omega, b.u)
        self.u_cmd = float(np.clip(self.ctrl.step(r, self.w_hat, self.d_hat, u_ol), -1, 1))
        u_out = self.u_cmd
        if self.u_dz and abs(u_out) > 1e-6:                # dead-zone compensation (A1)
            u_out = float(np.clip(u_out + math.copysign(self.u_dz, u_out), -1, 1))
        b.u, b.n_load = u_out, int(n_load)
        V, A, Ig, Vg = b.read_power()
        row = (round(t * 1000, 1), u_out, omega, V, A, Ig, int(n_load),
               r, self.w_hat, self.d_hat, b.w, Vg)
        b.advance()
        return row


# ---------------------------------------------------------------- experiments

def piecewise(steps, default=0.0):
    """[[t, value], ...] -> f(t), holding each value from its time onwards."""
    steps = sorted((float(t), float(v)) for t, v in (steps or []))
    def f(t):
        v = default
        for ts, vs in steps:
            if t + 1e-9 >= ts:
                v = vs
            else:
                break
        return v
    return f


def run_experiment(plant_params, design, cfg):
    """Run one test. cfg keys: T, seed, controller, estimator, avg_window, u_dz,
    u_steps, r_steps, load_steps (each a list of [t, value])."""
    loop = ControlLoop(plant_params, design, cfg.get("controller", "open"),
                       cfg.get("estimator", "raw"), cfg.get("avg_window", 4),
                       cfg.get("u_dz", 0.0), cfg.get("seed", 0))
    u_f = piecewise(cfg.get("u_steps"))
    r_f = piecewise(cfg.get("r_steps"))
    l_f = piecewise(cfg.get("load_steps"))
    n = int(round(float(cfg.get("T", 8.0)) / loop.dt))
    rows = []
    for k in range(n):
        t = k * loop.dt
        rows.append(loop.tick(r_f(t), int(l_f(t)), u_f(t)))
    return rows
