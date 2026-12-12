"""Count actual opportunities for v7 to take a freshly offered piece with its king."""
from collections import Counter, defaultdict
import json
from pathlib import Path

from benchmarks.v7_alias_attack.local_check import referee
from benchmarks.v7_target_structure import king_forecast as king


chess = referee.chess
OUT = king.ROOT/'results/local-v7-fresh-king-offers-2026-11-27.json'


def certain_support(view, move, white):
    # A private lower bound. Invisible squares block sliders and the mover
    # vacates its known source. Excluding the captured EP pawn is unnecessary
    # for a lower bound, so it can remain a blocker.
    board = chess.BaseBoard.empty()
    occupied = 0
    for square, symbol in enumerate(view):
        if square == move.from_square or square == move.to_square:
            continue
        if symbol != '-':
            occupied |= chess.BB_SQUARES[square]
        if symbol.isalpha() and symbol.isupper() == white:
            board.set_piece_at(square,chess.Piece.from_symbol(symbol))
    return set(chess.scan_forward(board.attackers_mask(white,move.to_square,occupied)))


def audit(rel):
    spec,frames = king.load_game(rel)
    board = referee.FowBoard()
    observations = []
    for ply in range(1,len(frames)):
        earlier,now = frames[ply-1:ply+1]
        white = board.turn
        side = 'white' if white else 'black'
        defender = 'black' if white else 'white'
        move = board.parse_uci(now['move'])
        piece = board.piece_type_at(move.from_square)
        origin = board.king(not white)
        was_capture = board.is_capture(move)
        board.push(move)
        if (ply<=len(spec['opening']) or ply+1>=len(frames) or piece==chess.KING
                or not chess.BB_KING_ATTACKS[origin] & chess.BB_SQUARES[move.to_square]):
            continue
        take = chess.Move(origin,move.to_square)
        legal = referee.fow_moves(board)
        assert take in legal and board.piece_at(move.to_square).color == white
        reply = board.parse_uci(frames[ply+1]['move'])
        assert reply in legal
        board.push(take)
        attackers=set(board.attackers(white,move.to_square))
        board.pop()
        known=certain_support(earlier[side],move,white)
        assert known<=attackers
        safe = False
        if attackers:
            for alternative in legal:
                board.push(alternative)
                safe = not board.is_attacked_by(white,board.king(not white))
                board.pop()
                if safe:break
        visible = any(now[defender][sq]!='?' for sq in attackers)
        accepted = reply==take
        fatal = bool(attackers and accepted)
        if fatal:
            assert ply+1==len(frames)-1
        item=dict(game=spec['id'],seed=spec['seed'],seat=side,ply=ply,offered=move.uci(),
                  target=chess.square_name(move.to_square),piece=chess.piece_symbol(piece),capture=was_capture,
                  attackerKnewSupport=bool(known),defenderKingHiddenBefore=earlier[side][origin]=='?',
                  defenders=[chess.square_name(sq) for sq in sorted(attackers)],allSupportHidden=bool(attackers and not visible),
                  canDeclineAndSurvive=safe if attackers else None,reply=reply.uci(),kingTook=accepted,
                  otherPieceTook=reply!=take and reply.to_square==move.to_square,kingLostImmediately=fatal)
        observations.append(item)
    return observations


def run():
    plan=json.loads(king.PLAN.read_bytes())
    games=plan['splits']['train']
    rows=[]
    for rel in games:
        path=(king.ROOT/rel).with_name('replay.json.gz')
        assert king.archive.digest(path)==plan['pins'][str(path.relative_to(king.ROOT))]
        rows.extend(audit(rel))
    strata=defaultdict(Counter)
    for r in rows:
        label=('unprotected' if not r['defenders'] else
               'hiddenSupport' if r['allSupportHidden'] else 'visibleSupport')
        for key in (label,label+('/quiet' if not r['capture'] else '/capture'),
                    label+('/attackerCertifies' if r['attackerKnewSupport'] else '/uncertified')):
            strata[key].update(offers=1,kingTook=r['kingTook'],otherPieceTook=r['otherPieceTook'],
                               avoidableFatal=bool(r['kingLostImmediately'] and r['canDeclineAndSurvive']))
    actionable=[r for r in rows if r['attackerKnewSupport'] and r['allSupportHidden']
                and r['defenderKingHiddenBefore'] and r['canDeclineAndSurvive']]
    king.archive.write(OUT,dict(source=king.archive.digest(Path(__file__)),roster=king.archive.digest(king.PLAN),
            games=len(games),offers=len(rows),strata=strata,privateSupportAndHiddenKing=dict(
            offers=len(actionable),kingTook=sum(r['kingTook'] for r in actionable),
            otherPieceTook=sum(r['otherPieceTook'] for r in actionable),
            gamesWithOffer=len({r['seed'] for r in actionable})),rows=rows,
            method='Descriptive Linux archive, one game per seed, both seats. A free nonking move offers a piece if the enemy king could legally capture it next and an actual reply followed. Support is checked on the king-capture branch; private certification uses only the mover’s pre-move view and its own proposed move. Hidden support uses the defending view before its reply. Opposing king adjacency, alternative safe replies and original outcomes are referee-only grades. Other-piece captures need further valuation. These on-policy frequencies do not establish a point gain from creating additional offers.'))


if __name__=='__main__':run()
