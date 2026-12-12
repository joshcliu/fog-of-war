"""Descriptive, engine-free review of a fixed set of already closed games.

Truth identifies endgames after play. Only the recorded private observations,
roots and commit telemetry explain what the player had available to decide.
This is neither a forced-win certificate nor a pooled strength evaluation.
"""
import argparse
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def read(path):
    return json.loads(Path(path).read_text())


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def pieces(board, side):
    return Counter(c.lower() for c in board
                   if c not in '-?' and c.isupper() == (side == 'white'))


def review():
    linux = ROOT / 'results/sketch5-misty-issue-cohort-2026-11-11-v1'
    mac = ROOT / 'results/local-misty-threat-strata-safety-2026-11-11-v1'
    schedule = read(ROOT / 'benchmarks/plans/sketch5-misty-issue-cohort-2026-11-11-v1.json')['games'][:32]
    sources = []
    for spec in schedule:
        stem = f"{spec['seed']}-{spec['color']}"
        folder = linux / f"{spec['arm']}-screen-{stem}" / 'game'
        sources.append(dict(host='Linux', replay=folder / (stem + '.json'),
                            audit=folder / 'audit.json', candidate=spec['color'],
                            metrics={spec['color']: folder / (stem + '-metrics.jsonl'),
                              ('black' if spec['color'] == 'white' else 'white'):
                                  folder / (stem + '-opponent-metrics.jsonl')}))
    plan = read(ROOT / 'benchmarks/plans/local-misty-threat-strata-safety-2026-11-11-v1.json')
    for spec in plan['games']:
        if spec['stage'] != 'safety':
            continue
        folder = mac / f"{spec['stage']}-{spec['seed']}-{spec['color']}"
        sources.append(dict(host='macOS', replay=folder / 'replay.json', audit=folder / 'audit.json',
                            candidate=spec['color'], metrics={spec['color']: folder / 'candidate.jsonl',
                              ('black' if spec['color'] == 'white' else 'white'): folder / 'parent.jsonl'}))
    evidence, games = {}, []
    for source in sources:
        path = source['replay']; replay = read(path); audit = read(source['audit'])
        if not audit['passed'] or replay['result'] == '*':
            raise ValueError(f'Unclosed or failed game: {path}')
        frames = replay['frames']; cases = []
        for side, opponent in [('white', 'black'), ('black', 'white')]:
            plies = [f['ply'] for f in frames if pieces(f['board'], opponent) == Counter(k=1)
                     and sum(pieces(f['board'], side).values()) > 1 and pieces(f['board'], side)['k'] == 1]
            if not plies:
                continue
            rows = [json.loads(line) for line in source['metrics'][side].read_text().splitlines()]
            decisions = []
            for row in rows:
                ply = row['ply']
                if ply < min(plies):
                    continue
                if row['move'] != frames[ply+1]['move']:
                    raise ValueError('Replay and telemetry disagree')
                guard = row.get('kingGuard') or {}
                decisions.append(dict(ply=ply, privateObservation=frames[ply][side],
                    move=row['move'], source=row['source'], currentWorlds=row['currentWorlds'],
                    enumerationComplete=row['enumerationComplete'], truncated=row['truncated'],
                    snapshot=row['snapshot'], roots=row['roots'], guards=row['guards'],
                    kingGuard=guard, inputClockSeconds=row['inputClockSeconds'],
                    iterations=row['iterations'], treeNodes=row['treeNodes']))
            cases.append(dict(strongSide=side, role='candidate' if side == source['candidate'] else 'parent',
                postDecisionBareKingFirstPly=min(plies), postDecisionBareKingFrames=len(plies),
                postDecisionFirstMaterial=dict(pieces(frames[min(plies)]['board'], side)),
                postDecisionLastMaterial=dict(pieces(frames[-1]['board'], side)),
                decisions=decisions))
            evidence[str(source['metrics'][side].relative_to(ROOT))] = sha(source['metrics'][side])
        games.append(dict(host=source['host'], replay=str(path.relative_to(ROOT)),
                          result=replay['result'], reason=replay['reason'], plies=len(frames)-1,
                          bareKingCases=cases))
        for f in (path, source['audit']):
            evidence[str(f.relative_to(ROOT))] = sha(f)
    return dict(checkedAt=datetime.now(timezone.utc).isoformat(), engineCalls=0,
        sourceSha256=sha(__file__), closedGames=len(games),
        sampleDefinition='First 32 registered Linux issue-cohort games plus all eight Mac sampler safety games.',
        gamesWithBareKing=sum(bool(g['bareKingCases']) for g in games),
        bareKingDraws=sum(bool(g['bareKingCases']) and g['result']=='1/2-1/2' for g in games),
        games=games, evidenceHashes=evidence, strengthEvidence=False,
        limits=['This post-hoc incidence sample does not pool host scores or estimate a tournament-wide rate.',
                'A bare king is classified using referee truth after the decision, not asserted as private knowledge.',
                'Nonempty retained belief and current enumeration completion do not imply full historical coverage.',
                'Material advantage and positive leaf values are not proofs of a forced fog-of-war win.',
                'No candidate input, policy, threshold, active protocol or default is changed.'])


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    report = review()
    with args.output.open('x') as stream:
        json.dump(report, stream, indent=2)
        stream.write('\n')
    print(json.dumps({k: report[k] for k in ('closedGames', 'gamesWithBareKing', 'bareKingDraws', 'engineCalls')}))


if __name__ == '__main__':
    main()
