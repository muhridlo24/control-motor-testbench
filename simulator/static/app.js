/* P1 Bench Simulator front end. Talks to the Flask API in benchsim/app.py. */
"use strict";

// ------------------------------------------------------------------ helpers
const $ = (id) => document.getElementById(id);
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const COLORS = ["#2563eb", "#e8590c", "#16a34a", "#9333ea", "#db2777", "#0891b2", "#ca8a04"];
const GREY = "#8d95a6";

async function api(url, body, method) {
  const opts = { method: method || (body === undefined ? "GET" : "POST"), headers: {} };
  if (body instanceof FormData) opts.body = body;
  else if (body !== undefined) { opts.body = JSON.stringify(body); opts.headers["Content-Type"] = "application/json"; }
  const res = await fetch(url, opts);
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.error || `${res.status} ${res.statusText}`);
  return data;
}

let toastTimer;
function toast(msg, err) {
  const t = $("toast");
  t.textContent = msg;
  t.className = "show" + (err ? " err" : "");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => (t.className = ""), err ? 5000 : 2500);
}
async function guarded(fn) {
  try { return await fn(); } catch (e) { console.error(e); toast(e.message, true); }
}

const fmt = (v, d = 3) => (v === null || v === undefined || Number.isNaN(v) ? "—" : Number(v).toFixed(d));
const fmtg = (v) => (v === null || v === undefined ? "—" : Math.abs(v) < 1e-3 || Math.abs(v) >= 1e4 ? Number(v).toExponential(3) : Number(v).toPrecision(4));
const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));

function parseSteps(s) {
  if (!s || !s.trim()) return [];
  return s.split(",").map((p) => p.trim()).filter(Boolean).map((p) => {
    const [t, v] = p.split(":").map(Number);
    if (Number.isNaN(t) || Number.isNaN(v)) throw new Error(`Bad step "${p}": use time:value`);
    return [t, v];
  });
}
const stepsText = (arr) => arr.map(([t, v]) => `${t}:${v}`).join(", ");

function col(rows, cols, name) {
  const i = cols.indexOf(name);
  return rows.map((r) => r[i]);
}
function xy(rows, cols, name, f) {
  const it = cols.indexOf("ms"), i = cols.indexOf(name);
  return rows.map((r) => ({ x: r[it] / 1000, y: f ? f(r[i], r) : r[i] }));
}

// ------------------------------------------------------------------ charts
function themeColor(v) { return getComputedStyle(document.documentElement).getPropertyValue(v).trim(); }

function makeChart(canvas, { title, y, y2, x = "t (s)", type = "line" }) {
  const scales = {
    x: { type: type === "bar" ? "category" : "linear", title: { display: !!x && type !== "bar", text: x },
         grid: { color: themeColor("--grid") }, ticks: { color: themeColor("--muted") } },
    y: { title: { display: true, text: y }, grid: { color: themeColor("--grid") }, ticks: { color: themeColor("--muted") } },
  };
  if (y2) scales.y2 = { position: "right", title: { display: true, text: y2 }, grid: { drawOnChartArea: false },
                        ticks: { color: themeColor("--muted") } };
  return new Chart($(canvas), {
    type,
    data: { datasets: [] },
    options: {
      animation: false, responsive: true, maintainAspectRatio: false, parsing: type === "bar",
      normalized: true, spanGaps: true,
      interaction: { mode: "nearest", axis: "x", intersect: false },
      elements: { point: { radius: 0 }, line: { borderWidth: 1.6, tension: 0 } },
      scales,
      plugins: {
        title: { display: !!title, text: title, color: themeColor("--ink"), align: "start", font: { weight: "600" } },
        legend: { labels: { boxWidth: 12, color: themeColor("--ink") } },
        decimation: { enabled: type !== "bar", algorithm: "min-max" },
        tooltip: { callbacks: { label: (c) => `${c.dataset.label}: ${fmtg(c.parsed.y)}` } },
      },
    },
  });
}

function setSeries(chart, series) {
  chart.data.datasets = series.map((s, i) => ({
    label: s.label, data: s.data, yAxisID: s.axis || "y",
    borderColor: s.color || COLORS[i % COLORS.length],
    backgroundColor: s.fill || s.color || COLORS[i % COLORS.length],
    borderDash: s.dash || [], stepped: s.stepped || false,
    borderWidth: s.width || 1.6, showLine: s.showLine !== false,
    pointRadius: s.points || 0, order: s.order ?? i,
  }));
  chart.update("none");
}

// ------------------------------------------------------------------ app state
const S = { plants: [], designs: [], runs: [], paramInfo: {}, defaults: {}, fittable: [],
            plantId: null, design: null };

function curPlant() { return S.plants.find((p) => p.id === S.plantId) || S.plants[0]; }

async function loadState() {
  const st = await api("/api/state");
  Object.assign(S, { plants: st.plants, designs: st.designs, paramInfo: st.param_info,
                     defaults: st.defaults, fittable: st.fittable });
  const saved = Number(localStorage.getItem("plantId"));
  if (!S.plants.some((p) => p.id === S.plantId)) S.plantId = S.plants.some((p) => p.id === saved) ? saved : S.plants[0].id;
  $("plantSel").innerHTML = S.plants.map((p) => `<option value="${p.id}">${esc(p.name)}${p.hidden ? " 🔒" : ""}</option>`).join("");
  $("plantSel").value = S.plantId;
  const active = S.designs.find((d) => d.active) || S.designs[0];
  S.design = active || null;
  $("designSel").innerHTML = S.designs.map((d) => `<option value="${d.id}">${esc(d.name)}</option>`).join("");
  if (active) $("designSel").value = active.id;
  renderPlants();
  renderDesignList();
  $("twStart").innerHTML = $("plantSel").innerHTML;
  $("twStart").value = S.plantId;
}

async function loadRuns() {
  S.runs = (await api("/api/runs")).runs;
  renderRuns();
  const opts = S.runs.map((r) => `<option value="${r.id}">#${r.id} ${esc(r.name)}</option>`).join("");
  const keep = $("dsRun").value;
  $("dsRun").innerHTML = opts || `<option value="">(no runs yet)</option>`;
  if (keep && S.runs.some((r) => String(r.id) === keep)) $("dsRun").value = keep;
  renderTwinRuns();
}

$("plantSel").onchange = () => {
  S.plantId = Number($("plantSel").value);
  localStorage.setItem("plantId", S.plantId);
  $("twStart").value = S.plantId;
  liveInvalidate();
  renderPlants();
};
$("designSel").onchange = () => guarded(async () => {
  await api(`/api/designs/${$("designSel").value}/activate`, {});
  await loadState();
  liveInvalidate();
  toast("Active design changed");
});

// tabs
document.querySelectorAll("#tabs button").forEach((b) => (b.onclick = () => {
  document.querySelectorAll("#tabs button").forEach((x) => x.classList.toggle("active", x === b));
  document.querySelectorAll(".tab").forEach((t) => t.classList.toggle("active", t.id === "tab-" + b.dataset.tab));
  localStorage.setItem("tab", b.dataset.tab);
}));

function segment(id, onChange) {
  const el = $(id);
  el.querySelectorAll("button").forEach((b) => (b.onclick = () => {
    el.querySelectorAll("button").forEach((x) => x.classList.toggle("on", x === b));
    onChange(b.dataset.v);
  }));
  return {
    get: () => el.querySelector("button.on").dataset.v,
    set: (v) => el.querySelectorAll("button").forEach((x) => x.classList.toggle("on", x.dataset.v === String(v))),
  };
}

// ================================================================== LIVE BENCH
const WINDOW_S = 10;
const live = { id: null, running: false, debt: 0, t: 0, lastU: 0, theta: 0, series: null };
const lc = {
  speed: makeChart("lcSpeed", { title: "Speed", y: "rad/s" }),
  u: makeChart("lcU", { title: "Command and load", y: "u", y2: "L (resistors)" }),
  power: makeChart("lcPower", { title: "Power", y: "W" }),
  load: makeChart("lcLoad", { title: "Load estimate vs generator current", y: "d̂ (command units)", y2: "Ig (A)" }),
};

function liveResetSeries() {
  live.series = { w: [], wm: [], wh: [], r: [], u: [], L: [], pin: [], pl: [], d: [], ig: [] };
  setSeries(lc.speed, [
    { label: "ω encoder (raw)", data: live.series.wm, color: GREY, width: 1, order: 3 },
    { label: "ω true", data: live.series.w, color: COLORS[0], width: 2 },
    { label: "ω̂ used by controller", data: live.series.wh, color: COLORS[1] },
    { label: "set point", data: live.series.r, color: COLORS[2], dash: [6, 4] },
  ]);
  setSeries(lc.u, [
    { label: "u", data: live.series.u, color: COLORS[0] },
    { label: "L", data: live.series.L, color: COLORS[1], axis: "y2", stepped: true },
  ]);
  setSeries(lc.power, [
    { label: "P in (V·A)", data: live.series.pin, color: COLORS[0] },
    { label: "P into resistors", data: live.series.pl, color: COLORS[1] },
  ]);
  setSeries(lc.load, [
    { label: "d̂ (Kalman)", data: live.series.d, color: COLORS[3] },
    { label: "Ig measured", data: live.series.ig, color: COLORS[1], axis: "y2" },
  ]);
}
liveResetSeries();

const liveMode = segment("liveMode", (v) => {
  $("liveUBox").classList.toggle("hidden", v !== "open");
  $("liveRBox").classList.toggle("hidden", v === "open");
  if (v === "open") { $("liveU").value = live.lastU.toFixed(2); $("liveUVal").textContent = live.lastU.toFixed(2); }
  liveConfigure();
});
const liveEst = segment("liveEst", () => liveConfigure());
const liveL = segment("liveL", () => {});
$("liveU").oninput = () => ($("liveUVal").textContent = Number($("liveU").value).toFixed(2));
$("liveR").oninput = () => ($("liveRVal").textContent = Number($("liveR").value).toFixed(1));

document.addEventListener("keydown", (e) => {
  if (!$("tab-live").classList.contains("active")) return;
  if (["INPUT", "SELECT", "TEXTAREA"].includes(document.activeElement.tagName)) return;
  if ("0123".includes(e.key)) liveL.set(e.key);
  if (e.key === " ") { e.preventDefault(); $("liveStart").click(); }
});

function liveInvalidate() {
  if (live.id) api("/api/live/stop", { id: live.id }).catch(() => {});
  live.id = null;
  live.running = false;
  $("liveStart").textContent = "▶ Start";
}

async function liveConfigure() {
  if (!live.id) return;
  await guarded(() => api("/api/live/config", { id: live.id, controller: liveMode.get(), estimator: liveEst.get() }));
}

async function liveEnsure() {
  if (live.id) return;
  if (!S.design) throw new Error("Save a controller design first (Design tab)");
  const res = await api("/api/live/start", { plant_id: S.plantId, controller: liveMode.get(), estimator: liveEst.get() });
  live.id = res.id;
  live.t = 0; live.debt = 0;
  liveResetSeries();
}

$("liveStart").onclick = () => guarded(async () => {
  if (live.running) { live.running = false; $("liveStart").textContent = "▶ Start"; return; }
  await liveEnsure();
  live.running = true;
  $("liveStart").textContent = "⏸ Pause";
  liveLoop();
});
$("liveReset").onclick = () => { liveInvalidate(); liveResetSeries(); liveReadouts(null); $("liveRec").textContent = "0 samples"; };
$("liveSave").onclick = () => guarded(async () => {
  if (!live.id) throw new Error("Start the bench first");
  const r = await api("/api/live/save", { id: live.id, name: $("liveName").value });
  toast(`Saved as run #${r.id}`);
  loadRuns();
});
$("liveClear").onclick = () => guarded(async () => {
  if (live.id) await api("/api/live/clear", { id: live.id });
  $("liveRec").textContent = "0 samples";
});

async function liveLoop() {
  let last = performance.now();
  while (live.running && live.id) {
    await sleep(40);
    const now = performance.now();
    live.debt += Math.min((now - last) / 1000, 0.3) * Number($("liveRate").value);
    last = now;
    const n = Math.floor(live.debt / 0.005 + 1e-9);
    if (n < 1) continue;
    live.debt -= n * 0.005;
    let res;
    try {
      res = await api("/api/live/step", {
        id: live.id, seconds: n * 0.005, L: Number(liveL.get()),
        u: Number($("liveU").value), r: liveMode.get() === "open" ? 0 : Number($("liveR").value),
      });
    } catch (e) { toast(e.message, true); liveInvalidate(); break; }
    liveAppend(res.rows);
    live.theta = res.theta;
    $("liveRec").textContent = `${res.recorded} samples recorded (${(res.recorded * 0.005).toFixed(1)} s)`;
  }
}

// row: ms,u,omega,V,A,Ig,L,r,w_hat,d_hat,w_true,Vg
function liveAppend(rows) {
  const s = live.series;
  for (const r of rows) {
    const t = r[0] / 1000;
    s.w.push({ x: t, y: r[10] }); s.wm.push({ x: t, y: r[2] }); s.wh.push({ x: t, y: r[8] });
    s.r.push({ x: t, y: liveMode.get() === "open" ? null : r[7] });
    s.u.push({ x: t, y: r[1] }); s.L.push({ x: t, y: r[6] });
    s.pin.push({ x: t, y: r[3] * r[4] }); s.pl.push({ x: t, y: r[5] * r[11] });
    s.d.push({ x: t, y: r[9] }); s.ig.push({ x: t, y: r[5] });
  }
  const last = rows[rows.length - 1];
  live.t = last[0] / 1000;
  live.lastU = last[1];
  const t0 = live.t - WINDOW_S;
  for (const k in s) { const a = s[k]; let i = 0; while (i < a.length && a[i].x < t0) i++; if (i) a.splice(0, i); }
  for (const c of Object.values(lc)) {
    c.options.scales.x.min = Math.max(0, t0); c.options.scales.x.max = Math.max(WINDOW_S, live.t);
    c.update("none");
  }
  liveReadouts(last);
}

function liveReadouts(r) {
  const set = (id, v) => ($(id).textContent = v);
  if (!r) { ["roW", "roWm", "roWh", "roU", "roPin", "roPl", "roD", "roT"].forEach((id) => set(id, "0")); return; }
  set("roW", r[10].toFixed(2)); set("roWm", r[2].toFixed(2)); set("roWh", r[8].toFixed(2));
  set("roU", r[1].toFixed(3)); set("roPin", (r[3] * r[4]).toFixed(2) + " W"); set("roPl", (r[5] * r[11]).toFixed(2) + " W");
  set("roD", liveEst.get() === "kf" ? r[9].toFixed(3) : "—"); set("roT", (r[0] / 1000).toFixed(1) + " s");
  $("svgRotor").setAttribute("transform", `rotate(${(live.theta * 180 / Math.PI) % 360})`);
  $("svgSpeed").textContent = `${r[10].toFixed(1)} rad/s`;
  $("svgDrive").textContent = `${r[4].toFixed(2)} A`;
  $("svgGen").textContent = `${r[5].toFixed(2)} A`;
  [...$("svgRes").children].forEach((el, i) => el.classList.toggle("on", i < r[6]));
}

// ================================================================== EXPERIMENTS
const VARIANTS = {
  open:   { controller: "open", estimator: "raw", label: "Open loop" },
  pi_raw: { controller: "pi", estimator: "raw", label: "PI, raw speed" },
  pi_avg: { controller: "pi", estimator: "avg", label: "PI, averaged speed" },
  pi_kf:  { controller: "pi", estimator: "kf", label: "PI + Kalman" },
  lqr_kf: { controller: "lqr", estimator: "kf", label: "LQR + Kalman + FF" },
  lqr_raw:{ controller: "lqr", estimator: "raw", label: "LQR, raw speed (no d̂)" },
};
const stair = [[0, 0]];
for (let k = 1; k <= 12; k++) stair.push([k * 0.5, +(k * 0.01).toFixed(2)]);
const PRESETS = {
  ol_step: { label: "Open-loop step (A1 model fit)", T: 4, u: "0:0, 1:0.5", r: "", L: "0:0", v: ["open"], name: "Open-loop step u=0.5",
             info: "Step u from 0 to 0.5 at t = 1 s with no load. Save it, then fit K and τ in the Design tab. Try u = 0.3 and 0.7, and L = 1 or 3." },
  ol_load: { label: "Open-loop load steps", T: 8, u: "0:0.5", r: "", L: "0:0, 3:1, 5:3", v: ["open"], name: "Open-loop load steps",
             info: "Constant u = 0.5 while the load goes 0 → 1 → 3 resistors: the disturbance with no controller." },
  deadzone: { label: "Dead-zone staircase (A1)", T: 6.5, u: stepsText(stair), r: "", L: "0:0", v: ["open"], name: "Dead-zone staircase",
              info: "u rises by 0.01 every 0.5 s. The first step where the shaft keeps turning is your dead zone u_dz." },
  sp_step: { label: "Set-point step 0 → 10 rad/s (A7)", T: 3, u: "", r: "0:0, 0.5:10", L: "0:0", v: ["pi_raw", "pi_kf", "lqr_kf"], name: "Set-point step",
             info: "Rise time, overshoot and settling time, empty bench." },
  load_steps: { label: "Load steps 0 → 1 → 2 → 3 at 10 rad/s (A6/A7)", T: 9, u: "", r: "0:10", L: "0:0, 3:1, 5:2, 7:3",
                v: ["pi_raw", "pi_kf", "lqr_kf"], name: "Load steps",
                info: "The main comparison: speed dip and recovery to ±2 % for each load step." },
  staircase: { label: "Load staircase: estimator check (A7)", T: 13, u: "", r: "0:10", L: "0:0, 3:1, 6:2, 9:3", v: ["pi_kf", "lqr_kf"],
               name: "Estimator check", info: "Mean d̂ against mean generator current at each level: the sensorless load measurement (R²)." },
  steady: { label: "Steady running 60 s (energy)", T: 60, u: "", r: "0:10", L: "0:2", v: ["pi_raw", "pi_kf", "lqr_kf"], name: "Steady running L2",
            info: "60 s at 10 rad/s with a fixed load. Compare RMS error, RMS command, energy in and efficiency. Repeat for L = 0, 1, 2, 3." },
  custom: { label: "Custom", T: 8, u: "", r: "0:10", L: "0:0, 3:2", v: ["pi_kf"], name: "Custom test", info: "Edit any field." },
};
$("expPreset").innerHTML = Object.entries(PRESETS).map(([k, p]) => `<option value="${k}">${esc(p.label)}</option>`).join("");
$("expVariants").innerHTML = Object.entries(VARIANTS).map(([k, v]) =>
  `<label><input type="checkbox" value="${k}"> ${esc(v.label)}</label>`).join("");
function applyPreset(k) {
  const p = PRESETS[k];
  $("expT").value = p.T; $("expU").value = p.u; $("expR").value = p.r; $("expL").value = p.L;
  $("expName").value = p.name; $("expPresetInfo").textContent = p.info;
  $("expVariants").querySelectorAll("input").forEach((i) => (i.checked = p.v.includes(i.value)));
}
$("expPreset").onchange = () => applyPreset($("expPreset").value);
$("expPreset").value = "load_steps";
applyPreset("load_steps");

const ec = {
  speed: makeChart("ecSpeed", { title: "Speed (true)", y: "rad/s" }),
  u: makeChart("ecU", { title: "Command u and load", y: "u", y2: "L" }),
  load: makeChart("ecLoad", { title: "Load estimate d̂ and generator current", y: "d̂", y2: "Ig (A)" }),
  energy: makeChart("ecEnergy", { title: "Energy over the test", y: "J", type: "bar" }),
};

function expConfig() {
  return {
    T: Number($("expT").value), seed: Number($("expSeed").value),
    u_steps: parseSteps($("expU").value), r_steps: parseSteps($("expR").value), load_steps: parseSteps($("expL").value),
    avg_window: Number($("expAvg").value), u_dz: Number($("expDz").value),
  };
}

$("expRun").onclick = () => guarded(async () => {
  const variants = [...$("expVariants").querySelectorAll("input:checked")].map((i) => VARIANTS[i.value]);
  if (!variants.length) throw new Error("Choose at least one controller");
  $("expStatus").textContent = "Running…";
  const t0 = performance.now();
  const res = await api("/api/experiment", {
    plant_id: S.plantId, config: expConfig(), variants, save: $("expSave").checked, name: $("expName").value,
  });
  $("expStatus").textContent = `Done in ${((performance.now() - t0) / 1000).toFixed(1)} s` +
    ($("expSave").checked ? ` · saved runs ${res.results.map((r) => "#" + r.run_id).join(", ")}` : "");
  showResults(res.results, ec, "expTable", "expEvents");
  if ($("expSave").checked) loadRuns();
});

function metricsTable(results) {
  const cols = [
    ["Controller", (r) => esc(r.label)],
    ["Dip %", (r) => fmt(r.metrics.dip_pct, 1)], ["Recovery s", (r) => r.metrics.load_events && r.metrics.dip_pct !== undefined && r.metrics.recovery_s === null ? "not recovered" : fmt(r.metrics.recovery_s, 3)],
    ["RMS err rad/s", (r) => fmt(r.metrics.rms_err, 3)], ["RMS u", (r) => fmt(r.metrics.rms_u, 3)],
    ["Rise s", (r) => fmt(r.metrics.rise_s, 3)], ["Overshoot %", (r) => fmt(r.metrics.overshoot_pct, 1)],
    ["Settling s", (r) => fmt(r.metrics.settling_s, 3)],
    ["Steady max err %", (r) => fmt(r.metrics.max_err_pct_steady, 2)],
    ["E in J", (r) => fmt(r.metrics.E_in_J, 2)], ["E load J", (r) => fmt(r.metrics.E_load_J, 2)],
    ["Efficiency", (r) => r.metrics.efficiency == null ? "—" : (r.metrics.efficiency * 100).toFixed(1) + " %"],
    ["d̂ vs Ig R²", (r) => r.metrics.load_estimate ? fmt(r.metrics.load_estimate.r2, 4) : "—"],
  ];
  const used = cols.filter(([, f], i) => i === 0 || results.some((r) => f(r) !== "—"));
  return `<table><tr>${used.map(([h], i) => `<th class="${i ? "num" : ""}">${h}</th>`).join("")}</tr>` +
    results.map((r) => `<tr>${used.map(([, f], i) => `<td class="${i ? "num" : ""}">${f(r)}</td>`).join("")}</tr>`).join("") + "</table>" +
    `<p class="hint">Metrics use the ${esc(results[0]?.metrics.speed_source || "true speed")}.</p>`;
}

function eventsTable(results) {
  const any = results.filter((r) => r.metrics.load_events);
  if (!any.length) return "";
  const ev = any[0].metrics.load_events;
  const closed = ev[0].dip_pct !== undefined;
  let h = `<h4>Per load step</h4><table><tr><th>Controller</th>${ev.map((e) => `<th class="num">t=${e.t}s L${e.from}→${e.to}</th>`).join("")}</tr>`;
  for (const r of any) {
    h += `<tr><td>${esc(r.label)}</td>` + r.metrics.load_events.map((e) => `<td class="num">${closed
      ? `${fmt(e.dip_pct, 1)} % / ${e.recovery_s === null ? "∞" : fmt(e.recovery_s, 2) + " s"}`
      : `−${fmt(e.drop_pct, 1)} % speed`}</td>`).join("") + "</tr>";
  }
  return h + `</table><p class="hint">${closed ? "Dip / recovery to ±2 %." : "Steady speed drop, open loop."}</p>`;
}

function showResults(results, charts, tableId, eventsId) {
  $(tableId).innerHTML = metricsTable(results);
  if (eventsId) $(eventsId).innerHTML = eventsTable(results);
  const first = results[0];
  const speed = results.map((r, i) => ({ label: r.label, data: xy(r.rows, r.cols, "w_true"), color: COLORS[i % COLORS.length] }));
  if (results.length === 1) speed.unshift({ label: "ω encoder (raw)", data: xy(first.rows, first.cols, "omega"), color: GREY, width: 1, order: 9 });
  if (col(first.rows, first.cols, "r").some((v) => v)) speed.push({ label: "set point", data: xy(first.rows, first.cols, "r"), color: GREY, dash: [6, 4] });
  setSeries(charts.speed, speed);
  setSeries(charts.u, [
    ...results.map((r, i) => ({ label: r.label, data: xy(r.rows, r.cols, "u"), color: COLORS[i % COLORS.length] })),
    { label: "L", data: xy(first.rows, first.cols, "L"), color: GREY, axis: "y2", stepped: true, dash: [3, 3] },
  ]);
  if (charts.load) {
    const kf = results.filter((r) => r.cols && col(r.rows, r.cols, "d_hat").some((v) => v));
    setSeries(charts.load, [
      ...kf.map((r) => ({ label: `d̂ ${r.label}`, data: xy(r.rows, r.cols, "d_hat"), color: COLORS[results.indexOf(r) % COLORS.length] })),
      { label: "Ig measured", data: xy(first.rows, first.cols, "Ig"), color: GREY, axis: "y2", width: 1 },
    ]);
  }
  if (charts.energy) {
    charts.energy.data = {
      labels: results.map((r) => r.label),
      datasets: [
        { label: "Energy in (supply)", data: results.map((r) => r.metrics.E_in_J), backgroundColor: COLORS[0] },
        { label: "Energy into resistors", data: results.map((r) => r.metrics.E_load_J), backgroundColor: COLORS[1] },
      ],
    };
    charts.energy.update("none");
  }
}

// ================================================================== DESIGN
const dc = {
  fit: makeChart("dcFit", { title: "Step response and fitted model", y: "rad/s" }),
  preview: makeChart("dcPreview", { title: "A6 preview: set-point step, then 3 resistors at t = 2.5 s", y: "rad/s" }),
};
let dsCurrent = null, dsTimer = null;

function dsFromDesign(d) {
  $("dsK").value = +d.K.toFixed(4); $("dsTau").value = +d.tau.toFixed(5); $("dsDt").value = d.dt;
  const st = d.settings;
  $("dsZeta").value = st.pi.zeta; $("dsTs").value = st.pi.Ts;
  $("dsQth").value = st.kf.q_theta; $("dsQw").value = st.kf.q_w; $("dsQd").value = st.kf.q_d;
  $("dsEmax").value = st.lqr.e_max; $("dsZmax").value = st.lqr.z_max; $("dsUmax").value = st.lqr.u_max;
}

function dsRequest() {
  const p = curPlant();
  return {
    K: Number($("dsK").value), tau: Number($("dsTau").value), dt: Number($("dsDt").value),
    cpr: p && p.params ? p.params.CPR : 1320,
    pi: { zeta: Number($("dsZeta").value), Ts: Number($("dsTs").value) },
    kf: { q_theta: Number($("dsQth").value), q_w: Number($("dsQw").value), q_d: Number($("dsQd").value) },
    lqr: { e_max: Number($("dsEmax").value), z_max: Number($("dsZmax").value), u_max: Number($("dsUmax").value) },
    source: dsCurrent?.source,
  };
}

const cplx = (e) => e.map(([re, im]) => (Math.abs(im) > 1e-9 ? `${fmtg(re)}${im >= 0 ? "+" : "−"}${fmtg(Math.abs(im))}j` : fmtg(re))).join(", ");

async function dsCompute() {
  const req = dsRequest();
  if (!(req.K > 0 && req.tau > 0)) return;
  const res = await api("/api/design/compute", req);
  dsCurrent = res.design;
  const d = res.design;
  $("dsPiOut").textContent = `Kp = ${fmtg(d.pi.Kp)}   Ki = ${fmtg(d.pi.Ki)}   ωn = ${fmtg(d.pi.wn)} rad/s\n` +
    `closed-loop poles (s): ${cplx(d.pi.poles)}` + (d.pi.Kp < 0 ? "\n⚠ Kp < 0: Ts is slower than the open loop; shorten Ts or lower ζ" : "");
  const mag = d.kf.eig.map(([re, im]) => Math.hypot(re, im));
  $("dsKfOut").textContent = `L = [${d.kf.L.map(fmtg).join(", ")}]\n` +
    `dlqe-style predictor gain A·L = [${d.kf.L_dlqe.map(fmtg).join(", ")}]\n` +
    `error eigenvalues |z| = ${mag.map(fmtg).join(", ")}  (time constants ${mag.map((m) => m > 0 && m < 1 ? fmtg(-d.dt / Math.log(m)) + " s" : "—").join(", ")})`;
  $("dsLqrOut").textContent = `Kl = [${d.lqr.Kl.map(fmtg).join(", ")}]   u = r/K + d̂ − Kl₀·(ω̂ − r) − Kl₁·z\n` +
    `closed-loop eigenvalues (z): ${cplx(d.lqr.eig)}`;
  $("dsSnippet").textContent = res.snippet;
}
function dsSchedule() { clearTimeout(dsTimer); dsTimer = setTimeout(() => guarded(dsCompute), 250); }
["dsK", "dsTau", "dsDt", "dsZeta", "dsTs", "dsQth", "dsQw", "dsQd", "dsEmax", "dsZmax", "dsUmax"].forEach((id) => ($(id).oninput = dsSchedule));

async function dsFit(runId) {
  const f = await api("/api/design/fit", { run_id: Number(runId) });
  $("dsK").value = +f.K.toFixed(4); $("dsTau").value = +f.tau.toFixed(5);
  $("dsFitInfo").innerHTML = `Run #${f.run_id}: step Δu = ${fmt(f.du, 2)} at t = ${fmt(f.t_step, 2)} s, load L${f.load ?? "?"} → ` +
    `<b>K = ${fmt(f.K, 2)} ± ${fmt(f.K_std, 2)}</b>, <b>τ = ${fmt(f.tau, 4)} ± ${fmt(f.tau_std, 4)} s</b>, R² = ${fmt(f.r2, 3)}, ` +
    `RMS residual ${fmt(f.rmse, 2)} rad/s (mostly encoder quantisation).`;
  setSeries(dc.fit, [
    { label: "ω encoder (raw)", data: f.measured.t.map((t, i) => ({ x: t, y: f.measured.w[i] })), color: GREY, width: 1 },
    { label: "fitted first-order model", data: f.curve.t.map((t, i) => ({ x: t, y: f.curve.w[i] })), color: COLORS[1], width: 2.2 },
  ]);
  const run = S.runs.find((r) => r.id === f.run_id);
  if (dsCurrent) dsCurrent.source = `run #${f.run_id}`;
  $("dsName").value = `Fit of #${f.run_id}${run ? " " + run.name : ""}`.slice(0, 60);
  await dsCompute();
  dsCurrent.source = `run #${f.run_id}`;
}
$("dsFit").onclick = () => guarded(() => dsFit($("dsRun").value));
$("dsMakeStep").onclick = () => guarded(async () => {
  const res = await api("/api/experiment", {
    plant_id: S.plantId, save: true, name: `Open-loop step u=0.5 (${curPlant().name})`,
    config: { T: 4, u_steps: [[0, 0], [1, 0.5]], load_steps: [[0, 0]], seed: Math.floor(Math.random() * 1e6) },
    variants: [VARIANTS.open],
  });
  await loadRuns();
  $("dsRun").value = res.results[0].run_id;
  await dsFit(res.results[0].run_id);
  toast(`Step test saved as run #${res.results[0].run_id} and fitted`);
});

$("dsPreview").onclick = () => guarded(async () => {
  await dsCompute();
  const res = await api("/api/experiment", {
    plant_id: S.plantId, design: dsCurrent, save: false,
    config: { T: 5, r_steps: [[0, 0], [0.5, 10]], load_steps: [[0, 0], [2.5, 3]] },
    variants: [VARIANTS.pi_kf, VARIANTS.lqr_kf, VARIANTS.pi_raw],
  });
  const series = res.results.map((r, i) => ({ label: r.label, data: xy(r.rows, r.cols, "w_true"), color: COLORS[i] }));
  series.push({ label: "set point", data: xy(res.results[0].rows, res.results[0].cols, "r"), color: GREY, dash: [6, 4] });
  setSeries(dc.preview, series);
  $("dsStatus").innerHTML = res.results.map((r) => `${esc(r.label)}: dip ${fmt(r.metrics.dip_pct, 1)} %, recovery ${r.metrics.recovery_s === null ? "never" : fmt(r.metrics.recovery_s, 2) + " s"}, overshoot ${fmt(r.metrics.overshoot_pct, 1)} %`).join("<br>");
});

$("dsSave").onclick = () => guarded(async () => {
  await dsCompute();
  const r = await api("/api/designs", { name: $("dsName").value || `K=${fmt(dsCurrent.K, 1)} τ=${fmt(dsCurrent.tau, 3)}`, data: dsCurrent });
  await loadState();
  liveInvalidate();
  toast(`Design #${r.id} saved and active`);
});

function renderDesignList() {
  if (!S.designs.length) { $("dsList").innerHTML = `<p class="muted">None yet.</p>`; return; }
  $("dsList").innerHTML = `<table><tr><th>Name</th><th class="num">K</th><th class="num">τ</th><th class="num">Kp</th><th class="num">Ki</th><th class="num">Kl</th><th></th></tr>` +
    S.designs.map((d) => `<tr><td>${esc(d.name)} ${d.active ? '<span class="badge on">active</span>' : ""}</td>
      <td class="num">${fmt(d.data.K, 2)}</td><td class="num">${fmt(d.data.tau, 4)}</td>
      <td class="num">${fmtg(d.data.pi.Kp)}</td><td class="num">${fmtg(d.data.pi.Ki)}</td>
      <td class="num">${d.data.lqr.Kl.map((x) => fmtg(x)).join(", ")}</td>
      <td><button class="small" data-load="${d.id}">Load</button> ${d.active ? "" : `<button class="small" data-act="${d.id}">Activate</button>`}
          <button class="small danger" data-del="${d.id}">✕</button></td></tr>`).join("") + "</table>";
  $("dsList").querySelectorAll("[data-load]").forEach((b) => (b.onclick = () => {
    const d = S.designs.find((x) => x.id === Number(b.dataset.load));
    dsCurrent = d.data; dsFromDesign(d.data); $("dsName").value = d.name; guarded(dsCompute);
  }));
  $("dsList").querySelectorAll("[data-act]").forEach((b) => (b.onclick = () => guarded(async () => {
    await api(`/api/designs/${b.dataset.act}/activate`, {}); await loadState(); liveInvalidate();
  })));
  $("dsList").querySelectorAll("[data-del]").forEach((b) => (b.onclick = () => guarded(async () => {
    if (S.designs.length <= 1) throw new Error("Keep at least one design");
    if (!confirm("Delete this design?")) return;
    await api(`/api/designs/${b.dataset.del}`, undefined, "DELETE"); await loadState();
  })));
}

// ================================================================== RUNS
const rc = {
  speed: makeChart("rcSpeed", { title: "Speed", y: "rad/s" }),
  u: makeChart("rcU", { title: "Command u and load", y: "u", y2: "L" }),
};

function renderRuns() {
  if (!S.runs.length) { $("runsTable").innerHTML = `<p class="muted">No runs yet: run a test or save a live session.</p>`; return; }
  $("runsTable").innerHTML = `<table><tr><th></th><th>#</th><th>Name</th><th>Source</th><th>Plant</th><th>When</th>
    <th class="num">Samples</th><th class="num">Dip %</th><th class="num">Recovery s</th><th class="num">RMS err</th><th class="num">E in J</th><th>Export</th><th></th></tr>` +
    S.runs.map((r) => `<tr><td><input type="checkbox" data-cmp="${r.id}"></td><td>${r.id}</td>
      <td><a class="link" data-view="${r.id}">${esc(r.name)}</a></td><td><span class="badge">${r.source}</span></td>
      <td>${esc(r.plant_name || "—")}</td><td>${new Date(r.created * 1000).toLocaleString()}</td>
      <td class="num">${r.n}</td><td class="num">${fmt(r.metrics.dip_pct, 1)}</td><td class="num">${fmt(r.metrics.recovery_s, 3)}</td>
      <td class="num">${fmt(r.metrics.rms_err, 3)}</td><td class="num">${fmt(r.metrics.E_in_J, 1)}</td>
      <td><a class="link" href="/api/runs/${r.id}/csv?format=firmware" title="ms,u,omega,V,A,Ig,L">firmware</a> ·
          <a class="link" href="/api/runs/${r.id}/csv?format=full" title="all columns incl. estimates">full</a></td>
      <td><button class="small danger" data-del="${r.id}">✕</button></td></tr>`).join("") + "</table>";
  $("runsTable").querySelectorAll("[data-view]").forEach((a) => (a.onclick = () => guarded(() => viewRuns([Number(a.dataset.view)]))));
  $("runsTable").querySelectorAll("[data-del]").forEach((b) => (b.onclick = () => guarded(async () => {
    if (!confirm(`Delete run #${b.dataset.del}?`)) return;
    await api(`/api/runs/${b.dataset.del}`, undefined, "DELETE"); loadRuns();
  })));
}

async function viewRuns(ids) {
  const runs = await Promise.all(ids.map((id) => api(`/api/runs/${id}?max=4000`)));
  const results = runs.map((r) => {
    const hasTrue = col(r.rows, r.cols, "w_true").some((v) => v !== null);
    return { label: `#${r.id} ${r.name}`, metrics: r.metrics, cols: r.cols, hasTrue,
             rows: hasTrue ? r.rows : r.rows.map((x) => { const y = [...x]; y[10] = null; return y; }), run: r };
  });
  const speed = [];
  results.forEach((r, i) => {
    if (r.hasTrue) speed.push({ label: `${r.label} (true)`, data: xy(r.rows, r.cols, "w_true"), color: COLORS[i % COLORS.length] });
    speed.push({ label: `${r.label} (encoder)`, data: xy(r.rows, r.cols, "omega"), color: r.hasTrue ? GREY : COLORS[i % COLORS.length], width: 1, order: 9 });
  });
  const f = results[0];
  if (col(f.rows, f.cols, "r").some((v) => v)) speed.push({ label: "set point", data: xy(f.rows, f.cols, "r"), color: GREY, dash: [6, 4] });
  setSeries(rc.speed, speed);
  setSeries(rc.u, [
    ...results.map((r, i) => ({ label: r.label, data: xy(r.rows, r.cols, "u"), color: COLORS[i % COLORS.length] })),
    { label: "L", data: xy(f.rows, f.cols, "L"), color: GREY, axis: "y2", stepped: true, dash: [3, 3] },
  ]);
  $("runViewTitle").textContent = ids.length > 1 ? `Comparing ${ids.length} runs` : `Run #${f.run.id}`;
  const cfg = f.run.config;
  $("runView").innerHTML = metricsTable(results) + (ids.length === 1 ? `
    <h4>Configuration</h4><pre>${esc(JSON.stringify(cfg, null, 1))}</pre>
    <div class="row"><input id="runNotes" placeholder="Notes" value="${esc(f.run.notes)}"><button id="runNotesSave" class="small">Save notes</button>
    <button id="runFit" class="small">Fit K, τ in Design</button></div>` : "");
  if (ids.length === 1) {
    $("runNotesSave").onclick = () => guarded(async () => { await api(`/api/runs/${f.run.id}`, { notes: $("runNotes").value }, "PATCH"); toast("Notes saved"); });
    $("runFit").onclick = () => guarded(async () => {
      $("dsRun").value = f.run.id; document.querySelector('#tabs [data-tab="design"]').click(); await dsFit(f.run.id);
    });
  }
}
$("runsCompare").onclick = () => guarded(async () => {
  const ids = [...$("runsTable").querySelectorAll("[data-cmp]:checked")].map((c) => Number(c.dataset.cmp));
  if (!ids.length) throw new Error("Tick the runs to compare");
  await viewRuns(ids);
});
$("runsRefresh").onclick = () => guarded(loadRuns);
$("importForm").onsubmit = (e) => {
  e.preventDefault();
  guarded(async () => {
    const fd = new FormData($("importForm"));
    fd.append("plant_id", S.plantId);
    const r = await api("/api/runs/import", fd);
    $("importStatus").textContent = `Imported run #${r.id} with ${r.n} samples.`;
    $("importForm").reset();
    await loadRuns();
  });
};

// ================================================================== TWIN
const tc = makeChart("tcFit", { title: "Measured (20 ms average) vs fitted simulator", y: "rad/s" });
let twLast = null;

function renderTwinRuns() {
  const checked = new Set([...$("twRuns").querySelectorAll("input:checked")].map((i) => i.value));
  $("twRuns").innerHTML = S.runs.length ? S.runs.map((r) =>
    `<label><input type="checkbox" value="${r.id}" ${checked.has(String(r.id)) ? "checked" : ""}> #${r.id} ${esc(r.name)} <span class="badge">${r.source}</span> <span class="muted">${esc(r.plant_name || "")}</span></label>`).join("")
    : `<span class="muted">No runs yet.</span>`;
}
function renderTwinNames() {
  $("twNames").innerHTML = S.fittable.map((n) => `<label title="${esc(S.paramInfo[n])}"><input type="checkbox" value="${n}" checked> ${n}</label>`).join("");
}

$("twFit").onclick = () => guarded(async () => {
  const run_ids = [...$("twRuns").querySelectorAll("input:checked")].map((i) => Number(i.value));
  const names = [...$("twNames").querySelectorAll("input:checked")].map((i) => i.value);
  $("twStatus").textContent = "Fitting… (a few seconds)";
  const res = await api("/api/twin", { run_ids, names, plant_id: Number($("twStart").value) });
  twLast = res;
  $("twStatus").textContent = `${res.success ? "Converged" : "Stopped"} after ${res.nfev} evaluations in ${res.seconds.toFixed(1)} s`;
  const hasTruth = !!res.truth;
  $("twResult").innerHTML = `<table><tr><th>Parameter</th><th class="num">Start</th><th class="num">Fitted</th>${hasTruth ? '<th class="num">Truth</th><th class="num">Error</th>' : ""}</tr>` +
    names.map((n) => {
      const err = hasTruth ? (res.fitted[n] - res.truth[n]) / res.truth[n] * 100 : null;
      return `<tr><td title="${esc(S.paramInfo[n])}">${n}</td><td class="num">${fmtg(res.start[n])}</td><td class="num"><b>${fmtg(res.fitted[n])}</b></td>` +
        (hasTruth ? `<td class="num">${fmtg(res.truth[n])}</td><td class="num ${Math.abs(err) < 10 ? "good" : "bad"}">${err.toFixed(1)} %</td>` : "") + "</tr>";
    }).join("") + `</table><p class="hint">RMS weighted residual ${fmt(res.cost_before, 3)} → <b>${fmt(res.cost_after, 3)}</b>
     (1 unit = 1 rad/s or 50 mA). ${hasTruth ? `Truth from ${esc(res.truth_name)}.` : "Reveal a mystery bench to see the true values."}
     Parameters that barely affect the data (often B_VISC vs T_COUL) can trade off against each other.</p>`;
  $("twSaveRow").classList.remove("hidden");
  const series = [];
  res.traces.forEach((tr, i) => {
    const t = res.t[i], c = COLORS[i % COLORS.length];
    series.push({ label: `${res.run_names[i]} measured`, data: t.map((x, k) => ({ x, y: tr.w_meas[k] })), color: GREY, width: 1 });
    series.push({ label: `${res.run_names[i]} twin`, data: t.map((x, k) => ({ x, y: tr.w_sim[k] })), color: c, width: 2 });
  });
  setSeries(tc, series);
});
$("twSave").onclick = () => guarded(async () => {
  if (!twLast) return;
  const r = await api("/api/plants", { name: $("twName").value || "Fitted twin", params: twLast.params, notes: "Fitted digital twin" });
  await loadState();
  toast(`Saved as plant #${r.id}`);
});

// ================================================================== PLANTS
let plEditing = null;
function renderPlants() {
  $("plList").innerHTML = `<table><tr><th>#</th><th>Name</th><th>Notes</th><th></th></tr>` + S.plants.map((p) =>
    `<tr class="${p.id === S.plantId ? "sel" : ""}"><td>${p.id}</td><td>${esc(p.name)} ${p.hidden ? '<span class="badge">hidden</span>' : ""}</td>
     <td class="muted">${esc(p.notes)}</td>
     <td><button class="small" data-use="${p.id}">Use</button>
       ${p.hidden ? `<button class="small" data-reveal="${p.id}">Reveal</button>` : `<button class="small" data-edit="${p.id}">Edit</button>`}
       <button class="small danger" data-del="${p.id}">✕</button></td></tr>`).join("") + "</table>";
  $("plList").querySelectorAll("[data-use]").forEach((b) => (b.onclick = () => { $("plantSel").value = b.dataset.use; $("plantSel").onchange(); }));
  $("plList").querySelectorAll("[data-edit]").forEach((b) => (b.onclick = () => plEdit(Number(b.dataset.edit))));
  $("plList").querySelectorAll("[data-reveal]").forEach((b) => (b.onclick = () => guarded(async () => {
    if (!confirm("Reveal the hidden parameters? Fit your twin first if you want to test yourself.")) return;
    await api(`/api/plants/${b.dataset.reveal}/reveal`, {}); await loadState(); plEdit(Number(b.dataset.reveal));
  })));
  $("plList").querySelectorAll("[data-del]").forEach((b) => (b.onclick = () => guarded(async () => {
    if (!confirm("Delete this plant? Its runs stay in the database.")) return;
    await api(`/api/plants/${b.dataset.del}`, undefined, "DELETE");
    if (S.plantId === Number(b.dataset.del)) S.plantId = null;
    await loadState(); liveInvalidate();
  })));
}
function plEdit(id) {
  const p = S.plants.find((x) => x.id === id);
  if (!p || !p.params) return;
  plEditing = id;
  $("plEditTitle").textContent = `Parameters · ${p.name}`;
  $("plEdit").innerHTML = `<label>Name <input id="plName" value="${esc(p.name)}"></label><div class="form2" style="margin-top:8px">` +
    Object.keys(S.defaults).map((k) => `<label title="${esc(S.paramInfo[k])}">${k} · ${esc(S.paramInfo[k])}
      <input type="number" step="any" data-param="${k}" value="${p.params[k]}"></label>`).join("") +
    `</div><div class="row"><button id="plSave" class="primary">Save</button><button id="plDup">Save as copy</button>
     <button id="plDefaults">Reset to defaults</button></div>
     <p class="hint">Changing a plant does not change existing runs. Redo the step test and the design after big changes.</p>`;
  const read = () => Object.fromEntries([...$("plEdit").querySelectorAll("[data-param]")].map((i) => [i.dataset.param, Number(i.value)]));
  $("plSave").onclick = () => guarded(async () => {
    await api(`/api/plants/${id}`, { name: $("plName").value, params: read() }, "PUT");
    await loadState(); liveInvalidate(); toast("Plant saved");
  });
  $("plDup").onclick = () => guarded(async () => {
    const r = await api("/api/plants", { name: $("plName").value + " (copy)", params: read() });
    await loadState(); plEdit(r.id);
  });
  $("plDefaults").onclick = () => $("plEdit").querySelectorAll("[data-param]").forEach((i) => (i.value = S.defaults[i.dataset.param]));
}
$("plNew").onclick = () => guarded(async () => {
  const r = await api("/api/plants", { name: "New plant", params: S.defaults });
  await loadState(); plEdit(r.id);
});
$("plMystery").onclick = () => guarded(async () => {
  const r = await api("/api/plants/mystery", {});
  S.plantId = r.id; localStorage.setItem("plantId", r.id);
  await loadState(); liveInvalidate();
  toast("Mystery bench created and selected. Start with an open-loop step test.");
});

// ================================================================== boot
(async function boot() {
  await guarded(async () => {
    await loadState();
    renderTwinNames();
    await loadRuns();
    if (S.design) { dsCurrent = S.design.data; dsFromDesign(S.design.data); $("dsName").value = S.design.name; await dsCompute(); }
    const tab = localStorage.getItem("tab");
    if (tab) document.querySelector(`#tabs [data-tab="${tab}"]`)?.click();
  });
})();
