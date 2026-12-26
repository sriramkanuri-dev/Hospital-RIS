from hospital_ns3.persistent_hospital import policy_observed_ris_code


def test_deferred_command_does_not_replace_applied_phase_in_observation():
    requested={1:9,2:4};applied={1:2,2:4}
    assert policy_observed_ris_code(requested,applied,1)==2
    assert policy_observed_ris_code(requested,applied,2)==4
    assert requested=={1:9,2:4} and applied=={1:2,2:4}


def test_historical_backend_without_applied_phase_keeps_its_known_initial_plan():
    assert policy_observed_ris_code({1:9},{},1)==9
