"""Regression tests for Version 2 multi-RIS topology, per-ward codebook override, and physics."""
from __future__ import annotations

import numpy as np
import pytest

from wardrl.hospital.radio import WardRadio
from wardrl.hospital.settings import HospitalSettings
from wardrl.hospital.topology import HospitalTopology


def test_version2_configs_preserve_wards_1_to_10_and_add_dual_ris_in_icu():
    s1 = HospitalSettings.load("configs/version2/hospital_v2_single512.json")
    s2 = HospitalSettings.load("configs/version2/hospital_v2_dual256.json")
    s3 = HospitalSettings.load("configs/version2/hospital_v2_dual512.json")
    for s in (s1, s2, s3):
        t = HospitalTopology(s.topology)
        assert len(t.wards) == 11
        assert sum(len(w.beds) for w in t.wards) == 110
        for w in t.wards[:10]:
            assert w.ris_panels == ()
    t1, t2, t3 = HospitalTopology(s1.topology), HospitalTopology(s2.topology), HospitalTopology(s3.topology)
    assert t1.wards[10].ris_panels == ()
    assert [p.elements for p in t2.wards[10].ris_panels] == [256, 256]
    assert [p.elements for p in t3.wards[10].ris_panels] == [512, 512]


def test_dual_ris_superposition_is_passive_and_unit_modulus():
    s = HospitalSettings.load("configs/version2/hospital_v2_dual512.json")
    w11 = HospitalTopology(s.topology).wards[10]
    wr = WardRadio(w11, s.radio)
    assert wr.n_panels == 2
    for cb in wr.panel_codebooks:
        assert np.allclose(np.abs(cb), 1.0, atol=1e-12)
    jr = wr.joint_reflected((5, 3))
    expected = wr.panel_reflected[0][5] + wr.panel_reflected[1][3]
    expected /= np.sqrt(np.maximum(1.0, (np.abs(expected) ** 2).sum(axis=1, keepdims=True)))
    assert np.allclose(jr, expected, atol=1e-12)
    assert float((np.abs(jr) ** 2).sum(axis=1).max()) <= 1.0
    eg = wr.joint_energy_gain((5, 3))
    assert float(eg.sum()) <= 1.0 + 1e-12
    assert float(eg.min()) >= 0.0
