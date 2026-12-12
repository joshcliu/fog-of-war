"""Opt-in removal of support-count scaling from the existing material budget."""


def configure_engine(engine,enabled=False):
    if not enabled:
        return
    assert engine._hv_prune_adaptive is True
    assert engine._hv_prune_tau==12 and engine._hv_prune_pref==100
    assert engine._hv_prune_pmax==8
    # Preserve severity weighting and its existing base threshold. Disabling
    # adaptive mode would instead switch to the different frequency-only policy.
    engine._hv_prune_pmax=1.0

