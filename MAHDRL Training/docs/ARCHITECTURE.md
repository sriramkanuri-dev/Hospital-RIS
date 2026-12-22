# Architecture and decision flow

The campaign uses the preserved hierarchical actor-critic (architecture version
2: `packet_options=0`, `joint_control=False`) and changes only where the geometry
prior acts on the RIS-code logits.

At start-up the new policy receives a copy of the preserved checkpoint's
weights. The campaign pins its path and SHA-256, and the trainer refuses a hash
or action-space mismatch. The reference file is read, never written. The
optimizer is new, so the run is a warm-started continuation rather than a
resumed optimizer state.

## Observation

For each ward (`wardrl/hospital/learning.py: observe`):

- **Patient rows**, 12 features each: normalised priority, age/deadline capped
  at 5, deadline relative to the configuration maximum, queue occupancy,
  battery fraction, log RF power, log stored energy, log SINR, log channel gain,
  loss rate, goodput and AP index.
- **Ward features**, 6: log patient count, log AP count, log ward count, active
  AP fraction, current RIS code and current charger power.
- **Code count and AP count**, and optionally the **geometry prior**: a
  17-value vector in `[-6, 0]` nats for the current geometry.

Priorities are exogenous. They are never actions.

## Network

| Module | Input → output | Role |
| --- | --- | --- |
| Shared patient encoder | 12 → 32 → 16 | One embedding per patient row |
| Ward encoder | 16 (mean pooled) + 6 = 22 → 32 → 24 | Ward representation |
| Hospital actor | 24 → 32 → 3 | Aggregate payload fraction 55/80/100 % |
| Ward actor | 24 + 3 (one-hot hospital action) = 27 → 32 → 23 | RIS code (17), charger (3), AP cardinality (3); 26 outputs when optional airtime is enabled |
| Patient actor | 16 + 27 = 43 → 32 → 3 | Weight 0.35 / 1 / 2.5 |
| Central critic | mean ward 24 → 32 → 1 | Pooled value baseline |

The hospital action is broadcast to every ward as a one-hot signal. The ward
actor's output is sliced: `[:17]` code logits, `[17:20]` charger, `[20:23]` AP
cardinality, and `[23:26]` optional airtime (present only when
`packet_options > 0`; the campaign sets it to 0, so the head has 23 outputs).

## Prior handling in the new policy

`GuidedPolicy` (`src/mahdrl_training/policy.py`) keeps the parent module names so
historical checkpoints load unchanged.

- `prior_mode="additive"` reproduces the parent exactly: the full `[-6, 0]` prior
  is added to the code logits. This mode exists only to load old checkpoints.
- `prior_mode="bias"` maps the prior to a state-independent bias of at most
  `prior_bias_nats` (0.1 in this campaign), with the best code at 0 and all
  other codes penalised by at most 0.1 nats. The bias is computed from the
  prior but its magnitude cannot exceed the configured bound, so it cannot pin
  the action.

The campaign validation rejects `prior_bias_nats > 0.5`, because a larger value
re-creates the saturation defect.

## One episode

1. Build a hospital simulation with seed `campaign.seed + episode_index`.
2. Curriculum: for the first 20 episodes only, stretch sampling intervals by
   2.0 (episodes 1-10) or 1.5 (episodes 11-20), then return to 1.0.
3. Observe, sample an action, step 0.25 s; repeat 32 times.
4. Compute rewards; GAE with gamma 0.98 and lambda 0.95; normalise advantages.
5. Three PPO epochs, ratio clip 0.2, gradient clip 1.0, Adam at 3e-4 constant.
6. Evaluate a rotating held-out seed (monitoring only).
7. Every 50 episodes, evaluate all three held-out seeds; if the mean improves,
   write `best.pt`.
8. Write the checkpoint atomically (archive, `latest.pt`, optional `best.pt`),
   append `metrics.jsonl` and `episodes.csv`, rewrite `monitor.json` and
   `STATUS.json`.

## Action application

| Head | Python simulator | Persistent ns-3 runner |
| --- | --- | --- |
| Hospital payload fraction | Yes | Indirectly, as a payload budget |
| RIS code | Yes | Yes |
| Charger fraction | Yes | Yes |
| AP cardinality | Yes | No |
| Patient weights | Yes | No |
| Airtime (optional, disabled here) | Yes when enabled | No |

The last column is finding A12. The ns-3 comparison is a reduced-action
comparison, not a full hierarchical-policy comparison.

## Checkpoint layout

Every checkpoint contains:

- `model` - `GuidedPolicy` state dict;
- `optimizer` - Adam state;
- `torch_rng` - RNG state for reproducible resume;
- `episode`, `model_hash`, `campaign_hash`;
- `config` - the campaign plus deployment and `policy_metadata`;
- `best_validation_aoi_s`, `best_episode`;
- `metrics` - the last episode's row.

`model_hash` covers the learned function and environment (episode count, seed,
prior mode, validation seeds, deployment). A mismatch refuses resume instead of
silently continuing a different experiment.
