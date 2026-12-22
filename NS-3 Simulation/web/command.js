const names = ["Overview", "Wards", "Patients", "Network", "Access points", "Dynamic bandwidth",
  "RIS control", "RF energy", "Battery monitoring", "Rectenna laboratory", "AI model training",
  "ICU monitoring", "Power management", "Alerts", "Analytics", "Reports", "Settings"];
const nav = document.querySelector("#pages");
const view = document.querySelector("#view");
const message = document.querySelector("#message");
let page = names[0];
let state;
let training;
let history;
const fmt = value => typeof value === "number" ? Number(value.toPrecision(4)).toString() : "—";
const table = (headers, rows) => `<div class="scroll"><table><thead><tr>${headers.map(item => `<th>${item}</th>`).join("")}</tr></thead><tbody>${rows.map(row => `<tr>${row.map(item => `<td>${item ?? "—"}</td>`).join("")}</tr>`).join("")}</tbody></table></div>`;
const cards = items => `<div class="grid">${items.map(([label, value]) => `<article class="card">${label}<strong>${fmt(value)}</strong></article>`).join("")}</div>`;

async function api(path, method = "GET", body) {
  const result = await fetch(path, {method, headers: {"Content-Type": "application/json"}, body: JSON.stringify(body)});
  const value = await result.json();
  if (!result.ok) throw new Error(typeof value.detail === "string" ? value.detail : "Invalid configuration");
  return value;
}

async function action(path, method, body) {
  message.textContent = "";
  try { await api(path, method, body); }
  catch (error) { message.textContent = error.message; }
}

for (const name of names) {
  const button = document.createElement("button");
  button.textContent = name;
  button.onclick = async () => {
    page = name;
    render(true);
    if (page === "Reports") history = await api("/api/history");
    if (page === "AI model training") training = await api("/api/training");
    render(false);
  };
  nav.append(button);
}

document.querySelector("#controls").onclick = event => {
  const command = event.target.dataset.command;
  if (command) action(`/api/control/${command}`, "POST");
};

function formMarkup() {
  if (page === "Wards") return `<form id="infrastructure" class="toolbar">
    <select name="operation" aria-label="Infrastructure operation"><option value="add_ward">Add ward</option>
    <option value="remove_ward">Remove ward</option><option value="add_bed">Add bed</option>
    <option value="remove_bed">Remove bed</option><option value="configure_aps">Configure APs</option></select>
    <input name="ward_id" type="number" min="1" placeholder="Ward ID" aria-label="Ward ID">
    <input name="bed_id" type="number" min="1" placeholder="Bed ID" aria-label="Bed ID">
    <input name="beds" type="number" min="0" placeholder="Beds in new ward" aria-label="Beds in new ward">
    <input name="manual_aps" type="number" min="1" placeholder="Manual AP count" aria-label="Manual AP count">
    <button>Apply</button></form><p class="muted">Leave AP count blank for automatic allocation.</p>`;
  if (page === "Patients") return `<form id="priority" class="toolbar"><input name="patient_id" required min="1" type="number" placeholder="Patient ID" aria-label="Patient ID">
    <select name="priority" aria-label="Priority"><option>normal</option><option>moderate</option><option>critical</option></select>
    <button>Set priority</button></form>`;
  if (page === "RIS control" || page === "RF energy") return `<form id="ward-controls" class="toolbar">
    <input name="ward_id" required type="number" min="1" placeholder="Ward ID" aria-label="Ward ID">
    <input name="code" type="number" min="0" placeholder="Auto RIS code" aria-label="RIS code">
    <label>Charging fraction <input name="charging_fraction" type="number" min="0" max="1" step=".05" value="1"></label>
    <label>Payload budget fraction <input name="rate_fraction" type="number" min="0" max="1" step=".05" value="1"></label>
    <input name="aps" placeholder="AP IDs, comma separated" aria-label="Active AP IDs">
    <button value="apply">Apply override</button><button value="clear">Return to automatic control</button></form>`;
  if (page === "Settings") return `<p>Stop the simulation before applying a new experiment configuration.</p>
    <form id="settings"><label for="config">Hospital and radio configuration (JSON)</label><textarea id="config" spellcheck="false"></textarea>
    <button>Apply configuration</button></form>`;
  if (page === "Access points") return `<form id="failure" class="toolbar">
    <select name="component"><option value="ap">Access point</option><option value="rf_charger">RF charger</option>
    <option value="ris">RIS panel</option><option value="poe_switch">PoE switch</option><option value="server">Central server</option></select>
    <input name="ward_id" type="number" min="1" placeholder="Ward ID"><input name="ap_id" type="number" min="1" placeholder="AP ID">
    <select name="failed"><option value="true">Fail</option><option value="false">Restore</option></select><button>Apply fault</button></form>`;
  if (page === "AI model training") return `<div class="toolbar"><button data-inference="heuristic">Heuristic inference</button><button data-inference="mahdrl">Load local MAHDRL checkpoint</button><button data-inference="geometry">Geometry RIS + heuristic</button><button data-inference="mahdrl_geometry">MAHDRL + geometry RIS</button></div>`;
  if (page === "Power management") return `<div class="toolbar"><button data-mains="false">Simulate mains cut</button><button data-mains="true">Restore mains</button></div><p class="muted">Six hours (21,600 s) is the nominal sensor battery design target. Battery lifetime below is estimated from recent measured net battery change; it is not a hardware guarantee.</p>`;
  return "";
}

function trend(history, key, label) {
  const points=(history || []).filter(p=>Number.isFinite(p[key]));
  if (!points.length) return "";
  const top=Math.max(.001,...points.map(p=>p[key]));
  const line=points.map((p,i)=>[8+584*i/Math.max(1,points.length-1),89-80*p[key]/top].join(",")).join(" ");
  return `<figure class="trend"><figcaption>${label} <b>${fmt(points.at(-1)[key])}</b></figcaption>
    <svg viewBox="0 0 600 96" role="img" aria-label="${label}, range zero to ${fmt(top)}"><path d="M8 9H592 M8 49H592 M8 89H592" stroke="#d3e4e4" fill="none"/>
    <polyline fill="none" stroke="#087d79" stroke-width="2.5" points="${line}"/></svg>
    <small>Updates ${points[0].update}–${points.at(-1).update} · vertical range 0–${fmt(top)}</small></figure>`;
}

function render(rebuild) {
  if (!state) return;
  const {telemetry: t, topology, settings} = state;
  document.querySelector("#controller").textContent = state.controller || "Connecting";
  const c = topology.counts;
  const patients = t.patients;
  document.querySelector("#status").textContent = state.error ? `Stopped · ${state.error}` :
    `${state.running ? "Running" : "Stopped"}${state.suspended ? " · transmissions paused" : ""} · ${fmt(t.time_s)} s`;
  [...nav.children].forEach((button, index) => button.setAttribute("aria-current", String(names[index] === page)));
  if (rebuild || !document.querySelector("#data")) {
    view.innerHTML = `<section><h2>${page}</h2>${formMarkup()}<div id="data"></div></section>`;
    const config = document.querySelector("#config");
    if (config) config.value = JSON.stringify(settings, null, 2);
  }
  const data = document.querySelector("#data");
  const applicable = patients.filter(row => row.attempted);
  const summed = key => patients.reduce((sum, item) => sum + (item[key] || 0), 0);
  const patientTable = (headers, fn) => table(["Patient", "Ward", ...headers], patients.map(row => [row.id, row.ward, ...fn(row)]));
  const active = Object.values(t.active_aps).flat().length;
  switch (page) {
    case "Overview":
      data.innerHTML = cards([["Wards", c.wards], ["Occupied modeled beds", c.beds], ["Installed APs", c.access_points],
        ["Active APs", active], ["Mean current AoI · s", t.metrics.mean_aoi_s],
        ["Maximum current AoI · s", t.metrics.max_aoi_s], ["Priority-weighted AoI · s", t.metrics.weighted_aoi_s],
        ["Delivered updates", t.metrics.delivered]]) +
        "<h3>Ward freshness</h3>" + table(["Ward","Occupied beds","Mean AoI · s","Critical patients"],topology.wards.map(w=>
          [w.id,w.beds.length,fmt(t.metrics.ward_mean_aoi_s[w.id]),patients.filter(p=>p.ward===w.id && p.priority==="critical").length]));
      break;
    case "Wards":
      data.innerHTML = table(["Ward", "Beds", "Installed APs", "Active APs", "RIS", "RF charger", "Mean current AoI · s"], topology.wards.map(w =>
        [w.id,w.beds.length,Object.keys(w.access_points).length,(t.active_aps[w.id] || []).length,1,1,
          fmt(t.metrics.ward_mean_aoi_s[w.id])]));
      break;
    case "Patients":
      data.innerHTML = patientTable(["Priority","AoI · s","Target · s","Queue","AP","Battery · %","Allocated · kbps","Delivery · %"],
        p => [p.priority,fmt(p.aoi_s),fmt(p.deadline_s),p.queue,p.ap,fmt(p.battery_fraction*100),fmt(p.allocated_bps/1000),p.offered?fmt(100*p.received/p.offered):"—"]);
      break;
    case "Network":
      data.innerHTML = (state.packet_replay ? `<p class="muted">Packet metrics source: ${state.packet_replay.source}. SINR provenance is shown per field; battery/energy are from a separate modeled ledger.</p>` + cards([[`${state.packet_replay.source} PDR · %`,100*state.packet_replay.pdr], ["ns-3 measured goodput · kbps",state.packet_replay.goodput_bps/1000], ["ns-3 failed MAC attempts",state.packet_replay.mac_failed_data_attempts], ["ns-3 final MAC failures",state.packet_replay.mac_final_data_failures]]) : "") +
        cards([["Python modeled RF bandwidth · MHz", settings.radio.bandwidth_hz / 1e6], ["Python modeled goodput · kbps", summed("goodput_bps") / 1000],
        ["Python modeled failed attempts", summed("attempted")-summed("received")]]) +
        table(["Patient",state.packet_replay?.mean_rx_sinr_linear != null ? "ns-3 aggregate PHY Rx SINR · linear (shared value)" : "Python modeled SINR · linear","Last delay · s","Attempt failure rate"],
          applicable.map(p => [p.id,fmt(p.sinr),fmt(p.delay_s),p.attempted?fmt(1-p.received/p.attempted):"—"]));
      break;
    case "Access points":
      data.innerHTML = table(["Ward","Type","AP","Role","State","Associated patients"], topology.wards.flatMap(w =>
        Object.keys(w.access_points).map(k => [w.id,w.config.kind==="icu"?"ICU":"General",k,
          w.config.kind==="icu" && Number(k)===3?"Redundant":"Data AP",
          (t.active_aps[w.id] || []).includes(Number(k)) ? "Active" : "Inactive",
          patients.filter(p => p.ward === w.id && p.ap === Number(k)).length])));
      break;
    case "Dynamic bandwidth":
      data.innerHTML = "<p>Application payload allocation under the configured ward and AP rate budgets.</p>" +
        patientTable(["Allocated · kbps","Goodput · kbps","Queue"], p => [
          fmt(p.allocated_bps == null ? null : p.allocated_bps/1000),fmt(p.goodput_bps == null ? null : p.goodput_bps/1000),p.queue]);
      break;
    case "RIS control":
      data.innerHTML = table(["Ward","Shared code","Elements","Phase bits"],topology.wards.map(w =>
        [w.id,t.ward_controls[w.id]?.code,settings.radio.elements,settings.radio.phase_bits]));
      break;
    case "RF energy":
      data.innerHTML = `<p>Modeled ${settings.radio.coexistence} operation at ${fmt(settings.radio.charging_hz/1e9)} GHz</p>` +
        patientTable(["Incident RF · W","Average converted DC · W","Stored · J per interval"],
          p => [fmt(p.rf_w),fmt(p.dc_w),fmt(p.stored_j)]);
      break;
    case "Battery monitoring":
      data.innerHTML = `<p class="muted">Nominal backup target: 6 h · capacity ${fmt(settings.network.battery_capacity_j)} J. RF harvesting is modeled separately from battery-supported operation.</p>` +
        patientTable(["Battery · J","Charge · %","Recent-net lifetime · h","RF harvest · W","Sensor use · J/interval","Balance","Outage"],
        p => [fmt(p.battery_j),fmt(p.battery_fraction*100),p.estimated_remaining_battery_s == null ? "Not discharging" : fmt(p.estimated_remaining_battery_s/3600),fmt(p.dc_w),fmt(p.consumed_j),p.energy_balance,p.outage ? "Yes" : p.outage === false ? "No" : "—"]);
      break;
    case "ICU monitoring": {
      const icu=patients.filter(p=>p.ward===11);
      const delivered=icu.reduce((s,p)=>s+p.received,0), offered=icu.reduce((s,p)=>s+p.offered,0);
      const powered=t.infrastructure_power;
      data.innerHTML=cards([["ICU patients",icu.length],["ICU weighted/current AoI · s",icu.length?icu.reduce((s,p)=>s+p.aoi_s,0)/icu.length:null],
        ["ICU cumulative delivery · %",offered?100*delivered/offered:null],["ICU Critical patients",icu.filter(p=>p.priority==="critical").length],
        ["ICU connected APs",(t.active_aps[11]||[]).length],["Power source",powered?.source||"Not configured"]])+
        table(["Patient","Priority","AoI · s","PDR · %","AP","Battery · %","Lifetime estimate · h","Queue"],icu.map(p=>
          [p.id,p.priority,fmt(p.aoi_s),p.offered?fmt(100*p.received/p.offered):"—",p.ap,fmt(100*p.battery_fraction),p.estimated_remaining_battery_s==null?"—":fmt(p.estimated_remaining_battery_s/3600),p.queue]));
      break;
    }
    case "Power management": {
      const p=t.infrastructure_power;
      data.innerHTML=cards([["Power source",p?.source||"Not configured"],["Mains",p?.mains_on?"On":"Off"],
        ["Generator",p?.generator_on?"On":"Off"],["UPS reserve · Wh",p?.ups_energy_wh],
        ["Infrastructure load · W",p?.load_w],["Powered APs",p?`${p.powered_aps}/${p.total_aps}`:"—"],
        ["Powered RIS controllers",p?.powered_ris_controllers],["Powered RF chargers",p?.powered_rf_chargers]])+
        `<div class="toolbar"><button data-mains="false">Simulate mains cut</button><button data-mains="true">Restore mains</button></div><p class="muted">Mains cut is a modeled scenario. AP, server, RF charger, RIS controller, UPS and generator states are simulation outputs, not facility telemetry.</p>`;
      break;
    }
    case "Rectenna laboratory":
      data.innerHTML = t.rectenna_model === "ngspice_lookup"
        ? "<p>Active model: 5.8 GHz ngspice calibration table. Power conversion is circuit-simulated.</p>"
        : "<p>Active model: analytical nonlinear sensitivity and saturation curve.</p>";
      break;
    case "AI model training": {
      const m=training?.latest;
      if (!m) { data.textContent="Waiting for the first trainer update."; break; }
      data.innerHTML=cards([["Completed updates",m.update],["Target updates",m.total_updates],
        ["Training speed · steps/s",m.steps_per_second],["Peak memory · MiB",m.peak_rss_mib]]) +
        trend(training.history,"evaluation_aoi_s","Validation · weighted AoI (seconds)") +
        trend(training.history,"pdr","Training · packet delivery ratio") +
        table(["Latest completed update","Value"],[
          ["Episode reward",fmt(m.episode_reward)],["Critical AoI · s",fmt(m.critical_aoi_s)],
          ["Moderate AoI · s",fmt(m.moderate_aoi_s)],["Normal AoI · s",fmt(m.normal_aoi_s)],
          ["Battery · %",fmt(m.battery_percent)],["Stored per patient interval · J",fmt(m.mean_harvested_j)],
          ["Energy outage fraction",fmt(m.energy_outage_fraction)],["Deadline violation fraction",fmt(m.deadline_violations)],
          ["CPU · %",fmt(m.cpu_percent)],["Elapsed · s",fmt(m.elapsed_s)],["Estimated remaining · s",fmt(m.eta_s)]]);
      break;
    }
    case "Alerts":
      data.innerHTML = table(["Patient","Priority","Freshness target","Energy outage"],patients.filter(p => p.outage || p.aoi_s > p.deadline_s)
        .map(p => [p.id,p.priority,p.aoi_s > p.deadline_s ? "Exceeded" : "Within target",p.outage ? "Yes" : "No"]));
      break;
    case "Analytics":
      data.innerHTML = cards([["95th-percentile current AoI · s", t.metrics.p95_aoi_s],
        ["Deadline violations · patient intervals", summed("violations")],["Handovers",summed("handovers")]]) +
        patientTable(["Time-average AoI · s","Peak AoI · s"],p => [fmt(p.mean_aoi_s),fmt(p.peak_aoi_s)]);
      break;
    case "Reports":
      data.innerHTML = '<p><a href="/api/export.csv">Export current patient telemetry as CSV</a></p>' +
        table(["Experiment","Started"],(history || []).map(item => [item.id,new Date(item.started*1000).toLocaleString()]));
      break;
    default: data.innerHTML = "";
  }
}

view.addEventListener("submit", event => {
  event.preventDefault();
  const form = event.target;
  const fields = Object.fromEntries(new FormData(form));
  if (form.id === "infrastructure") {
    const body = {operation: fields.operation};
    for (const key of ["ward_id","bed_id","manual_aps"]) if (fields[key]) body[key] = Number(fields[key]);
    if (fields.operation === "add_ward") body.ward = {beds: fields.beds ? Number(fields.beds) : 10, manual_aps: body.manual_aps};
    action("/api/infrastructure","POST",body);
  } else if (form.id === "priority") {
    action("/api/priority","POST",{patient_id:Number(fields.patient_id),priority:fields.priority});
  } else if (form.id === "failure") {
    action("/api/failure","POST",{component:fields.component,
      ward_id:fields.ward_id?Number(fields.ward_id):null,
      ap_id:fields.ap_id?Number(fields.ap_id):null,failed:fields.failed==="true"});
  } else if (form.id === "ward-controls") {
    const path = `/api/wards/${Number(fields.ward_id)}/controls`;
    if (event.submitter.value === "clear") action(path,"DELETE");
    else action(path,"PUT",{
      code:fields.code === "" ? null : Number(fields.code),
      charging_fraction:Number(fields.charging_fraction), rate_fraction:Number(fields.rate_fraction),
      active_aps:fields.aps.trim() ? fields.aps.split(",").map(value => Number(value.trim())) : null
    });
  } else if (form.id === "settings") {
    try { action("/api/settings","PUT",JSON.parse(document.querySelector("#config").value)); }
    catch (error) { message.textContent = error.message; }
  }
});

view.addEventListener("click", event => {
  const button=event.target.closest("[data-mains]");
  if (button) action("/api/power/mains","POST",{mains_on:button.dataset.mains==="true"});
});
view.addEventListener("click", event => {
  if (event.target.dataset.inference) action(`/api/inference/${event.target.dataset.inference}`,"POST");
});
const feed = new EventSource("/api/events?view=command");
feed.onmessage = event => { state = {...state,...JSON.parse(event.data)}; render(false); };
feed.onerror = () => { document.querySelector("#status").textContent = "Reconnecting"; };
setInterval(async () => {
  if (page === "AI model training") {
    try { training = await api("/api/training"); render(false); }
    catch (error) { message.textContent = error.message; }
  }
}, 3000);
