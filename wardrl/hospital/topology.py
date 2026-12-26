"""Validated infrastructure and stable identities for the hospital simulator."""
from dataclasses import asdict, dataclass, field, replace
from math import ceil, cos, isfinite, radians, sin

Point = tuple[float, float, float]


@dataclass(frozen=True)
class Obstacle:
    lower: Point
    upper: Point
    attenuation_db: float

    def __post_init__(self):
        if (len(self.lower) != 3 or len(self.upper) != 3
                or any(not isfinite(x) for x in (*self.lower, *self.upper))
                or any(a >= b for a, b in zip(self.lower, self.upper))
                or not isfinite(self.attenuation_db) or self.attenuation_db < 0):
            raise ValueError("Invalid obstacle")


@dataclass(frozen=True)
class RisPanelConfig:
    """Configuration for one independent passive RIS panel inside a ward (Version 2)."""
    position: Point
    yaw_deg: float = 0.
    elements: int | None = None
    spacing_m: float | None = None
    aperture_m: float | None = None
    phase_codebook: tuple[tuple[int, ...], ...] | None = None
    label: str = ""

    def __post_init__(self):
        if len(self.position) != 3 or any(not isfinite(x) for x in self.position):
            raise ValueError("RIS panel position must have three finite coordinates")
        if not isfinite(self.yaw_deg):
            raise ValueError("RIS panel orientation must be finite")
        if self.elements is not None and (type(self.elements) is not int or self.elements < 1):
            raise ValueError("RIS panel elements must be a positive integer")
        if self.spacing_m is not None and (not isfinite(self.spacing_m) or self.spacing_m <= 0):
            raise ValueError("RIS panel spacing_m must be positive")
        if self.aperture_m is not None and (not isfinite(self.aperture_m) or self.aperture_m <= 0):
            raise ValueError("RIS panel aperture_m must be positive")


@dataclass(frozen=True)
class RisPanelGeometry:
    """Resolved world-space geometry for one passive RIS panel."""
    label: str
    position: Point
    normal: Point
    elements: int | None = None
    spacing_m: float | None = None
    aperture_m: float | None = None
    phase_codebook: tuple[tuple[int, ...], ...] | None = None


@dataclass(frozen=True)
class WardConfig:
    beds: int = 10
    manual_aps: int | None = None
    size: Point = (24., 12., 3.5)
    obstacles: tuple[Obstacle, ...] = ()
    ris_position: Point | None = None
    ris_yaw_deg: float = 0.
    charger_position: Point | None = None
    # "general" wards keep dynamic priorities; "icu" wards are permanently
    # critical. The kind is a topology property, not a scheduler preference.
    kind: str = "general"
    # Version 2 optional overrides (empty/None preserves Version 1 single-RIS-per-ward).
    ris_panels: tuple[RisPanelConfig, ...] = ()
    phase_codebook_override: tuple[tuple[int, ...], ...] | None = None

    def __post_init__(self):
        if self.kind not in {"general", "icu"}:
            raise ValueError("Ward kind must be general or icu")
        if type(self.beds) is not int or self.beds < 0:
            raise ValueError("Beds must be a nonnegative integer")
        if self.manual_aps is not None and (type(self.manual_aps) is not int or self.manual_aps < 1):
            raise ValueError("Manual AP count must be a positive integer")
        if len(self.size) != 3 or any(not isfinite(x) for x in self.size):
            raise ValueError("Ward size must have three finite dimensions")
        if self.size[0] < 5 or self.size[1] < 4 or self.size[2] < 3:
            raise ValueError("Ward dimensions are too small")
        if self.beds > self.slot_count:
            raise ValueError("Ward has insufficient floor area for the requested beds")
        if not isfinite(self.ris_yaw_deg):
            raise ValueError("RIS orientation must be finite")
        for device in (self.ris_position, self.charger_position):
            if device is not None and (len(device) != 3 or any(
                    not isfinite(x) or x < 0 or x > upper for x, upper in zip(device, self.size))):
                raise ValueError("Equipment outside ward")
        if self.ris_position is not None and self.ris_position == self.charger_position:
            raise ValueError("RIS and charger coordinates coincide")
        for obstacle in self.obstacles:
            if any(a < 0 or b > limit for a, b, limit in zip(obstacle.lower, obstacle.upper, self.size)):
                raise ValueError("Obstacle outside ward")
        for panel in self.ris_panels:
            if any(x < 0 or x > upper for x, upper in zip(panel.position, self.size)):
                raise ValueError("RIS panel outside ward")
            if self.charger_position is not None and panel.position == self.charger_position:
                raise ValueError("RIS panel and charger coordinates coincide")

    @property
    def slot_count(self):
        return int((self.size[0] - 2) // 2.4) * int((self.size[1] - 1) // 2)


@dataclass(frozen=True)
class HospitalConfig:
    wards: tuple[WardConfig, ...] = field(default_factory=lambda: (WardConfig(),) * 10)
    mode: str = "dynamic"
    beds_per_ap: int = 7
    inter_ward_gap_m: float = 3.

    def __post_init__(self):
        if self.mode not in {"static", "dynamic"}:
            raise ValueError("Mode must be static or dynamic")
        if type(self.beds_per_ap) is not int or self.beds_per_ap < 1:
            raise ValueError("beds_per_ap must be a positive integer")
        if not isfinite(self.inter_ward_gap_m) or self.inter_ward_gap_m <= 0:
            raise ValueError("Inter-ward gap must be positive")


@dataclass(frozen=True)
class Bed:
    id: int
    slot: int
    position: Point
    sensor: Point
    rectenna: Point
    pmu: Point
    battery: Point


@dataclass(frozen=True)
class Ward:
    id: int
    origin: Point
    config: WardConfig
    beds: tuple[Bed, ...]
    access_points: dict[int, Point]
    candidate_ap_positions: tuple[Point, ...]
    ris: Point
    ris_normal: Point
    charger: Point
    ris_panels: tuple[RisPanelGeometry, ...] = ()


class HospitalTopology:
    def __init__(self, config=HospitalConfig()):
        self.config = config
        self._next_ward = 1
        self._next_bed = 1
        self._next_origin = 0.
        self._wards = {}
        for ward_config in config.wards:
            self._add_ward(ward_config)

    @property
    def wards(self):
        return tuple(self._wards.values())

    def _build(self, ward_id, origin, config, beds):
        length, width, height = config.size
        count = config.manual_aps or max(1, ceil(config.beds / self.config.beds_per_ap))
        # Select well-separated ceiling mounting points incrementally so additions
        # preserve the physical positions of existing AP identifiers.
        grid = [(origin[0] + x, y, height - .25) for x in (
            .75 + i for i in range(int(length - 1))) for y in (.45, width - .45)]
        candidates = []
        anchor = (origin[0] + length / 2, width - .45, height - .25)
        if count > len(grid):
            raise ValueError("AP count exceeds available ceiling mounting positions")
        while len(candidates) < count and grid:
            position = max(grid, key=lambda item: min(
                (sum((a - b) ** 2 for a, b in zip(item, point)) for point in candidates),
                default=-sum((a - b) ** 2 for a, b in zip(item, anchor))))
            candidates.append(position)
            grid.remove(position)
        ris_pos = tuple(a + b for a, b in zip(origin, config.ris_position or (.1, width / 2, height - .7)))
        ris_norm = (cos(radians(config.ris_yaw_deg)), sin(radians(config.ris_yaw_deg)), 0.)
        if config.ris_panels:
            panels = tuple(
                RisPanelGeometry(
                    label=p.label or f"RIS-{i + 1}",
                    position=tuple(a + b for a, b in zip(origin, p.position)),
                    normal=(cos(radians(p.yaw_deg)), sin(radians(p.yaw_deg)), 0.),
                    elements=p.elements,
                    spacing_m=p.spacing_m,
                    aperture_m=p.aperture_m,
                    phase_codebook=p.phase_codebook,
                )
                for i, p in enumerate(config.ris_panels)
            )
            ris_pos, ris_norm = panels[0].position, panels[0].normal
        else:
            panels = ()
        return Ward(ward_id, origin, config, tuple(beds), dict(enumerate(candidates[:count], 1)),
                    tuple(candidates + grid),
                    ris_pos, ris_norm,
                    tuple(a + b for a, b in zip(origin, config.charger_position or (1.2, width / 2, height - .25))),
                    panels)

    def _bed(self, origin, config, slot):
        columns = int((config.size[0] - 2) // 2.4)
        row, column = divmod(slot, columns)
        x = origin[0] + 2.2 + 2.4 * column
        y = 1.2 + 2 * row
        bed = Bed(self._next_bed, slot, (x, y, .65), (x, y, 1.), (x + .2, y, .95),
                  (x + .3, y + .15, .75), (x + .4, y + .35, .65))
        self._next_bed += 1
        return bed

    def _add_ward(self, config):
        ward_id = self._next_ward
        origin = (self._next_origin, 0., 0.)
        beds = [self._bed(origin, config, slot) for slot in range(config.beds)]
        self._wards[ward_id] = self._build(ward_id, origin, config, beds)
        self._next_ward += 1
        self._next_origin += config.size[0] + self.config.inter_ward_gap_m
        return ward_id

    def change(self, operation, ward_id=None, bed_id=None, config=None, manual_aps=None):
        if self.config.mode != "dynamic":
            raise ValueError("Infrastructure is fixed in static mode")
        if operation == "add_ward":
            return self._add_ward(config or WardConfig())
        ward = self._wards[ward_id]
        if operation == "remove_ward":
            del self._wards[ward_id]
            return
        beds = ward.beds
        updated = ward.config
        if operation == "add_bed":
            updated = replace(updated, beds=len(beds) + 1)
            used = {bed.slot for bed in beds}
            slot = next(i for i in range(updated.slot_count) if i not in used)
            bed = self._bed(ward.origin, updated, slot)
            beds += (bed,)
        elif operation == "remove_bed":
            beds = tuple(bed for bed in beds if bed.id != bed_id)
            if len(beds) == len(ward.beds):
                raise KeyError(bed_id)
            updated = replace(updated, beds=len(beds))
        elif operation == "configure_aps":
            updated = replace(updated, manual_aps=manual_aps)
        elif operation == "configure_obstacles":
            updated = replace(updated, obstacles=config.obstacles)
        else:
            raise ValueError(f"Unknown infrastructure operation {operation}")
        self._wards[ward_id] = self._build(ward.id, ward.origin, updated, beds)
        if operation == "add_bed":
            return bed.id

    def export(self, ward_id=None):
        wards = self.wards if ward_id is None else (self._wards[ward_id],)
        beds = sum(len(ward.beds) for ward in wards)
        icu = sum(1 for ward in wards if ward.config.kind == "icu")
        icu_beds = sum(len(ward.beds) for ward in wards if ward.config.kind == "icu")
        return {"mode": self.config.mode, "server": (0., -2., 1.),
                "wards": [asdict(ward) for ward in wards],
                "counts": {"wards": len(wards), "ris": len(wards), "chargers": len(wards),
                           "beds": beds, "rectennas": beds, "sensors": beds, "batteries": beds,
                           "access_points": sum(len(ward.access_points) for ward in wards),
                           "general_wards": len(wards) - icu, "icu_wards": icu,
                           "general_beds": beds - icu_beds, "icu_beds": icu_beds}}


def hospital_config(icu=True, general_wards=10, general_beds=10, general_aps=2,
                    icu_beds=10, icu_aps=3, mode="dynamic"):
    """The updated 110-bed hospital, or the preserved 100-bed benchmark.

    Ten general wards carry two data access points each (20 APs). The ICU is
    ward 11 with ten beds and three access points (23 total). Every ward keeps
    exactly one passive RIS and one dedicated RF charger; every bed keeps one
    sensor, battery and rectenna. These counts are enforced by ``export``.
    """
    wards = [WardConfig(beds=general_beds, manual_aps=general_aps, kind="general")
             for _ in range(general_wards)]
    if icu:
        wards.append(WardConfig(beds=icu_beds, manual_aps=icu_aps, kind="icu"))
    return HospitalConfig(wards=tuple(wards), mode=mode)


def preserved_100_bed_config(mode="dynamic"):
    """The historical 100-bed configuration without ICU."""
    wards = [WardConfig(beds=10, manual_aps=2, kind="general") for _ in range(10)]
    return HospitalConfig(wards=tuple(wards), mode=mode)

