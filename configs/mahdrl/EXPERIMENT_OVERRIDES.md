# MAHDRL experiment overrides

`configs/mahdrl/hospital.json` is the single canonical hospital configuration. It is
the final evaluated configuration (`configs/version4/hospital_v4_5charger.json`) with
only its `version` and `name` labels changed; `tests/test_mahdrl_unified.py` checks this.

Experiments change behaviour through documented keyword overrides, never by editing
the canonical file:

| Override | Where | Values | Used for |
|---|---|---|---|
| `scenario` | `HospitalEnv(scenario=...)`, `--scenario` | one of the 11 names in `wardrl.mahdrl.SCENARIOS` | robustness scenarios (default `combined_worst_case`) |
| `episode_duration_s` | `HospitalEnv(episode_duration_s=...)`, `--duration` | seconds; final protocol uses 30 and 300 | short and sustained windows |
| `dual_ris` | `HospitalEnv(dual_ris=False)` | bool, default `True` | `single_ris` ablation |
| `fixed_ris` | `HospitalEnv(fixed_ris=True)` | bool, default `False` | `fixed_ris` ablation |
| `fixed_charging` | `HospitalEnv(fixed_charging=True)` | bool, default `False` | `fixed_charging` ablation |
| `gateway_redundancy` | `HospitalEnv(gateway_redundancy=False)` | bool, default `True` | `no_gateway_redundancy` ablation |
| `use_lagrangian`, `energy_projection`, `use_ddpg`, `use_adaptive_discrete`, `use_qmix` | MAHDRL-DDM agent keyword arguments | bool | hybrid-controller ablations |
| `config_path` | `HospitalEnv(config_path=...)` | path to another JSON | historical configurations only |

The ten ablation configurations are listed in `wardrl.mahdrl.ABLATIONS`.

Historical configurations (`configs/version2`, `configs/version3`, `configs/version4`,
and the older files in `configs/`) are kept unchanged for reproduction of earlier results.
