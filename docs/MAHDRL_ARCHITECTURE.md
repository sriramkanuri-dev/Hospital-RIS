# Hierarchical MAHDRL

The new policy uses a hospital actor, one shared ward actor and one pooled
centralized critic. A shared 32-hidden-unit patient encoder maps variable
patient rows into fixed-width embeddings. Mean pooling summarizes each ward
and the hospital. Empty wards get a zero patient embedding. Codebook and
AP action options are masked at the distribution. Patient counts determine
the number of scheduling actions, and no neural network is allocated per
bed or AP. Deployment uses a hospital decision and ward actors conditioned
on that decision. The centralized critic is used for training.

The hospital action selects 55%, 80% or 100% of nominal aggregate payload
budget. A deterministic allocator shares it across wards with greater
weight on observed freshness pressure and caps each ward at its budget.
The ward selects a shared quantized RIS code, a charger fraction of 25%,
60% or 100%, and an AP activation cardinality. A coverage heuristic picks
installed APs under that cardinality. Patient actions multiply local
scheduling weights by 0.35, 1 or 2.5. The simulation projects payload
allocation into valid patient, ward, AP and airtime limits. The station
association kernel handles the final selection based on live link and
load. It also accepts explicit associations through the simulation API.
Priority is an exogenous observation and is absent from the action space.

PPO uses a joint log probability of the hierarchical actions, ratio clipping
at 0.2, discount 0.98, GAE λ 0.95 and entropy coefficient 0.005. Each
bounded rollout is an episode. The legacy MAPPO/receipt stack is preserved
for its original experiments. Its fixed-size state and checkpoints are
incompatible with this action model.

## Reward terms

| Signal | Coefficient | Normalization |
| --- | ---: | --- |
| Priority-weighted interval AoI | −1.00 | AoI divided by class target, clipped at 5 |
| Deadline misses | −0.25 | Fraction of current patients above target |
| Energy outages | −0.20 | Fraction of current patients affected |
| Failed transmission attempts | −0.05 | Interval failures per patient, clipped at 1 |
| Charger power | −0.02 | Fraction of aggregate maximum |
| Normal-patient fairness | −0.05 | Worst normal patient AoI divided by target, clipped at 5 |
| Interference | −0.02 | Mean `I/(I+1 pW)` |
| AP activation | −0.01 | Active fraction of installed APs |
| Handovers | −0.03 | Interval handovers per patient |
| Deadline debt drift | −0.03 | Per-patient previous debt times excess violation over target, divided by 10 |
| Harvested usable energy | +0.02 | Stored energy per interval divided by 100 µJ, clipped at 1 |

Deadline debt adapts the historical virtual-queue idea. It is bounded at 10
to avoid an unbounded cost and also influences the AoI heuristic. This
prototype does not demonstrate Lyapunov feasibility under physical outages.
