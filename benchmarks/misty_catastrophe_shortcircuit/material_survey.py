"""Postgame accounting only: no chess engine, bot decisions, fitting or games.

Use every closed screen game. Record every candidate decision followed by an
opponent reply with a net material change <= -300cp across the two plies. This
is an event inventory, not a claim that those moves were avoidable mistakes.
"""
import hashlib
import json
from pathlib import Path
from datetime import datetime, timezone

ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT/'results/sketch5-catastrophe-shortcircuit-2026-11-06-v1'
REVIEW = ROOT/'results/sketch5-catastrophe-shortcut-cohort-review-2026-11-06-v1/audit.json'
OUTPUT = BASE/'completed-material-event-survey-2026-11-06.json'
VALUES = dict(p=100, n=320, b=330, r=500, q=900, k=0)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_text())


def square(text):
    return ord(text[0])-97+8*(int(text[1])-1)


def material(board, side):
    sign = 1 if side == 'white' else -1
    return sign*sum((1 if p.isupper() else -1)*VALUES[p.lower()]
                    for p in board if p.lower() in VALUES)


def fen_squares(fen):
    result = ['-']*64
    for rank, line in enumerate(fen.split()[0].split('/')):
        file = 0
        for p in line:
            if p.isdigit(): file += int(p)
            else:
                result[(7-rank)*8+file] = p
                file += 1
    return result


def run():
    if OUTPUT.exists():
        raise FileExistsError('Preserve the completed analysis; do not overwrite')
    review = read(REVIEW)
    if not review['passed']:
        raise ValueError('Completed independent review required')
    summaries = [g for g in read(BASE/'games.json') if g['seed'] >= 71470101]
    if len(summaries) != 24 or any(g['failure'] for g in summaries):
        raise ValueError('Require all24 original clean screen games')
    games = []
    for g in summaries:
        key = f"{g['seed']}-{g['color']}"; folder = BASE/('screen-'+key)/'game'
        rp = folder/g['replay']; mp = folder/(key+'-metrics.jsonl')
        replay = read(rp); frames = replay['frames']
        rows = [json.loads(line) for line in mp.read_text().splitlines()]
        events = []
        for row in rows:
            p = row['ply']
            if p+2 >= len(frames): continue
            before, after, reply = frames[p:p+3]
            delta = material(reply['board'], g['color'])-material(before['board'], g['color'])
            if delta > -300: continue
            ownmove = after['move']; oppmove = reply['move']
            origin, target = square(oppmove[:2]), square(oppmove[2:4])
            piece = after['board'][target]
            attacker = after['board'][origin]
            at_origin = [fen_squares(fen)[origin] == attacker for fen in row['roots']]
            future = frames[p+4] if p+4 < len(frames) else None
            king = row.get('kingGuard') or {}
            events.append(dict(ply=p, move=ownmove, reply=oppmove,
                beforeMaterialCp=material(before['board'],g['color']),
                afterOwnMaterialCp=material(after['board'],g['color']),
                afterReplyMaterialCp=material(reply['board'],g['color']), twoPlyDeltaCp=delta,
                fourPlyDeltaCp=None if future is None else material(future['board'],g['color'])-material(before['board'],g['color']),
                victim=piece, attacker=attacker, movingPieceCaptured=ownmove[2:4]==oppmove[2:4],
                attackerSquare=oppmove[:2], attackerPreviouslyVisible=before[g['color']][origin]==attacker,
                rootAttackerPresence=[sum(at_origin),len(at_origin)],
                rootPresenceCaveat='Only piece identity at the observed future capture origin; not a legal-attack test or posterior probability.',
                source=row['source'], currentWorlds=row['currentWorlds'],
                enumerationComplete=row['enumerationComplete'], truncated=row['truncated'],
                decisionSeconds=row['decisionSeconds'],budgetSeconds=row['budgetSeconds'],
                guards=row['guards'],optionalIncomplete=row['guardIncomplete'],
                kingGuardCompleted=king.get('completed'),
                selectedKingRisk=king.get('counts',{}).get(row['move']),
                selectedSearchValue=king.get('values',{}).get(row['move']),
                privateBefore=before[g['color']],privateAfterOwn=after[g['color']],privateAfterReply=reply[g['color']]))
        games.append(dict(seed=g['seed'],color=g['color'],score=g['score'],plies=g['plies'],
            decisions=len(rows),emergencies=sum(r['source']=='emergency' for r in rows),
            optionalIncomplete=sum(bool(r['guardIncomplete']) for r in rows),events=events,
            inputHashes={str(p.relative_to(ROOT)):sha(p) for p in (rp,mp)}))
    events=[e for g in games for e in g['events']]
    return dict(checkedAt=datetime.now(timezone.utc).isoformat(),diagnosticOnly=True,
        strengthEvidence=False,newGames=0,newDecisions=0,sourceSha256=sha(Path(__file__)),
        independentReview=str(REVIEW.relative_to(ROOT)),reviewSha256=sha(REVIEW),
        selection='All24 completed games, both outcomes, every candidate decision with a following opponent reply; material delta<=-300cp across those2plies. No score-based filtering.',
        pieceValues=VALUES,totalGames=24,originalPoints=sum(g['score'] for g in games),
        aggregate=dict(events=len(events),emergencyEvents=sum(e['source']=='emergency' for e in events),
            incompleteCheckEvents=sum(e['optionalIncomplete'] for e in events),
            previouslyVisibleAttackerEvents=sum(e['attackerPreviouslyVisible'] for e in events),
            movingPieceCapturedEvents=sum(e['movingPieceCaptured'] for e in events),
            recoveredByFourPlies=sum(e['fourPlyDeltaCp'] is not None and e['fourPlyDeltaCp']>=0 for e in events)),
        games=games,limitations=['Two/four-ply material accounting does not establish optimality or identify an avoidable blunder.',
            'King safety, later compensation and different samples may justify material loss.',
            'Saved search roots are not the full retained belief or original1000-world tactical samples.',
            'Referee boards used only for postgame accounting; every diagnostic event includes the original private observation. No changed decisions or runtime candidate.'])


if __name__ == '__main__':
    result=run();OUTPUT.write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(dict(path=str(OUTPUT.relative_to(ROOT)),aggregate=result['aggregate'],
                         originalPoints=result['originalPoints']),indent=2))
