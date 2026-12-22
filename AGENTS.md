# PROJECT development

Develop the scalable hospital implementation on `scalable-hospital-v2`.
The modules in `wardrl/hospital` share one simulation across training, evaluation
and both localhost sites. Keep the historical simulator, configurations, output
directories and checkpoint formats available for reproduction.

- Maintain one passive programmable RIS and one dedicated RF charger per ward.
- Keep patient priorities exogenous and enforce energy causality.
- Calculate AoI at the server from the latest valid generation timestamp.
- Report modeled signal, circuit simulation, packet simulation and hardware
  measurement as distinct evidence.
- Use the Python 3.11 project environment and CPU-only PyTorch on this laptop.
- Run `scripts/run-tests.sh` and the affected scenario before reporting results.
- Write new experiment outputs under their own output directory. Preserve
  historical artifacts and avoid automatic pushes.
