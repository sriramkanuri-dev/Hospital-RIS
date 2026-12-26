# Isolated clean ns-3.44 build and 110-patient smoke

All paths are relative to the project root. System Python and the preserved vendor source/build were not modified. The `source/` subtree here is the isolated copy with the two preserved hospital Wi-Fi recovery changes and a GCC16-only unused-variable cleanup. CMake and Ninja are project-local in `.venv`.

```bash
OUT="$PWD/outputs/environment-restoration/ns3-clean-copied-source-20261223T"
PATH="$PWD/.venv/bin:$PATH" .venv/bin/cmake -G Ninja \
  -S "$OUT/source" -B "$OUT/source/build" -DCMAKE_BUILD_TYPE=Release
PATH="$PWD/.venv/bin:$PATH" .venv/bin/cmake --build "$OUT/source/build" \
  --target applications wifi bridge csma internet propagation mobility network core \
  --parallel 4
```

The hospital adapter was compiled against those isolated libraries:

```bash
OUT="$PWD/outputs/environment-restoration/ns3-clean-copied-source-20261223T"
LIB="$OUT/source/build/lib"
INC="$OUT/source/build/include"
g++ -std=c++20 -O2 -Wall -Wextra -Wno-unused-parameter -I"$INC" \
  'NS-3 Simulation/src/cpp/hospital-ns3.cc' -L"$LIB" \
  -Wl,-rpath,"$LIB" -Wl,-rpath-link,"$LIB" \
  -lns3.44-applications -lns3.44-wifi -lns3.44-bridge -lns3.44-csma \
  -lns3.44-internet -lns3.44-propagation -lns3.44-mobility \
  -lns3.44-network -lns3.44-core -o "$OUT/hospital-ns3-clean"
```

The full-topology smoke used the preserved 110-patient dynamic 50 J config and 10k checkpoint, seed 97301, 2 s, interval .05, priority-adaptive sampling, .5 s controller ticks, 3 concurrent channels, reflected propagation, MAHDRL, geometry-live-minimax RIS, TPC on, charger off and parity association. The exact invocation is recorded in `persistent-110-patient-command.txt`; JSON summary is in `persistent-110-patient-run.log`; raw output is in `persistent-110-patient-with-model/`. Result: 4 ticks, PDR 1.0, battery min 49.9805 J, energy residual 8.49e-13 J. This is an integration smoke only.

Test commands:

```bash
scripts/run-tests.sh -p no:cacheprovider -v
OUT="$PWD/outputs/environment-restoration/ns3-clean-copied-source-20261223T"
PYTHONPATH="$PWD/NS-3 Simulation/src" \
HOSPITAL_TASK10_BINARY="$OUT/hospital-ns3-clean" \
HOSPITAL_SERVICE_BINARY="$OUT/hospital-ns3-clean" \
  .venv/bin/python -m pytest -p no:cacheprovider -q \
  'NS-3 Simulation/tests/test_task10_redundant_uplink.py' \
  'NS-3 Simulation/tests/test_queued_service_parity.py' \
  'NS-3 Simulation/tests/test_action_application_parity.py'
```
