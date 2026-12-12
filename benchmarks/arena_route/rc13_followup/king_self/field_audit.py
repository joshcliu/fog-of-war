"""Grade played and pre-guard moves on the same referee position after the field screen."""
from collections import Counter,defaultdict
import gzip
import hashlib
import json
from pathlib import Path
import sys
import tarfile

ROOT=Path(__file__).resolve().parents[4]
sys.path.insert(0,str(ROOT/'vendor/mit-starter'))
import referee


def grade(archive):
    panels=defaultdict(Counter)
    triggers=[]
    slots=set()
    with tarfile.open(archive) as tar:
        plan=json.load(tar.extractfile('protocol.json'))
        for name in sorted(tar.getnames()):
            if not name.endswith('.row.json'): continue
            row=json.load(tar.extractfile(name))
            arm,pair,color=row['arm'],row['pair'],row['color']
            _,op,_,filename=name.split('/')
            slot=(op,arm,pair,color)
            if slot in slots or row['infra'] or row['failedSide']: raise ValueError(slot)
            slots.add(slot)
            if row['candidateSeed']!=plan['screen']['opponents'][op]+pair or row['opponentSeed']!=row['candidateSeed']+1000000:
                raise ValueError(('Seed provenance',slot))
            stem=filename.removesuffix('.row.json')
            raw=tar.extractfile(f'screen/{op}/games/{stem}.json.gz').read()
            game=json.loads(gzip.decompress(raw))
            trace=list(map(json.loads,tar.extractfile(f'screen/{op}/metrics/{stem}.candidate.jsonl')))
            if game['result']!=row['result'] or game['reason']!=row['reason'] or game['timeControl']!={'baseSeconds':180,'incrementSeconds':2}:
                raise ValueError(('Result/clock mismatch',slot))
            board=referee.FowBoard()
            stats=panels[op+'/'+arm]
            stats['games']+=1
            seen=Counter()
            turns=0
            for ply,frame in enumerate(game['frames']):
                if ply: board.push_uci(frame['move'])
                seen[referee.position_key(board)]+=1
                for c in ('white','black'):
                    if referee.observation(board,c=='white')!=frame[c]: raise ValueError(('Private view',slot,ply))
                if ply+1==len(game['frames']) or board.turn!=(color=='white'): continue
                r=trace[turns];turns+=1
                if r['move']!=game['frames'][ply+1]['move'] or abs(r['bank']-frame['clocks'][int(color=='black')])>0.01:
                    raise ValueError(('Actual action/clock mismatch',slot,ply))
                stats['decisions']+=1
                if not r.get('kingOverride'): continue
                before=r['kingSearchedMove']
                after=r['move']
                m=board.parse_uci(before)
                actor=board.piece_at(m.from_square)
                stats['allOverrides']+=1
                if not r.get('kingSelfRule'): continue
                only=not r.get('kingUnderstated',False)
                def fatal(move):
                    b=board.copy(stack=False)
                    b.push_uci(move)
                    k=b.king(not b.turn)
                    return k is None or b.is_attacked_by(b.turn,k)
                old,new=fatal(before),fatal(after)
                kind='king' if actor.piece_type==referee.chess.KING else 'other'
                stats['selfTriggers']+=1
                stats['selfOnlyTriggers']+=only
                stats['selfOnly/'+kind]+=only
                stats['self/'+kind]+=1
                stats['avoidedImmediateLoss']+=old and not new
                stats['introducedImmediateLoss']+=new and not old
                stats['selfOnlyAvoided']+=only and old and not new
                stats['selfOnlyIntroduced']+=only and new and not old
                triggers.append(dict(opponent=op,pair=pair,color=color,ply=ply,id=game['id'],selfOnly=only,
                                     piece=actor.symbol(),searched=before,played=after,
                                     immediatelyFatal=[old,new],points=row['points'],replaySha=hashlib.sha256(raw).hexdigest()))
            if turns!=len(trace) or referee.outcome(board,seen)!=(row['result'],row['reason']):
                raise ValueError(('Missing turns or terminal mismatch',slot,turns,len(trace)))
    if len(slots)!=144: raise ValueError('Incomplete field')
    return dict(slots=len(slots),archiveSha=hashlib.sha256(archive.read_bytes()).hexdigest(),
                panels=panels,triggers=triggers)


if __name__=='__main__':
    result=grade(Path(sys.argv[1]))
    with Path(sys.argv[2]).open('x') as f: json.dump(result,f,indent=2)
    print(json.dumps(result['panels']))
