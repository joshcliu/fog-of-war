"""Independent reference-rule evaluation of one fixed checking script."""
from collections import Counter,defaultdict
from referee import FowBoard, fow_moves, observation, outcome


def mover_result(board,attacker):
    result=outcome(board,Counter())
    if result is None:
        return None
    return int(result[0]==('1-0' if attacker else '0-1'))


def checked(board,hero):
    king=board.king(hero)
    return king is not None and board.is_attacked_by(not hero,king)


def successor(board,uci):
    if not uci:
        return None
    move=next((m for m in fow_moves(board) if m.uci()==uci),None)
    if move is None:
        return None
    child=board.copy(stack=False)
    child.push(move)
    return child


def finishes(checked_board,hero):
    if checked_board is None or not checked(checked_board,hero):
        return False
    result=mover_result(checked_board,not hero)
    if result is not None:
        return bool(result)
    for defense in fow_moves(checked_board):
        checked_board.push(defense)
        escapes=mover_result(checked_board,not hero)!=1
        checked_board.pop()
        if escapes:
            return False
    return True


def evaluate(fens,action,script):
    immediate=direct_small=already=oracle=0
    groups=defaultdict(list)
    for i,fen in enumerate(fens):
        board=FowBoard(fen)
        hero=board.turn
        after=successor(board,action)
        assert after is not None and mover_result(board,not hero) is None
        result=mover_result(after,not hero)
        if result is not None:
            immediate+=result;direct_small+=result and i<32;already+=result;oracle+=result
            continue
        reply=successor(after,script[0])
        if reply is None or not checked(reply,hero):
            continue
        result=mover_result(reply,not hero)
        if result is not None:
            already+=result;oracle+=result
            continue
        signature=(observation(after,hero),observation(reply,hero))
        table={}
        for defense in fow_moves(reply):
            reply.push(defense)
            result=mover_result(reply,not hero)
            table[defense.uci()]=result if result is not None else int(finishes(successor(reply,script[1]),hero))
            reply.pop()
        assert table
        oracle+=min(table.values())
        groups[signature].append(table)
    common=already
    for tables in groups.values():
        legal=set.intersection(*(set(row) for row in tables))
        assert legal
        common+=min(sum(row[m] for row in tables) for m in legal)
    return dict(smallImmediate=direct_small,immediate=immediate,fullInformation=oracle,shared=common,
                checked=sum(map(len,groups.values())),classes=len(groups))


def fixtures(engine,fen):
    import chess
    without=FowBoard(fen)
    assert without.remove_piece_at(chess.E8).symbol()=='r'
    example=['e7e1','e8e1']
    A='1r2k3/8/8/8/3n4/8/6P1/K7 w - - 0 1'
    B='4k3/8/8/8/3n4/2n5/6P1/K7 w - - 0 1'
    fifty=chess.STARTING_FEN.replace('0 1','99 1')
    fixtures=[('recorded rook and queen',[fen],'e5c6',example,1),
              ('hidden rook removed',[without.fen(en_passant='fen')],'e5c6',example,0),
              ('illegal second move',[fen],'e5c6',['e7e1','e8d7'],0),
              ('indistinguishable defenses',[A,B],'g2g3',['d4c2',''],1),
              ('50 move rule',[fifty],'g1f3',['e7e6',''],0),
              ('quiet start',[chess.STARTING_FEN],'e2e4',['e7e5',''],0)]
    result={}
    for name,worlds,own,script,wanted in fixtures:
        board=FowBoard(worlds[0])
        view=observation(board,board.turn)
        assert all(observation(FowBoard(f),board.turn)==view for f in worlds)
        report=engine.assess(worlds,view,own,script)
        independent=evaluate(worlds,own,script)
        assert report==independent and report['shared']==wanted,(name,report,independent)
        if name=='indistinguishable defenses':
            assert report['fullInformation']==0 and report['classes']==1
        found=engine.search(worlds,view,own)
        if name=='recorded rook and queen':
            assert found['witnesses']==1
            assert evaluate(worlds,own,found['script'])['fullInformation']==1
        result[name]=dict(evaluatedScript=script,found=found,counts=report)
    return result
