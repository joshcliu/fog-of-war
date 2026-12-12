"""Audit the first live T3 safety failure and its same-trajectory clock sensitivity."""
import gzip
import hashlib
import json
from pathlib import Path
import sys
import tarfile

from simulator import POLICIES, budget


def audit(archive):
    with tarfile.open(archive) as evidence:
        row_file, = [x for x in evidence.getnames() if x.endswith('.row.json')]
        row = json.load(evidence.extractfile(row_file))
        stem = Path(row_file).name.removesuffix('.row.json')
        replay = json.loads(gzip.decompress(evidence.extractfile(f'games/{stem}.json.gz').read()))
        metrics = [json.loads(x) for x in evidence.extractfile(f'metrics/{stem}.candidate.jsonl')]
    frames = replay['frames']
    if (row['arm'], row['color'], row['pair'], row['failedSide'], row['infra']) != ('T3', 'white', 33, None, False):
        raise ValueError('Unexpected first low-clock receipt')
    if (replay['timeControl'] != {'baseSeconds': 180, 'incrementSeconds': 2}
            or (row['plies'], row['result'], row['reason']) != (len(frames)-1, replay['result'], replay['reason'])
            or len(metrics) != len(frames)//2):
        raise ValueError('Clock, result or trace mismatch')
    turns = []
    prior_engine = 0.
    for n, metric in enumerate(metrics, 1):
        before, after = frames[2*n-2:2*n]
        bank = before['clocks'][0]
        final = after['clocks'][0]
        if metric['decision'] != n or metric['move'] != after['move'] or abs(metric['bank'] - bank) > 1e-4:
            raise ValueError(('Move or bank mismatch', n))
        engine = metric['engineSeconds']
        increment = 0. if engine is None else engine - prior_engine
        if engine is not None:
            prior_engine = engine
        belief = metric['beliefSeconds'] or 0.
        search = metric['searchSeconds'] or 0.
        setup = metric['constructionSeconds'] or 0.
        turns.append(dict(n=n, bank=bank, final=final, spent=bank+2-final, search=search, setup=setup,
                          belief=belief, nonEngine=max(0., belief-increment)))
    if abs(turns[-1]['final'] - row['candidateClock']) > 1e-4:
        raise ValueError('Final ledger disagrees')
    suffix = []
    for turn in reversed(turns):
        if turn['spent'] <= 2.:
            break
        suffix.append(turn)
    suffix.reverse()

    def simulate(fraction):
        bank = 180.
        minimum = bank
        for t in turns:
            saving = fraction * t['nonEngine']
            change = 0.
            if t['search']:
                original = budget(POLICIES['T3'], t['n'], t['bank'], t['belief'], t['setup'])
                revised = budget(POLICIES['T3'], t['n'], bank, t['belief']-saving, t['setup'])
                # Preserve each actual turn's measured refinement-to-allowance ratio.
                change = (revised/original - 1.) * (t['search']-t['setup'])
            bank += 2. - t['spent'] + saving - change
            minimum = min(minimum, bank-2.)
        return dict(final=bank,minimumBeforeIncrement=minimum)

    if abs(simulate(0.)['final']-row['candidateClock']) > 1e-4:
        raise ValueError('Simulation baseline mismatch')
    return dict(archiveSha256=hashlib.sha256(archive.read_bytes()).hexdigest(), game=stem, result=row['reason'],
                final=row['candidateClock'], turns=len(turns), firstFinalBelow10=next(t['n'] for t in turns if t['final']<10),
                suffix=dict(firstTurn=suffix[0]['n'], moves=len(suffix), startingBank=suffix[0]['bank'],
                            maxMove=max(t['spent'] for t in suffix), belief=sum(t['belief'] for t in suffix),
                            search=sum(t['search'] for t in suffix), charged=sum(t['spent'] for t in suffix)),
                scenarios={str(x):simulate(x) for x in [0.,.05,.15225469369622724,.25,.5]},
                interpretation='One selected trajectory after observing the failure. The sensitivity holds the moves, engine effort, nonbelief overhead and per-turn solver efficiency fixed. It is not a prediction of the optimized player.')


if __name__ == '__main__':
    source, target = map(Path, sys.argv[1:])
    with target.open('x') as out:
        json.dump(audit(source), out, indent=2)
        out.write('\n')
