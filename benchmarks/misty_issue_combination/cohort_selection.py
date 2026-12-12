"""Complete-cohort selection only; this cannot certify the five-opponent goal."""


ARMS = ('a', 'b', 'ab')


def select(totals, tie_order):
    if set(totals) != set(ARMS) or set(tie_order) != set(ARMS) or len(tie_order) != 3:
        raise ValueError('All three declared ablations and one exact tie order required')
    for name, row in totals.items():
        if row['games'] != 24 or row['expectedGames'] != 24 or row['partial']:
            raise ValueError('Cannot select from partial or missing screens: '+name)
        if not row['cleanAudits'] or row['failures'] or row['candidateForfeits'] or row['opponentForfeits']:
            raise ValueError('Cannot select after an integrity failure: '+name)
        if any(type(row[k]) is not int or not 0 <= row[k] <= 24 for k in ('wins', 'draws', 'losses')):
            raise ValueError('Invalid outcome count')
        if row['wins']+row['draws']+row['losses'] != 24:
            raise ValueError('Invalid game accounting')
        if row['points'] != row['wins']+.5*row['draws']:
            raise ValueError('Invalid point accounting')
    eligible = [name for name in tie_order if totals[name]['points'] >= 15]
    selected = max(eligible, key=lambda name: totals[name]['points']) if eligible else None
    return dict(complete=True, eligible=eligible, selected=selected,
        selectionRule='At least15/24, clean complete screens; highest points then preregistered tie order.',
        confirmationPassed=False, fiveOpponentGoalSatisfied=False, defaultChanged=False)


def contracts():
    """Reject early selection, contaminated/duplicate accounting and false goals."""
    from copy import deepcopy
    def row(wins):
        return dict(games=24, expectedGames=24, partial=False, cleanAudits=True,
            failures=0, candidateForfeits=0, opponentForfeits=0,
            wins=wins, draws=0, losses=24-wins, points=float(wins))
    base = {name: row(15) for name in ARMS}; order = list(ARMS)
    assert select(base, order)['selected'] == 'a'
    unequal = deepcopy(base); unequal['b'] = row(18)
    assert select(unequal, order)['selected'] == 'b'
    none = {name: row(14) for name in ARMS}
    assert select(none, order)['selected'] is None
    cases = []
    for key, value in [('games', 23), ('expectedGames', 25), ('partial', True),
                       ('cleanAudits', False), ('failures', 1), ('candidateForfeits', 1),
                       ('opponentForfeits', 1), ('points', 15.5), ('wins', 16)]:
        bad = deepcopy(base); bad['ab'][key] = value; cases.append(bad)
    cases.append({name: base[name] for name in ('a', 'b')})
    bad = deepcopy(base); bad['a'].update(wins=25, losses=-1, points=25.)
    cases.append(bad)
    for bad in cases:
        try: select(bad, order)
        except ValueError: pass
        else: raise AssertionError('Invalid selection evidence accepted')
    assert not any(select(unequal, order)[k] for k in
        ('confirmationPassed', 'fiveOpponentGoalSatisfied', 'defaultChanged'))
    return dict(passed=True, rejectedCases=len(cases), engineWork=False,
        tiedAndUntiedSelectionChecked=True, allBelowThresholdChecked=True,
        separateConfirmationAndGoalRequired=True)
