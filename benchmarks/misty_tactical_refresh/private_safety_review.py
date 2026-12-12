"""Post-decision, engine-free review of every closed safety game in the ledger.

Private observations and telemetry are the decision evidence. Referee boards
are used only afterward to describe material changes and piece-placement root
coverage; none of this output is a candidate input or a causal strength claim.
"""
import argparse
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
VALUES = dict(p=1, n=3, b=3, r=5, q=9, k=0)


def read(path): return json.loads(Path(path).read_text())
def sha(path): return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def material(board, side):
    assert len(board) == 64 and set(board) <= set('-PNBRQKpnbrqk')
    ours = sum(VALUES[c.lower()] for c in board if c != '-' and c.isupper() == (side == 'white'))
    theirs = sum(VALUES[c.lower()] for c in board if c != '-' and c.isupper() != (side == 'white'))
    return dict(ours=ours, theirs=theirs, balance=ours-theirs)


def placement(fen):
    ranks = fen.split()[0].split('/'); assert len(ranks) == 8
    rows = []
    for rank in reversed(ranks):
        row = ''.join('-'*int(c) if c.isdigit() else c for c in rank)
        assert len(row) == 8; rows.append(row)
    return ''.join(rows)


def slice_at(row, frames, side):
    f = frames[row['ply']]
    roots = row['roots']; matches = [i for i, fen in enumerate(roots) if placement(fen) == f['board']]
    return dict(ply=row['ply'], side=side, observation=f[side], selectedMove=row['move'],
        source=row['source'], inputClock=row['inputClockSeconds'], decisionSeconds=row['decisionSeconds'],
        beliefSeconds=row['beliefSeconds'], currentWorlds=row['currentWorlds'], inputWorlds=row['inputWorlds'],
        enumerationComplete=row['enumerationComplete'], truncated=row['truncated'],
        droppedContinuations=row['droppedContinuations'], snapshot=row['snapshot'],
        iterations=row['iterations'], treeNodes=row['treeNodes'], rootCount=len(roots),
        postDecisionPiecePlacementRootMatches=matches,
        piecePlacementMatchIsNotFullStateOrProbability=True,
        kingGuard=row['kingGuard'], guards=row['guards'],
        tacticalRefresh={k: v for k, v in row.get('tacticalRefresh', {}).items() if k != 'queries'})


def main():
    p = argparse.ArgumentParser(); p.add_argument('--plan', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True); a = p.parse_args()
    plan = read(a.plan); out = ROOT/plan['output']; progress = read(out/'progress.json')
    assert progress['games']
    records = []; hashes = {}
    for game in progress['games']:
        label = f"{game['arm']}-{game['stage']}-{game['seed']}-{game['color']}"
        attempt = next(x for x in progress['attempts'] if x['label'] == label)
        assert attempt['status'] == 'completed' and attempt['returncode'] == 0
        folder = out/label/'game'; stem = f"{game['seed']}-{game['color']}"
        replay_path = folder/(stem+'.json'); replay = read(replay_path)
        frames = replay['frames']; audit = read(folder/'audit.json')
        assert audit['passed'] and game['failure'] is None
        assert audit['candidateForfeits'] == audit['opponentForfeits'] == 0
        assert len(frames) == game['plies']+1
        sides = {}; early = {}
        for name, suffix in [('candidate', '-metrics.jsonl'), ('parent', '-opponent-metrics.jsonl')]:
            path = folder/(stem+suffix); rows = [json.loads(s) for s in path.read_text().splitlines()]
            side = game['color'] if name == 'candidate' else ('black' if game['color'] == 'white' else 'white')
            assert [r['ply'] for r in rows] == list(range(int(side == 'black'), game['plies'], 2))
            assert all(row['move'] == frames[row['ply']+1]['move'] for row in rows)
            losses = []
            for row in rows:
                ply = row['ply']
                if ply+2 >= len(frames): continue
                before = material(frames[ply]['board'], side)
                after = material(frames[ply+2]['board'], side)
                if after['balance'] > before['balance']-3: continue
                later = material(frames[min(ply+4, len(frames)-1)]['board'], side)
                losses.append(dict(before=before, afterOwnMoveAndReply=after,
                    opponentReply=frames[ply+2]['move'], afterUpToFourPlies=later,
                    persistsThroughFourPlies=(ply+4 < len(frames) and later['balance'] <= before['balance']-3),
                    decision=slice_at(row, frames, side)))
            emergency = [r for r in rows if r['source'] == 'emergency']
            episodes = []
            for row in emergency:
                if episodes and row['ply'] == episodes[-1]['lastPly']+2:
                    episodes[-1]['lastPly'] = row['ply']; episodes[-1]['decisions'] += 1
                else:
                    episodes.append(dict(firstPly=row['ply'], lastPly=row['ply'], decisions=1,
                        firstDecision=slice_at(row, frames, side)))
            for episode in episodes:
                episode['searchResumedAt'] = next((r['ply'] for r in rows
                    if r['ply'] > episode['lastPly'] and r['source'] != 'emergency'), None)
            result = dict(side=side, decisions=len(rows), emergencies=len(emergency),
                episodes=episodes, materialLossWindows=losses,
                finalDecision=slice_at(rows[-1], frames, side),
                finalMaterialAfterward=material(frames[-1]['board'], side))
            if name == 'candidate':
                result['refreshReasons'] = dict(Counter(r['tacticalRefresh']['reason'] for r in rows))
                result['committedRefreshPlies'] = [r['ply'] for r in rows if r['tacticalRefresh']['committed']]
                result['publishedRefreshes'] = sum(bool(r['tacticalRefresh'].get('refreshedPolicyPublished')) for r in rows)
            sides[name] = result; hashes[str(path.relative_to(ROOT))] = sha(path)
        for path in [replay_path, folder/'audit.json', folder/'summary.json']:
            hashes[str(path.relative_to(ROOT))] = sha(path)
        records.append(dict(arm=game['arm'], stage=game['stage'], seed=game['seed'], color=game['color'],
            score=game['score'], plies=game['plies'], reason=game['reason'],
            opening=[f['move'] for f in frames[1:19]], **sides))
    report = dict(checkedAt=datetime.now(timezone.utc).isoformat(), partial=progress['partial'],
        sourceProgressAt=progress['checkedAt'], closedGames=len(records), games=records,
        evidenceHashes=hashes, analysisSourceSha256=sha(Path(__file__)), engineCalls=0,
        strengthEvidence=False, candidateChanged=False,
        limitations=['Every ledger-closed game is included; no live game is inspected as complete.',
            'Overlapping two-ply material windows are descriptive, not independent tactical errors or optimality judgments.',
            'Piece-placement equality ignores castling and en passant; neither a match nor its absence is a posterior probability.',
            'Referee truth appears only in post-decision material/root-coverage audits; no decision replay or candidate input uses it.',
            'Safety scores and private replay descriptions do not establish causal benefit or general playing strength.'])
    with a.output.open('x') as f: json.dump(report, f, indent=2); f.write('\n')
    print(json.dumps(dict(closedGames=len(records), partial=progress['partial'], engineCalls=0,
        scores={arm: {stage: sum(r['score'] for r in records if r['arm'] == arm and r['stage'] == stage)
            for stage in ('smoke', 'screen')} for arm in ('b', 'ab')})))


if __name__ == '__main__': main()
