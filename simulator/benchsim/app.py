"""Local web app for the P1 bench simulator."""
import csv
import io
import random
import threading
import time
import uuid
from pathlib import Path

from flask import Flask, Response, abort, jsonify, request, send_from_directory

from . import metrics, twin
from .db import DB
from .design import firmware_snippet, fit_first_order, full_design
from .loop import COLUMNS, FIRMWARE_COLUMNS, ControlLoop, run_experiment
from .plant import DEFAULT_PARAMS, FITTABLE, PARAM_INFO, full_params

ROOT = Path(__file__).resolve().parent.parent
STATIC = ROOT / "static"


def default_design(params=None):
    """Fit the open-loop step of a plant and design every controller from it."""
    rows = run_experiment(params, None, {"T": 4, "u_steps": [[0, 0], [1, 0.5]]})
    f = fit_first_order(*([r[i] for r in rows] for i in (0, 1, 2, 6)))
    p = full_params(params)
    return full_design(f["K"], f["tau"], p["DT_CTRL"], p["CPR"])


def create_app(db_path=None):
    app = Flask(__name__, static_folder=None)
    db = DB(str(db_path or ROOT / "bench.db"))
    if not db.plants():
        pid = db.add_plant("JGB37 placeholder (guide)", dict(DEFAULT_PARAMS),
                           notes="Placeholder values from the build guide")
        db.add_design("Default: fitted to the placeholder step", default_design(), active=True)

    live, live_lock = {}, threading.Lock()

    # ------------------------------------------------------------- helpers
    def body():
        return request.get_json(force=True, silent=True) or {}

    def plant_or_404(pid):
        p = db.plant(int(pid)) if pid is not None else db.plants()[0]
        if not p:
            abort(404, "plant not found")
        return p

    def public_plant(p):
        q = dict(p)
        if q["hidden"]:
            q["params"] = None
        return q

    def design_from(b):
        if b.get("design"):
            return None, b["design"]
        d = db.design(b.get("design_id"))
        if not d:
            abort(400, "no controller design saved yet")
        return d["id"], d["data"]

    def decimate(rows, n_max):
        if n_max and len(rows) > n_max:
            step = -(-len(rows) // n_max)
            return rows[::step]
        return rows

    def run_metrics(rows, cols, plant=None):
        r_each = (plant or {}).get("params", {}) or {}
        return metrics.compute(rows, cols, r_each=float(r_each.get("R_EACH", 10.0)))

    @app.errorhandler(400)
    @app.errorhandler(404)
    def err(e):
        return jsonify(error=e.description), e.code

    @app.errorhandler(ValueError)
    def value_err(e):
        return jsonify(error=str(e)), 400

    # -------------------------------------------------------------- static
    @app.get("/")
    def index():
        return send_from_directory(STATIC, "index.html")

    @app.get("/static/<path:name>")
    def static_file(name):
        return send_from_directory(STATIC, name)

    # --------------------------------------------------------------- state
    @app.get("/api/state")
    def state():
        return jsonify(plants=[public_plant(p) for p in db.plants()],
                       designs=db.designs(), param_info=PARAM_INFO,
                       defaults=DEFAULT_PARAMS, fittable=FITTABLE)

    # -------------------------------------------------------------- plants
    @app.post("/api/plants")
    def add_plant():
        b = body()
        params = full_params(b.get("params") or DEFAULT_PARAMS)
        pid = db.add_plant(b.get("name") or "New plant", params, notes=b.get("notes", ""))
        return jsonify(id=pid)

    @app.post("/api/plants/mystery")
    def add_mystery():
        """A bench with hidden, randomly perturbed parameters: practice system ID on it."""
        rng = random.Random()
        p = dict(DEFAULT_PARAMS)
        p["R"] *= rng.uniform(0.7, 1.4)
        p["Ke"] *= rng.uniform(0.8, 1.25)
        p["ETA"] = rng.uniform(0.6, 0.85)
        p["J"] *= rng.uniform(0.6, 2.5)          # e.g. steel washers on the coupler
        p["B_VISC"] *= rng.uniform(0.5, 3.0)
        p["T_COUL"] *= rng.uniform(1.0, 4.0)      # real gearboxes have more stiction
        n = sum(1 for x in db.plants() if x["name"].startswith("Mystery bench")) + 1
        pid = db.add_plant(f"Mystery bench #{n}", p, hidden=True,
                           notes="Parameters hidden: treat it as real hardware")
        return jsonify(id=pid)

    @app.put("/api/plants/<int:pid>")
    def edit_plant(pid):
        p, b = plant_or_404(pid), body()
        fields = {}
        if "name" in b:
            fields["name"] = b["name"]
        if "params" in b:
            if p["hidden"]:
                abort(400, "reveal the mystery bench before editing it")
            fields["params"] = full_params(b["params"])
        db.update_plant(pid, **fields)
        return jsonify(ok=True)

    @app.post("/api/plants/<int:pid>/reveal")
    def reveal(pid):
        plant_or_404(pid)
        db.update_plant(pid, hidden=False)
        return jsonify(ok=True)

    @app.delete("/api/plants/<int:pid>")
    def delete_plant(pid):
        if len(db.plants()) <= 1:
            abort(400, "keep at least one plant")
        db.delete_plant(pid)
        return jsonify(ok=True)

    # -------------------------------------------------------------- design
    @app.post("/api/design/fit")
    def design_fit():
        run = db.run(int(body()["run_id"]))
        if not run:
            abort(404, "run not found")
        cols, rows = run["cols"], run["rows"]
        f = fit_first_order(*([r[cols.index(c)] for r in rows] for c in ("ms", "u", "omega", "L")))
        f["run_id"] = run["id"]
        f["measured"] = {"t": [r[0] / 1000 for r in rows], "w": [r[2] for r in rows]}
        return jsonify(f)

    @app.post("/api/design/compute")
    def design_compute():
        b = body()
        d = full_design(float(b["K"]), float(b["tau"]), float(b.get("dt", 0.005)),
                        int(b.get("cpr", 1320)), b.get("pi"), b.get("kf"), b.get("lqr"))
        if b.get("source"):
            d["source"] = b["source"]
        return jsonify(design=d, snippet=firmware_snippet(d))

    @app.post("/api/designs")
    def save_design():
        b = body()
        did = db.add_design(b.get("name") or "Design", b["data"], active=True)
        return jsonify(id=did)

    @app.post("/api/designs/<int:did>/activate")
    def activate_design(did):
        db.activate_design(did)
        return jsonify(ok=True)

    @app.delete("/api/designs/<int:did>")
    def delete_design(did):
        db.delete_design(did)
        return jsonify(ok=True)

    # --------------------------------------------------------- experiments
    @app.post("/api/experiment")
    def experiment():
        b = body()
        plant = plant_or_404(b.get("plant_id"))
        design_id, design = design_from(b)
        cfg = b.get("config", {})
        if float(cfg.get("T", 8)) > 300:
            abort(400, "keep tests under 300 s")
        results = []
        for v in b.get("variants") or [{"controller": "open", "estimator": "raw"}]:
            c = {**cfg, **v}
            rows = run_experiment(plant["params"], design, c)
            m = run_metrics(rows, COLUMNS, plant)
            label = v.get("label") or f"{c['controller']}+{c['estimator']}"
            rid = None
            if b.get("save"):
                rid = db.add_run(f"{b.get('name') or 'Test'} · {label}", "sim", rows,
                                 plant_id=plant["id"], design_id=design_id, config=c, metrics=m)
            results.append({"label": label, "run_id": rid, "metrics": m, "cols": COLUMNS,
                            "rows": decimate(rows, b.get("max_points", 3000))})
        return jsonify(results=results)

    # ---------------------------------------------------------------- runs
    @app.get("/api/runs")
    def list_runs():
        return jsonify(runs=db.runs())

    @app.get("/api/runs/<int:rid>")
    def get_run(rid):
        run = db.run(rid)
        if not run:
            abort(404, "run not found")
        run["rows"] = decimate(run["rows"], int(request.args.get("max", 4000)))
        return jsonify(run)

    @app.patch("/api/runs/<int:rid>")
    def edit_run(rid):
        b = body()
        db.update_run(rid, **{k: b[k] for k in ("name", "notes") if k in b})
        return jsonify(ok=True)

    @app.post("/api/runs/<int:rid>/metrics")
    def recompute_metrics(rid):
        run = db.run(rid)
        if not run:
            abort(404, "run not found")
        plant = db.plant(run["plant_id"]) if run["plant_id"] else None
        m = run_metrics(run["rows"], run["cols"], plant)
        db.update_run(rid, metrics=m)
        return jsonify(metrics=m)

    @app.delete("/api/runs/<int:rid>")
    def delete_run(rid):
        db.delete_run(rid)
        return jsonify(ok=True)

    @app.get("/api/runs/<int:rid>/csv")
    def run_csv(rid):
        run = db.run(rid)
        if not run:
            abort(404, "run not found")
        cols = FIRMWARE_COLUMNS if request.args.get("format", "firmware") == "firmware" else COLUMNS
        idx = [run["cols"].index(c) for c in cols]
        buf = io.StringIO()
        w = csv.writer(buf, lineterminator="\n")
        w.writerow(cols)
        for row in run["rows"]:
            w.writerow(["" if row[i] is None else row[i] for i in idx])
        safe = "".join(ch if ch.isalnum() or ch in "-_" else "_" for ch in run["name"])[:60]
        return Response(buf.getvalue(), mimetype="text/csv",
                        headers={"Content-Disposition": f'attachment; filename="run{rid}_{safe}.csv"'})

    @app.post("/api/runs/import")
    def import_csv():
        """Import a CSV logged by the firmware (or the guide's simulator)."""
        f = request.files.get("file")
        if not f:
            abort(400, "no file uploaded")
        rows, cols = parse_csv(f.read().decode("utf-8-sig", errors="ignore"))
        plant = db.plant(int(request.form["plant_id"])) if request.form.get("plant_id") else None
        m = run_metrics(rows, cols, plant)
        rid = db.add_run(request.form.get("name") or f.filename or "Imported", "import", rows,
                         cols=cols, plant_id=plant["id"] if plant else None, metrics=m,
                         notes=request.form.get("notes", ""))
        return jsonify(id=rid, n=len(rows), cols=cols)

    # ---------------------------------------------------------------- twin
    @app.post("/api/twin")
    def twin_fit():
        b = body()
        runs = [db.run(int(i)) for i in b.get("run_ids", [])]
        if not runs or any(r is None for r in runs):
            abort(400, "choose at least one run")
        names = [n for n in b.get("names", FITTABLE) if n in FITTABLE]
        if not names:
            abort(400, "choose at least one parameter to fit")
        start = plant_or_404(b.get("plant_id"))
        start_params = DEFAULT_PARAMS if start["hidden"] else start["params"]
        data = []
        for r in runs:
            c = r["cols"]
            data.append({k: [row[c.index(k)] or 0.0 for row in r["rows"]]
                         for k in ("ms", "u", "omega", "A", "Ig", "L")})
        t0 = time.time()
        res = twin.fit(data, start_params, names)
        res["seconds"] = time.time() - t0
        res["start"] = {n: full_params(start_params)[n] for n in names}
        res["t"] = [[x / 1000 for x in d["ms"]] for d in data]
        res["run_names"] = [r["name"] for r in runs]
        # Ground truth is shown only for a revealed bench the runs came from
        truth = {r["plant_id"] for r in runs}
        if len(truth) == 1 and None not in truth:
            p = db.plant(truth.pop())
            if p and not p["hidden"]:
                res["truth"] = {n: p["params"][n] for n in names}
                res["truth_name"] = p["name"]
        for tr in res["traces"]:
            for k in tr:
                tr[k] = decimate(tr[k], 3000)
        res["t"] = [decimate(t, 3000) for t in res["t"]]
        return jsonify(res)

    # ---------------------------------------------------------------- live
    def session(sid):
        s = live.get(sid)
        if not s:
            abort(404, "live session expired: press Start again")
        s["used"] = time.time()
        return s

    @app.post("/api/live/start")
    def live_start():
        b = body()
        plant = plant_or_404(b.get("plant_id"))
        design_id, design = design_from(b)
        loop = ControlLoop(plant["params"], design, b.get("controller", "open"),
                           b.get("estimator", "raw"), b.get("avg_window", 4),
                           b.get("u_dz", 0.0), b.get("seed", int(time.time())))
        sid = uuid.uuid4().hex
        with live_lock:
            now = time.time()
            for k in [k for k, s in live.items() if now - s["used"] > 900]:
                del live[k]
            live[sid] = {"loop": loop, "rows": [], "used": now, "lock": threading.Lock(),
                         "plant_id": plant["id"], "design_id": design_id,
                         "log": [{"t": 0.0, "controller": loop.controller_name,
                                  "estimator": loop.estimator_name}]}
        return jsonify(id=sid, dt=loop.dt)

    @app.post("/api/live/step")
    def live_step():
        b = body()
        s = session(b["id"])
        with s["lock"]:
            loop = s["loop"]
            n = max(1, min(80, int(round(float(b.get("seconds", 0.05)) / loop.dt))))
            out = [loop.tick(float(b.get("r", 0)), int(b.get("L", 0)), float(b.get("u", 0)))
                   for _ in range(n)]
            if len(s["rows"]) < 120_000:         # record up to 10 minutes
                s["rows"].extend(out)
            return jsonify(rows=out, theta=loop.bench.th, recorded=len(s["rows"]))

    @app.post("/api/live/config")
    def live_config():
        b = body()
        s = session(b["id"])
        with s["lock"]:
            loop = s["loop"]
            loop.configure(b.get("controller", loop.controller_name),
                           b.get("estimator", loop.estimator_name),
                           b.get("avg_window"), b.get("u_dz"))
            s["log"].append({"t": loop.bench.t, "controller": loop.controller_name,
                             "estimator": loop.estimator_name})
        return jsonify(ok=True)

    @app.post("/api/live/save")
    def live_save():
        b = body()
        s = session(b["id"])
        with s["lock"]:
            rows = list(s["rows"])
        if not rows:
            abort(400, "nothing recorded yet")
        plant = db.plant(s["plant_id"])
        m = run_metrics(rows, COLUMNS, plant)
        rid = db.add_run(b.get("name") or "Live session", "live", rows, plant_id=s["plant_id"],
                         design_id=s["design_id"], config={"modes": s["log"]}, metrics=m)
        return jsonify(id=rid)

    @app.post("/api/live/clear")
    def live_clear():
        s = session(body()["id"])
        with s["lock"]:
            s["rows"].clear()
        return jsonify(ok=True)

    @app.post("/api/live/stop")
    def live_stop():
        live.pop(body().get("id"), None)
        return jsonify(ok=True)

    return app


def parse_csv(text):
    """Rows and column names from a firmware or simulator CSV, with or without a header."""
    lines = [l for l in csv.reader(io.StringIO(text)) if l and any(x.strip() for x in l)]
    if not lines:
        raise ValueError("the file is empty")
    first = [x.strip() for x in lines[0]]
    try:
        [float(x) for x in first]
        header = None
    except ValueError:
        header, lines = first, lines[1:]
    if header is None:
        n = len(first)
        if n == 7:
            header = list(FIRMWARE_COLUMNS)
        elif n == 6:
            header = ["ms", "u", "omega", "V", "A", "g"]   # the belt firmware with a load cell
        else:
            raise ValueError(f"{n} columns without a header: expected ms,u,omega,V,A,Ig,L")
    missing = [c for c in ("ms", "u", "omega") if c not in header]
    if missing:
        raise ValueError(f"missing columns: {', '.join(missing)}")
    rows = []
    for l in lines:
        if len(l) != len(header):
            continue                                  # skip partial serial lines
        try:
            rows.append([float(x) if x.strip() else None for x in l])
        except ValueError:
            continue
    if len(rows) < 10:
        raise ValueError("fewer than 10 valid rows")
    zero = ("V", "A", "Ig", "L")                      # absent sensors read as zero
    out = []
    for r in rows:
        rec = dict(zip(header, r))
        out.append(tuple(0.0 if rec.get(c) is None and c in zero else rec.get(c) for c in COLUMNS))
    return out, list(COLUMNS)
