"""Seal one decision per archived v7 game and an opening-disjoint assessment."""
from collections import Counter, defaultdict
from itertools import combinations
import gzip
import hashlib
import json
from pathlib import Path
import random

from benchmarks.v7_target_points import archive_teacher as archive
from benchmarks.v7_target_structure.verified_target_archive import expected_command

ROOT = archive.ROOT
JOB = 'sketch5-v7-archive-paired-points-2026-11-27-v1'
HERE = Path(__file__).resolve().parent


def read(path):
    return json.loads(path.read_bytes())


def register():
    parent = read(ROOT/archive.PARENT)
    whole = read(ROOT/archive.NEW)
    excluded = {tuple(o['opening'][:2]) for o in parent['origins']} | {tuple(o[:2]) for o in whole['openings']}
    groups = defaultdict(list)
    pins = dict(parent['remoteHashes'])
    fingerprints = defaultdict(set)
    with gzip.open(ROOT/archive.CORPUS, 'rt') as stream:
        for line in stream:
            game = json.loads(line)
            family = tuple(game['moves'][:2])
            if game['failedSide'] or game['forkOrigin'] is not None or len(game['moves']) < 37 or family in excluded:
                continue
            for side, color in enumerate(('white', 'black')):
                if game['players'][color]['name'] != 'v7':
                    continue
                folder = (ROOT/game['source']).parent
                spec_path = folder/'spec.json'
                spec = read(spec_path)
                receipt = read(folder/'receipt.json')
                assert receipt['commands'][side] == expected_command(spec_path, spec, color)
                assert receipt['opening'] == spec['opening'] and receipt['clock'] == [180, 2]
                assert game['moves'][:len(spec['opening'])] == spec['opening']
                with gzip.open(ROOT/game['source'], 'rt') as src:
                    frames = json.load(src)['frames']
                assert frames == game['frames']
                with gzip.open(folder/(color+'.jsonl.gz'), 'rt') as src:
                    turns = list(map(json.loads, src))
                for t in (5, 9, 13, 17):
                    row = turns[t-1]
                    ply = 2*(t-1)+side
                    assert row['decision'] == t and row['move'] == frames[ply+1]['move']
                    assert abs(row['bank'] - frames[ply]['clocks'][side]) < 1e-5
                for file in (spec_path, folder/'receipt.json', ROOT/game['source'], folder/(color+'.jsonl.gz')):
                    pins[str(file.relative_to(ROOT))] = archive.digest(file)
                groups[family].append((game['key'], side, folder, frames, turns))
                fingerprints[family].add((4, frames[4]['board']))
    assert len(groups) == 21 and sum(map(len,groups.values())) == 132
    families = sorted(groups)
    origins = []
    for block, family in enumerate(families):
        side_counts = Counter()
        for key, side, folder, frames, turns in sorted(groups[family], key=lambda x:x[0]):
            turn = (5,9,13,17)[(side_counts[side]+block) % 4]
            side_counts[side] += 1
            ply = 2*(turn-1)+side
            fingerprints[family].add((side, frames[ply]['board']))
            idx = len(origins)
            origins.append(dict(index=idx, block=block, family=list(family), key=key, side=side,
                                folder=str(folder.relative_to(ROOT)), turn=turn, archivedMove=frames[ply+1]['move'],
                                archivedSource=turns[turn-1]['decisionSource'], proposalSeed=3922100001+idx,
                                futureSeeds=[3922200001+32*idx+8*j for j in range(4)]))
    # Sample among balanced family splits, keeping transposed opening and focal boards together.
    rng = random.Random(3922800061)
    choices = list(combinations(families, 7))
    rng.shuffle(choices)
    for group in choices:
        held = set(group)
        if sum(len(groups[f]) for f in held) != 44:
            continue
        if set.union(*(fingerprints[f] for f in held)) & set.union(*(fingerprints[f] for f in set(families)-held)):
            continue
        if Counter(o['side'] for o in origins if tuple(o['family']) in held) == {0:22, 1:22}:
            break
    else:
        raise ValueError('No balanced independent assessment panel')
    for o in origins:
        o['split'] = 'held-out' if tuple(o['family']) in held else 'development'
    assert len({o['key'] for o in origins}) == 132
    old_ledger = parent['output']+'/forks-closed.jsonl'
    pins[old_ledger] = archive.digest(ROOT/old_ledger)
    checkpoint = whole['checkpoint']
    p = {k:parent[k] for k in ('clock','release','stockfish','modelPython','frozenExperiment','baseLaboratory','hashes','resources')}
    for path in (ROOT/archive.PARENT, ROOT/archive.NEW, ROOT/checkpoint, HERE/'analyze.py', HERE/'archive_teacher.py',
                 HERE/'archive_forks.py', HERE/'archive_fork_scores.py', Path(__file__).resolve(),
                 ROOT/'benchmarks/v7_target_structure/verified_target_archive.py', ROOT/'benchmarks/v7_shadow_reply/menu_support.hpp'):
        p['hashes'][str(path.relative_to(ROOT))] = archive.digest(path)
    p.update(id=JOB, output='results/'+JOB, runner='benchmarks/v7_target_points/archive_forks.py',
             remoteHashes=pins, origins=origins, priorLedger=old_ledger, currentModel=checkpoint,
             corpus=dict(path=archive.CORPUS,sha256=archive.digest(ROOT/archive.CORPUS)), resources=dict(p['resources'],maximumWorkers=48),
             qualifySeed=3922930001, bootstrapSeed=3922930101, ridgePenalty=4,
             design='One prerecorded v7 seat per game, at own turn 5/9/13/17, assigned before seeing branch outcomes. 88 training games in 14 first-move families; 44 test games in seven other families. Distinct from the previous 64 and the 100 full-game openings. Prior v7 opponent may have been a different policy. Reconstruct both seats as v7 with original player seeds, own observations, archived own actions and clocks. Both arms share the regenerated pre-move state. Record disagreement with the archived move. The native action for the fork is the live reconstructed v7 choice. Never use a future board or outcome for action selection.',
             branches='Use the existing private proposal distribution. Against the frozen v7 policy, play native versus proposed move to terminal with four independently registered common future streams. Use exact historical post-decision banks for both. Log unsupported menus, missing worker state or early failures. No retiming, reselecting origins, reseeding or replacing cases.',
             model='Before held-out jobs, fit one 16-coefficient point-difference ridge with penalty 4 on the original 95 development decisions plus eligible new development decisions. Average outcomes over seeds within decision. Keep features, proposer and strictly-positive decision threshold identical to current frozen points model. Save coefficients, training IDs and hash. Outcomes of the separate 600 games stay sealed.',
             evaluation='Primary: updated minus frozen rule on the same terminal outcomes. Average four paired seeds per game, then equally weight held-out opening families. Skips count as zero incremental gain; report eligible W/D/L separately. Bootstrap families 10000 times, also report colors, historical-move agreement subset, decisions changed and forfeit/error counts. Positive paired lower 95% bound, at least five changed held-out decisions, at least 48/88 train and 28/44 test eligible, all seven test families represented and zero forfeits/errors earn independent full-game replication. No promotion.')
    path = ROOT/'benchmarks/plans'/(JOB+'.json')
    with path.open('x') as f:
        json.dump(p, f, indent=2)
        f.write('\n')


if __name__ == '__main__':
    register()
