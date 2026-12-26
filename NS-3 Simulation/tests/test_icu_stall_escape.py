"""Issue 12 opt-in ICU stall escape (``--icu-stall-escape``): unit check of the rule."""
from types import SimpleNamespace

import numpy as np

from hospital_ns3.persistent_hospital import HospitalController


class _Ward:
    def __init__(self, kind):
        self.id = 11
        self.config = SimpleNamespace(kind=kind)
        self.beds = [SimpleNamespace(id=109)]


def _controller(kind='icu', gains=(1e-6, 1e-6, 1e-9)):
    ctl = HospitalController.__new__(HospitalController)
    ward = _Ward(kind)
    ctl.ward_of = {109: ward}
    ctl.sim = SimpleNamespace(radios={11: SimpleNamespace(ap_ids=[1, 2, 3])})
    ctl.codes = {11: 10}
    ctl.dynamics = object()
    ctl.args = SimpleNamespace(rssi_floor_dbm=-82., rssi_margin_db=3.)
    ctl.nominal = 16.9897
    ctl.csi_gains = lambda w, code: np.array([gains])
    ctl.ap_available = {}
    ctl.association_targets = {}
    ctl.reassociate = set()
    ctl.last_icu_escape = {}
    ctl.association_diagnostics = {}
    return ctl


def _step(ctl, now, age=.279, tx=3., decodes=0., ap=1):
    rows = {109: {'ap_id': ap, 'age_s': age}}
    deltas = {109: {'data_mpdu_tx': tx, 'sinr_samples': decodes}}
    ctl.association_targets, ctl.reassociate = {}, set()
    ctl.apply_icu_stall_escape(rows, deltas, now)
    return ctl.association_targets.get(109)


def test_measured_stall_moves_to_feasible_alternative_and_respects_cooldown():
    ctl = _controller()
    assert _step(ctl, 58.25) == 2 and 109 in ctl.reassociate
    assert _step(ctl, 58.5) is None            # within 1 s cooldown
    assert _step(ctl, 59.5) == 2               # cooldown elapsed
    assert ctl.association_diagnostics['icu_stall_escapes'] == 2


def test_no_escape_without_measured_stall_or_for_normal_wards():
    ctl = _controller()
    assert _step(ctl, 1., decodes=1.) is None  # still decoding
    assert _step(ctl, 2., age=.2) is None      # below 0.25 s
    assert _step(ctl, 3., tx=0.) is None       # not transmitting
    assert _step(ctl, 4., ap=None) is None     # scanning: existing recovery applies
    assert _step(_controller(kind='normal'), 5.) is None


def test_no_escape_when_no_alternative_is_predicted_feasible():
    ctl = _controller(gains=(1e-6, 1e-12, 1e-12))
    assert _step(ctl, 6.) is None
