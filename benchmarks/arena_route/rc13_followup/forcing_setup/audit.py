"""Count certified two-turn king attacks and cross-check witnesses with the course referee."""
from collections import Counter, defaultdict
import gzip
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tarfile

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'material_concession'))
from exchange import referee,played

PACKAGES={'A3':'fogitos-v11-rc11','rc12':'fogitos-v11-rc12','v10':'fogitos-v10-rc19',
          'v9':'fogitos-v9-rc3','v8':'fogitos-v8-rc2'}


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load(paths,ledger):
    if sha(ledger)!='bc9b56701fbc6375fb5e9d462721db964c46ba32b826de3a74b4b3b59fba2fc9':
        raise ValueError('Source ledger changed')
    plan=json.loads((HERE/'protocol.json').read_text())
    if sorted(map(sha,paths))!=sorted(plan['archives'].values()):raise ValueError('Replays changed')
    slots=defaultdict(list);seen=set();games={};issues=Counter();wire=[];ids=set()
    with tarfile.open(ledger) as f:
        for member in f:
            if not member.isfile() or not member.name.startswith(('attack-confirm-','rc12-')):continue
            op=Path(member.name).parts[0].rsplit('-',1)[1]
            for line in f.extractfile(member):
                r=json.loads(line)
                if r['arm'] in ('rc12','A3'):slots[r['arm'],op,r['pair'],r['color']].append(r)
    for path in paths:
        with tarfile.open(path) as archive:
            for m in archive:
                entry=Path(m.name)
                if not m.isfile() or not entry.name.endswith('.json.gz'):continue
                arm,pair,color=entry.name.split('.')[0].split('-')
                op='v10' if len(entry.parts)==1 else entry.parts[0].rsplit('-',1)[1]
                k=arm,op,int(pair),color
                if k in seen:raise ValueError(('Duplicate member',k))
                seen.add(k)
                if len(slots[k])!=1:issues['ambiguous or missing']+=1;continue
                row=slots[k][0]
                if row['failedSide'] or row['infra']:issues['failure']+=1;continue
                g=json.loads(gzip.decompress(archive.extractfile(m).read()))
                other='black' if color=='white' else 'white'
                meta={c:json.loads(v.splitlines()[0]) for c,v in g['privateDiagnostics'].items()}
                pts=.5 if g['result']=='1/2-1/2' else float((g['result']=='1-0')==(color=='white'))
                if (g['id'] in ids or g[color]!=arm or g['timeControl']!={'baseSeconds':180,'incrementSeconds':2}
                     or (pts,g['result'],g['reason'])!=(row['points'],row['result'],row['reason'])
                     or (meta[color]['seed'],meta[other]['seed'])!=(row['candidateSeed'],row['opponentSeed'])
                     or (meta[color]['checkpoint'],meta[other]['checkpoint'])!=(PACKAGES[arm],PACKAGES[op])
                     or len(g['frames'])+4>=1000):raise ValueError(('Invalid replay',k))
                ids.add(g['id'])
                key='/'.join([arm,op,pair,color]);games[key]=dict(points=pts,frames=g['frames'],id=g['id'])
                wire.append(key+' '+color)
                for x,y in zip(g['frames'],g['frames'][1:]):wire.append(' '.join((x['white'],x['black'],y['move'])))
                wire.append('END')
    if seen!=set(slots) or len(seen)!=800:raise ValueError('Incomplete census')
    return games,issues,'\n'.join(wire)+'\n'


def verify(b,counts,action):
    us=b.turn;victory='1-0' if us else '0-1'
    shared={};direct=True
    with played(b,counts,b.parse_uci(action)):
        end=referee.outcome(b,counts)
        if end:return end[0]==victory,end[0]==victory,{}
        for reply in referee.fow_moves(b):
            with played(b,counts,reply):
                end=referee.outcome(b,counts)
                if end:
                    if end[0]!=victory:return False,False,{}
                    continue
                direct=False
                actions=referee.fow_moves(b)
                obs=referee.observation(b,us)+':'+','.join(sorted(a.uci() for a in actions))
                wins=set()
                for follow in actions:
                    with played(b,counts,follow):
                        end=referee.outcome(b,counts)
                        if end:
                            if end[0]==victory:wins.add(follow.uci())
                            continue
                        if not b.is_attacked_by(us,b.king(not us)):continue
                        forces=True
                        for response in referee.fow_moves(b):
                            with played(b,counts,response):
                                end=referee.outcome(b,counts)
                                if not end or end[0]!=victory:forces=False;break
                        if forces:wins.add(follow.uci())
                if not wins:return False,False,{}
                if obs in shared:shared[obs]&=wins
                else:shared[obs]=wins
    return all(shared.values()),direct,{k:sorted(v) for k,v in shared.items()}


def run(probe,dest,ledger,paths):
    games,issues,wire=load(paths,ledger)
    fixtures={'quiet':('k7/8/2K5/2Q5/8/8/8/8 w - - 0 1','c5b4',True),
              'draw':('k7/8/2K5/2Q5/8/8/8/8 w - - 99 53','c5b4',False),
              'negative':('k7/8/8/8/8/8/8/7K w - - 0 1','h1h2',False)}
    fwire=''.join(f'fixture {k} {fen}\n' for k,(fen,*_) in fixtures.items())
    totals=defaultdict(Counter);rows=defaultdict(list);sample={};last={};fixtures_seen=set()
    for key,g in games.items():
        panel='/'.join(key.split('/')[:2]);totals[panel]['games']+=1;totals[panel]['nonwins']+=g['points']<1
    result=subprocess.run([probe],input=fwire+wire,capture_output=True,text=True,check=True)
    for line in result.stdout.splitlines():
        key,ply,action,raw,private,now=line.split()
        informed,shared,direct=[set(x.split(',')) if x!='-' else set() for x in (raw,private,now)]
        if not direct<=shared<=informed:raise ValueError('Certificate ordering')
        if key in fixtures:
            fen,move,expected=fixtures[key];b=referee.FowBoard(fen)
            ok,immediate,_=verify(b,Counter({referee.position_key(b):1}),move)
            if (move in shared)!=expected or ok!=expected or immediate or move in direct:raise ValueError(('fixture',key,move))
            fixtures_seen.add(key);continue
        i=int(ply);g=games[key];panel='/'.join(key.split('/')[:2]);t=totals[panel]
        if g['frames'][i+1]['move']!=action or last.get(key,-1)>=i:raise ValueError(('Misaligned decision',key,i))
        last[key]=i;t['tested']+=1
        if shared or informed:
            rows[key].append(dict(ply=i,played=action,shared=sorted(shared),direct=sorted(direct),informed=sorted(informed)))
            t['sharedPositions']+=bool(shared);t['informedOnlyPositions']+=bool(informed and not shared)
        if shared:
            priority=(int(g['points']<1 and action not in shared),int(action not in shared),int(not direct))
            if panel not in sample or priority>sample[panel][0]:
                sample[panel]=(priority,key,i,action,next(iter(sorted(shared-{action} or shared))),sorted(shared),sorted(direct))
    if fixtures_seen!=set(fixtures):raise ValueError('Missing fixtures')
    for key,g in games.items():
        panel='/'.join(key.split('/')[:2]);t=totals[panel]
        t['eligibleGames']+=key in last
        positions=rows.get(key,[])
        for which in ('shared','informed','direct'):
            missed=any(r[which] and r['played'] not in r[which] for r in positions)
            t[which+'MissedGames']+=missed
            if missed:t[which+{0.:'MissedLosses',.5:'MissedDraws',1.:'MissedWins'}[g['points']]]+=1
    witnesses={}
    for panel,(_,key,i,action,alt,shared,direct) in sample.items():
        b=referee.FowBoard();counts=Counter({referee.position_key(b):1})
        g=games[key]
        for f in g['frames'][1:i+1]:
            b.push_uci(f['move']);counts[referee.position_key(b)]+=1
        checked={}
        for u in {action,alt}:
            ok,immediate,replies=verify(b,counts,u)
            if ok!=(u in shared) or immediate!=(u in direct):raise ValueError(('Independent referee mismatch',key,i,u))
            checked[u]=dict(certified=ok,direct=immediate,policies=replies)
        witnesses[panel]=dict(id=g['id'],game=key,ply=i,fen=b.fen(),played=action,alternate=alt,points=g['points'],checked=checked)
    def missed(panel):return totals[panel]['sharedMissedLosses']+totals[panel]['sharedMissedDraws']
    passed=all(missed(p)>=n for p,n in [('A3/v10',12),('rc12/v10',8),('A3/v9',3),('A3/v8',3)])
    out=dict(passed=passed,summary=totals,excluded=issues,fixtures=sorted(fixtures_seen),witnesses=witnesses,
             provenance={p.name:sha(p) for p in [probe,HERE/'protocol.json',HERE/'probe.cpp',Path(__file__),ledger,*paths]})
    dest.mkdir(parents=True,exist_ok=True)
    with (dest/'certificate-positions.json.gz').open('xb') as f:f.write(gzip.compress(json.dumps(rows).encode(),mtime=0))
    with (dest/'decision.json').open('x') as f:json.dump(out,f,indent=2)
    print(json.dumps(dict(passed=passed,summary=totals,excluded=issues)))


if __name__=='__main__':run(Path(sys.argv[1]),Path(sys.argv[2]),Path(sys.argv[3]),list(map(Path,sys.argv[4:])))
