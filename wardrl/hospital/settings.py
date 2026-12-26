"""Shared schema for JSON hospital experiment settings."""
from dataclasses import asdict, dataclass
import json
from pathlib import Path

from .radio import RadioConfig
from .sim import HospitalSimulation, InfrastructurePowerConfig, SimulationConfig
from .topology import HospitalConfig, HospitalTopology, Obstacle, RisPanelConfig, WardConfig


def ward_config(data):
    settings = dict(data)
    settings["obstacles"] = tuple(Obstacle(**item) for item in settings.get("obstacles", ()))
    if "ris_panels" in settings and settings["ris_panels"] is not None:
        settings["ris_panels"] = tuple(
            RisPanelConfig(
                position=tuple(p["position"]),
                yaw_deg=p.get("yaw_deg", 0.),
                elements=p.get("elements"),
                spacing_m=p.get("spacing_m"),
                aperture_m=p.get("aperture_m"),
                phase_codebook=(tuple(tuple(int(x) for x in row) for row in p["phase_codebook"])
                                if p.get("phase_codebook") is not None else None),
                label=p.get("label", ""),
            )
            for p in settings["ris_panels"]
        )
    if settings.get("phase_codebook_override") is not None:
        settings["phase_codebook_override"] = tuple(
            tuple(int(x) for x in row) for row in settings["phase_codebook_override"]
        )
    return WardConfig(**settings)


@dataclass(frozen=True)
class HospitalSettings:
    topology: HospitalConfig = HospitalConfig()
    network: SimulationConfig = SimulationConfig()
    radio: RadioConfig = RadioConfig()
    infrastructure_power: InfrastructurePowerConfig | None = None

    @classmethod
    def from_mapping(cls, data):
        infrastructure = dict(data)
        network = SimulationConfig(**infrastructure.pop("network", {}))
        radio = RadioConfig(**infrastructure.pop("radio", {}))
        power = infrastructure.pop("infrastructure_power", None)
        power = InfrastructurePowerConfig(**power) if power is not None else None
        if "wards" in infrastructure:
            infrastructure["wards"] = tuple(ward_config(item) for item in infrastructure["wards"])
        return cls(HospitalConfig(**infrastructure), network, radio, power)

    @classmethod
    def load(cls, path):
        return cls.from_mapping(json.loads(Path(path).read_text()))

    def export(self):
        return {**asdict(self.topology), "network": asdict(self.network), "radio": asdict(self.radio),
                "infrastructure_power": (asdict(self.infrastructure_power)
                                         if self.infrastructure_power is not None else None)}

    def simulation(self, seed=1):
        return HospitalSimulation(HospitalTopology(self.topology), self.network, self.radio, seed=seed,
                                  infrastructure_power_config=self.infrastructure_power)
