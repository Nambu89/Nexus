from nexus.safety.policy import Risk, decide_hitl_required


def test_risk_ordering():
    assert Risk.RECON < Risk.ACTIVE < Risk.EXPLOIT


def test_hitl_only_for_exploit():
    assert decide_hitl_required(Risk.EXPLOIT) is True
    assert decide_hitl_required(Risk.RECON) is False
    assert decide_hitl_required(Risk.ACTIVE) is False
