"""logit(code 6) - logit(code 7) per ward for frozen and candidate checkpoints.

Observations: the Python simulator (50 J candidate config, seed 71001) after
0 and 200 steps of the default AoI scheduler (no learned actions), so the gap is measured on states the
policy actually encounters. Read-only: no optimizer, no weight writes.
"""
import sys, json, torch
sys.path[:0] = ["NS-3 Simulation/src", "."]
from hospital_ns3.closed_loop import load_checkpoint
from wardrl.hospital.settings import HospitalSettings
from wardrl.hospital.learning import observe, MAX_CODES
cfg, paths = sys.argv[1], sys.argv[2:]
sim = HospitalSettings.load(cfg).simulation(71001)
states = [observe(sim, sim.snapshot(), False)]
for _ in range(200):
    sim.step()
states.append(observe(sim, sim.snapshot(), False))
out = {}
for path in paths:
    model = load_checkpoint(path); model.eval()
    gaps = []
    with torch.no_grad():
        for obs in states:
            encoded = [model.patient_encoder(item[2]) for item in obs]
            wards = [model.ward_encoder(torch.cat((h.mean(0), item[3]))) for h, item in zip(encoded, obs)]
            signal = torch.nn.functional.one_hot(torch.tensor(2), 3).float()
            row = []
            for item, local in zip(obs, wards):
                logits = model.ward_actor(torch.cat((local, signal)))[:item[4]]
                row.append(round(float(logits[6] - logits[7]), 4))
            gaps.append(row)
    out[path] = gaps
    print(path.split("icu-110-candidate/")[1], "step0", gaps[0], "step200 min/max", min(gaps[1]), max(gaps[1]))
json.dump(out, open(sys.argv[0].replace(".py", ".json"), "w"), indent=1)
