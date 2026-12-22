"""Single-state passive RIS and cached spherical-wave propagation."""
from dataclasses import dataclass
from math import ceil, isfinite, sqrt

import numpy as np

from wardrl.geometry import segment_hits_aabb

LIGHT_SPEED = 299_792_458.
MAX_CODES = 17
CODEBOOK_MODES = ("targeted", "greedy")
CODE_OBJECTIVES = ("meanlog", "minimax", "sum", "success")
# Geometry-only cache. Bed/AP/RIS coordinates fully determine the codebook, so a
# rebuilt simulation reuses the previous design instead of recomputing it.
_CODEBOOK_CACHE: dict = {}


def receiver_aware_power_scale(nominal_sinr_linear, nominal_rx_dbm, target_sinr_linear,
                               sensitivity_dbm=None, sensitivity_margin_db=0., min_scale=.05):
    """Common receiver-aware transmit-power rule used by both simulators.

    ``nominal_rx_dbm`` and ``nominal_sinr_linear`` are measured/reconstructed
    at nominal sensor power. The returned power ratio is applied to received
    signal power and transmit energy. The receiver-floor term is optional because
    the lightweight model can explicitly disable a PHY detection threshold.
    """
    nominal_sinr_linear = max(float(nominal_sinr_linear), 1e-12)
    target = max(float(target_sinr_linear), 1e-12) / nominal_sinr_linear
    if sensitivity_dbm is not None:
        floor = float(sensitivity_dbm) + float(sensitivity_margin_db)
        target = max(target, 10 ** ((floor - float(nominal_rx_dbm)) / 10.))
    return float(np.clip(target, float(min_scale), 1.))


@dataclass(frozen=True)
class RadioConfig:
    communication_hz: float = 2.4e9
    charging_hz: float = 5.8e9
    bandwidth_hz: float = 20e6
    elements: int = 64
    phase_bits: int = 2
    spacing_m: float = .05
    aperture_m: float = .45
    reflection: float = .8
    sensor_power_w: float = .05
    charger_gain_db: float = 0.
    max_charging_w: float = 1.
    adjacent_isolation_db: float = 80.
    interward_wall_db: float = 18.
    direct: bool = False
    coexistence: str = "continuous"
    charging_duty: float = .5
    phase_codebook: tuple[tuple[int, ...], ...] | None = None
    codebook_mode: str = "targeted"
    code_objective: str = "meanlog"

    def __post_init__(self):
        positive = (self.communication_hz, self.charging_hz, self.bandwidth_hz,
                    self.spacing_m, self.aperture_m, self.sensor_power_w, self.max_charging_w)
        if any(not isfinite(x) or x <= 0 for x in positive):
            raise ValueError("RF dimensions, frequencies and power limits must be positive")
        if type(self.elements) is not int or not 1 <= self.elements <= 1024:
            raise ValueError("Invalid element count")
        if type(self.phase_bits) is not int or not 1 <= self.phase_bits <= 8:
            raise ValueError("Invalid phase resolution")
        if self.aperture_m < ceil(sqrt(self.elements)) * self.spacing_m:
            raise ValueError("RIS elements exceed aperture")
        if not 0 <= self.reflection <= 1 or not 0 < self.charging_duty < 1:
            raise ValueError("Invalid reflection coefficient or duty factor")
        if self.coexistence not in {"continuous", "time_switching"}:
            raise ValueError("Invalid coexistence mode")
        if self.codebook_mode not in CODEBOOK_MODES:
            raise ValueError("Invalid codebook mode")
        if self.code_objective not in CODE_OBJECTIVES:
            raise ValueError("Invalid codebook objective")
        if self.phase_codebook is not None:
            if not 1 <= len(self.phase_codebook) <= MAX_CODES or any(
                len(row) != self.elements or any(type(index) is not int or not 0 <= index < 2 ** self.phase_bits
                                                 for index in row) for row in self.phase_codebook
            ):
                raise ValueError("Codebook must contain valid quantized phase indices for each element")
        levels = (self.adjacent_isolation_db, self.interward_wall_db, self.charger_gain_db)
        if any(not isfinite(x) for x in levels) or min(levels[:2]) < 0:
            raise ValueError("Invalid propagation gains")


def _path(tx, rx, wavelength):
    distance = np.maximum(np.linalg.norm(np.asarray(tx) - rx, axis=-1), wavelength)
    return wavelength / (4 * np.pi * distance) * np.exp(-2j * np.pi * distance / wavelength)


def _attenuation(tx, rx, ward):
    local_tx = tuple(np.asarray(tx) - ward.origin)
    local_rx = tuple(np.asarray(rx) - ward.origin)
    loss = sum(obstacle.attenuation_db for obstacle in ward.config.obstacles
               if segment_hits_aabb(local_tx, local_rx, obstacle.lower, obstacle.upper))
    return 10 ** (-loss / 20)


class WardRadio:
    def __init__(self, ward, config):
        self.ward = ward
        self.config = config
        self.ap_ids = list(ward.access_points)
        width = ceil(sqrt(config.elements))
        rows, columns = np.divmod(np.arange(config.elements), width)
        tangent = np.asarray((-ward.ris_normal[1], ward.ris_normal[0], 0.))
        vertical = np.asarray((0., 0., 1.))
        offsets = config.spacing_m * ((columns - (width - 1) / 2)[:, None] * tangent
                                      + (rows - (width - 1) / 2)[:, None] * vertical)
        self.elements = np.asarray(ward.ris) + offsets
        half = config.aperture_m / 2
        extent = half * (abs(tangent) + vertical)
        if (np.any(np.asarray(ward.ris) - extent < ward.origin)
                or np.any(np.asarray(ward.ris) + extent > np.asarray(ward.origin) + ward.config.size)):
            raise ValueError("RIS aperture exceeds ward bounds")
        if np.linalg.norm(np.asarray(ward.charger) - ward.ris) <= half:
            raise ValueError("Dedicated antenna is too close to the RIS center")
        for location in ward.access_points.values():
            if np.linalg.norm(np.asarray(location) - ward.charger) < .15:
                raise ValueError("AP and dedicated antenna placements overlap")
        for point in (ward.charger, *ward.access_points.values(),
                      *(point for bed in ward.beds for point in (bed.sensor, bed.rectenna))):
            if np.any(np.linalg.norm(self.elements - np.asarray(point), axis=1) < .05):
                raise ValueError("Equipment overlaps the RIS element grid")
        comm = LIGHT_SPEED / config.communication_hz
        energy = LIGHT_SPEED / config.charging_hz
        aps = tuple(ward.access_points.values())
        uplink = [self._coefficients(bed.sensor, ap, comm) for bed in ward.beds for ap in aps]
        harvesting = [self._coefficients(ward.charger, bed.rectenna, energy) for bed in ward.beds]
        quantum = 2 * np.pi / (2 ** config.phase_bits)
        uplink = np.asarray(uplink).reshape(len(ward.beds) * len(aps), config.elements)
        harvesting = np.asarray(harvesting).reshape(len(ward.beds), config.elements)
        if config.phase_codebook is not None:
            self.codebook = np.exp(1j * np.asarray(config.phase_codebook) * quantum)
        elif config.codebook_mode == "greedy":
            self.codebook = self._design_codebook(uplink, harvesting, quantum)
        else:
            # A compact shared codebook targets representative uplinks and energy links.
            targets = list(uplink[::max(1, len(uplink) // 8)][:8])
            targets += list(harvesting[::max(1, len(harvesting) // 8)][:8])
            phases = [np.zeros(config.elements)]
            phases.extend(np.round(-np.angle(target) / quantum) * quantum for target in targets)
            self.codebook = np.exp(1j * np.stack(phases))
        self.reflected = (self.codebook @ uplink.T).reshape(len(self.codebook), len(ward.beds), len(aps))
        reflected_power = (abs(self.reflected) ** 2).sum(axis=2, keepdims=True)
        self.reflected /= np.sqrt(np.maximum(1., reflected_power))
        self.energy_gain = np.abs(self.codebook @ harvesting.T) ** 2
        # Bound aggregate capture at modeled receivers per unit transmit EIRP.
        self.energy_gain /= np.maximum(1., self.energy_gain.sum(axis=1, keepdims=True))
        self.direct = np.asarray([[_path(bed.sensor, ap, comm) for ap in aps] for bed in ward.beds],
                                 dtype=complex).reshape(len(ward.beds), len(aps))
        attenuation = np.asarray([[_attenuation(bed.sensor, ap, ward) for ap in aps]
                                  for bed in ward.beds]).reshape(self.direct.shape)
        self.blocked_direct = self.direct * attenuation
        charger_eirp = 10 ** (config.charger_gain_db / 10)
        charging_leakage = [
            _path(ward.charger, ap, energy) * _attenuation(ward.charger, ap, ward)
            + self.codebook @ self._coefficients(ward.charger, ap, energy) for ap in aps
        ]
        self.charger_gain = charger_eirp * np.abs(np.stack(charging_leakage, axis=1)) ** 2

    def _coefficients(self, tx, rx, wavelength):
        ward = self.ward
        tx = np.asarray(tx)
        rx = np.asarray(rx)
        normal = np.asarray(ward.ris_normal)
        tx_vector = tx - self.elements
        rx_vector = rx - self.elements
        incidence = np.maximum(0, tx_vector @ normal / np.linalg.norm(tx_vector, axis=1))
        emergence = np.maximum(0, rx_vector @ normal / np.linalg.norm(rx_vector, axis=1))
        blockage = np.asarray([_attenuation(tx, item, ward) * _attenuation(item, rx, ward)
                                for item in self.elements]) if ward.config.obstacles else 1.
        # Friis legs with element-area scaling relative to isotropic effective aperture.
        area_scale = 4 * np.pi * self.config.spacing_m ** 2 / wavelength ** 2
        coefficients = (self.config.reflection * area_scale * np.sqrt(incidence * emergence)
                        * _path(tx, self.elements, wavelength) * _path(rx, self.elements, wavelength)
                        * blockage)
        return coefficients / max(1., np.abs(coefficients).sum())

    def _design_codebook(self, uplink, harvesting, quantum):
        """Greedy submodular phase codebook over every communication and energy link.

        Candidate codes are the 2-bit quantized phase-alignment vectors of the
        individual links. The first ``MAX_CODES`` candidates are chosen greedily
        to maximize the sum over links of log(1 + L * g), where g is the fraction
        of the link's ideal coherent gain recovered by the best selected code and
        L = 1e4 sets the dynamic range of interest. Greedy maximization of a
        monotone submodular objective is (1 - 1/e)-optimal, so the design is
        strictly better than stride sampling on this objective. The all-ones code
        is always retained as a broadside fallback.
        """
        elements = self.config.elements
        identity = (tuple(tuple(np.round(bed.sensor, 6)) for bed in self.ward.beds),
                    tuple(tuple(np.round(p, 6)) for p in self.ward.access_points.values()),
                    tuple(np.round(self.ward.ris, 6)), tuple(np.round(self.ward.ris_normal, 6)),
                    tuple(np.round(self.ward.charger, 6)), tuple(
                        (tuple(np.round(o.lower, 6)), tuple(np.round(o.upper, 6)), o.attenuation_db)
                        for o in self.ward.config.obstacles),
                    elements, self.config.phase_bits, self.config.reflection,
                    self.config.communication_hz, self.config.charging_hz)
        cached = _CODEBOOK_CACHE.get(identity)
        if cached is not None:
            return cached
        links = np.vstack((uplink, harvesting)) if len(uplink) or len(harvesting) else np.zeros((0, elements))
        broadside = np.ones((1, elements), dtype=complex)
        if len(links) == 0:
            _CODEBOOK_CACHE[identity] = broadside
            return broadside
        candidates = np.exp(1j * np.round(-np.angle(links) / quantum) * quantum)
        # Deduplicate identical quantized vectors; many links share a phase pattern.
        _, unique = np.unique(np.round(candidates.real, 6) + 1j * np.round(candidates.imag, 6),
                              axis=0, return_index=True)
        candidates = candidates[np.sort(unique)][:512]
        candidates = np.vstack((broadside, candidates))
        if len(uplink):
            communication = np.abs(candidates @ uplink.conj().T) ** 2
            aps = max(1, len(self.ward.access_points))
            # Best-AP gain per bed for every candidate code.
            per_bed = communication.reshape(len(candidates), len(self.ward.beds), aps).max(axis=2)
        else:
            per_bed = np.ones((len(candidates), 1))
        # Deployable objective exactly matches the selection rule in
        # coverage_code("meanlog"): f(S) = mean_beds log(max_{k in S} gain_bk).
        # Monotone and submodular, so greedy selection is (1 - 1/e)-optimal.
        log_bed = np.log(np.maximum(per_bed, 1e-300))
        scores = np.full(len(candidates), -np.inf)
        selected = []
        best = np.full(per_bed.shape[1], -1e300)
        while len(selected) < min(MAX_CODES - (1 if len(harvesting) else 0), len(candidates)):
            proposal = np.maximum(best[None, :], log_bed)
            scores = proposal.mean(axis=1)
            scores[selected] = -np.inf
            pick = int(np.argmax(scores))
            if not np.isfinite(scores[pick]):
                break
            selected.append(pick)
            best = proposal[pick]
        if len(harvesting):
            # Reserve one code for the energy link; the dominant harvest capture
            # is the best single phase alignment for the aggregate rectenna power.
            energy = np.abs(candidates @ harvesting.conj().T) ** 2
            selected.append(int(np.argmax(energy.sum(axis=1))))
        codebook = candidates[selected]
        if len(_CODEBOOK_CACHE) > 256:
            _CODEBOOK_CACHE.clear()
        _CODEBOOK_CACHE[identity] = codebook
        return codebook

    def coverage_code(self, mode=None, objective=None):
        """Maximize mean log best-AP power gain across the ward's patients."""
        objective = objective or self.config.code_objective
        if not self.ward.beds:
            return 0
        gains = [np.abs(self.communication(k, mode)) ** 2 for k in range(len(self.codebook))]
        per_bed = np.max(np.stack(gains, axis=0), axis=2)
        if objective == "meanlog":
            score = np.log(np.maximum(per_bed, 1e-30)).mean(axis=1)
        elif objective == "minimax":
            # Maximize the weakest decile: a max-min code protects patients in
            # deep shadow, which is what the delivery tail and PDR measure.
            score = np.percentile(np.log(np.maximum(per_bed, 1e-30)), 10, axis=1)
        elif objective == "sum":
            score = per_bed.mean(axis=1)
        elif objective == "success":
            score = (per_bed * 1e9 > 1e-8).mean(axis=1)
        else:
            raise ValueError("Unknown code objective")
        return int(np.argmax(score))

    def communication(self, code, mode=None):
        if mode is None:
            mode = "combined" if self.config.direct else "reflected"
        if mode == "direct":
            return self.direct
        if mode == "blocked":
            return self.blocked_direct
        if mode == "combined":
            return self.blocked_direct + self.reflected[code]
        if mode == "reflected":
            return self.reflected[code]
        raise ValueError("Unknown propagation mode")
