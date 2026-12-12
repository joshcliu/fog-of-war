"""Find material gains available after v7 gives the same reply to two hidden setups."""
from collections import Counter
import gzip
import json
from pathlib import Path
import sys

from benchmarks.v7_target_structure import placement_study as source

ref = source.referee
chess = ref.chess
ID = 'local-v7-same-sight-material-2026-11-27-v1'
PLAN = source.PLAN.with_name(ID+'.json')
OUT = source.OUT.with_name(ID)
VALUES = (0, 1, 3, 3, 5, 9, 0)


def read(path):
    return json.loads(path.read_bytes())


def register():
    old = read(source.PLAN)
    book = source.OUT/'sealed.json'
    sealed = read(book)
    casefiles = []
    pins = {str(f.relative_to(source.ROOT)):source.digest(f) for f in
            (Path(__file__).resolve(), Path(ref.__file__), source.PLAN, book,
             source.OUT/'grades.json',source.RELEASE)}
    assert pins[str(source.RELEASE.relative_to(source.ROOT))]==old['pins'][str(source.RELEASE.relative_to(source.ROOT))]
    for i,case in enumerate(old['cases']):
        if case['group']!='transfer':
            continue
        predictions = source.OUT/f'predictions-{i}.json'
        assert source.digest(predictions)==sealed[i]
        pins[str(predictions.relative_to(source.ROOT))]=sealed[i]
        folder = source.ROOT/case['folder']
        for name in ('spec.json','replay.json.gz'):
            key=str((folder/name).relative_to(source.ROOT))
            assert source.digest(source.ROOT/key)==old['pins'][key]
            pins[key]=old['pins'][key]
        casefiles.append(dict(**case,sourceIndex=i,predictions=str(predictions.relative_to(source.ROOT))))
    assert len(casefiles)==40
    source.write(PLAN,dict(id=ID,cases=casefiles,pins=pins,
        question='Do invisible setups have opportunities to gain a whole piece beyond the previous immediate king traps in games ordinary play drew or lost?',
        method='All previously sealed indistinguishable sibling moves in all 40 transfer games. Use every post-opening eligible attacker decision. Play the actual defender reply after each candidate, verify identical defender sights and legal menus and ongoing positions with the full repetition ledger. Skip any origin where the ordinary line already wins or draws on that reply. A qualifying branch remains live and permits an immediate capture of a knight, bishop, rook or queen. Count all captures and promotions from the start of our setup through that capture. Charge the strongest immediate opposing material capture or promotion anywhere, even if that response exposes its own king. Exclude cash-outs exposing our king or causing a terminal outcome. Require at least three net points of material and at least three more than the ordinary move under the same metric, floored at zero for a line without a profitable cash-out. Save every qualifying alternative and cash-out. Full board used only for this retrospective upper-bound survey. Neither the challenger nor its simulated opponent may receive referee truth in a later playing test.',
        gate='Count each affected game only once, at 1 minus its original points. Require at least four additional attainable game points in games outside the earlier immediate king-hit set, across at least four families. This generous ceiling treats every material opportunity as a win. Passing justifies measuring reachability on the attacker private belief and a paired continuation test. It supplies no estimate of achievable game points.',
        resources='One serial postgame replay reader under the local compute lock. No bot build, matches or training. Stop on input or referee disagreement.'))


def material_gain(board, move):
    capture = chess.PAWN if board.is_en_passant(move) else board.piece_type_at(move.to_square)
    return VALUES[capture or 0] + (VALUES[move.promotion]-1 if move.promotion else 0)


def push(board, move, prior):
    board.push(move)
    key=ref.position_key(board)
    prior[key]+=1
    return key


def pop(board, key, prior):
    prior[key]-=1
    if not prior[key]:
        del prior[key]
    board.pop()


def tactical_value(board, prior, setup, reply, sight, menu):
    move=board.parse_uci(setup)
    net=material_gain(board,move)
    key=push(board,move,prior)
    assert ref.outcome(board,prior) is None and ref.observation(board,board.turn)==sight
    assert set(ref.fow_moves(board))==menu and reply in menu
    net-=material_gain(board,reply)
    next_key=push(board,reply,prior)
    best=0
    captures=[]
    end=ref.outcome(board,prior)
    if end is None:
        for move in ref.fow_moves(board):
            victim=board.piece_type_at(move.to_square)
            if victim not in (chess.KNIGHT,chess.BISHOP,chess.ROOK,chess.QUEEN):
                continue
            gross=net+material_gain(board,move)
            if gross<=0 or gross<best:
                continue
            cash_key=push(board,move,prior)
            if ref.outcome(board,prior) is None:
                charge=max(material_gain(board,m) for m in ref.fow_moves(board))
                score=gross-charge
                if score>best:
                    best=score
                    captures=[]
                if score>0 and score==best:
                    captures.append(move.uci())
            pop(board,cash_key,prior)
    pop(board,next_key,prior)
    pop(board,key,prior)
    return dict(score=best,captures=captures,terminal=end)


def examine(case, prior_king_hits):
    folder=source.ROOT/case['folder']
    with gzip.open(folder/'replay.json.gz','rt') as f:
        game=json.load(f)
    frames=game['frames']
    starts=read(folder/'spec.json')['opening']
    sibling_rows={r['ply']:r for r in read(source.ROOT/case['predictions'])}
    board=ref.FowBoard()
    prior=Counter([ref.position_key(board)])
    hits=[]
    opportunities=0
    side=case['seat']
    defender='black' if side=='white' else 'white'
    for ply,frame in enumerate(frames[1:],1):
        action=board.parse_uci(frame['move'])
        if ply in sibling_rows:
            r=sibling_rows[ply]
            assert board.turn==(side=='white') and r['played']==frame['move'] and ply>len(starts)
            board.push(action)
            menu=set(ref.fow_moves(board))
            reply=board.parse_uci(frames[ply+1]['move'])
            board.pop()
            native=tactical_value(board,prior,r['played'],reply,frame[defender],menu)
            if native['terminal'] is None:
                for other in sorted(set(r['logits'])-{r['played']}):
                    alternative=tactical_value(board,prior,other,reply,frame[defender],menu)
                    opportunities+=1
                    if alternative['score']>=native['score']+3:
                        hits.append(dict(ply=ply,ordinary=r['played'],alternative=other,reply=reply.uci(),
                                         native=native,changed=alternative))
        push(board,action,prior)
    outcomes={'1-0':1.,'1/2-1/2':.5,'0-1':0.}
    points=outcomes[game['result']]
    return dict(folder=case['folder'],seat=side,opening=starts[:4],originalPoints=points if side=='white' else 1-points,
                kingOpportunity=bool(prior_king_hits),comparedSiblings=opportunities,ambiguousOrigins=len(sibling_rows),hits=hits)


def run(plan):
    assert all(source.digest(source.ROOT/p)==h for p,h in plan['pins'].items())
    OUT.mkdir(exist_ok=False)
    grades=read(source.OUT/'grades.json')
    games=[]
    for idx,case in enumerate(plan['cases']):
        record=grades[case['sourceIndex']]
        assert record['folder']==case['folder'] and record['seat']==case['seat']
        row=examine(case,record['hits'])
        source.write(OUT/f'{idx:02d}.json',row)
        games.append(row)
    assert len(set(tuple(r['opening']) for r in games))==len(games)
    hits=[r for r in games if r['hits']]
    additional=[r for r in hits if not r['kingOpportunity'] and r['originalPoints']<1]
    headroom=sum(1-r['originalPoints'] for r in additional)
    source.write(OUT/'result.json',dict(protocol=source.digest(PLAN),games=len(games),
        comparedSiblings=sum(r['comparedSiblings'] for r in games),ambiguousOrigins=sum(r['ambiguousOrigins'] for r in games),
        hits=len(hits),alternatives=sum(len(r['hits']) for r in games),additionalFamilies=len(additional),
        additionalPointsCeiling=headroom,qualifies=headroom>=4 and len(additional)>=4,
        originalPointsOnHitGames=sum(r['originalPoints'] for r in hits)))


if __name__=='__main__':
    if sys.argv[1:]==['register']:
        register()
    elif not sys.argv[1:]:
        with source.compute_slot(ID):
            run(read(PLAN))
    else:
        raise SystemExit('use register or no arguments')
