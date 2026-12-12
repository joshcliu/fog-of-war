"""Read-only phase validation independent of the native queue selector."""


def phase_check(previous, row, schedule):
    current = row['schedule']
    assert current['current'] == row['stats']['current']
    assert current['services'] >= sum(current[k] for k in ('catchup', 'refinement', 'fairness'))
    if row['stats']['pending']:
        assert current['oldest'] <= current['deepest'] < row['stats']['events']
    if previous is None:
        return
    before = previous['schedule']
    difference = current['services'] - before['services']
    assert difference >= 0
    changes = {k: current[k] - before[k] for k in ('catchup', 'refinement', 'fairness')}
    assert all(v >= 0 for v in changes.values())
    if schedule != 5:
        assert sum(changes.values()) == 0
        return
    assert sum(changes.values()) == difference
    # Appends, normalization and terminal retirement can be observed between
    # service boundaries. Ordinary diagnostic advance executes only one unit.
    if row['reset']:
        assert difference == 0
        return
    assert difference in (0, 1)
    if not difference:
        assert changes == dict(catchup=0, refinement=0, fairness=0)
        return
    if before['services'] % 8 == 7:
        expected, kind = 'fairness', 3
        assert current['lastDepth'] == before['oldest']
    elif not before['current']:
        expected, kind = 'catchup', 1
        assert current['lastDepth'] == before['deepest']
    else:
        expected, kind = 'refinement', 2
    assert current['lastKind'] == kind
    assert changes == {k: int(k == expected) for k in changes}
