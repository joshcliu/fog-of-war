"""Audit private-search recommendations and locate the clock cost in archived v7 games."""
from collections import Counter, defaultdict
import gzip
from hashlib import sha256
import json
from pathlib import Path
from statistics import median


ROOT = Path(__file__).resolve().parents[2]
PROBE = ROOT / 'results/local-v7-asymmetric-refinement-2026-11-22-v1'
FIELD = ROOT / 'results/sketch5-v7-behavioral-entry-field-2026-11-22-v1'
MODES = ('off', 'flat', 'sighting', 'longReference')


def read(path):
    return json.loads(path.read_text())


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def recommendations():
    cases = read(PROBE / 'roster.json')
    score = Counter()
    changed = Counter()
    timeouts = Counter()
    by_side = defaultdict(Counter)
    eligible = []
    examples = []
    assert len(cases) == len({r['seed'] for r in cases}) == 12
    for case in cases:
        folder = PROBE / 'cases' / case['id']
        assert digest(folder / 'wire.json') == case['wire']
        decisions = read(folder / 'decisions.json')
        turns = read(folder / 'wire.json')['turns']
        for turn, *events in zip(turns, *(decisions[m] for m in MODES), strict=True):
            assert all(e['choice'] in turn['legal'] for e in events)
            assert len({(e['positions'], e['seq']) for e in events}) == 1
            moves = [e['choice'] for e in events]
            row = dict(turns=1, **{m: int(move == moves[-1]) for m, move in zip(MODES[:-1], moves[:-1])})
            score.update(row)
            by_side[case['side']].update(row)
            timeouts.update({m: int(e['samplerExpired']) for m, e in zip(MODES, events)})
            signal = events[2]
            if signal['sightCandidates']:
                eligible.append(signal)
            if moves[1] != moves[2]:
                winner = 'flat' if moves[1] == moves[3] else 'sighting' if moves[2] == moves[3] else 'neither'
                changed[winner] += 1
                examples.append(dict(game=case['id'], ownTurn=signal['seq'], positions=signal['positions'],
                                     choices=dict(zip(MODES, moves)), targetedOwn=signal['sightOwn']))
    result = read(PROBE / 'result.json')['totals']
    assert [score[k] for k in ('turns', *MODES[:-1])] == [result[k] for k in ('turns', 'offAgree', 'flatAgree', 'signalAgree')]
    assert len(eligible) == result['eligible'] and sum(changed.values()) == result['changed']
    return dict(scores=score, bySide=by_side, changedChoices=changed, samplerExpired=timeouts, eligible=len(eligible),
                medianCarriedMass=median(r['sightCovered'] for r in eligible),
                medianFullPrefixFractionOfCarried=median(r['sightAnchored'] for r in eligible),
                eligibleWithAnyFullPrefix=sum(r['sightAnchored'] > 0 for r in eligible), examples=examples)


def update_cost():
    roster = [r for r in read(FIELD / 'match-roster.json') if r['arm'] == 'off']
    assert len({r['id'] for r in roster}) == len(roster) == 144
    phase = defaultdict(Counter)
    measured_by_game = []
    for row in roster:
        folder = FIELD / 'match' / row['id']
        audit = read(folder / 'audited.json')
        with gzip.open(folder / 'replay.json.gz', 'rt') as file:
            frames = json.load(file)['frames'][int(row['color'] == 'black') + 1::2]
        tracepath = folder / (row['color'] + '.jsonl.gz')
        trace = []
        if tracepath.exists():
            with gzip.open(tracepath, 'rt') as file:
                trace = [json.loads(line) for line in file][:len(frames)]
        assert len(frames) - len(trace) == audit['missingTrace']
        total = 0
        for i, (e, f) in enumerate(zip(trace, frames), 1):
            assert e['move'] == f['move'] and e['decision'] == i
            name = '1–12' if i <= 12 else '13–30' if i <= 30 else '31+'
            counts = phase[name]
            counts['loggedMoves'] += 1
            if 'beliefSeconds' in e:
                sec = e['beliefSeconds']
                assert sec >= 0
                total += sec
                counts.update(measured=1, seconds=sec, overOneSecond=int(sec > 1))
        if frames:
            phase['unlogged']['moves'] += len(frames) - len(trace)
        measured_by_game.append(total)
    return dict(games=len(roster), phases=phase, totalMeasuredSeconds=sum(measured_by_game),
                medianRecordedSecondsPerGame=median(measured_by_game))


if __name__ == '__main__':
    out = dict(recommendations=recommendations(), ordinaryClockExposure=update_cost())
    path = PROBE / 'audit.json'
    path.write_text(json.dumps(out, indent=2) + '\n')
    print(json.dumps({**out['recommendations'], 'examples':len(out['recommendations']['examples']),
                      'updateCost':out['ordinaryClockExposure']}))
