"""Controller and estimator design (guide sections A1, A3, A4, A5).

Uses scipy instead of python-control so the app has fewer dependencies; the
results match control.dlqr / control.dlqe (see notes on the Kalman gain below).
"""
import math

import numpy as np
from scipy.linalg import solve_discrete_are
from scipy.optimize import curve_fit


def first_step(u):
    """Index of the first change in the command, or None."""
    for k in range(1, len(u)):
        if abs(u[k] - u[0]) > 1e-9:
            return k
    return None


def fit_first_order(ms, u, omega, L=None):
    """A1: fit omega = w0 + K*du*(1 - exp(-t/tau)) to the first step in u.

    The fit window runs from the step to the next change in u or in the load.
    """
    ms, u, omega = np.asarray(ms, float), np.asarray(u, float), np.asarray(omega, float)
    k0 = first_step(u)
    if k0 is None:
        raise ValueError("No step in u found: run an open-loop step test first.")
    end = len(u)
    for k in range(k0 + 1, len(u)):
        if abs(u[k] - u[k0]) > 1e-9 or (L is not None and L[k] != L[k0]):
            end = k
            break
    t = (ms[k0:end] - ms[k0]) / 1000.0
    w = omega[k0:end]
    if len(t) < 20:
        raise ValueError("The step lasts too few samples to fit.")
    du = u[k0] - u[k0 - 1]
    w0 = float(np.mean(omega[max(0, k0 - 20):k0]))
    f = lambda t, K, tau: w0 + K * du * (1 - np.exp(-t / tau))
    (K, tau), cov = curve_fit(f, t, w, p0=[20.0, 0.1], bounds=([0.1, 1e-3], [1e3, 10.0]))
    resid = w - f(t, K, tau)
    ss_tot = float(np.sum((w - w.mean()) ** 2)) or 1.0
    return {
        "K": float(K), "tau": float(tau),
        "K_std": float(math.sqrt(cov[0, 0])), "tau_std": float(math.sqrt(cov[1, 1])),
        "rmse": float(np.sqrt(np.mean(resid ** 2))),
        "r2": float(1 - np.sum(resid ** 2) / ss_tot),
        "du": float(du), "w0": w0, "t_step": float(ms[k0] / 1000.0),
        "load": None if L is None else int(L[k0]),
        "curve": {"t": (t + ms[k0] / 1000.0).tolist(), "w": f(t, K, tau).tolist()},
    }


def discretise(K, tau, dt):
    """Exact zero-order-hold discretisation of tau*w' = -w + K*u."""
    a = math.exp(-dt / tau)
    return a, K * (1 - a)


def design_pi(K, tau, zeta=0.8, Ts=0.4):
    """A3: pole placement for PI on a first-order plant."""
    wn = 4 / (zeta * Ts)
    Kp = (2 * zeta * wn * tau - 1) / K
    Ki = wn ** 2 * tau / K
    poles = np.roots([tau, 1 + K * Kp, K * Ki])
    return {"Kp": float(Kp), "Ki": float(Ki), "wn": float(wn),
            "poles": [[float(p.real), float(p.imag)] for p in poles]}


def kalman_model(K, tau, dt):
    a, b = discretise(K, tau, dt)
    A = np.array([[1, dt, 0], [0, a, -b], [0, 0, 1]])
    B = np.array([0.0, b, 0.0])
    C = np.array([[1.0, 0, 0]])
    return A, B, C


def design_kalman(K, tau, dt, cpr, q_theta=1e-8, q_w=0.5, q_d=1e-3):
    """A4: steady-state Kalman filter for x = [theta, omega, d], measuring theta.

    Process noise follows the guide: diag([q_theta, q_w*dt, q_d*dt]); measurement
    noise is the encoder quantisation, one count squared over 12.

    The gain returned is M = P C' (C P C' + R)^-1, the right gain for the
    predict-then-correct loop used here and in the firmware. python-control's
    dlqe returns the predictor gain A*M instead; the two differ only slightly.
    """
    A, B, C = kalman_model(K, tau, dt)
    dth = 2 * math.pi / cpr
    Qn = np.diag([q_theta, q_w * dt, q_d * dt])
    Rn = np.array([[dth ** 2 / 12]])
    P = solve_discrete_are(A.T, C.T, Qn, Rn)          # prior (predicted) covariance
    M = P @ C.T @ np.linalg.inv(C @ P @ C.T + Rn)
    eig = np.linalg.eigvals(A - M @ C @ A)            # estimation error dynamics
    return {"L": M.ravel().tolist(), "L_dlqe": (A @ M).ravel().tolist(),
            "eig": [[float(e.real), float(e.imag)] for e in eig],
            "A": A.tolist(), "B": B.tolist()}


def design_lqr(K, tau, dt, e_max=1.0, z_max=0.2, u_max=0.5):
    """A5: LQR on [speed error, its integral] with Bryson's rule weights."""
    a, b = discretise(K, tau, dt)
    Aa = np.array([[a, 0], [dt, 1]])
    Ba = np.array([[b], [0]])
    Q = np.diag([1 / e_max ** 2, 1 / z_max ** 2])
    R = np.array([[1 / u_max ** 2]])
    S = solve_discrete_are(Aa, Ba, Q, R)
    Kl = np.linalg.solve(Ba.T @ S @ Ba + R, Ba.T @ S @ Aa)
    eig = np.linalg.eigvals(Aa - Ba @ Kl)
    return {"Kl": Kl.ravel().tolist(),
            "eig": [[float(e.real), float(e.imag)] for e in eig]}


def full_design(K, tau, dt=0.005, cpr=1320, pi=None, kf=None, lqr=None):
    """Every gain the controllers need, from a fitted K and tau."""
    pi = {"zeta": 0.8, "Ts": 0.4, **(pi or {})}
    kf = {"q_theta": 1e-8, "q_w": 0.5, "q_d": 1e-3, **(kf or {})}
    lqr = {"e_max": 1.0, "z_max": 0.2, "u_max": 0.5, **(lqr or {})}
    out = {"K": K, "tau": tau, "dt": dt, "cpr": cpr,
           "settings": {"pi": pi, "kf": kf, "lqr": lqr}}
    out["pi"] = design_pi(K, tau, **pi)
    out["kf"] = design_kalman(K, tau, dt, cpr, **kf)
    out["lqr"] = design_lqr(K, tau, dt, **lqr)
    return out


def firmware_snippet(d):
    """C++ constants to paste into main.cpp."""
    L, Kl = d["kf"]["L"], d["lqr"]["Kl"]
    a, b = discretise(d["K"], d["tau"], d["dt"])
    return "\n".join([
        f"// Model: tau*w' = -w + K*(u - d), K = {d['K']:.4f}, tau = {d['tau']:.4f} s",
        f"const float K_PLANT = {d['K']:.6f}f, A_D = {a:.8f}f, B_D = {b:.8f}f;",
        f"const float KP = {d['pi']['Kp']:.6f}f, KI = {d['pi']['Ki']:.6f}f;",
        f"const float L_KF[3] = {{{L[0]:.8f}f, {L[1]:.6f}f, {L[2]:.6f}f}};",
        f"const float K_LQR[2] = {{{Kl[0]:.6f}f, {Kl[1]:.6f}f}};",
    ])
