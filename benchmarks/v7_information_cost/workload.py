"""Forecast the following turn's update cost from the current turn's private support."""
from collections import Counter, defaultdict
import gzip
from hashlib import sha256
import json
from math import ceil
from pathlib import Path
import random

from benchmarks.compute_slot import compute_slot


ROOT = Path(__file__).resolve().parents[2]
DEV = ROOT / 'results/sketch5-v7-compiled-view-field-2026-11-22-v2'
EVAL = ROOT / 'results/sketch5-v7-behavioral-entry-field-2026-11-22-v1'
OUT = ROOT / 'results/local-v7-next-update-exposure-2026-11-22-v1.json'
PROTOCOL = Path(__file__).with_name('workload-protocol.json')


def sample(study):
    roster = json.loads((study / 'match-roster.json').read_text())
    groups = defaultdict(list)
    excluded = Counter()
    for game in roster:
        if game['arm'] != 'off':
            continue
        folder = study / 'match' / game['id']
        with gzip.open(folder / 'replay.json.gz', 'rt') as f:
            frames = json.load(f)['frames'][1 + int(game['color'] == 'black')::2]
        tracepath = folder / (game['color'] + '.jsonl.gz')
        trace = []
        if tracepath.exists():
            with gzip.open(tracepath, 'rt') as f:
                trace = [json.loads(line) for line in f][:len(frames)]
        assert all(event['decision'] == t and event['move'] == frame['move']
                   for t, (event, frame) in enumerate(zip(trace, frames), 1))
        key = (game['opponent'], game['seed'])
        observations = groups[key]
        excluded['noFollowingTrace'] += max(0, len(frames)-1) - max(0, len(trace)-1)
        for current, following in zip(trace, trace[1:]):
            if current['decisionSource'] != 'search' or current.get('positions', 0) <= 0:
                excluded['noCurrentSearch'] += 1
            elif 'beliefSeconds' not in following:
                excluded['noFollowingCost'] += 1
            else:
                observations.append((current['positions'], following['beliefSeconds']))
    assert sum(g['arm'] == 'off' for g in roster) == 144 and len(groups) == 72
    return groups, excluded


def scores(items, threshold):
    tally = Counter()
    for count, secs in items:
        selected = count >= threshold
        tally.update(turns=1, flagged=int(selected), seconds=secs, flaggedSeconds=secs*selected,
                     overOne=int(secs>1), flaggedOverOne=int(selected and secs>1))
    return tally


def frac(tally):
    return tally['flaggedSeconds'] / tally['seconds']


def main():
    dev, _ = sample(DEV)
    evaluation, excluded = sample(EVAL)
    assert {s for _,s in dev}.isdisjoint(s for _,s in evaluation)
    retained = sorted(n for cases in dev.values() for n,_ in cases)
    threshold = retained[ceil(.9 * len(retained))-1]
    strata = defaultdict(list)
    for (opponent, _), cases in evaluation.items():
        strata[opponent].append(scores(cases, threshold))
    by_opponent = {k:sum(v, Counter()) for k,v in strata.items()}
    overall = sum(by_opponent.values(), Counter())
    rng = random.Random(268991101)
    draws = []
    for _ in range(4000):
        selected = [g for stratum in strata.values() for g in rng.choices(stratum,k=len(stratum))]
        draws.append(sum(s['flaggedSeconds'] for s in selected)/sum(s['seconds'] for s in selected))
    draws.sort()
    report = dict(development=DEV.name, evaluation=EVAL.name, developmentTransitions=len(retained),
                  minimumCurrentBoards=threshold, overall=overall, byOpponent=by_opponent, excluded=excluded,
                  secondsCaptured=frac(overall), paired95=[draws[99], draws[3899]],
                  eligibleForForkDiagnostic=overall['flagged']/overall['turns']<=.15 and frac(overall)>=.5,
                  protocol=sha256(PROTOCOL.read_bytes()).hexdigest())
    with OUT.open('x') as f:
        json.dump(report, f, indent=2)
        f.write('\n')
    print(json.dumps(report))


if __name__ == '__main__':
    with compute_slot('Audit next belief-update exposure from privately available support'):
        main()
