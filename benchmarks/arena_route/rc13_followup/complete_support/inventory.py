"""Locate small, current private beliefs and freeze non-outcome-selected replay prefixes."""
import gzip
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path
import sys
import tarfile

BASE=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(BASE.parents[1]/'vendor/mit-starter'))
import referee


def load_jsonl(path):
    with gzip.open(path,'rt') as stream:
        return [json.loads(line) for line in stream]


def save(path, obj):
    content=json.dumps(obj,separators=(',',':'),allow_nan=False).encode()
    if path.suffix=='.gz':
        content=gzip.compress(content,mtime=0)
    with path.open('xb') as f:
        f.write(content)


def inventory(clock_path, policy_path, archives):
    clocks={(r['study'],f"{r['arm']}-{r['pair']:03d}-{r['color']}"):r for r in load_jsonl(clock_path)}
    policy={(study,slot):[dict(zip(cols,row)) for row in rows]
            for study,slot,cols,rows in load_jsonl(policy_path) if study.startswith('attack-confirm-')}
    counts=defaultdict(Counter)
    pool=defaultdict(list)
    excluded={}
    seen=set()
    for path in archives:
        with tarfile.open(path) as tar:
            for f in tar:
                parts=Path(f.name)
                study=parts.parts[0] if len(parts.parts)>1 else 'attack-confirm-v10'
                if not f.isfile() or not f.name.endswith('.json.gz') or not study.startswith('attack-confirm-'):
                    continue
                slot=parts.name.split('.')[0]
                arm,pair,color=slot.split('-')
                if arm!='A3':
                    continue
                key=(study,slot)
                if key in seen:raise ValueError(('duplicate',key))
                seen.add(key)
                r=clocks[key]
                if r['excluded']:
                    excluded['/'.join(key)]=r['excluded']
                    continue
                opp=study.rsplit('-',1)[1]
                g=json.loads(gzip.decompress(tar.extractfile(f).read()))
                frames=g['frames']; side=int(color=='black')
                plies=range(side,len(frames)-1,2)
                if len(r['turns'])!=len(plies) or len(policy[key])!=len(plies):
                    raise ValueError(('misaligned game',key))
                eligible=[]
                for n,(p,t,q) in enumerate(zip(plies,r['turns'],policy[key]),1):
                    v=dict(zip(r['columns'],t))
                    if (q['decision']!=n or q['move']!=frames[p+1]['move'] or
                        abs(q['bank']-v['bank'])>.0001 or abs(v['bank']-frames[p]['clocks'][side])>.0001):
                        raise ValueError(('wrong move/clock',key,n))
                    if n>=12 and v['bank']>=12 and v['decisionSource']=='search' and 0<(v['positions'] or 0)<=32 and not q['kingOverride']:
                        eligible.append((n,p))
                if not eligible:continue
                result=g['result']
                points=.5 if result=='1/2-1/2' else float((result=='1-0')==(color=='white'))
                stats=counts[opp]
                stats.update({'turns':len(eligible),'games':1,{1.:'wins',.5:'draws',0.:'losses'}[points]:1})
                pool[opp].append((int(pair),color,frames,eligible))
    if seen!=set(clocks) or len(seen)!=400:
        raise ValueError('Incomplete inventory')
    advance=all(v['losses']+v['draws']>=(24 if op=='v10' else 10)
                for op,v in counts.items()) and counts['v10']['losses']>=10 and len(counts)==3
    return counts,excluded,pool,advance


def cases(pool, study_id):
    def rank(*fields):
        return hashlib.sha256('/'.join(map(str,(study_id,*fields))).encode()).digest()
    inputs=[]; truth={}
    for opp in sorted(pool):
        plan=BASE.parents[1]/'results/arena-route/sketch5'/('attack-confirm-'+opp)/'plan.json'
        first=json.loads(plan.read_text())['firstSeed']
        entries=sorted(pool[opp],key=lambda item:rank(opp,item[0]))
        chosen=set()
        for j in range(16):
            color=('white','black')[j%2]
            pair,_,frames,options=next(e for e in entries if e[0] not in chosen and e[1]==color)
            chosen.add(pair)
            n,p=min(options,key=lambda item:rank(opp,pair,color,item[0]))
            side=int(color=='black')
            slot=f'{opp}-{pair:03d}-{color}'
            turns=[dict(views=[frames[i][color]] if i==0 else [frames[i-1][color],frames[i][color]],
                        bank=frames[i]['clocks'][side],move=frames[i+1]['move'] if i<p else None)
                   for i in range(side,p+1,2)]
            inputs.append(dict(id=slot,color=color,seed=first+pair,turns=turns))
            board=referee.FowBoard()
            for frame in frames[1:p+1]:
                board.push(referee.chess.Move.from_uci(frame['move']))
            if referee.make_frame(board,frames[p]['clocks'],frames[p]['move'])!=frames[p]:
                raise ValueError(('false endpoint',slot))
            truth[slot]=dict(fen=board.fen(en_passant='fen'),turn=n,archived=frames[p+1]['move'])
    return inputs,truth


if __name__=='__main__':
    dest,clock,policy,*archives=map(Path,sys.argv[1:])
    counts,excluded,pool,advance=inventory(clock,policy,archives)
    dest.mkdir()
    save(dest/'inventory.json',dict(counts=counts,excluded=excluded,advance=advance,
         hashes={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in [clock,policy,*archives]}))
    if advance:
        inputs,truth=cases(pool,json.loads(Path(__file__).with_name('protocol.json').read_text())['id'])
        save(dest/'private-prefixes.json.gz',inputs)
        save(dest/'grading-only.json.gz',truth)
