"""Geometry ablation must recompute phase selection for the actual geometry."""
from dataclasses import replace
from hospital_ns3.persistent_hospital import selected_ris_code
from wardrl.hospital.settings import HospitalSettings
from _action_fixture import BASE_CONFIG


def test_geometry_ablation_uses_channel_scores_for_each_geometry():
    settings = HospitalSettings.load(BASE_CONFIG)
    selected = []
    for yaw in (-30., 0., 30.):
        # Move the aperture inside the ward before rotating it. Keep its source
        # more than half an aperture away; the physical checks must remain on.
        config = replace(settings.topology, wards=tuple(
            replace(w, ris_position=(2., 6., 2.8), ris_yaw_deg=yaw)
            for w in settings.topology.wards))
        sim = replace(settings, topology=config).simulation(48201)
        for ward in sim.topology.wards:
            radio = sim.radios[ward.id]
            code = selected_ris_code('geometry-minimax', 6, radio, 'reflected')
            assert code == radio.coverage_code('reflected', objective='minimax')
            selected.append(code)
    assert len(set(selected)) > 1
