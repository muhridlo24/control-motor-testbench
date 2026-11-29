"""Test metrics (guide sections A6, A7, A8 and the energy test)."""
import numpy as np

from .plant import load_resistance


def _col(rows, cols, name):
    i = cols.index(name)
    return np.array([np.nan if r[i] is None else r[i] for r in rows], dtype=float)


def speed_signal(rows, cols):
    """True speed when the run is simulated; otherwise a 20 ms average of the encoder speed."""
    if "w_true" in cols:
        w = _col(rows, cols, "w_true")
        if not np.isnan(w).any():
            return w, "true speed"
    w = _col(rows, cols, "omega")
    k = 4
    return np.convolve(w, np.ones(k) / k, mode="full")[:len(w)], "encoder speed, 20 ms average"


def _changes(x):
    return [k for k in range(1, len(x)) if abs(x[k] - x[k - 1]) > 1e-9]


def compute(rows, cols, r_each=10.0, band=0.02):
    if len(rows) < 10:
        return {}
    t = _col(rows, cols, "ms") / 1000.0
    dt = float(np.median(np.diff(t)))
    u = _col(rows, cols, "u")
    V, A, Ig, L = (_col(rows, cols, c) for c in ("V", "A", "Ig", "L"))
    w, w_src = speed_signal(rows, cols)
    r = _col(rows, cols, "r") if "r" in cols else np.full(len(t), np.nan)
    closed = not np.isnan(r).all() and np.nanmax(np.abs(r)) > 0
    out = {"speed_source": w_src, "duration_s": float(t[-1] - t[0] + dt)}

    # Energy (weekend 10): supply energy in, energy delivered to the resistors
    rl = np.array([load_resistance({"R_EACH": r_each}, int(n)) or 0.0 for n in L])
    p_in, p_load = V * A, Ig ** 2 * rl
    out["E_in_J"] = float(np.sum(p_in) * dt)
    out["E_load_J"] = float(np.sum(p_load) * dt)
    out["efficiency"] = out["E_load_J"] / out["E_in_J"] if out["E_in_J"] > 1e-6 else None
    out["rms_u"] = float(np.sqrt(np.mean(u ** 2)))

    # Set-point step: rise time, overshoot, settling time
    rc = _changes(r) if closed else []
    if rc:
        k0 = rc[0]
        k1 = rc[1] if len(rc) > 1 else len(t)
        lc = [k for k in _changes(L) if k > k0]
        k1 = min([k1] + lc)
        r0, r1 = r[k0 - 1], r[k0]
        seg_t, seg_w = t[k0:k1] - t[k0], w[k0:k1]
        span = r1 - r0
        if abs(span) > 1e-9:
            frac = (seg_w - r0) / span
            i10 = np.argmax(frac >= 0.1) if (frac >= 0.1).any() else None
            i90 = np.argmax(frac >= 0.9) if (frac >= 0.9).any() else None
            out["rise_s"] = float(seg_t[i90] - seg_t[i10]) if i10 is not None and i90 is not None else None
            out["overshoot_pct"] = float(max(0.0, (frac.max() - 1) * 100))
            off = np.where(np.abs(seg_w - r1) > band * abs(r1 if r1 else span))[0]
            settled = len(off) == 0 or off[-1] < len(seg_t) - 1
            out["settling_s"] = float(seg_t[off[-1] + 1]) if len(off) and settled else (0.0 if settled else None)

    # Load steps: dip and recovery to the +/-2 % band, one entry per step
    events = []
    lc = _changes(L)
    for j, k0 in enumerate(lc):
        k1 = lc[j + 1] if j + 1 < len(lc) else len(t)
        ref = r[k0] if closed else float(np.mean(w[max(0, k0 - 40):k0]))
        if not ref:
            continue
        seg_t, seg_w = t[k0:k1] - t[k0], w[k0:k1]
        ev = {"t": float(t[k0]), "from": int(L[k0 - 1]), "to": int(L[k0])}
        if closed:
            dev = seg_w - ref
            ev["dip_pct"] = float(np.max(np.abs(dev)) / abs(ref) * 100)
            off = np.where(np.abs(dev) > band * abs(ref))[0]
            if len(off) == 0:
                ev["recovery_s"] = 0.0
            elif off[-1] < len(seg_t) - 1:
                ev["recovery_s"] = float(seg_t[off[-1] + 1])
            else:
                ev["recovery_s"] = None              # never back inside the band
        else:
            tail = seg_w[len(seg_w) // 2:]
            ev["drop_pct"] = float((ref - np.mean(tail)) / ref * 100)
        events.append(ev)
    if events:
        out["load_events"] = events
        if closed:
            worst = max(events, key=lambda e: e["dip_pct"])
            out["dip_pct"] = worst["dip_pct"]
            rec = [e["recovery_s"] for e in events]
            out["recovery_s"] = None if any(x is None for x in rec) else max(rec)

    if closed:
        # RMS from the first load step, or from the set-point step on a no-load test
        k_from = lc[0] if lc else (rc[0] if rc else 0)
        m = slice(k_from, None)
        out["rms_err"] = float(np.sqrt(np.mean((w[m] - r[m]) ** 2)))
        out["rms_u_after"] = float(np.sqrt(np.mean(u[m] ** 2)))
        out["max_err_pct_steady"] = _steady_band(t, w, r, L, rc, lc)

    # Sensorless load measurement: mean d_hat against mean generator current per level
    if "d_hat" in cols:
        d = _col(rows, cols, "d_hat")
        if not np.isnan(d).all() and np.nanmax(np.abs(d)) > 0 and len(set(L.astype(int))) >= 2:
            pts = []
            bounds = [0] + lc + [len(t)]
            for a, b in zip(bounds[:-1], bounds[1:]):
                h = a + (b - a) // 2
                if b - h > 10:
                    pts.append([float(np.mean(Ig[h:b])), float(np.mean(d[h:b])), int(L[a])])
            if len(pts) >= 2:
                x, y = np.array([p[0] for p in pts]), np.array([p[1] for p in pts])
                slope, icpt = np.polyfit(x, y, 1)
                ss = np.sum((y - y.mean()) ** 2)
                r2 = 1 - np.sum((y - (slope * x + icpt)) ** 2) / ss if ss > 0 else 1.0
                out["load_estimate"] = {"points": pts, "slope": float(slope),
                                        "intercept": float(icpt), "r2": float(r2)}
    return out


def _steady_band(t, w, r, L, rc, lc):
    """Largest speed error (% of r) in the last half of every constant segment."""
    bounds = sorted(set([0] + rc + lc + [len(t)]))
    worst = 0.0
    for a, b in zip(bounds[:-1], bounds[1:]):
        h = a + (b - a) // 2
        if b - h > 10 and abs(r[a]) > 0:
            worst = max(worst, float(np.max(np.abs(w[h:b] - r[a])) / abs(r[a]) * 100))
    return worst
