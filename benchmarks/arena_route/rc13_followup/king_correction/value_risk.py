"""Grade the signed-utility bound and count outcomes once per first eligible risk."""
from collections import Counter
import gzip
import hashlib
import json
import math
from pathlib import Path
import sys


def outcome(slot, result):
    if result == '1/2-1/2':
        return 'draw'
    if result not in ('1-0', '0-1'):
        raise ValueError(result)
    return 'win' if (result == '1-0') == slot.endswith('-white') else 'loss'


def keyed(rows, key):
    result = {}
    for row in rows:
        ident = key(row)
        if ident in result:
            raise ValueError(('duplicate slot', ident))
        result[ident] = row
    return result


def grade(traces, risks):
    exports = keyed(traces, lambda r: (r['opponent'], r['slot']))
    triggers = keyed((r for r in risks if r['study'].startswith('attack-confirm-')),
                     lambda r: (r['study'].split('-')[-1], r['slot']))
    if exports.keys() != triggers.keys():
        raise ValueError('Game populations differ')
    panels = {}
    for opponent, expected in [('v10', 200), ('v9', 100), ('v8', 100)]:
        c, first = Counter(), Counter()
        survivors = Counter()
        largest = None
        for (op, slot), row in exports.items():
            if op != opponent:
                continue
            c['games'] += 1
            prior = triggers[op, slot]
            label = outcome(slot, row['outcome'])
            if prior['result'] != row['outcome'] or bool(prior.get('exclude')) != bool(row.get('excluded')):
                raise ValueError(('outcome or alignment differs', op, slot))
            if row.get('excluded'):
                c['excluded'] += 1
                continue
            if prior['triggered']:
                turn, move, _, _, _, _, died = prior['triggered'][0]
                first['triggeredGames'] += 1
                if died:
                    if label != 'loss':
                        raise ValueError((slot, turn, move, label))
                    first['immediateLoss'] += 1
                else:
                    survivors[label] += 1
            affected = False
            for turn, searched, value, prob, override in row['samples']:
                if not (math.isfinite(value) and -1.0000001 <= value <= 1.0000001 and 0 <= prob <= 1.0000001):
                    raise ValueError(('invalid input', op, slot, turn, value, prob))
                gap = value - (1 - 2 * prob)
                c['completeSearches'] += 1
                c['overrides'] += int(override)
                c['excessAboveTolerance'] += int(gap > 1e-7)
                if gap > 0.02:
                    affected = True
                    c['excessAboveMargin'] += 1
                    c['overridesAboveMargin'] += int(override)
                if largest is None or gap > largest['excess']:
                    largest = dict(slot=slot, turn=turn, searched=searched, value=value,
                                   risk=prob, excess=gap, overridden=override)
            if affected:
                c['affectedGames'] += 1
                c['affectedNonwins'] += int(label != 'win')
        if c['games'] != expected:
            raise ValueError((opponent, c))
        panels[opponent] = dict(counts=dict(c),largest=largest,
                                firstRisk=dict(first),afterSurvival=dict(survivors))
    advance = all(panels[op]['counts'].get('affectedNonwins', 0) >= minimum
                  for op, minimum in [('v10', 5), ('v9', 3)])
    return dict(advanceToAlignedSnapshotDiagnostic=advance, opponents=panels)


if __name__ == '__main__':
    trace, risk, dest = map(Path, sys.argv[1:])
    with gzip.open(trace, 'rt') as a, gzip.open(risk, 'rt') as b:
        result = grade(map(json.loads, a), map(json.loads, b))
    inputs = [trace, risk, Path(__file__), Path(__file__).with_name('value-risk-protocol.json'),
              Path(__file__).with_name('export_value_risk.py')]
    result['sha256'] = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in inputs}
    with dest.open('x') as f:
        json.dump(result, f, indent=2, allow_nan=False)
        f.write('\n')
    print(json.dumps(result['opponents']))
