"""Engine-free B/AB comparisons selected by matching private history and roots."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def read(path): return json.loads(Path(path).read_text())
def sha(path): return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser(); parser.add_argument('--plan', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True); args = parser.parse_args()
    plan = read(args.plan); out = ROOT/plan['output']; progress = read(out/'progress.json')
    indexed = {}; hashes = {}; records = []
    for game in progress['games']:
        label = f"{game['arm']}-{game['stage']}-{game['seed']}-{game['color']}"
        attempt = next(a for a in progress['attempts'] if a['label'] == label)
        assert attempt['status'] == 'completed' and attempt['returncode'] == 0
        path = out/label/'game'/f"{game['seed']}-{game['color']}-metrics.jsonl"
        rows = [json.loads(s) for s in path.read_text().splitlines()]
        indexed[(game['arm'], game['stage'], game['seed'], game['color'])] = rows
        hashes[str(path.relative_to(ROOT))] = sha(path)
    for (arm, stage, seed, color), rows in sorted(indexed.items()):
        if arm != 'b' or ('ab', stage, seed, color) not in indexed: continue
        other = {r['ply']: r for r in indexed[('ab', stage, seed, color)]}
        for first in rows:
            second = other.get(first['ply'])
            if second is None or first['digest'] != second['digest']: continue
            # Exact ordered-root equality is stronger than equal seed or root
            # count, but does not equalize prior native Stockfish hash history.
            if not first['roots'] or first['roots'] != second['roots']: continue
            row = dict(stage=stage, seed=seed, color=color, ply=first['ply'],
                samePrivateDigest=True, sameOrderedRoots=True, rootCount=len(first['roots']),
                privateDigest=first['digest'])
            for name, decision in [('b', first), ('ab', second)]:
                q = decision['tacticalRefresh']
                row[name] = {k: decision[k] for k in ('move', 'source', 'inputClockSeconds',
                    'budgetSeconds', 'decisionSeconds', 'beliefSeconds', 'iterations', 'treeNodes',
                    'currentWorlds', 'enumerationComplete', 'truncated')}
                row[name]['refresh'] = {k: q.get(k) for k in ('committed', 'selectedActions',
                    'seconds', 'changedLeaves', 'resolvedIterations', 'refreshedPolicyPublished')}
            row['clockDifferenceSeconds'] = second['inputClockSeconds']-first['inputClockSeconds']
            row['budgetDifferenceSeconds'] = second['budgetSeconds']-first['budgetSeconds']
            row['finalMoveChanged'] = second['move'] != first['move']
            row['sameRefreshActions'] = first['tacticalRefresh'].get('selectedActions') == second['tacticalRefresh'].get('selectedActions')
            records.append(row)
    report = dict(checkedAt=datetime.now(timezone.utc).isoformat(), closedGames=len(progress['games']),
        partial=progress['partial'], comparisons=records, evidenceHashes=hashes,
        analysisSourceSha256=sha(Path(__file__)), engineCalls=0, refereeBoardsRead=False,
        selection='Every closed B/AB same-stage/seed/color decision with identical private-history digest and nonempty identical ordered roots; no score/outcome/iteration filtering.',
        strengthEvidence=False, limitations=[
            'Recorded contexts, not new counterfactual experiments or independent game samples.',
            'Budget and clock differences are reported, not assumed equal.',
            'Time-based search, host conditions, preceding native Stockfish hash state and algorithm paths can differ.',
            'Same roots do not establish that the complete private belief has equal service progress.',
            'More iterations or changed choices do not establish better decisions.'])
    with args.output.open('x') as stream: json.dump(report, stream, indent=2); stream.write('\n')
    print(json.dumps(dict(closedGames=report['closedGames'], comparisons=len(records),
        normal=[dict(seed=r['seed'], color=r['color'], ply=r['ply'], roots=r['rootCount'],
            bIterations=r['b']['iterations'], abIterations=r['ab']['iterations'],
            bNodes=r['b']['treeNodes'], abNodes=r['ab']['treeNodes'],
            sameActions=r['sameRefreshActions'], changedMove=r['finalMoveChanged'],
            budgetDifference=r['budgetDifferenceSeconds']) for r in records if r['stage'] == 'screen']), indent=2))


if __name__ == '__main__': main()
