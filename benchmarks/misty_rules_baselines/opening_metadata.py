"""Read opening metadata from already completed, audited games; no bot execution.

This is exploratory timing evidence, not an equal-work CPU benchmark. The
initial exploratory artifact had an empty Linux glob and is preserved.
"""
import hashlib
import json
from pathlib import Path
import statistics

ROOT = Path(__file__).resolve().parents[2]


def main():
    hashes = {}

    def raw(path):
        data = path.read_bytes()
        hashes[str(path.relative_to(ROOT))] = hashlib.sha256(data).hexdigest()
        return data

    def read(path):
        return json.loads(raw(path))

    def sample(replay, side, identifier, extra=None):
        index = 0 if side == 'white' else 1
        frames = replay['frames']
        assert len(frames) > index+1
        assert replay['timeControl'] == dict(baseSeconds=180, incrementSeconds=2)
        assert frames[index]['clocks'][index] == 180
        private = dict(side=side, observations=[f[side] for f in frames[:index+1]],
                       clock=180, increment=2)
        digest = hashlib.sha256(json.dumps(private, sort_keys=True).encode()).hexdigest()
        return dict(id=identifier, side=side, privateInputSha256=digest,
                    move=frames[index+1]['move'],
                    seconds=frames[index]['clocks'][index]+2-frames[index+1]['clocks'][index],
                    **(extra or {}))

    arena = ROOT/'results/arena-fogitos-v3-monitor'
    arena_rows, linux_rows = [], []
    for game in read(arena/'survey-selection-2026-11-05.json')['games']:
        side = 'white' if game['white'] == 'Fogitos' else 'black'
        arena_rows.append(sample(read(arena/'replays'/f"{game['id']}.json"), side, game['id']))
    linux = ROOT/'results/sketch5-misty-arena-terminal-2026-11-05-v2'
    progress = read(linux/'progress.json')
    assert progress['stages']['screen']['games'] == 24
    for folder in sorted(linux.glob('screen-*/game')):
        summary = read(folder/'summary.json')['games']
        assert len(summary) == 1 and summary[0]['opponent'] == 'parent'
        game = summary[0]
        side = 'black' if game['color'] == 'white' else 'white'
        identifier = f"{game['seed']}-{game['color']}"
        replay = read(folder/(identifier+'.json'))
        assert replay[side] == 'Fogitos EP parent'
        row = json.loads(raw(folder/(identifier+'-opponent-metrics.jsonl')).splitlines()[0])
        assert row['ply'] == (0 if side == 'white' else 1)
        assert row['inputClockSeconds'] == 180 and row['budgetSeconds'] == 5
        linux_rows.append(sample(replay, side, identifier, {
            key: row[key] for key in ('decisionSeconds', 'treeNodes', 'iterations',
                                     'searchInterrupted', 'currentWorlds', 'source')}))
    assert len(arena_rows) == 150 and len(linux_rows) == 24

    def statistics_for(rows):
        values = [row['seconds'] for row in rows]
        if not values:
            return None
        return dict(n=len(rows), median=statistics.median(values), minimum=min(values),
                    maximum=max(values), moves={move:sum(r['move'] == move for r in rows)
                    for move in sorted({r['move'] for r in rows})})

    groups = []
    for side in ('white', 'black'):
        assert sum(r['side'] == side for r in arena_rows) == 75
        assert sum(r['side'] == side for r in linux_rows) == 12
        digests = {r['privateInputSha256'] for r in arena_rows+linux_rows if r['side'] == side}
        assert len(digests) == 1, 'Opening private observations differ; do not pool'
        groups.append(dict(side=side, privateInputSha256=next(iter(digests)),
                           arena=statistics_for([r for r in arena_rows if r['side'] == side]),
                           linuxParent=statistics_for([r for r in linux_rows if r['side'] == side])))
    report = dict(kind='Exploratory saved-opening metadata; no engine, new games or strength pooling',
                  inputHashes=hashes, arena=arena_rows, linuxParent=linux_rows, groups=groups,
                  limitations=[
                      'Private opening observations and clock match; random seeds are unmatched.',
                      'Arena v3 and Linux EP-repaired parent differ in correctness containment; initial turns have no en passant.',
                      'Charged time is not CPU time or completed work; production work counters are unavailable.',
                      'Initial-position timing cannot rule out later belief-maintenance or sandbox overhead.',
                      'The V1 exploratory file contains zero Linux samples because its glob omitted the game subdirectory.'])
    target = arena/'opening-runtime-metadata-2026-11-06-v2.json'
    with target.open('x') as output:
        json.dump(report, output, indent=2)
        output.write('\n')
    print(json.dumps(groups, indent=2))


if __name__ == '__main__':
    main()
