"""Locate the same enemy pawn in a player's last private sightings before promotion."""
import gzip
import json
from collections import Counter,defaultdict
from pathlib import Path
import sys
import tarfile

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'material_concession'))
from exchange import chess,referee,margin


def study(game,color):
    side=color=='white'
    enemy=not side
    pawn='P' if enemy else 'p'
    ranks={5,6} if enemy else {1,2}
    b=referee.FowBoard()
    # Referee-only tags for grading an alert after it was made.
    tags={sq:sq for sq in b.pieces(chess.PAWN,enemy)}
    last_sight={}
    visible_history=[]
    alerts=[]
    promotions=[]
    net=None
    for ply,frame in enumerate(game['frames']):
        if ply:
            move=b.parse_uci(frame['move'])
            if b.turn==enemy:
                identity=tags.pop(move.from_square,None)
                if identity is not None:
                    if move.promotion: promotions.append(dict(ply=ply,tag=identity,previousMargin=net,move=move.uci()))
                    else: tags[move.to_square]=identity
            else:
                target=move.to_square
                if b.is_en_passant(move):target+=-8 if side else 8
                tags.pop(target,None)
            b.push(move)
        view=frame[color]
        if view!=referee.observation(b,side) or frame['ply']!=ply:
            raise ValueError(('Incorrect private observation',game['id'],ply))
        for square,symbol in enumerate(view):
            if square//8 not in ranks or symbol=='?':continue
            if symbol==pawn: last_sight[square]=ply
            else:last_sight.pop(square,None)
        visible_history.append(dict(tags))
        if b.turn==side and ply+1<len(game['frames']):
            net=margin(b,side)
            # The online alarm has only squares and sighting ages. Grading joins its
            # already emitted observation to the identity of the pawn seen there.
            warnings=[(sq,at) for sq,at in last_sight.items() if ply-at<=4]
            if warnings:
                alerts.append((ply,[(sq,at,visible_history[at][sq]) for sq,at in warnings]))
    first=promotions[0] if promotions else None
    credited=[]
    for p in promotions[:1]:
        for ply,alarms in alerts:
            if 0<p['ply']-ply<=8:
                for sq,at,tag in alarms:
                    if p['tag']==tag:
                        credited.append(dict(decisionPly=ply,square=chess.square_name(sq),age=ply-at))
    false_alerts=sum(not any(0<p['ply']-ply<=8 and any(tag==p['tag'] for _,_,tag in ws) for p in promotions)
                     for ply,ws in alerts)
    return dict(first=first,credited=credited,warningDecisions=len(alerts),unmatchedWarnings=false_alerts)


def audit(ledger,archives):
    rows=defaultdict(list)
    with tarfile.open(ledger) as t:
        for m in t:
            opath=Path(m.name)
            if not m.isfile() or not opath.parts[0].startswith('attack-confirm-'): continue
            for l in t.extractfile(m):
                r=json.loads(l)
                if r['arm']=='A3':rows[(opath.parts[0].rsplit('-',1)[1],r['pair'],r['color'])].append(r)
    counts=defaultdict(Counter)
    saved=[]
    seen=set()
    ids=set()
    for file in archives:
        with tarfile.open(file) as t:
            for m in t:
                p=Path(m.name)
                if not m.isfile() or not p.name.startswith('A3-') or not p.name.endswith('.json.gz'):continue
                _,pair,color=p.name.split('.')[0].split('-')
                op='v10' if len(p.parts)==1 else p.parts[0].rsplit('-',1)[1]
                key=(op,int(pair),color);stats=counts[op]
                if key in seen:raise ValueError(('Duplicate replay',key))
                seen.add(key)
                if len(rows[key])!=1:stats['unmatchedOrRepeatedSlots']+=1;continue
                r=rows[key][0]
                if r['infra'] or r['failedSide']:stats['failedSlots']+=1;continue
                g=json.loads(gzip.decompress(t.extractfile(m).read()))
                meta={c:json.loads(s.splitlines()[0]) for c,s in g['privateDiagnostics'].items()}
                other='black' if color=='white' else 'white'
                opp={'v10':'fogitos-v10-rc19','v9':'fogitos-v9-rc3','v8':'fogitos-v8-rc2'}[op]
                score=.5 if g['result']=='1/2-1/2' else float((g['result']=='1-0')==(color=='white'))
                if (g['id'] in ids or g[color]!='A3' or g['result']!=r['result'] or g['reason']!=r['reason']
                   or score!=r['points'] or g['timeControl']!={'baseSeconds':180,'incrementSeconds':2}
                   or meta[color]['seed']!=r['candidateSeed'] or meta[other]['seed']!=r['opponentSeed']
                   or meta[color]['checkpoint']!='fogitos-v11-rc11' or meta[other]['checkpoint']!=opp):
                    raise ValueError(('Invalid game identity',key))
                ids.add(g['id'])
                result=study(g,color);stats['games']+=1
                stats['warnings']+=result['warningDecisions'];stats['unmatchedWarnings']+=result['unmatchedWarnings']
                first=result['first']
                if first:
                    stats['firstPromotions']+=1
                    qualified=(score<1 and first['previousMargin']>=-2)
                    stats['eligibleNonwins']+=qualified
                    stats['recognized']+=qualified and bool(result['credited'])
                    stats['recognizedOnlyByMemory']+=qualified and bool(result['credited']) and all(s['age'] for s in result['credited'])
                    saved.append(dict(key=key,game=g['id'],points=score,**result))
    if set(rows)!=seen:raise ValueError('Ledger/replay census incomplete')
    passed=(counts['v10']['eligibleNonwins']>=12 and counts['v10']['recognized']>=6 and
            min(counts[x]['recognized'] for x in ('v9','v8'))>=3)
    return dict(passed=passed,counts=counts,cases=saved)


if __name__=='__main__':
    result=audit(Path(sys.argv[1]),map(Path,sys.argv[3:]))
    with Path(sys.argv[2]).open('x') as f:json.dump(result,f,indent=2)
    print(json.dumps(result['counts']))
