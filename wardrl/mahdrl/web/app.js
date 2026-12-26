(() => {
  let topo = null;
  let state = null;
  let pulsePhase = 0;

  const canvas = document.getElementById("hospital-canvas");
  const ctx = canvas.getContext("2d");

  function wardRect(w) {
    // 11 wards arranged cleanly in 2 rows (W01-W06 top, W07-W11 bottom with ICU W11 wider highlight)
    const pad = 16, gap = 10;
    const cols = 6;
    const cw = (canvas.width - pad * 2 - gap * (cols - 1)) / cols;
    const ch = (canvas.height - pad * 2 - gap) / 2;
    const row = w < 6 ? 0 : 1;
    const col = w < 6 ? w : w - 6;
    return { x: pad + col * (cw + gap), y: pad + row * (ch + gap), w: cw, h: ch };
  }

  function mapPoint(ward, px, py) {
    const r = wardRect(ward.ward_id);
    const ox = ward.origin[0], oy = ward.origin[1];
    const lx = (px - ox) / 12.0;
    const ly = (py - oy) / 6.0;
    return {
      x: r.x + 12 + Math.max(0, Math.min(1, lx)) * (r.w - 24),
      y: r.y + 28 + Math.max(0, Math.min(1, ly)) * (r.h - 40),
    };
  }

  function draw() {
    ctx.clearRect(0, 0, canvas.width, canvas.height);
    if (!topo) return;
    pulsePhase = (pulsePhase + 0.08) % (Math.PI * 2);

    for (const ward of topo.wards) {
      const r = wardRect(ward.ward_id);
      ctx.fillStyle = ward.is_icu ? "rgba(124, 58, 237, 0.14)" : "rgba(30, 41, 59, 0.72)";
      ctx.strokeStyle = ward.is_icu ? "#a78bfa" : "#334155";
      ctx.lineWidth = ward.is_icu ? 2 : 1;
      ctx.fillRect(r.x, r.y, r.w, r.h);
      ctx.strokeRect(r.x, r.y, r.w, r.h);

      const ws = state && state.wards ? state.wards[ward.ward_id] : null;
      ctx.fillStyle = ward.is_icu ? "#ddd6fe" : "#cbd5e1";
      ctx.font = "bold 11px system-ui";
      ctx.fillText(ward.label, r.x + 8, r.y + 15);
      if (ws) {
        ctx.fillStyle = "#94a3b8";
        ctx.font = "10px system-ui";
        ctx.fillText(`GW:${ws.gw_mode} RIS:${ws.ris_code} D:${ws.duty.toFixed(2)}`, r.x + 62, r.y + 15);
      }

      // Draw RF chargers
      for (const chg of ward.chargers) {
        const pt = mapPoint(ward, chg.pos[0], chg.pos[1]);
        ctx.fillStyle = "rgba(234, 179, 8, 0.20)";
        ctx.beginPath();
        ctx.arc(pt.x, pt.y, 10 + 3 * Math.sin(pulsePhase), 0, Math.PI * 2);
        ctx.fill();
        ctx.fillStyle = "#eab308";
        ctx.beginPath();
        ctx.arc(pt.x, pt.y, 3.2, 0, Math.PI * 2);
        ctx.fill();
      }

      // Draw passive RIS panels (ICU only)
      for (const ris of ward.ris_panels) {
        const pt = mapPoint(ward, ris.pos[0], ris.pos[1]);
        ctx.fillStyle = "#a78bfa";
        ctx.fillRect(pt.x - 12, pt.y - 3, 24, 6);
      }

      // Draw BLE gateways
      for (let i = 0; i < ward.gateways.length; i++) {
        const gw = ward.gateways[i];
        const pt = mapPoint(ward, gw.pos[0], gw.pos[1]);
        const active = ws && ((ws.gw_mode === 0 && i === 0) || (ws.gw_mode === 1 && i === 1));
        ctx.fillStyle = active ? "#38bdf8" : "#475569";
        ctx.fillRect(pt.x - 5, pt.y - 5, 10, 10);
      }
    }

    // Draw patients & active packet pulse
    if (state && state.patients) {
      for (const p of state.patients) {
        const ward = topo.wards[p.ward];
        const pt = mapPoint(ward, p.pos[0], p.pos[1]);
        const activeGwIdx = state.wards[p.ward].gw_mode === 1 ? 1 : 0;
        const gw = ward.gateways[Math.min(activeGwIdx, ward.gateways.length - 1)];
        const gpt = mapPoint(ward, gw.pos[0], gw.pos[1]);

        ctx.strokeStyle = p.is_icu ? "rgba(56, 189, 248, 0.25)" : "rgba(148, 163, 184, 0.14)";
        ctx.lineWidth = p.is_icu ? 1.1 : 0.7;
        ctx.beginPath();
        ctx.moveTo(pt.x, pt.y);
        ctx.lineTo(gpt.x, gpt.y);
        ctx.stroke();

        let color = "#10b981";
        if (p.is_icu && p.aoi_ms > 500.0) color = "#ef4444";
        else if (!p.neutral) color = "#f59e0b";

        ctx.fillStyle = color;
        ctx.beginPath();
        ctx.arc(pt.x, pt.y, p.is_icu ? 4.8 : 3.8, 0, Math.PI * 2);
        ctx.fill();
      }
    }
    requestAnimationFrame(draw);
  }

  function updateKPIs(s) {
    state = s;
    document.getElementById("kpi-time").textContent = `${s.t_s.toFixed(2)} s (${s.step})`;
    document.getElementById("kpi-ret").textContent = s.total_return.toFixed(3);
    const vEl = document.getElementById("kpi-viol");
    vEl.textContent = String(s.icu_violations);
    vEl.className = "v " + (s.icu_violations === 0 ? "ok" : "bad");
    document.getElementById("kpi-pdr").textContent = `${(s.icu_pdr * 100).toFixed(3)}%`;
    document.getElementById("kpi-neut").textContent = `${s.neutral_count} / 110`;
    document.getElementById("kpi-sw").textContent = `${s.gw_handovers} / ${s.ris_switches}`;
  }

  async function postControl(cmd) {
    const r = await fetch(`/api/control/${cmd}`, { method: "POST" });
    updateKPIs(await r.json());
  }

  async function loadResults() {
    const r = await fetch("/api/results");
    const data = await r.json();
    const tbody = document.querySelector("#results-table tbody");
    tbody.innerHTML = "";
    const order = ["mahdrl-ddm-v4", "dqn", "fixed", "heuristic", "qmix", "ddpg", "dueling-per-dqn", "greedy", "random"];
    for (const k of order) {
      const c = data.controllers_30s[k];
      if (!c) continue;
      const tr = document.createElement("tr");
      if (k === "mahdrl-ddm-v4") tr.className = "highlight";
      tr.innerHTML = `<td>${k === "mahdrl-ddm-v4" ? "MAHDRL-DDM" : k}</td>`
        + `<td>${c.mean_return.toFixed(3)}</td>`
        + `<td>${c.icu_violations}/${c.icu_pairs}</td>`
        + `<td>${(c.mean_icu_pdr * 100).toFixed(3)}%</td>`
        + `<td>${c.avg_neutral.toFixed(2)} (${c.min_neutral})</td>`
        + `<td>${c.mean_gw_handovers.toFixed(1)}</td>`
        + `<td>${c.mean_ris_switches.toFixed(1)}</td>`;
      tbody.appendChild(tr);
    }
    const m3 = data.mahdrl_300s;
    document.getElementById("sustained-box").innerHTML =
      `<strong>300 s MAHDRL-DDM (90 eps = 9,900 patient-seeds):</strong><br>` +
      `Return: <b>${m3.mean_return.toFixed(2)}</b> &middot; ICU AoI viol: <b>${m3.icu_violations}/${m3.icu_pairs}</b> &middot; ` +
      `ICU PDR: <b>${(m3.mean_icu_pdr * 100).toFixed(3)}%</b><br>` +
      `Energy-neutral: <b>${m3.avg_neutral.toFixed(2)}/110 (min ${m3.min_neutral}, neg ${m3.neg_obs}/9,900)</b><br>` +
      `Unserved: <b>${m3.total_unserved_j.toFixed(1)} J</b> &middot; Residual: <b>${m3.max_ledger_residual_j.toExponential(2)} J</b> &middot; ` +
      `RF exposure: <b>${m3.rf_exposure_max_wm2.toFixed(4)} W/m&sup2;</b>`;
  }

  async function init() {
    topo = await (await fetch("/api/topology")).json();
    const prov = await (await fetch("/api/provenance")).json();
    const cs = document.getElementById("ctrl-select");
    for (const c of topo.controllers) {
      const o = document.createElement("option");
      o.value = c; o.textContent = c;
      if (c === "mahdrl-ddm") o.selected = true;
      cs.appendChild(o);
    }
    const ss = document.getElementById("scen-select");
    for (const sc of topo.scenarios) {
      const o = document.createElement("option");
      o.value = sc; o.textContent = sc;
      if (sc === "combined_worst_case") o.selected = true;
      ss.appendChild(o);
    }
    document.getElementById("limits-box").innerHTML =
      "<strong>Honest Limitations &amp; Evidence Scope:</strong><ul>" +
      prov.limitations.map(x => `<li>${x}</li>`).join("") + "</ul>";

    updateKPIs(await (await fetch("/api/state")).json());
    await loadResults();

    document.getElementById("btn-play").onclick = () => postControl("play");
    document.getElementById("btn-pause").onclick = () => postControl("pause");
    document.getElementById("btn-step").onclick = () => postControl("step");
    document.getElementById("btn-reset").onclick = () => postControl("reset");
    document.getElementById("btn-apply").onclick = async () => {
      const r = await fetch("/api/reset", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          controller: cs.value,
          scenario: ss.value,
          seed: Number(document.getElementById("seed-input").value),
          duration_s: Number(document.getElementById("dur-input").value),
          train_seed: 0,
        }),
      });
      updateKPIs(await r.json());
    };

    const es = new EventSource("/api/events");
    es.onmessage = (ev) => updateKPIs(JSON.parse(ev.data));
    requestAnimationFrame(draw);
  }

  init();
})();
