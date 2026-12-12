"""Classify the last losing decision in the pinned timed v7 self-play archive."""
from collections import Counter
import gzip
import json
from pathlib import Path

from benchmarks.v7_alias_attack.local_check import referee
from benchmarks.v7_target_structure import twin_histories as archive


OUT = archive.ROOT / 'results/local-v7-terminal-defenses-geometry-2026-11-27.json'


def classify(game, folder, pins):
    frames = game['frames']
    before, after = frames[-2:]
    board = referee.FowBoard()
    for frame in frames[1:-1]:
        board.push(board.parse_uci(frame['move']))
    side = board.turn
    name = 'white' if side else 'black'
    view = referee.observation(board, side)
    assert view == before[name] and game['result'] == ('0-1' if side else '1-0')
    assert referee.make_frame(board, before['clocks'], before['move']) == before
    legal = referee.fow_moves(board)
    escapes = []
    for move in legal:
        board.push(move)
        if not board.is_attacked_by(not side, board.king(side)):
            escapes.append(move.uci())
        board.pop()
    king_before = board.king(side)
    was_attacked = board.is_attacked_by(not side, king_before)
    board.push(board.parse_uci(after['move']))
    assert referee.make_frame(board, after['clocks'], after['move']) == after
    assert after['move'] not in escapes
    attackers = []
    for sq in board.attackers(not side, board.king(side)):
        symbol = board.piece_at(sq).symbol()
        assert before['board'][sq] == symbol and view[sq] in (symbol, '?')
        attackers.append(dict(piece=symbol, square=referee.chess.square_name(sq),
                              hidden=view[sq] == '?',
                              stayedOnLastOpponentMove=len(frames) >= 3 and frames[-3]['board'][sq] == symbol))
    assert attackers
    log = folder / (name + '.jsonl.gz')
    assert archive.digest(log) == pins[str(log.relative_to(archive.ROOT))]
    with gzip.open(log, 'rt') as handle:
        rows = [json.loads(line) for line in handle]
    turn = (after['ply']+1)//2
    last = rows[-1] if rows and rows[-1]['decision'] == turn else None
    if last is None:
        assert not rows or rows[-1]['decision'] == turn-1
    else:
        assert last['move'] == after['move']
    return dict(game=folder.name, loser=name, ply=after['ply'], played=after['move'],
                legal=len(legal), escapes=escapes, alreadyAttacked=was_attacked, attackers=attackers,
                kingMoved=board.king(side)!=king_before,
                source=last['decisionSource'] if last else 'missing',
                positions=last.get('positions') if last else None, fresh=last.get('freshWorlds') if last else None,
                bank=before['clocks'][0 if side else 1])


def summarize(cases):
    # A newly exposed stationary king implies an opened line; the defender
    # moved a blocker, possibly via an en passant capture.
    geometry = Counter()
    for c in cases:
        kind = ('alreadyUnderAttack' if c['alreadyAttacked'] else
                'kingSteppedIntoAttack' if c['kingMoved'] else 'defenderOpenedLine')
        if kind == 'defenderOpenedLine':
            assert all(a['piece'].lower() in ('b','r','q') for a in c['attackers'])
        geometry[kind] += 1
    return dict(games=len(cases), onePlyEscape=sum(bool(c['escapes']) for c in cases),
                alreadyAttacked=sum(c['alreadyAttacked'] for c in cases),
                allAttackersHidden=sum(all(a['hidden'] for a in c['attackers']) for c in cases),
                allHiddenAndStationary=sum(all(a['hidden'] and a['stayedOnLastOpponentMove']
                                               for a in c['attackers']) for c in cases),
                zeroFreshWhileSearching=sum(c['source']=='search' and c['fresh']==0 for c in cases),
                decisionSources=Counter(c['source'] for c in cases), attackGeometry=geometry)


def run():
    src = json.loads(archive.OUTPUT.read_bytes())
    cases, reasons = [], Counter()
    for name, pin in src['pins'].items():
        path = archive.ROOT / name
        if path.name != 'replay.json.gz':
            continue
        assert archive.digest(path) == pin
        with gzip.open(path, 'rt') as handle:
            game = json.load(handle)
        assert game['white'] == game['black'] == 'v7'
        reasons[game['reason']] += 1
        if game['reason'] == 'King capturable':
            cases.append(classify(game, path.parent, src['pins']))
    assert sum(reasons.values()) == 600
    searchable = [c for c in cases if c['source'] == 'search' and c['escapes']]
    result = dict(census=archive.digest(archive.OUTPUT), source=archive.digest(Path(__file__)),
                  reasons=reasons, overall=summarize(cases),
                  avoidable=summarize([c for c in cases if c['escapes']]),
                  avoidableSearch=summarize(searchable), cases=cases,
                  interpretation='Retrospective true-board classification after play. An escape avoids immediate king capture on the realized board only. Hidden refers to the losing player’s last pre-move observation. A stationary attacker occupied the same square before the opponent’s last move. These frequencies describe endpoints and do not identify what caused a loss or what an attacker could choose privately.')
    archive.write(OUT, result)
    print(json.dumps({k:v for k,v in result.items() if k not in ('cases','interpretation')}))


if __name__ == '__main__':
    run()
