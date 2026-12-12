"""Additional candidate checks; shared frozen protocol audits still apply."""
from benchmarks.misty_fallback_knowledge.audit import audit_knowledge


def audit_candidate(row, history, flags, recent=()):
    assert '--early-king-guard' in flags
    if row['source'].startswith('search'):
        guard=row['kingGuard']
        assert guard['computedBeforeSearch'] and guard['completed']
        assert guard['endpoint']==row['endpoint'] and guard['digest']==row['digest']
        assert guard['output']==row['move']
    if '--private-emergency' in flags:
        return audit_knowledge(row,history,flags,recent)
    return dict(shieldOverrides=0,captorOverrides=0,
                emergencyUsed=int(row['source']=='emergency'),guardRejections=0)
