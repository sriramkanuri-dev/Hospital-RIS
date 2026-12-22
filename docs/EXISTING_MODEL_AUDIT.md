# Existing model audit

The starting worktree was clean on main. Development uses scalable-hospital-v2.
Historical configurations, tests, checkpoints and output directories are preserved.

| Source | Findings and reuse |
| --- | --- |
| wardrl/env.py | WardEnv uses fixed AP agents and two RIS states. Actions update those states, but the link calculation calls direct_link without RIS or blockers. Charging credits a configured increment independently of incident RF power. Preserve this environment for historical checkpoint comparison. |
| wardrl/channel.py, ris.py, geometry.py, physics_config.py | Reuse propagation conventions, segment intersection, thermal noise, BER and capacity primitives. The historical RIS control permits separate band states. The hospital simulator needs one shared hardware state and separate frequency-dependent propagation. |
| wardrl/research/sim.py | IntegratedWard already maps incident RF through a nonlinear rectenna and separates packet events from RF propagation. Its AP-powered charging and historical infrastructure do not match the requested dedicated charging path. |
| wardrl/energy.py, rectenna.py | Reuse the nonlinear conversion curve. The battery function rejects an unaffordable spend by skipping both harvesting and leakage, so the hospital interval ledger needs different semantics. |
| wardrl/policy.py, learning.py, train.py | Retain historical policies and checkpoint readers. Variable patient and ward axes require a new shared policy interface. Historical checkpoints cannot be directly loaded into it. |
| outputs/eval_stage70*/report.md | The reported 20.22% alert miss rate is dominated by predetermined unservable events. Comparative scheduling needs independent exogenous traffic and physical blockage that can sometimes be recovered by control. |

System Python was 3.14.10 and had no pytest. The project requires Python 3.11.
The machine exposes 16 CPU threads, about 14 GiB usable memory, and the Radeon
680M. tmux and uv are installed. ngspice and ns3 were absent from PATH.
Effective logind configuration showed ignore for lid events. Desktop power
management may still suspend the system.

The historical suite was run with Python 3.11.18 and CPU PyTorch 2.7.1 before
changing any historical module. It returned 132 passes and three readiness
failures. The archived receipt declares Torch 2.6.0+cu124. The readiness
tests now explicitly test whether the archived environment matches and use
temporary compatible fixtures when testing later checks. The validator
and archived artifacts are unchanged.
