"""Audit the cost of an offer and whether its defender could have been hidden earlier."""
from collections import Counter, defaultdict
import gzip
import json
from pathlib import Path
from statistics import mean
import sys

from benchmarks.v7_target_structure import king_capture_offers as offers
from benchmarks.v7_target_structure.concealed_sequences import ongoing, successor
from benchmarks.v7_target_structure.material_replies import VALUES


chess=offers.chess
referee=offers.referee
root=offers.king.ROOT
archive=offers.king.archive
name='local-v7-hidden-escort-audit-2026-11-27-v1'
plan=root/'benchmarks/plans'/(name+'.json')
out=root/'results'/name


def register():
    roster=json.loads(offers.king.PLAN.read_bytes())
    files=[offers.OUT,offers.king.PLAN,Path(__file__).resolve(),Path(offers.__file__).resolve(),
           root/'benchmarks/v7_target_structure/concealed_sequences.py',
           root/'benchmarks/v7_target_structure/material_replies.py',root/'vendor/mit-starter/referee.py']
    pins={str(f.relative_to(root)):archive.digest(f) for f in files}
    for f in roster['splits']['train']:
        for path in (f,str(Path(f).with_name('replay.json.gz'))):
            pins[path]=roster['pins'][path]
    archive.write(plan,dict(id=name,pins=pins,games=roster['splits']['train'],
        accounting='Starting from the position before each real offer, measure net material through the defending reply and the next actual attacking move, when available. Track actual recaptures of the same piece on the offered square, game points and game counts. Pawns count 1, minors 3, rooks 5, queens 9, kings 0. Report all 159 privately certified hidden-support offers with unseen defender king and a viable alternative defense, grouped by actual reply. The safe-alternative filter and material scores are retrospective.',
        hypothesis='For every originally unprotected offer with an unforced previous setup move, vary only that one setup by the attacking side. Preserve both subsequent recorded moves through the offer. The defending seat must have exactly the same three intervening observations and both legal menus. Both colors must stay alive throughout. The same offered piece must be able to go to the same square on the new path. The attacker must certify protection from its private observation before making the offer. Pre-existing material differential immediately after the offer cannot be worse than in the actual game. Finish finding candidate setups on every offer before joining the actual defense or the terminal result.',
        gate='For this narrow mechanism to merit a prospective fork test, at least eight different recorded games must contain such a setup followed by an actual king capture that now loses, including both attacking colors and at least six additional terminal points available across distinct formerly losing/drawing attacker game-seats. The hindsight opportunity bound only includes recorded replies to initially unprotected offers. It omits alternative downstream play, sampled-search fluctuation and timing. No new matches or seed rerolls.'))


def material(board,white):
    return sum(weight*(len(board.pieces(k,white))-len(board.pieces(k,not white))) for k,weight in VALUES.items())


def reaction(row):
    return 'king takes' if row['kingTook'] else 'other piece takes' if row['otherPieceTook'] else 'declines'


def cost(boards,frames,row,points):
    p=row['ply']
    white=row['seat']=='white'
    before=material(boards[p-1],white)
    last=p+1
    assert frames[p]['move']==row['offered'] and frames[last]['move']==row['reply']
    next_move=frames[p+2]['move'] if p+2<len(frames) else None
    recaptured=False
    if next_move and row['otherPieceTook']:
        move=boards[last].parse_uci(next_move)
        recaptured=chess.square_name(move.to_square)==row['target'] and boards[last].is_capture(move)
    return dict(game=row['game'],seat=row['seat'],ply=p,point=points,offered=row['offered'],
                reply=row['reply'],next=next_move,otherRecaptured=recaptured,category=reaction(row),
                deltaThroughReply=material(boards[last],white)-before,
                deltaThroughNext=material(boards[p+2],white)-before if next_move else None)


def setups(boards,frames,counts,row):
    p=row['ply']
    before=boards[p-3]
    white=before.turn
    side=row['seat'];defender='black' if white else 'white'
    assert white==(side=='white')
    actual=frames[p-2]['move']
    mid=chess.Move.from_uci(frames[p-1]['move'])
    offered=chess.Move.from_uci(row['offered'])
    first_menu=set(referee.fow_moves(boards[p-2]))
    last_menu=set(referee.fow_moves(boards[p]))
    king=boards[p].king(not white)
    take=chess.Move(king,offered.to_square)
    assert take in last_menu
    certain=[]
    for first in referee.fow_moves(before):
        if first.uci()==actual:continue
        s=successor(before,first)
        if referee.observation(s,not white)!=frames[p-2][defender] or not ongoing(s,counts,()):continue
        if set(referee.fow_moves(s))!=first_menu:continue
        key1=referee.position_key(s)
        t=successor(s,mid)
        if referee.observation(t,not white)!=frames[p-1][defender] or not ongoing(t,counts,(key1,)):continue
        if t.piece_at(offered.from_square)!=boards[p-1].piece_at(offered.from_square):continue
        if offered not in t.generate_pseudo_legal_moves():continue
        view=referee.observation(t,white)
        guard=offers.certain_support(view,offered,white)
        if not guard:continue
        u=successor(t,offered)
        keys=(key1,referee.position_key(t))
        if not ongoing(u,counts,keys) or referee.observation(u,not white)!=frames[p][defender]:continue
        if set(referee.fow_moves(u))!=last_menu or material(u,white)<material(boards[p],white):continue
        final=successor(u,take)
        assert guard<=set(final.attackers(white,offered.to_square)) and final.is_attacked_by(white,final.king(not white))
        certain.append(dict(setup=first.uci(),guards=[chess.square_name(z) for z in sorted(guard)]))
    return certain


def run():
    cfg=json.loads(plan.read_bytes())
    assert all(archive.digest(root/k)==v for k,v in cfg['pins'].items())
    out.mkdir(exist_ok=False)
    catalog=json.loads(offers.OUT.read_bytes())
    by_game=defaultdict(list)
    for r in catalog['rows']:by_game[r['game']].append(r)
    costs=[];sealed=[];labels={}
    for path in cfg['games']:
        spec=json.loads((root/path).read_bytes())
        with gzip.open((root/path).with_name('replay.json.gz'),'rt') as stream:game=json.load(stream)
        frames=game['frames'];rows=by_game[spec['id']]
        board=referee.FowBoard();boards=[board.copy(stack=False)]
        for f in frames[1:]:
            board.push(board.parse_uci(f['move']))
            boards.append(board.copy(stack=False))
        prepare={r['ply']-3:r for r in rows if not r['defenders'] and r['ply']>=len(spec['opening'])+3}
        counts=Counter()
        for i,b in enumerate(boards):
            counts[referee.position_key(b)]+=1
            if i not in prepare:continue
            row=prepare[i]
            sealed.append(dict(game=spec['id'],seat=row['seat'],ply=row['ply'],offered=row['offered'],
                               actualSetup=frames[i+1]['move'],setups=setups(boards,frames,counts,row)))
        for row in rows:
            points=.5 if game['result']=='1/2-1/2' else int(game['result']==('1-0' if row['seat']=='white' else '0-1'))
            labels[spec['id'],row['ply']]=(points,reaction(row))
            if row['attackerKnewSupport'] and row['defenderKingHiddenBefore'] and row['allSupportHidden'] and row['canDeclineAndSurvive']:
                costs.append(cost(boards,frames,row,points))
    archive.write(out/'setups.json',sealed)
    archive.write(out/'costs.json',costs)
    summary={}
    for category in ('king takes','other piece takes','declines'):
        group=[r for r in costs if r['category']==category]
        nxt=[r['deltaThroughNext'] for r in group if r['next']]
        summary[category]=dict(offers=len(group),games=len({r['game'] for r in group}),points=sum(r['point'] for r in group),
              negativeAfterReply=sum(r['deltaThroughReply']<0 for r in group),
              meanDeltaAfterReply=mean(r['deltaThroughReply'] for r in group),
              nextMoves=len(nxt),recaptured=sum(r['otherRecaptured'] for r in group),negativeAfterNext=sum(v<0 for v in nxt),
              downAtLeastThreeAfterNext=sum(v<=-3 for v in nxt),meanDeltaAfterNext=mean(nxt) if nxt else None)
    assert len(costs)==catalog['privateSupportAndHiddenKing']['offers']
    hits=[];available={}
    for r in json.loads((out/'setups.json').read_bytes()):
        pts,reply=labels[r['game'],r['ply']]
        if r['setups'] and reply=='king takes':
            hits.append(r|dict(originalPoints=pts))
            available[r['game'],r['seat']]=1-pts
    colors=Counter(r['seat'] for r in hits)
    games={r['game'] for r in hits}
    archive.write(out/'result.json',dict(costs=summary,originallyUnprotected=len(sealed),
        eligibleKingCaptures=sum(labels[r['game'],r['ply']][1]=='king takes' for r in sealed),
        originsWithSetup=sum(bool(r['setups']) for r in sealed),hits=hits,distinctHitGames=len(games),
        hitSeats=colors,hindsightAdditionalPoints=sum(available.values()),
        qualifies=len(games)>=8 and len(colors)==2 and sum(available.values())>=6,
        sealed=archive.digest(out/'setups.json'),protocol=archive.digest(plan)))


if __name__=='__main__':
    if sys.argv[1:]==['register']:register()
    elif not sys.argv[1:]:run()
    else:raise SystemExit('use register or no arguments')
