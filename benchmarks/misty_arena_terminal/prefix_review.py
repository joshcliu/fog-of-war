"""Read-only attribution across the first six closed arena-terminal pairs.

No policy is invoked. Saved player-private traces establish choices and stages;
referee boards are used afterward to describe realized consequences only.
"""
from collections import Counter
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'vendor/mit-starter')]
import chess
from referee import FowBoard, fow_moves, observation
from benchmarks.arena_v3_survey.analyze import material, VALUES
from benchmarks.compute_slot import compute_slot


def read(p): return json.loads(Path(p).read_text())
def sha(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def main():
    plan = read(sys.argv[1]); out = ROOT/plan['output']
    with compute_slot(plan['id']):
        out.mkdir(parents=True, exist_ok=False)
        for path, digest in plan['hashes'].items():
            assert sha(ROOT/path) == digest, path
        (out/'protocol.json').write_text(json.dumps(plan, indent=2)+'\n')
        totals = {arm: Counter() for arm in ('candidate', 'parent')}
        changes = []; captures = []; endings = []; games = []
        for directory in plan['games']:
            base = ROOT/directory
            assert read(base/'audit.json')['passed']
            game = read(base/'summary.json')['games'][0]
            assert not game['failure']
            name = f"{game['seed']}-{game['color']}"
            replay = read(base/(name+'.json')); frames = replay['frames']
            assert replay['timeControl'] == dict(baseSeconds=180.0, incrementSeconds=2.0)
            boards = []; board = FowBoard()
            for i, frame in enumerate(frames):
                if i:
                    move = chess.Move.from_uci(frame['move'])
                    assert move in fow_moves(board)
                    board.push(move)
                assert frame['ply'] == i
                assert frame['board'] == ''.join(board.piece_at(s).symbol() if board.piece_at(s) else '-' for s in range(64))
                assert frame['white'] == observation(board, True)
                assert frame['black'] == observation(board, False)
                boards.append(board.copy(stack=False))
            assert len(frames)-1 == game['plies']
            for arm in ('candidate', 'parent'):
                suffix = '' if arm == 'candidate' else '-opponent'
                rows = [json.loads(s) for s in (base/(name+suffix+'-metrics.jsonl')).read_text().splitlines()]
                side = (game['color']=='white') == (arm=='candidate')
                color = 'white' if side else 'black'
                assert [r['ply'] for r in rows] == list(range(0 if side else 1, game['plies'], 2))
                count = totals[arm]
                for row in rows:
                    assert row['arenaTerminal'] == (arm == 'candidate')
                    p = row['ply']; move = chess.Move.from_uci(row['move'])
                    assert frames[p+1]['move'] == row['move']
                    assert move in fow_moves(boards[p])
                    count['decisions'] += 1; count['source:'+row['source']] += 1
                    count['guardIncomplete'] += int(row['guardIncomplete'])
                    count['searchInterrupted'] += int(row['searchInterrupted'])
                    count['truncated'] += int(row['truncated'])
                    count['empty'] += int(row['currentWorlds']==0)
                    count['finishedEmpty'] += int(row['currentWorlds']==0 and row['enumerationComplete'])
                    guards = row.get('guards', [])
                    for g in guards:
                        count[g['name']+(':complete' if g['completed'] else ':expired')] += 1
                        if g['completed'] and g.get('input')!=g.get('output'):
                            count[g['name']+':changed'] += 1
                    kg = row.get('kingGuard') or {}
                    kg_change = bool(kg.get('completed') and kg.get('input')!=kg.get('output') and kg.get('input') and kg.get('output'))
                    count['finalKingGuardChanged'] += int(kg_change)
                    if kg_change:
                        assert kg['output'] == row['move']
                        prior = [g for g in guards if g['completed'] and g.get('input')!=g.get('output')]
                        undo = [g['name'] for g in prior if g.get('input')==kg['output']]
                        count['finalKingGuardReintroducesEarlierInput'] += int(bool(undo))
                        changes.append(dict(game=name, arm=arm, ply=p, move=row['move'],
                            source=row['source'], guards=guards, kingGuard=kg,
                            reintroducedEarlierInputs=undo, privateObservation=frames[p][color],
                            materialBefore=material(boards[p],side)))
                    # Realized next-ply major-piece losses, without assuming a blunder.
                    if p+2 < len(frames):
                        reply = chess.Move.from_uci(frames[p+2]['move'])
                        victim = boards[p+1].piece_at(reply.to_square)
                        attacker = boards[p+1].piece_at(reply.from_square)
                        if victim and victim.color==side and victim.piece_type in (chess.ROOK,chess.QUEEN):
                            obs = frames[p][color]
                            known = obs[reply.from_square]==attacker.symbol()
                            if attacker.piece_type in (chess.ROOK,chess.BISHOP,chess.QUEEN):
                                known = known and all(s==move.from_square or obs[s]=='-' for s in chess.SquareSet(chess.between(reply.from_square,reply.to_square)))
                            gain = material(boards[p+1],side)-material(boards[p],side)
                            following = material(boards[p+3],side)-material(boards[p+2],side) if p+3<len(frames) else None
                            count['majorLossNextPly'] += 1
                            count['majorLossKnownAttackNextPly'] += int(known)
                            captures.append(dict(game=name,arm=arm,ply=p,move=row['move'],reply=reply.uci(),
                                victim=victim.symbol(),attacker=attacker.symbol(),
                                victimMoved=move.to_square==reply.to_square,knownAttackBeforeDecision=known,
                                ownCaptureCredit=gain,nextOwnCaptureCredit=following,
                                privateObservation=obs,source=row['source'],guards=guards,
                                kingGuardChanged=kg_change,kingGuard=kg,
                                worlds=row['currentWorlds'],truncated=row['truncated'],
                                decisionSeconds=row['decisionSeconds'],budgetSeconds=row['budgetSeconds']))
                score = game['score'] if arm=='candidate' else 1-game['score']
                if score==0:
                    row=rows[-1]; kg=row.get('kingGuard') or {}; counts=kg.get('counts', {})
                    supported={k:v for k,v in counts.items() if v[0]==kg.get('worlds') and v[0]>0}
                    endings.append(dict(game=name,arm=arm,ply=row['ply'],move=row['move'],
                        source=row['source'],worlds=row['currentWorlds'],inputWorlds=row['inputWorlds'],
                        enumerationComplete=row['enumerationComplete'],truncated=row['truncated'],
                        guardIncomplete=row['guardIncomplete'],guards=row['guards'],
                        finalGuardComplete=kg.get('completed',False),
                        modelZeroRisk=[k for k,v in supported.items() if v[1]==0],
                        chosenRisk=counts.get(row['move']),sampleWorlds=kg.get('worlds'),
                        privateObservation=frames[row['ply']][color],
                        material=material(boards[row['ply']],side)))
            games.append(dict(game=name,score=game['score'],plies=game['plies']))
        assert len(games)==plan['expectedGames'] and sum(g['score'] for g in games)==plan['expectedPoints']
        for path,digest in plan['hashes'].items(): assert sha(ROOT/path)==digest,path
        result=dict(passed=True,scope=plan['scope'],totals=totals,games=games,
            finalGuardChanges=changes,majorCaptures=captures,losingFinalDecisions=endings,
            strengthEvidence=False,limitations=plan['limitations'])
        (out/'audit.json').write_text(json.dumps(result,indent=2)+'\n')
        print(json.dumps(dict(totals=totals,games=len(games),changes=len(changes),captures=len(captures))))


if __name__=='__main__': main()
