"""Compose existing wire and private-policy audits for all frozen interfaces."""
from benchmarks.misty_v1_opponents.match import audit_protocol
from benchmarks.misty_idle_budget.match import audit_idle
from benchmarks.misty_early_guard.strength_audit import audit_candidate
from benchmarks.misty_validation.contracts import KINDS


def audit_game(replay, rows_by_side, specs_by_side, clock_spec):
    assert set(rows_by_side) == set(specs_by_side) == {'black', 'white'}
    assert all(s['kind'] in KINDS for s in specs_by_side.values())
    report = {'startup': audit_protocol(replay, rows_by_side,
        {s: b['kind'] for s, b in specs_by_side.items()}, clock_spec), 'sides': {}}
    for side, spec in specs_by_side.items():
        rows = rows_by_side[side]
        extra = dict(decisions=len(rows), emergencyDecisions=0, fallbackDecisions=0,
                     idleBudgetActivations=0, idleBudgetRecoveries=0,
                     shieldOverrides=0, captorOverrides=0)
        history = None
        if '--early-king-guard' in spec['flags']:
            from benchmarks.misty_bridge.adapter import PrivateHistory
            history = PrivateHistory(side == 'white')
        seen, recent = -1, []
        for row in rows:
            if spec['kind'] == 'bounded-misty':
                extra['emergencyDecisions'] += int(row['source'] == 'emergency')
                if '--idle-belief-budget' in spec['flags']:
                    activated, recovered = audit_idle(row)
                    extra['idleBudgetActivations'] += activated
                    extra['idleBudgetRecoveries'] += recovered
                if history is not None:
                    while seen < row['ply']:
                        seen += 1
                        history.accept(replay['frames'][seen][side])
                    added = audit_candidate(row, history, spec['flags'], recent)
                    extra['shieldOverrides'] += added['shieldOverrides']
                    extra['captorOverrides'] += added['captorOverrides']
                    recent = (recent + [row['move']])[-12:]
            else:
                extra['fallbackDecisions'] += int(bool(row.get('fallback')))
        report['sides'][side] = extra
    return report
