"""Checks that the simulator matches the numbers in the build guide and the app API works."""
import io
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from benchsim import metrics  # noqa: E402
from benchsim.app import create_app  # noqa: E402
from benchsim.design import fit_first_order, full_design  # noqa: E402
from benchsim.loop import COLUMNS, run_experiment  # noqa: E402
from benchsim.plant import DEFAULT_PARAMS  # noqa: E402
from benchsim import twin  # noqa: E402


def _col(rows, name):
    return np.array([r[COLUMNS.index(name)] for r in rows])


def test_open_loop_speeds_match_guide():
    rows = run_experiment(None, None, {"T": 8, "u_steps": [[0, 0.5]], "load_steps": [[0, 0], [3, 1], [5, 3]]})
    w = _col(rows, "w_true")
    assert 15.5 < w[590] < 17          # about 16 rad/s with no load
    assert 11 < w[990] < 13            # about 12 with one resistor
    assert 9 < w[-1] < 10.5            # 9-10 with three


def test_model_fit_recovers_guide_values():
    rows = run_experiment(None, None, {"T": 4, "u_steps": [[0, 0], [1, 0.5]]})
    f = fit_first_order(_col(rows, "ms"), _col(rows, "u"), _col(rows, "omega"), _col(rows, "L"))
    assert 30 <= f["K"] <= 35
    assert 0.07 <= f["tau"] <= 0.09


def test_lqr_beats_pi_on_load_steps():
    d = full_design(32.7, 0.082)
    cfg = {"T": 9, "r_steps": [[0, 10]], "load_steps": [[0, 0], [3, 1], [5, 2], [7, 3]]}
    m = {}
    for c, e in [("pi", "raw"), ("lqr", "kf")]:
        rows = run_experiment(None, d, {**cfg, "controller": c, "estimator": e})
        m[c] = metrics.compute(rows, COLUMNS)
    assert m["lqr"]["dip_pct"] < m["pi"]["dip_pct"]
    assert m["lqr"]["recovery_s"] < m["pi"]["recovery_s"]
    assert m["lqr"]["load_estimate"]["r2"] > 0.9


def test_twin_fit_recovers_changed_inertia():
    truth = {**DEFAULT_PARAMS, "J": 3.0e-3, "T_COUL": 0.05}
    runs = []
    for cfg in ({"T": 3, "u_steps": [[0, 0], [0.5, 0.5]]},
                {"T": 6, "u_steps": [[0, 0.6]], "load_steps": [[0, 0], [2, 1], [4, 3]]}):
        rows = run_experiment(truth, None, cfg)
        runs.append({k: list(_col(rows, k)) for k in ("ms", "u", "omega", "A", "Ig", "L")})
    res = twin.fit(runs, DEFAULT_PARAMS, ["J", "T_COUL"])
    assert abs(res["fitted"]["J"] / truth["J"] - 1) < 0.1
    assert abs(res["fitted"]["T_COUL"] / truth["T_COUL"] - 1) < 0.2


@pytest.fixture
def client(tmp_path):
    return create_app(tmp_path / "test.db").test_client()


def test_api_flow(client):
    st = client.get("/api/state").get_json()
    assert st["plants"] and st["designs"]
    pid = st["plants"][0]["id"]
    res = client.post("/api/experiment", json={
        "plant_id": pid, "save": True, "name": "step",
        "config": {"T": 4, "u_steps": [[0, 0], [1, 0.5]]}, "variants": [{"controller": "open", "estimator": "raw"}],
    }).get_json()
    rid = res["results"][0]["run_id"]
    fit = client.post("/api/design/fit", json={"run_id": rid}).get_json()
    assert 30 < fit["K"] < 35
    csv = client.get(f"/api/runs/{rid}/csv?format=firmware").get_data(as_text=True)
    assert csv.splitlines()[0] == "ms,u,omega,V,A,Ig,L"
    up = client.post("/api/runs/import", data={"file": (io.BytesIO(csv.encode()), "real.csv"), "name": "real"},
                     content_type="multipart/form-data").get_json()
    assert up["n"] == 800
    tw = client.post("/api/twin", json={"run_ids": [up["id"]], "names": ["J"], "plant_id": pid}).get_json()
    assert abs(tw["fitted"]["J"] / DEFAULT_PARAMS["J"] - 1) < 0.1


def test_live_session(client):
    sid = client.post("/api/live/start", json={"controller": "pi", "estimator": "kf"}).get_json()["id"]
    for _ in range(40):
        out = client.post("/api/live/step", json={"id": sid, "seconds": 0.05, "r": 10, "L": 2}).get_json()
    assert abs(out["rows"][-1][COLUMNS.index("w_true")] - 10) < 0.5
    client.post("/api/live/config", json={"id": sid, "controller": "lqr", "estimator": "kf"})
    out = client.post("/api/live/step", json={"id": sid, "seconds": 0.05, "r": 10, "L": 2}).get_json()
    assert abs(out["rows"][-1][COLUMNS.index("w_true")] - 10) < 0.5      # bumpless switch
    assert client.post("/api/live/save", json={"id": sid, "name": "live"}).get_json()["id"]


def test_mystery_plant_is_hidden(client):
    client.post("/api/plants/mystery", json={})
    st = client.get("/api/state").get_json()
    hidden = [p for p in st["plants"] if p["hidden"]]
    assert hidden and hidden[0]["params"] is None
