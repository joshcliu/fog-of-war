"""Read-only audit of saved games; no bot, engine, training, or match execution.

Private observations and original telemetry are separated from referee-only
explanations. A safe alternative on the true board is not a known-safe policy.
"""
import json
from collections import Counter
from pathlib import Path
import statistics
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'vendor/mit-starter'))
import chess
from referee import FowBoard, fow_moves, observation

STUDY = ROOT / 'results/sketch5-aux-recovery-100-2026-10-28'


def quantiles(values):
    x = sorted(values)
    if not x:
        return None
    return dict(n=len(x), mean=statistics.mean(x), median=statistics.median(x),
                p95=x[int(.95 * (len(x)-1))], maximum=x[-1], minimum=x[0])


def outcomes(rows):
    scores = Counter(r['score'] for r in rows)
    return dict(games=len(rows), points=sum(r['score'] for r in rows),
                wins=scores[1], draws=scores[.5], losses=scores[0])


def main():
    records, all_metrics, opponents = [], [], []
    values = {'p': 1, 'n': 3, 'b': 3, 'r': 5, 'q': 9, 'k': 0}
    for path in sorted((STUDY / 'matches').glob('*/game/summary.json')):
        game = json.loads(path.read_text())['games'][0]
        replay_path = path.parent / game['replay']
        frames = json.loads(replay_path.read_text())['frames']
        color = game['color']; side = color == 'white'; ms = game['metrics']
        om = [json.loads(line) for line in
              (path.parent / f'{game["seed"]}-{color}-opponent-metrics.jsonl').read_text().splitlines()]
        opponents.extend(om); all_metrics.extend(ms)
        row = {k: game[k] for k in ('seed', 'color', 'score', 'plies', 'reason')}
        row.update(replay=str(replay_path.relative_to(ROOT)),
                   summary=str(path.relative_to(ROOT)), decisions=len(ms),
                   fallbackDecisions=sum(m['fallback'] for m in ms),
                   recoveries=sum(m['auxRecoveryCommitted'] for m in ms),
                   reductions=ms[-1]['reductions'],
                   minimumClock=min(m['clockAtPrompt'] for m in ms),
                   finalClock=frames[-1]['clocks'][int(not side)],
                   openingOwnMoves=[m['move'] for m in ms[:6]],
                   modelEmptyEvents=[], recoveryEpisodes=[], ending=None)
        for i, m in enumerate(ms):
            ply = 2*i + int(not side)
            if m['modelReason'] == 'empty':
                row['modelEmptyEvents'].append(dict(ply=ply,
                    priorModelStates=ms[i-1]['modelStates'] if i else None,
                    reseeded=m['modelSeeded'], fallback=m['fallback'],
                    mainPositions=m['positions']))
            if m['auxRecoveryCommitted']:
                row['recoveryEpisodes'].append(dict(ply=ply, states=m['auxRecoveryStates'],
                    turnsUntilFallback=next((j-i for j in range(i+1,len(ms)) if ms[j]['fallback']), None)))

        board = FowBoard()
        for ply, after in enumerate(frames[1:]):
            before = frames[ply]
            moving_color = 'white' if board.turn else 'black'
            assert observation(board, board.turn) == before[moving_color]
            if board.turn == side:
                assert ms[ply//2]['move'] == after['move']
            move = chess.Move.from_uci(after['move'])
            if ply == len(frames)-2 and game['score'] != .5:
                moving_side = board.turn; view = before[moving_color]
                safe = []
                for alternative in fow_moves(board):
                    child = board.copy(stack=False); child.push(alternative)
                    king = child.king(moving_side)
                    if king is not None and not child.is_attacked_by(not moving_side, king):
                        safe.append(alternative.uci())
                before_fen = board.fen(en_passant='fen', promoted=True)
                material = {c: sum(values[p.symbol().lower()] for p in board.piece_map().values()
                                   if p.color == (c=='white')) for c in ('white','black')}
                king_before = board.king(moving_side)
                already_attacked = board.is_attacked_by(not moving_side, king_before)
                own_piece = board.piece_at(move.from_square).symbol()
                metric = (ms if moving_side==side else om)[ply//2]
                board.push(move)
                attackers = list(board.attackers(not moving_side, board.king(moving_side)))
                last_seen = []
                for square in attackers:
                    piece = board.piece_at(square).symbol()
                    seen = [f['ply'] for f in frames[:ply+1] if f[moving_color][square] == piece]
                    last_seen.append(dict(square=chess.square_name(square), piece=piece,
                        visibleBefore=view[square]!='?', lastSeenSameSquarePly=seen[-1] if seen else None))
                row['ending'] = dict(plyBefore=ply, losingColor=moving_color,
                    move=after['move'], movedPiece=own_piece,
                    privateObservation=view, actualAttackers=last_seen,
                    alreadyAttacked=already_attacked, actualSafeAlternatives=safe,
                    materialBefore=material, fullBoardFenForPosthocOnly=before_fen,
                    lastOwnMoves=[f['move'] for f in frames[max(1,ply-7):ply+2]],
                    metrics=metric)
            else:
                board.push(move)
            assert ''.join(board.piece_at(s).symbol() if board.piece_at(s) else '-' for s in range(64)) == after['board']
        records.append(row)

    solved = [m for m in all_metrics if not m['fallback']]
    losses = [r for r in records if r['score']==0]
    bins = []
    for lo, hi in [(1,64),(65,256),(257,1024),(1025,2048),(2049,4096)]:
        selected = [m for m in solved if lo<=m['rootWorlds']<=hi]
        extra = [m['expansions']-m['freshWorlds'] for m in selected]
        assert all(x>=0 for x in extra)
        bins.append(dict(rootRange=[lo,hi], decisions=len(selected),
            constructionSeconds=quantiles([m['constructionSeconds'] for m in selected]),
            expansionsAfterFreshRootsUpperBound=quantiles(extra),
            zeroExtraExpansions=sum(x==0 for x in extra),
            cfrIterations=quantiles([m['iterations'] for m in selected])))
    subsets = {name:outcomes([r for r in records if pred(r)]) for name,pred in [
        ('white',lambda r:r['color']=='white'),('black',lambda r:r['color']=='black'),
        ('withFallback',lambda r:r['fallbackDecisions']>0),('withoutFallback',lambda r:r['fallbackDecisions']==0),
        ('withRecovery',lambda r:r['recoveries']>0),('withoutRecovery',lambda r:r['recoveries']==0)]}
    summary = dict(outcomes=outcomes(records), subsets=subsets,
        terminalLosses=dict(total=len(losses),fallback=sum(r['ending']['metrics']['fallback'] for r in losses),
            exactMain=sum(not r['ending']['metrics']['approximateBelief'] for r in losses),
            solvedAtMost256Roots=sum(not r['ending']['metrics']['fallback'] and r['ending']['metrics']['rootWorlds']<=256 for r in losses),
            hiddenAttacker=sum(any(not a['visibleBefore'] for a in r['ending']['actualAttackers']) for r in losses),
            actualSafeAlternative=sum(bool(r['ending']['actualSafeAlternatives']) for r in losses)),
        modelAbortDecisions=sum(m['modelAborted'] for m in all_metrics),
        modelEmptyTransitions=sum(len(r['modelEmptyEvents']) for r in records),
        modelReseeds=sum(m['modelSeeded'] for m in all_metrics),
        recoveryCommits=sum(m['auxRecoveryCommitted'] for m in all_metrics),
        modelSeconds=quantiles([m['modelWorkSeconds'] for m in all_metrics]),
        candidateDecisionSeconds=quantiles([m['decisionSeconds'] for m in all_metrics]),
        opponentDecisionSeconds=quantiles([m['decisionSeconds'] for m in opponents]),
        candidateClock=quantiles([m['clockAtPrompt'] for m in all_metrics]),
        postConstructionSeconds=quantiles([m['searchSeconds']-m['constructionSeconds'] for m in solved]),
        resourceEvents=dict(Counter(e for m in all_metrics for e in m['resourceEvents'])),
        rootBins=bins)
    report = dict(summary=summary,games=records,qualification=[
        'Post-hoc analysis of one finished batch; subgroup outcomes are descriptive, not causal.',
        'Referee truth labels endings only; private observations and telemetry are the policy evidence.',
        'Expansion minus fresh roots is an upper bound on deeper expansions: it may include carried-root expansion.',
        'No original internal root samples or action-value vectors were logged.'])
    (STUDY/'gameplay-review.json').write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(summary,indent=2))


if __name__ == '__main__':
    main()
