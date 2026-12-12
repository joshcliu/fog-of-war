"""Count how much headroom the sealed same-view king threats had in the played games."""
from collections import Counter
import gzip
import json
from pathlib import Path

from benchmarks.v7_target_structure import placement_study as study


def run():
    plan = json.loads(study.PLAN.read_bytes())
    result = json.loads((study.OUT / 'result.json').read_bytes())
    assert result['protocol'] == study.digest(study.PLAN)
    grades = study.OUT / 'grades.json'
    rows = json.loads(grades.read_bytes())
    assert len(rows) == len(plan['cases'])
    groups = {}
    games = []
    for case, row in zip(plan['cases'], rows, strict=True):
        assert all(row[key] == value for key, value in case.items())
        totals = groups.setdefault(case['group'], Counter())
        totals['games'] += 1
        if not row['hits']:
            continue
        replay = study.ROOT / case['folder'] / 'replay.json.gz'
        assert study.digest(replay) == plan['pins'][str(replay.relative_to(study.ROOT))]
        with gzip.open(replay, 'rt') as stream:
            outcome = json.load(stream)['result']
        scores = {'1-0': (1, 0), '1/2-1/2': (.5, .5), '0-1': (0, 1)}
        points = scores[outcome][int(case['seat'] == 'black')]
        totals['gamesWithOpportunity'] += 1
        totals['recordedPointsInThoseGames'] += points
        totals['additionalPointsIfAllConverted'] += 1 - points
        totals['alreadyWon'] += points == 1
        totals['drew'] += points == .5
        totals['lost'] += points == 0
        for hit in row['hits']:
            totals[hit['sampler']] += 1
        games.append(dict(**case, outcome=outcome, points=points, plies=[h['ply'] for h in row['hits']]))
    for group, totals in groups.items():
        previous = result['groups'][group]
        assert totals['games'] == previous['games']
        assert totals['gamesWithOpportunity'] == previous['gamesWithHit']
    output = study.OUT / 'recorded-point-headroom.json'
    with output.open('x') as stream:
        json.dump(dict(protocol=study.digest(study.PLAN), grades=study.digest(grades),
                       code=study.digest(Path(__file__)), groups=groups, games=games,
                       interpretation='Post-hoc arithmetic. Replace the recorded outcome by a win once per game with a known alternative beating the recorded next reply. This assumes the move is found and the opponent repeats the reply. It bounds this exact set of wins on these trajectories. Other replies, earlier deviations and different threats can change outcomes.'), stream, indent=2)
        stream.write('\n')


if __name__ == '__main__':
    run()
