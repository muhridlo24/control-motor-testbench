"""SQLite storage for plants, designs, runs and their samples.

Open bench.db with any SQLite browser to query your runs directly, for example:
    SELECT run_id, AVG(A * V) FROM samples GROUP BY run_id;
"""
import json
import sqlite3
import time
from contextlib import contextmanager

from .loop import COLUMNS

SCHEMA = """
CREATE TABLE IF NOT EXISTS plants (
    id INTEGER PRIMARY KEY, name TEXT NOT NULL, params TEXT NOT NULL,
    hidden INTEGER NOT NULL DEFAULT 0, notes TEXT DEFAULT '', created REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS designs (
    id INTEGER PRIMARY KEY, name TEXT NOT NULL, data TEXT NOT NULL,
    active INTEGER NOT NULL DEFAULT 0, created REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS runs (
    id INTEGER PRIMARY KEY, name TEXT NOT NULL, source TEXT NOT NULL,
    plant_id INTEGER, design_id INTEGER, config TEXT, metrics TEXT,
    notes TEXT DEFAULT '', created REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS samples (
    run_id INTEGER NOT NULL REFERENCES runs(id) ON DELETE CASCADE,
    k INTEGER NOT NULL,
    ms REAL, u REAL, omega REAL, V REAL, A REAL, Ig REAL, L INTEGER,
    r REAL, w_hat REAL, d_hat REAL, w_true REAL, Vg REAL,
    PRIMARY KEY (run_id, k)
);
"""


class DB:
    def __init__(self, path):
        self.path = path
        with self.conn() as c:
            c.executescript(SCHEMA)

    @contextmanager
    def conn(self):
        c = sqlite3.connect(self.path)
        c.row_factory = sqlite3.Row
        c.execute("PRAGMA foreign_keys = ON")
        try:
            yield c
            c.commit()
        finally:
            c.close()

    # ------------------------------------------------------------- plants
    def add_plant(self, name, params, hidden=False, notes=""):
        with self.conn() as c:
            cur = c.execute("INSERT INTO plants (name, params, hidden, notes, created) VALUES (?,?,?,?,?)",
                            (name, json.dumps(params), int(hidden), notes, time.time()))
            return cur.lastrowid

    def plants(self):
        with self.conn() as c:
            return [self._plant(r) for r in c.execute("SELECT * FROM plants ORDER BY id")]

    def plant(self, pid):
        with self.conn() as c:
            r = c.execute("SELECT * FROM plants WHERE id = ?", (pid,)).fetchone()
            return self._plant(r) if r else None

    def update_plant(self, pid, **fields):
        if "params" in fields:
            fields["params"] = json.dumps(fields["params"])
        if "hidden" in fields:
            fields["hidden"] = int(fields["hidden"])
        self._update("plants", pid, fields)

    def delete_plant(self, pid):
        with self.conn() as c:
            c.execute("DELETE FROM plants WHERE id = ?", (pid,))

    @staticmethod
    def _plant(r):
        d = dict(r)
        d["params"] = json.loads(d["params"])
        d["hidden"] = bool(d["hidden"])
        return d

    # ------------------------------------------------------------ designs
    def add_design(self, name, data, active=True):
        with self.conn() as c:
            if active:
                c.execute("UPDATE designs SET active = 0")
            cur = c.execute("INSERT INTO designs (name, data, active, created) VALUES (?,?,?,?)",
                            (name, json.dumps(data), int(active), time.time()))
            return cur.lastrowid

    def designs(self):
        with self.conn() as c:
            return [self._design(r) for r in c.execute("SELECT * FROM designs ORDER BY id DESC")]

    def design(self, did=None):
        """The design with this id, or the active one."""
        with self.conn() as c:
            if did is None:
                r = c.execute("SELECT * FROM designs ORDER BY active DESC, id DESC LIMIT 1").fetchone()
            else:
                r = c.execute("SELECT * FROM designs WHERE id = ?", (did,)).fetchone()
            return self._design(r) if r else None

    def activate_design(self, did):
        with self.conn() as c:
            c.execute("UPDATE designs SET active = (id = ?)", (did,))

    def delete_design(self, did):
        with self.conn() as c:
            c.execute("DELETE FROM designs WHERE id = ?", (did,))

    @staticmethod
    def _design(r):
        d = dict(r)
        d["data"] = json.loads(d["data"])
        d["active"] = bool(d["active"])
        return d

    # --------------------------------------------------------------- runs
    def add_run(self, name, source, rows, cols=COLUMNS, plant_id=None, design_id=None,
                config=None, metrics=None, notes=""):
        idx = [cols.index(c) if c in cols else None for c in COLUMNS]
        with self.conn() as c:
            cur = c.execute(
                "INSERT INTO runs (name, source, plant_id, design_id, config, metrics, notes, created)"
                " VALUES (?,?,?,?,?,?,?,?)",
                (name, source, plant_id, design_id, json.dumps(config or {}),
                 json.dumps(metrics or {}), notes, time.time()))
            rid = cur.lastrowid
            c.executemany(
                f"INSERT INTO samples (run_id, k, {', '.join(COLUMNS)}) VALUES (?, ?{', ?' * len(COLUMNS)})",
                ((rid, k, *[None if i is None else row[i] for i in idx]) for k, row in enumerate(rows)))
            return rid

    def runs(self):
        with self.conn() as c:
            q = ("SELECT runs.*, plants.name AS plant_name, designs.name AS design_name,"
                 " (SELECT COUNT(*) FROM samples WHERE run_id = runs.id) AS n"
                 " FROM runs LEFT JOIN plants ON plants.id = runs.plant_id"
                 " LEFT JOIN designs ON designs.id = runs.design_id ORDER BY runs.id DESC")
            return [self._run(r) for r in c.execute(q)]

    def run(self, rid, with_samples=True):
        with self.conn() as c:
            r = c.execute("SELECT * FROM runs WHERE id = ?", (rid,)).fetchone()
            if not r:
                return None
            out = self._run(r)
            if with_samples:
                rows = c.execute(f"SELECT {', '.join(COLUMNS)} FROM samples WHERE run_id = ? ORDER BY k",
                                 (rid,)).fetchall()
                out["cols"] = COLUMNS
                out["rows"] = [tuple(x) for x in rows]
            return out

    def update_run(self, rid, **fields):
        if "metrics" in fields:
            fields["metrics"] = json.dumps(fields["metrics"])
        self._update("runs", rid, fields)

    def delete_run(self, rid):
        with self.conn() as c:
            c.execute("DELETE FROM runs WHERE id = ?", (rid,))

    @staticmethod
    def _run(r):
        d = dict(r)
        d["config"] = json.loads(d["config"] or "{}")
        d["metrics"] = json.loads(d["metrics"] or "{}")
        return d

    def _update(self, table, rid, fields):
        if not fields:
            return
        sets = ", ".join(f"{k} = ?" for k in fields)
        with self.conn() as c:
            c.execute(f"UPDATE {table} SET {sets} WHERE id = ?", (*fields.values(), rid))
