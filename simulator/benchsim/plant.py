"""Physics of the motor-generator test bench.

Two coupled JGB37-520 12 V 1:30 gear motors: the drive motor is powered through a
BTS7960 H-bridge (command u in -1..1), the second motor is a generator braked by
0-3 switchable 10 ohm resistors. Same model as bench_sim.py in the build guide.
"""
import math
import random

DEFAULT_PARAMS = {
    "V_SUP": 12.0,     # supply voltage (V)
    "N": 30,           # gear ratio
    "R": 4.0,          # armature resistance (ohm), same for both motors
    "Ke": 0.0115,      # back-EMF constant at the motor shaft (V*s/rad)
    "ETA": 0.75,       # gearbox efficiency of the drive motor
    "J": 1.8e-3,       # inertia at the output shaft (kg*m^2)
    "B_VISC": 2e-4,    # viscous friction (N*m*s/rad)
    "T_COUL": 0.02,    # Coulomb friction (N*m)
    "W_COUL": 0.05,    # speed scale that smooths the Coulomb friction (rad/s)
    "R_EACH": 10.0,    # each load resistor (ohm); n of them in parallel
    "CPR": 1320,       # encoder counts per output turn (11 PPR x4 x30)
    "DT_SIM": 1e-4,    # physics step (s)
    "DT_CTRL": 0.005,  # control loop period (s), 200 Hz
    "NOISE_A": 0.005,  # INA219 #1 noise (A, std)
    "NOISE_IG": 0.002, # INA219 #2 noise (A, std)
}

# Short descriptions shown in the UI
PARAM_INFO = {
    "V_SUP": "Supply voltage (V)",
    "N": "Gear ratio",
    "R": "Armature resistance (Ω)",
    "Ke": "Back-EMF constant, motor side (V·s/rad)",
    "ETA": "Gearbox efficiency",
    "J": "Inertia at output shaft (kg·m²)",
    "B_VISC": "Viscous friction (N·m·s/rad)",
    "T_COUL": "Coulomb friction (N·m)",
    "W_COUL": "Coulomb smoothing speed (rad/s)",
    "R_EACH": "Each load resistor (Ω)",
    "CPR": "Encoder counts per output turn",
    "DT_SIM": "Physics step (s)",
    "DT_CTRL": "Control period (s)",
    "NOISE_A": "Supply current noise σ (A)",
    "NOISE_IG": "Generator current noise σ (A)",
}

# Parameters that a digital-twin fit may adjust
FITTABLE = ["R", "Ke", "ETA", "J", "B_VISC", "T_COUL"]


def full_params(params=None):
    p = dict(DEFAULT_PARAMS)
    if params:
        p.update({k: float(v) for k, v in params.items() if k in DEFAULT_PARAMS})
    p["CPR"] = int(round(p["CPR"]))
    return p


def load_resistance(p, n_load):
    """Resistance of n parallel resistors, or None when the generator is open."""
    return None if n_load <= 0 else p["R_EACH"] / n_load


class Bench:
    """Drive motor + generator + resistor load, advanced one control period at a time."""

    def __init__(self, params=None, seed=0):
        self.p = full_params(params)
        self.ke = self.p["N"] * self.p["Ke"]          # back-EMF constant at the output shaft
        self.substeps = max(1, round(self.p["DT_CTRL"] / self.p["DT_SIM"]))
        self.h = self.p["DT_CTRL"] / self.substeps
        self.rng = random.Random(seed)
        self.w = 0.0        # true output speed (rad/s)
        self.th = 0.0       # true output angle (rad)
        self.u = 0.0        # command held by the driver
        self.n_load = 0     # resistors switched on
        self.t = 0.0
        self.last_cnt = 0

    def currents(self):
        """Drive motor current, generator current and load resistance at the present state."""
        p = self.p
        i = (self.u * p["V_SUP"] - self.ke * self.w) / p["R"]
        rl = load_resistance(p, self.n_load)
        i_g = 0.0 if rl is None else self.ke * self.w / (p["R"] + rl)
        return i, i_g, rl

    def read_encoder(self):
        """Encoder count and the speed differentiated over one control period."""
        cpr = self.p["CPR"]
        cnt = math.floor(self.th / (2 * math.pi) * cpr)
        omega = (cnt - self.last_cnt) / cpr * 2 * math.pi / self.p["DT_CTRL"]
        self.last_cnt = cnt
        return cnt, omega

    def read_power(self):
        """INA219 readings: supply voltage, supply current, generator current, generator voltage."""
        p = self.p
        i, i_g, rl = self.currents()
        amps = self.u * i + self.rng.gauss(0, p["NOISE_A"])   # PWM duty x motor current
        ig = i_g + self.rng.gauss(0, p["NOISE_IG"])
        vg = 0.0 if rl is None else i_g * rl
        return p["V_SUP"], amps, ig, vg

    def advance(self):
        """Hold u and the load for one control period."""
        p = self.p
        V, R, ke, J, h = p["V_SUP"], p["R"], self.ke, p["J"], self.h
        eta, bv, tc, wc = p["ETA"], p["B_VISC"], p["T_COUL"], p["W_COUL"]
        rl = load_resistance(p, self.n_load)
        g = 0.0 if rl is None else ke / (R + rl)       # generator current per rad/s
        u, w, th = self.u, self.w, self.th
        for _ in range(self.substeps):
            i = (u * V - ke * w) / R
            torque = eta * ke * i - ke * g * w - bv * w - tc * math.tanh(w / wc)
            w += torque / J * h
            th += w * h
        self.w, self.th = w, th
        self.t += p["DT_CTRL"]


def replay(params, u_seq, l_seq, w0=0.0, dt_sim=5e-4):
    """Noise-free open-loop replay of a logged command and load sequence.

    Returns (speed, supply current, generator current) at each log sample. Used by
    the digital-twin fit, so it is smooth in the parameters (no encoder quantisation).
    """
    p = full_params(params)
    dt = p["DT_CTRL"]
    n_sub = max(1, round(dt / dt_sim))
    h = dt / n_sub
    V, R, ke, J = p["V_SUP"], p["R"], p["N"] * p["Ke"], p["J"]
    eta, bv, tc, wc = p["ETA"], p["B_VISC"], p["T_COUL"], p["W_COUL"]
    w = w0
    ws, amps, igs = [], [], []
    for u, n in zip(u_seq, l_seq):
        rl = load_resistance(p, int(n))
        g = 0.0 if rl is None else ke / (R + rl)
        ws.append(w)
        amps.append(u * (u * V - ke * w) / R)
        igs.append(g * w)
        for _ in range(n_sub):
            i = (u * V - ke * w) / R
            w += (eta * ke * i - ke * g * w - bv * w - tc * math.tanh(w / wc)) / J * h
    return ws, amps, igs
