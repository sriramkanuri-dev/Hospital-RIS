"""Build docs/MAHDRL_IEEE_Research_Paper.docx: two-column IEEE-style manuscript (US Letter, Times 10 pt).

All numbers are read from the frozen final JSON at build time or come from the verified records named in
delivery/finalization/IEEE_CLAIM_EVIDENCE_MAP.csv. References were checked against Crossref / arXiv
(delivery/finalization/refcheck/raw.json).
Run:  .venv/bin/python -I delivery/finalization/build_ieee_paper_docx.py
"""
import json
import sys
from pathlib import Path

from docx.enum.section import WD_SECTION
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
from docx_common import Doc, fix_table_width, set_font  # noqa: E402

FIG = ROOT / "figures"
F = json.loads((ROOT / "outputs/mahdrl-final-gap0093-20261225/FINAL_VALIDATION_100801.json").read_text())
C, ST, M3, ROB = F["controllers_30s"], F["statistical_comparisons_30s"], F["mahdrl_300s"], F["robustness_11_scenarios_30s"]
M = C["mahdrl-ddm-v4"]
NAME = {"mahdrl-ddm-v4": "MAHDRL-DDM", "dqn": "DQN", "fixed": "Fixed rule", "heuristic": "Heuristic", "qmix": "QMIX", "ddpg": "DDPG",
        "dueling-per-dqn": "Dueling-PER-DQN", "greedy": "Greedy", "random": "Random"}

D = Doc(body_font="Times New Roman", head_font="Times New Roman", body_size=10, margins=0.7)
st = D.d.styles
for n, sz in (("Heading 1", 10), ("Heading 2", 10)):
    set_font(st[n], "Times New Roman", sz, bold=(n == "Heading 1"))
    st[n].font.small_caps = n == "Heading 1"
    st[n].font.italic = n == "Heading 2"
    st[n].paragraph_format.space_before = Pt(6)
    st[n].paragraph_format.space_after = Pt(2)
st["Heading 1"].paragraph_format.alignment = WD_ALIGN_PARAGRAPH.CENTER
st["Normal"].paragraph_format.space_after = Pt(2)
st["Normal"].paragraph_format.line_spacing = 1.0
st["Normal"].paragraph_format.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
S0 = D.d.sections[0]
S0.top_margin = Inches(0.75); S0.bottom_margin = Inches(0.9); S0.left_margin = S0.right_margin = Inches(0.65)


def columns(section, n):
    sp = section._sectPr
    for c in sp.findall(qn("w:cols")):
        sp.remove(c)
    cols = OxmlElement("w:cols"); cols.set(qn("w:num"), str(n)); cols.set(qn("w:space"), "288")
    sp.append(cols)


def new_section(n):
    s = D.d.add_section(WD_SECTION.CONTINUOUS)
    columns(s, n)
    return s


EQN = [0]


def eq(text):
    EQN[0] += 1
    para = D.d.add_paragraph()
    para.alignment = WD_ALIGN_PARAGRAPH.LEFT
    para.paragraph_format.space_before = Pt(2); para.paragraph_format.space_after = Pt(2)
    para.paragraph_format.left_indent = Inches(0.1)
    tabs = para.paragraph_format.tab_stops
    tabs.add_tab_stop(Inches(3.3), alignment=2)
    r = para.add_run(text + "\t"); r.font.name = "Cambria Math"; r.font.size = Pt(9)
    r.element.get_or_add_rPr().get_or_add_rFonts().set(qn("w:hAnsi"), "Cambria Math")
    r2 = para.add_run(f"({EQN[0]})"); r2.font.size = Pt(9)
    return EQN[0]


def P(text, **k):
    k.setdefault("after", 3)
    para = D.p(text, **k)
    para.paragraph_format.first_line_indent = Inches(0.15)
    return para


def H1(roman, text):
    return D.h(f"{roman}. {text}", 1)


def H2(letter, text):
    return D.h(f"{letter}. {text}", 2)


def fig(path, caption, width):
    para = D.d.add_paragraph(); para.alignment = WD_ALIGN_PARAGRAPH.CENTER
    para.paragraph_format.keep_with_next = True; para.paragraph_format.space_after = Pt(1)
    para.add_run().add_picture(str(path), width=Inches(width))
    D.fig += 1
    c = D.d.add_paragraph(); c.paragraph_format.space_after = Pt(5); c.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    r = c.add_run(f"Fig. {D.fig}. "); r.font.size = Pt(8)
    r = c.add_run(caption); r.font.size = Pt(8)


def wide_fig(path, caption):
    new_section(1)
    fig(path, caption, 6.4)
    new_section(2)


ROMAN = ["I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X"]


def tab_caption(text):
    D.tab += 1
    c = D.d.add_paragraph(); c.alignment = WD_ALIGN_PARAGRAPH.CENTER
    c.paragraph_format.keep_with_next = True; c.paragraph_format.space_before = Pt(4); c.paragraph_format.space_after = Pt(1)
    r = c.add_run(f"TABLE {ROMAN[D.tab - 1]}\n"); r.font.size = Pt(8)
    r = c.add_run(text.upper()); r.font.size = Pt(7.5); r.font.small_caps = False


def tab(header, rows, widths, size=7.5):
    t = D.d.add_table(rows=1, cols=len(header)); t.style = "Table Grid"; t.alignment = WD_TABLE_ALIGNMENT.CENTER; t.autofit = False
    for i, h in enumerate(header):
        c = t.rows[0].cells[i]; c.text = ""; r = c.paragraphs[0].add_run(h); r.bold = True; r.font.size = Pt(size)
    for row in rows:
        cells = t.add_row().cells
        for i, v in enumerate(row):
            cells[i].text = ""; r = cells[i].paragraphs[0].add_run(str(v)); r.font.size = Pt(size)
    for row in t.rows:
        for i, w in enumerate(widths):
            row.cells[i].width = Inches(w)
            for para in row.cells[i].paragraphs:
                para.paragraph_format.space_after = Pt(0); para.alignment = WD_ALIGN_PARAGRAPH.LEFT
    fix_table_width(t, widths)
    sp = D.d.add_paragraph(); sp.paragraph_format.space_after = Pt(2)
    return t


# ============================================================================ title block (1 column)
columns(S0, 1)
t = D.d.add_paragraph(); t.alignment = WD_ALIGN_PARAGRAPH.CENTER; t.paragraph_format.space_after = Pt(6)
r = t.add_run("Multi-Agent Hybrid Deep Reinforcement Learning for RIS-Assisted Energy-Efficient Hospital Monitoring"); r.font.size = Pt(22)
a = D.d.add_paragraph(); a.alignment = WD_ALIGN_PARAGRAPH.CENTER; a.paragraph_format.space_after = Pt(10)
r = a.add_run("[AUTHOR NAMES — to be completed by the authors]\n"); r.font.size = Pt(11)
r = a.add_run("[Affiliation, city, country — to be completed]  ·  [corresponding e-mail — to be completed]"); r.font.size = Pt(9); r.italic = True

new_section(2)
ab = D.d.add_paragraph(); ab.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY; ab.paragraph_format.space_after = Pt(4)
r = ab.add_run("Abstract—"); r.bold = True; r.italic = True; r.font.size = Pt(9)
r = ab.add_run(
    "Wearable patient sensors must deliver fresh vital signs while living on harvested energy. We study a simulated hospital with "
    "110 Bluetooth Low Energy (BLE) sensors in 11 wards, 23 gateways, 55 RF chargers and two passive 512-element reconfigurable "
    "intelligent surfaces (RIS) in the intensive-care unit (ICU). Each ward is controlled by an agent that selects an RIS phase code and "
    "gateway (discrete) and a charger duty cycle and transmit power (continuous). We propose MAHDRL-DDM, a hybrid controller that combines "
    "a masked double dueling deep Q-network, a deep deterministic policy-gradient actor with a centralised critic, and a monotone QMIX-style "
    "mixer under centralised training with decentralised execution, together with Lagrangian constraint costs and deterministic "
    "energy-balance and link-margin safeguards. On 30 unseen evaluation seeds of a combined worst-case scenario, MAHDRL-DDM obtains the best "
    f"mean return of nine controllers ({M['mean_return']:.3f}), ahead of DQN by {ST['mahdrl_vs_dqn']['mean_diff']:.3f} "
    f"(Holm-adjusted p = {ST['mahdrl_vs_dqn']['p_holm']:.2e}), with zero ICU Age-of-Information violations at 30 s and 300 s horizons, "
    f"ICU packet delivery of {100 * M['mean_icu_pdr']:.3f}% and {100 * M3['mean_icu_pdr']:.3f}%, and all 110 sensors energy-neutral over 300 s. "
    "Over 30 s windows only 108.42 of 110 sensors are energy-neutral on average; constant maximum charging reaches 108.83 on separate seeds. "
    "All results are from simulation; the advantage over DQN is small and much of the ICU safety comes from gateway redundancy.")
r.bold = True; r.font.size = Pt(9)
it = D.d.add_paragraph(); it.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY; it.paragraph_format.space_after = Pt(6)
r = it.add_run("Index Terms—"); r.bold = True; r.italic = True; r.font.size = Pt(9)
r = it.add_run("Age of Information, Bluetooth Low Energy, deep reinforcement learning, multi-agent systems, QMIX, RF energy harvesting, "
               "reconfigurable intelligent surface, wireless body area networks."); r.font.size = Pt(9); r.bold = True

# ============================================================================ I. Introduction
H1("I", "Introduction")
P("Continuous monitoring of hospital patients relies on small wireless sensors whose readings are only useful while fresh. "
  "Age of Information (AoI), the time since the newest delivered reading was generated, captures freshness directly [1], [2]. "
  "Replacing batteries in hundreds of wearables is impractical, so RF wireless power transfer is attractive [3], but harvested power at "
  "metre-scale distances is only hundreds of microwatts. Low-power BLE [4] keeps consumption in the same range, so energy and freshness "
  "must be managed together.")
P("Passive RIS panels can steer reflected energy towards selected receivers without amplification [5]–[7]. Choosing RIS phase codes, "
  "gateways, charging duty cycles and transmit power jointly across wards is a mixed discrete-continuous, multi-agent control problem. "
  "Value-based deep reinforcement learning (DRL) handles discrete choices [8]–[11], actor-critic methods handle continuous ones [12], and "
  "value-factorisation methods such as QMIX coordinate cooperative agents under centralised training and decentralised execution "
  "(CTDE) [13]–[15].")
P("This paper does not propose a new DRL algorithm. Its contributions are: (i) a hospital-scale simulation model with per-patient "
  "energy accounting, a passive dual-RIS channel and an event-driven BLE link layer; (ii) MAHDRL-DDM, a combination of existing "
  "DQN, DDPG and QMIX components with constraint costs and explicit safeguards, where learned and rule-based parts are kept separate; and "
  "(iii) a paired, multiple-comparison-corrected evaluation against eight baselines over 11 disturbance scenarios and two horizons, "
  "with an honest account of where the learned controller helps and where it does not.")

# ============================================================================ II. System model
H1("II", "System Model")
H2("A", "Hospital Topology and Traffic")
P("The hospital has 11 wards of 12 m × 6 m × 3 m, each with 10 beds at x ∈ {1.8, 3.9, 6.0, 8.1, 10.2} m and y ∈ {1.5, 4.5} m (Fig. 1). "
  "Ward 11 is the ICU (patients 101–110). Each ward has a primary and a backup BLE gateway on the ceiling; the ICU adds an auxiliary "
  "gateway (23 in total). Five chargers per ward (55 in total) at 2.40 GHz and 4 W EIRP each sit at 1.75 m height between the bed rows. "
  "ICU sensors generate 64-byte readings at 5 Hz and normal sensors at 1 Hz. Two passive RIS panels of 16 × 32 elements with "
  "λ/2 spacing, 2-bit phases and reflection efficiency η_r = 0.8 are mounted on the ICU's north and south walls. Control steps last "
  "Δt = 0.25 s; an episode is 30 s (120 steps) or 300 s.")
wide_fig(FIG / "fig01_hospital_topology.png", "Simulated hospital. (a) Eleven wards with their gateways and chargers. (b) ICU ward drawn from the "
    "configured coordinates: 10 beds, primary, auxiliary and backup gateways, five chargers and two RIS panels.")
H2("B", "Channel and RIS Model")
P("The direct link uses a log-distance amplitude a(d) = (λ/4π) d^(−n/2) with n = 2.2, Rician K = 4 fading, AR(1) shadowing "
  "(ρ = 0.85, σ = 1.5 dB), orientation loss U(0, 2.5) dB and random body blockage U(6, 14) dB. With RIS code c, the effective channel "
  "from sensor i to gateway g is")
eq("h_ig(c) = h_ig^d + η_r Σ_p Σ_n g_pn,g · e^{jθ_pn(c)} · h_i,pn")
P("where θ_pn(c) is the 2-bit quantisation of k(d_1 + d_2) for the steering target of code c (broadside; west, centre or east bed "
  "group via the primary gateway; or a split beam to the backup gateway). The panels are passive: |e^{jθ}| = 1 exactly (the simulator "
  "reports a unit-modulus error of 0). The SINR with transmit power P_t, thermal noise N_0 = kTB·F (B = 1 MHz, F = 6 dB) and "
  "interference I is")
eq("γ_ig = P_t |h_ig(c)|² 10^{−L/10} / (N_0 + I)")
H2("C", "BLE Link Layer and Age of Information")
P("Each reading is sent in the next 50 ms connection event with up to three retransmissions. The packet error rate of a 64-byte "
  "packet at SINR γ is PER(γ) = 1 − (1 − ½ e^{−γ/2})^{512}. ICU sensors are received by every available gateway and the best copy "
  "is kept (reception diversity); if a selected gateway is down, the link layer fails over immediately. The server computes AoI from "
  "the generation time u_i(t) of the newest delivered reading,")
eq("A_i(t) = t − u_i(t)")
P("and an ICU patient-episode is a violation if max_t A_i(t) > 0.5 s.")
H2("D", "RF Harvesting and Energy Accounting")
P("Charger power reaching sensor i is computed with the same propagation model at 2.40 GHz (receive gain 3 dBi, a blockage factor of "
  "0.35 when a charger is obstructed). The rectenna efficiency depends on the instantaneous on-time power P_i, and the usable energy "
  "per step for ward duty cycle d_w ∈ [0.1, 0.9] is")
eq("E_i^h = η_PMU · η_rect(P_i) · P_i · d_w · Δt,   η_rect = 0.72 / (1 + e^{−0.35(P_dBm + 8)})")
P("with η_PMU = 0.9. Consumption follows an nRF52840-class current model (3.3–6.4 mA for −8 to +4 dBm at 3 V), plus receive, idle, "
  "sleep, wake-up, MCU/sensor front end and leakage terms. An independent ledger books every joule:")
eq("B_i ← min(B_i + E_i^h, B_max) − E_i^c,   B_max = 50 J")
P("Unserved demand and the conservation residual are tracked separately. A sensor is energy-neutral in a window if its harvested "
  "energy is at least its consumption. Aggregate RF exposure S = Σ_k d_k P_k^EIRP / (4π r_k²) is compared with the ICNIRP public "
  "limit of 10 W/m² [16]; this is a modelled quantity, not a measurement.")

# ============================================================================ III. Problem formulation
H1("III", "Problem Formulation")
P("We model control as a cooperative decentralised partially observable Markov decision process with N = 11 agents. Agent w observes a "
  "16-dimensional vector o_w (ward mean and maximum AoI, battery mean and minimum, normalised harvest and consumption, mean and minimum "
  "SINR, alternate-gateway SINR, interference, gateway status, current gateway and RIS code, an ICU flag and episode progress). Its action "
  "is a_w = (c_w, g_w, d_w, P_w): one of 10 discrete (RIS code, gateway) pairs, masked when a gateway is down, and a continuous duty "
  "cycle and transmit power in [−8, +4] dBm (well below the 17 dBm regulatory cap). All agents share the reward")
eq("r = −(0.5 Ā + 1.5 Ā_ICU + 2 V + 0.8 f_drop + 0.08 N_HO + 0.02 N_RIS + 0.35 ē + 0.02 p̂)")
P("where Ā and Ā_ICU are mean AoI (s), V the number of ICU violations in the step, f_drop the dropped fraction, N_HO and N_RIS gateway "
  "and RIS changes, ē the mean energy deficit max(0, C_i − H_i)/500 µW and p̂ the normalised transmit power. The objective is "
  "max E[Σ_t γ^t r_t] with γ = 0.98, subject to the ICU AoI and energy-neutrality constraints.")

# ============================================================================ IV. MAHDRL-DDM
H1("IV", "The MAHDRL-DDM Controller")
wide_fig(FIG / "fig02_mahdrl_architecture.png", "MAHDRL-DDM. Learned parts (actor and Q-networks) propose actions; rule-based safeguards "
    "then project them; the centralised critic, mixer and Lagrange multipliers are used only in training.")
H2("A", "Discrete Decisions: Double Dueling DQN with Mixing")
P("Each agent has a dueling Q-network Q_w(o_w, c_w, a) [10] over the 10 discrete actions, conditioned on its continuous proposal "
  "c_w, with parameters shared across agents and a one-hot agent identifier. Transitions are stored in a prioritised replay buffer [11] "
  "(capacity 20 000, α = 0.6). The chosen Q-values are combined by a monotone mixer [13]")
eq("Q_tot = w₂(s)ᵀ ELU(W₁(s)ᵀ Q + b₁(s)) + b₂(s)")
P("whose hyper-network weights pass through a softmax, so ∂Q_tot/∂Q_w ≥ 0 and decentralised greedy selection stays consistent "
  "with the joint value. The target uses double Q-learning [9]: the online networks pick a′ and the target networks evaluate it,")
eq("y = r + γ Q_tot⁻(s′, Q_w⁻(o′_w, μ⁻(o′_w), argmax_a Q_w(o′_w, μ⁻(o′_w), a)))")
H2("B", "Continuous Decisions: DDPG with a Centralised Critic")
P("A shared actor μ(o_w) with tanh output gives the duty cycle and transmit power [12]. A centralised critic Q_c(s, μ(o_1), …, "
  "μ(o_11)) is trained with a Huber loss on rewards scaled by 0.1. The actor maximises")
eq("J(μ) = 0.5 Q_c(s, μ(o)) + 0.5 · 0.1 · Q_tot(s, Q_w(o_w, μ(o_w), ·))")
P("so continuous actions are pushed both by the critic and by the discrete value they enable. ICU-violation and energy-deficit costs "
  "update Lagrange multipliers λ ← clip(λ + 0.02 c̄, 0, 5) during training only.")
H2("C", "Rule-Based Safeguards")
P("Three deterministic rules act after the networks and are not learned. (i) Energy projection: the duty cycle is raised to at least "
  "C_w / (0.40 · H_w/d_w^prev), smoothed with α = 0.85 and bounded to [0.1, 0.9]. (ii) ICU transmit guard: if the minimum ICU SINR is "
  "below 10 dB the power is raised to +4 dBm; otherwise it is capped at 0 dBm, with a 0 dBm floor while the primary gateway is down or "
  "the SINR is below 20 dB. (iii) Normal-ward fade margin: power is at least 0 dBm below 12 dB SINR, exactly 0 dBm between 12 and 24 dB "
  "and at most 0 dBm above 24 dB. At greedy execution the previous discrete action is kept unless the best Q-value exceeds it by 1.20 "
  "(RIS change only) or 0.90 (gateway change). Gateway masking and failover are properties of the environment.")
alg = D.d.add_table(rows=1, cols=1); alg.style = "Table Grid"; alg.alignment = WD_TABLE_ALIGNMENT.CENTER
cell = alg.rows[0].cells[0]; cell.width = Inches(3.3); cell.text = ""
fix_table_width(alg, [3.3])
lines = [("Algorithm 1: MAHDRL-DDM training (per training seed)", True),
         ("1: init Q_w, mixer, μ, Q_c and targets; replay D; λ ← 0", False),
         ("2: for episode = 1 … 150 do  (30 s, combined worst case)", False),
         ("3:   for t = 1 … 120 do", False),
         ("4:     c_w ← μ(o_w) + noise;  project c_w (safeguards)", False),
         ("5:     a_w ← ε-greedy over masked Q_w(o_w, c_w, ·)", False),
         ("6:     step environment; store (o, a, c, r, o′, mask, costs) in D", False),
         ("7:     sample 64 transitions by priority", False),
         ("8:     update Q_w and mixer on double-Q target y (Huber)", False),
         ("9:     update Q_c on 0.1·r; update μ by ∇J(μ)", False),
         ("10:    soft-update targets (τ = 0.01); update priorities", False),
         ("11:    λ ← clip(λ + 0.02 c̄, 0, 5)", False),
         ("12: return μ, Q_w (execution uses greedy Q_w with hysteresis)", False)]
for i, (txt, b) in enumerate(lines):
    para = cell.paragraphs[0] if i == 0 else cell.add_paragraph()
    para.paragraph_format.space_after = Pt(0); para.alignment = WD_ALIGN_PARAGRAPH.LEFT
    r = para.add_run(txt); r.font.size = Pt(8); r.bold = b
    if not b:
        r.font.name = "Courier New"; r.font.size = Pt(7.5)
D.d.add_paragraph().paragraph_format.space_after = Pt(2)

# ============================================================================ V. Experimental setup
H1("V", "Experimental Setup")
P("Training. Five learned controllers (MAHDRL-DDM, DQN [8], [9], Dueling-PER-DQN [10], [11], DDPG [12] and QMIX [13]) were each trained "
  "for 150 episodes of 30 s (18 000 steps) on the combined worst-case scenario with training seeds 0, 1 and 2, using ε decaying from 1.0 "
  "to 0.05 over the first 40% of steps, batch size 64 and one update per step. Each run took 254–394 s on a laptop CPU (PyTorch 2.7.1). "
  "Table I lists the hyperparameters. Earlier development runs with other protocols are not used in this paper.")
tab_caption("Hyperparameters of MAHDRL-DDM")
tab(["Parameter", "Value"], [
    ["Networks", "MLP 64-64, ReLU; one-hot agent id"],
    ["Learning rates", "DQN 1e-3; actor 5e-4; critic 1e-3 (Adam)"],
    ["γ / τ / batch", "0.98 / 0.01 / 64"],
    ["Replay", "20 000, prioritised (α = 0.6, β = 0.4)"],
    ["Mixer embedding", "32, softmax-positive weights"],
    ["Gradient clip", "10 (all networks)"],
    ["Lagrange step / cap", "0.02 / 5"],
    ["Exploration", "ε: 1.0 → 0.05 over 40% of steps; Gaussian action noise σ = (0.08ε + 0.01)·range"],
], [1.05, 2.25])
P("Evaluation. Every controller was evaluated greedily on 30 unseen seeds (100801–100830) of the combined worst-case scenario, which "
  "superimposes staff movement, Wi-Fi interference, charger obstruction, power fluctuation, congestion and a primary-gateway outage from "
  "10.5 s to 18 s. Learned controllers give 3 × 30 = 90 episodes and rule-based ones 30. MAHDRL-DDM was also run for 300 s and in ten "
  "single-disturbance scenarios. Baselines include a fixed rule (RIS code 2, primary gateway, duty 0.90, 0 dBm), a SINR heuristic, a greedy "
  "rule and a random policy. The DQN-type baselines learn only the discrete action, with duty 0.90 and 0 dBm fixed.")
P("Statistics. Returns are averaged over training seeds per evaluation seed, and MAHDRL-DDM is compared with each baseline by a paired "
  "Wilcoxon signed-rank test over the 30 seeds, with Holm–Bonferroni correction across the eight comparisons and percentile bootstrap "
  "95% confidence intervals (5 000 resamples).")

# ============================================================================ VI. Results
H1("VI", "Results")
H2("A", "Controller Comparison")
order = sorted(C, key=lambda k: -C[k]["mean_return"])
sec_wide = new_section(1)
tab_caption("Nine controllers, combined worst case, 30 s, seeds 100801–100830 (simulation)")
rows = []
for k in order:
    v = C[k]; s = ST.get("mahdrl_vs_" + k)
    rows.append([NAME[k], f"{v['mean_return']:.3f} ± {v['std_return']:.3f}",
                 "—" if s is None else f"{s['mean_diff']:+.3f} [{s['ci95_low']:.3f}, {s['ci95_high']:.3f}]",
                 "—" if s is None else f"{s['p_holm']:.1e}", f"{v['icu_violations']}/{v['icu_pairs']}", f"{100 * v['mean_icu_pdr']:.3f}",
                 f"{v['avg_neutral']:.2f} ({v['min_neutral']})", f"{v['mean_gw_handovers']:.2f}", f"{v['mean_ris_switches']:.2f}"])
tab(["Controller", "Return (mean ± sd)", "Δ vs. MAHDRL-DDM [95% CI]", "p_Holm", "ICU viol.", "ICU PDR (%)", "Neutral /110 (min)", "HO", "RIS sw."],
    rows, [1.0, 1.0, 1.45, 0.6, 0.6, 0.65, 0.85, 0.6, 0.55], size=7.5)
fig(FIG / "fig06_controller_comparison.png", "Mean return with 95% CI (left) and paired difference MAHDRL-DDM − baseline on a log scale, "
    "with Holm-adjusted p-values (right).", 6.6)
new_section(2)
P(f"MAHDRL-DDM has the highest mean return ({M['mean_return']:.3f}), and all eight differences are positive and significant after Holm "
  f"correction (largest p_Holm = {ST['mahdrl_vs_dqn']['p_holm']:.2e}, against DQN). The margin over DQN is small, "
  f"{ST['mahdrl_vs_dqn']['mean_diff']:.3f} (0.17%, Cohen's d = {ST['mahdrl_vs_dqn']['cohens_d']:.2f}); over the fixed rule it is "
  f"{ST['mahdrl_vs_fixed']['mean_diff']:.3f}. MAHDRL-DDM makes {M['mean_gw_handovers']:.2f} gateway handovers and "
  f"{M['mean_ris_switches']:.2f} RIS switches per episode, against 22.00 and 22.00 for the fixed rule and {C['dqn']['mean_ris_switches']:.2f} "
  f"RIS switches for DQN; QMIX makes fewer handovers ({C['qmix']['mean_gw_handovers']:.2f}) and the heuristic fewer RIS switches "
  f"({C['heuristic']['mean_ris_switches']:.2f}). Its mean energy-neutral count over 30 s (108.42) is slightly below DQN's and the fixed "
  "rule's (108.63).")
H2("B", "Freshness and Reliability")
P("No controller, including the random one, has an ICU AoI violation in this scenario: the worst ICU peak is 0.50 s for all of them. "
  "ICU freshness therefore does not separate the controllers; it is carried by the gateway redundancy, reception diversity and failover. "
  f"MAHDRL-DDM delivers {100 * M['mean_icu_pdr']:.3f}% of ICU readings at 30 s and {100 * M3['mean_icu_pdr']:.3f}% at 300 s, with 0/900 "
  "violations at both horizons (Fig. 3). It also has the lowest retransmission share of the learned controllers (3.6% of BLE "
  "transmissions) and the highest all-patient delivery ratio (99.38%).")
wide_fig(FIG / "fig08_communication_30s_300s.png", "MAHDRL-DDM at 30 s and 300 s (90 episodes each): ICU peak AoI, ICU PDR and all-patient PDR.")
H2("C", "Energy Neutrality")
P(f"Over 300 s all 110 sensors are energy-neutral in all 90 episodes (0 negative of 9 900 observations), with zero unserved energy and a "
  f"maximum ledger residual of {M3['max_ledger_residual_j']:.2e} J (Fig. 4). Over 30 s windows the average is {M['avg_neutral']:.2f}/110 "
  f"(minimum {M['min_neutral']}; 142 negative of 9 900 patient-episodes). Constant maximum charging on separate seeds 100601–100630 "
  "with minimum transmit power reaches only 108.83/110, so most of the 30 s shortfall is a limit of the charger layout rather than of "
  f"the controller. Modelled exposure peaks at {M['rf_exposure_max_wm2']:.4f} W/m², about 50 times below the ICNIRP public limit.")
wide_fig(FIG / "fig12_energy_neutrality_exposure.png", "Energy-neutral sensors at 30 s for nine controllers, 30 s versus 300 s for MAHDRL-DDM, "
    "and modelled RF exposure.")
H2("D", "Robustness")
rb = sorted(ROB.items(), key=lambda kv: kv[0])
pdr_min = min(v["mean_icu_pdr"] for v in ROB.values())
P(f"Across the 11 scenarios MAHDRL-DDM has 0/900 ICU violations in every one and ICU PDR between {100 * pdr_min:.3f}% and 100% "
  "(Fig. 5). In the ten single-disturbance scenarios every sensor is energy-neutral over 30 s (110/110, minimum 110); only the combined "
  "worst case falls short.")
wide_fig(FIG / "fig13_robustness.png", "MAHDRL-DDM across 11 scenarios (30 s, 90 episodes each): return, ICU PDR and violations, and energy neutrality.")
H2("E", "Training Behaviour and Ablation")
P("Training rewards of all learned controllers rise from about −140 to a plateau within roughly 70 episodes (Fig. 6). MAHDRL-DDM has the "
  "lowest training reward (−92.7 over the last 20 episodes) although it ranks first in greedy evaluation, so training reward with "
  "exploration is a poor proxy for deployed performance. An ablation run earlier on the same weights (seeds 99801–99830, before later "
  "changes to the channel, environment and controller code) indicates that gateway redundancy and the energy projection dominate: "
  "removing them lowers the return to −534.5 and −88.8. Switching off QMIX or the multipliers at inference changes nothing because they "
  "act only in training; their training-time contribution was not measured.")
fig(FIG / "fig03_training_reward.png", "Training reward (three seeds per controller): moving mean with min–max band, and mean of the last 20 episodes per seed.", 3.4)

# ============================================================================ VII. Discussion
H1("VII", "Discussion and Limitations")
P("The study is simulation-based. The channel, BLE link layer, rectenna and battery are models with parameters from datasheets and the "
  "literature; the BLE stack is a custom model, not a qualified implementation; RF exposure is computed, not measured. Firmware for the "
  "sensors and gateways was compiled and booted in an emulator, but no physical boards or power measurements were available. The "
  "learned controller's advantage is statistically clear but small, and the main safety result does not distinguish controllers. The "
  "strict 30 s energy-neutrality target is not met in the combined worst case, and the ablation was not repeated on the final code with "
  "retraining. The evaluation uses one hospital layout and one traffic mix.")

# ============================================================================ VIII. Conclusion
H1("VIII", "Conclusion")
P("We combined existing DQN, DDPG and QMIX components with constraint costs and explicit safeguards to control RIS phases, gateways, "
  "charging and transmit power in a simulated 110-patient hospital. The controller achieves the best mean return of nine controllers, "
  "zero ICU AoI violations at both horizons, ICU delivery above 99.97% and sustained energy neutrality over 300 s. Future work should "
  "measure the system on hardware, retrain ablated variants, and test other layouts and denser ICU traffic.")

# ============================================================================ References
H1("", "References").text = "References"
refs = [
    "S. Kaul, R. Yates, and M. Gruteser, “Real-time status: How often should one update?” in Proc. IEEE INFOCOM, 2012, pp. 2731–2735, doi: 10.1109/INFCOM.2012.6195689.",
    "R. D. Yates, Y. Sun, D. R. Brown, S. K. Kaul, E. Modiano, and S. Ulukus, “Age of information: An introduction and survey,” IEEE J. Sel. Areas Commun., vol. 39, no. 5, pp. 1183–1210, 2021, doi: 10.1109/JSAC.2021.3065072.",
    "X. Lu, P. Wang, D. Niyato, D. I. Kim, and Z. Han, “Wireless networks with RF energy harvesting: A contemporary survey,” IEEE Commun. Surveys Tuts., vol. 17, no. 2, pp. 757–789, 2015, doi: 10.1109/COMST.2014.2368999.",
    "C. Gomez, J. Oller, and J. Paradells, “Overview and evaluation of Bluetooth Low Energy: An emerging low-power wireless technology,” Sensors, vol. 12, no. 9, pp. 11734–11753, 2012, doi: 10.3390/s120911734.",
    "Q. Wu and R. Zhang, “Intelligent reflecting surface enhanced wireless network via joint active and passive beamforming,” IEEE Trans. Wireless Commun., vol. 18, no. 11, pp. 5394–5409, 2019, doi: 10.1109/TWC.2019.2936025.",
    "E. Basar, M. Di Renzo, J. De Rosny, M. Debbah, M.-S. Alouini, and R. Zhang, “Wireless communications through reconfigurable intelligent surfaces,” IEEE Access, vol. 7, pp. 116753–116773, 2019, doi: 10.1109/ACCESS.2019.2935192.",
    "W. Tang et al., “Wireless communications with reconfigurable intelligent surface: Path loss modeling and experimental measurement,” IEEE Trans. Wireless Commun., vol. 20, no. 1, pp. 421–439, 2021, doi: 10.1109/TWC.2020.3024887.",
    "V. Mnih et al., “Human-level control through deep reinforcement learning,” Nature, vol. 518, no. 7540, pp. 529–533, 2015, doi: 10.1038/nature14236.",
    "H. van Hasselt, A. Guez, and D. Silver, “Deep reinforcement learning with double Q-learning,” in Proc. AAAI Conf. Artif. Intell., vol. 30, no. 1, 2016, doi: 10.1609/aaai.v30i1.10295.",
    "Z. Wang, T. Schaul, M. Hessel, H. van Hasselt, M. Lanctot, and N. de Freitas, “Dueling network architectures for deep reinforcement learning,” in Proc. Int. Conf. Mach. Learn. (ICML), 2016, arXiv:1511.06581.",
    "T. Schaul, J. Quan, I. Antonoglou, and D. Silver, “Prioritized experience replay,” in Proc. Int. Conf. Learn. Represent. (ICLR), 2016, arXiv:1511.05952.",
    "T. P. Lillicrap et al., “Continuous control with deep reinforcement learning,” in Proc. Int. Conf. Learn. Represent. (ICLR), 2016, arXiv:1509.02971.",
    "T. Rashid, M. Samvelyan, C. Schroeder de Witt, G. Farquhar, J. Foerster, and S. Whiteson, “QMIX: Monotonic value function factorisation for deep multi-agent reinforcement learning,” in Proc. Int. Conf. Mach. Learn. (ICML), 2018, arXiv:1803.11485.",
    "R. Lowe, Y. Wu, A. Tamar, J. Harb, P. Abbeel, and I. Mordatch, “Multi-agent actor-critic for mixed cooperative-competitive environments,” in Proc. Adv. Neural Inf. Process. Syst. (NeurIPS), 2017, arXiv:1706.02275.",
    "J. Foerster, G. Farquhar, T. Afouras, N. Nardelli, and S. Whiteson, “Counterfactual multi-agent policy gradients,” in Proc. AAAI Conf. Artif. Intell., vol. 32, no. 1, 2018, doi: 10.1609/aaai.v32i1.11794.",
    "International Commission on Non-Ionizing Radiation Protection (ICNIRP), “Guidelines for limiting exposure to electromagnetic fields (100 kHz to 300 GHz),” Health Phys., vol. 118, no. 5, pp. 483–524, 2020, doi: 10.1097/HP.0000000000001210.",
]
for i, ref in enumerate(refs, 1):
    para = D.d.add_paragraph(); para.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    para.paragraph_format.left_indent = Inches(0.25); para.paragraph_format.first_line_indent = Inches(-0.25)
    para.paragraph_format.space_after = Pt(1)
    r = para.add_run(f"[{i}]\t{ref}"); r.font.size = Pt(8)

for sec in D.d.sections[1:]:
    sec.footer.is_linked_to_previous = True
para = D.d.sections[0].footer.paragraphs[0]; para.alignment = WD_ALIGN_PARAGRAPH.CENTER
r = para.add_run()
for kind, txt in (("begin", None), (None, "PAGE"), ("end", None)):
    if kind:
        fc = OxmlElement("w:fldChar"); fc.set(qn("w:fldCharType"), kind); r._r.append(fc)
    else:
        it = OxmlElement("w:instrText"); it.set(qn("xml:space"), "preserve"); it.text = txt; r._r.append(it)
r.font.size = Pt(8)
out = ROOT / "docs/MAHDRL_IEEE_Research_Paper.docx"
D.save(out)
print("saved", out, "figures", D.fig, "tables", D.tab, "equations", EQN[0], "refs", len(refs))
