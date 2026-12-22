# Smoke test report

Evidence directory: `outputs/final-research/smoke-final-refresh-20261211`

Isolated backend configuration: `configs/hospital_v2_selected.json`.
Both web applications shared one simulator database. Dynamic bed and ward lifecycle, ICU AP failover, mains switching, battery telemetry, live simulation controls, and the complete test suite were exercised.

## Functional checks

- PASS — 8501_page_served
- PASS — 8502_page_served
- PASS — dashboard_controls
- PASS — simulation_controls
- PASS — 110_bed_topology
- PASS — dynamic_bed_add_remove
- PASS — dynamic_ward_add_remove
- PASS — patient_state_preserved
- PASS — battery_telemetry
- PASS — icu_active_ap_pair
- PASS — suspend_resume
- PASS — one_ap_failover
- PASS — two_ap_failover
- PASS — mains_cut_restore
- PASS — live_telemetry

## Automated test suite

209 passed, 14 warnings in 46.85s
Full log: `outputs/final-research/smoke-final-refresh-20261211/test-suite.log`
