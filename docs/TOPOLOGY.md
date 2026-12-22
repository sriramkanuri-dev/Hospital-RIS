# Hospital topology

The current deployment configuration `configs/hospital_v2.json` has ten general
wards (100 beds, 20 data APs) plus Ward 11 ICU (10 beds, 3 data APs). It has 110
sensors, rectennas, PMUs and batteries; 11 passive RIS panels; and 11 dedicated
RF charging antennas. ICU AP-1/AP-2 are preferred active radios and AP-3 is
redundant, activated when both primaries are unavailable. The historical
10-ward, 100-bed configuration remains selectable for reproduction. One central
server receives patient updates from the AP network.

- Communication follows sensor → RIS → selected AP → central server.
- Charging follows dedicated antenna → same RIS → rectenna → PMU → battery → sensor.
- Automatic installation uses `max(1, ceil(beds / beds_per_ap))` per ward.
  The default ratio of seven is a planning assumption. ICU AP installation is
  explicitly configured as three in the current deployment setup.
- Manual AP counts override the automatic estimate. Ceiling candidates are
  distinct from installed APs. Candidates are chosen incrementally using
  separation, so existing mounting positions survive automatic expansion.
- A ward controller can select a subset of the installed APs. Association
  uses modeled SINR, queue-weighted load and a 15% preference for retaining
  the current AP. Priority and AoI determine the order in which associations
  are evaluated. AP failure removes that AP from the available set. In Ward 11,
  failover to AP-3 occurs only after both active primary APs become unavailable.

Static mode fixes infrastructure after setup. Patient conditions and scheduling
can still change. Dynamic mode applies edits between synchronous simulation steps.
Ward and bed identifiers are monotonic within one simulation. Remaining patients
retain identifiers, queues, battery states, condition history and AoI integrals.
Restart begins a new experiment and initializes patient state again.

Ward geometry uses metres. The default 24 × 12 × 3.5 m layout has separate bed
slots along a deterministic aisle grid. Increase ward dimensions if the
requested bed count exceeds its floor area. Ward configurations can specify
local RIS and charger coordinates, RIS yaw, and axis-aligned obstacles with
independent attenuation. Ward origins are spaced by each ward's length and the
configured gap. The lightweight cross-ward radio model applies one configured
wall loss on inter-ward links. Use `GET /api/topology` and
`GET /api/topology?ward_id=1` for JSON geometry.

Selectable configurations are `configs/hospital_100_historical.json` (10 wards,
100 beds, 20 APs), `configs/hospital_v2.json` (10 general wards plus a 10-bed
ICU; 110 beds and 23 APs), and `configs/hospital_v2_candidate.json` (same
topology, held-out balanced association and opt-in event timing for the local
websites). Event timing is a Python effective-goodput abstraction, not Wi-Fi
MAC validation. The trainer accepts JSON overrides with `--config`; each
experiment records the configuration in its metadata or checkpoint. Ward
entries may have unequal bed counts, dimensions and AP allocation modes.
