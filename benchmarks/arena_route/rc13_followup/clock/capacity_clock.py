"""Read existing Sketch5 traces and distinguish intermediate from final weighted trims."""
from collections import Counter, defaultdict
import gzip
import hashlib
import json
from pathlib import Path
from statistics import median


def measure(folder, row, side):
    stem=f"{row['arm']}-{row['pair']:03d}-{row['color']}"
    raw=(folder/'metrics'/(stem+'.'+side+'.jsonl')).read_bytes()
    replay=(folder/'games'/(stem+'.json.gz')).read_bytes()
    g=json.loads(gzip.decompress(replay))
    actor=int(row['color']=='black') ^ int(side=='opponent')
    if g['timeControl']!={'baseSeconds':180,'incrementSeconds':2} or g['result']!=row['result']:
        raise ValueError('Source mismatch '+stem)
    frames=g['frames']
    turns=[json.loads(line) for line in raw.splitlines() if line]
    trace=range(actor,len(frames)-1,2)
    if len(trace)!=len(turns):raise ValueError(('Missing turn',stem,side))
    events=[];valid=final=0;excluded=None;last=(0,0)
    for n,(ply,t) in enumerate(zip(trace,turns),1):
        if t['decision']!=n or frames[ply+1]['move']!=t['move'] or abs(t['bank']-frames[ply]['clocks'][actor])>.0001:
            raise ValueError(('Trace mismatch',stem,side,n))
        if excluded is not None:continue
        if t['decisionSource']!='search' or any(t.get(k) is None for k in
                ['beliefTrims','overflowUpdates','beliefWeightedFailures','beliefRepairs','reserveAttempts','empty','beliefCapacity']):
            excluded='missing ordinary counters';continue
        if t['empty'] or t['beliefWeightedFailures'] or t['beliefRepairs'] or t['reserveAttempts']:
            excluded='empty, repair or recovery';continue
        a,b=t['beliefTrims'],t['overflowUpdates']
        da,db=a-last[0],b-last[1]
        if min(da,db)<0:excluded='counter reset';continue
        last=(a,b);valid+=1
        if da>db:
            events.append(dict(turn=n,bank=t['bank'],cap=t['beliefCapacity'],excess=da-db))
        elif da and da==db:final+=1
    return dict(stem=stem,side=side,turns=len(turns),valid=valid,excluded=excluded,
                finalOnly=final,events=events,trace=hashlib.sha256(raw).hexdigest(),
                replay=hashlib.sha256(replay).hexdigest())


def collect(root):
    data=defaultdict(list)
    for study in ('attack-confirm-v10','clock-phase-h2h'):
        folder=root/study
        rows={}
        for line in (folder/'rows.jsonl').read_text().splitlines():
            item=json.loads(line)
            if study=='attack-confirm-v10' and (item['arm']!='A3' or item['pair']>=100):continue
            if study=='clock-phase-h2h' and item['pair']>=10:continue
            rows.setdefault((item['arm'],item['pair'],item['color']),item)
        expected=200 if study=='attack-confirm-v10' else 40
        if len(rows)!=expected:raise ValueError((study,len(rows),expected))
        for key,row in rows.items():
            # Closed replay files can reflect a later completion for a duplicated slot.
            # Select the matching terminal record and explicitly record the archive convention.
            g=json.loads(gzip.decompress((folder/'games'/f"{key[0]}-{key[1]:03d}-{key[2]}.json.gz").read_bytes()))
            if (row['result'],row['reason'],row['plies'])!=(g['result'],g['reason'],len(g['frames'])-1):
                if study!='attack-confirm-v10':raise ValueError(('Terminal mismatch',key))
                row=dict(row,result=g['result'],reason=g['reason'],plies=len(g['frames'])-1)
            sides=('candidate',) if study=='attack-confirm-v10' else ('candidate','opponent')
            for side in sides:
                data[(study+'-'+key[0]+'-'+side)].append(measure(folder,row,side))
    summary={}
    for name,rows in data.items():
        first=[r['events'][0] for r in rows if r['events']]
        summary[name]=dict(games=len(rows),turns=sum(r['turns'] for r in rows),valid=sum(r['valid'] for r in rows),
            gamesWithInteriorTrim=len(first),interiorTurns=sum(len(r['events']) for r in rows),
            excess=sum(e['excess'] for r in rows for e in r['events']),onlyFinalTurns=sum(r['finalOnly'] for r in rows),
            firstMedianBank=median(e['bank'] for e in first) if first else None,
            firstMedianCapacity=median(e['cap'] for e in first) if first else None,
            exclusions=dict(Counter(r['excluded'] for r in rows if r['excluded'])))
    return dict(summary=summary,games=data)


if __name__=='__main__':
    import sys
    sys.stdout.buffer.write(gzip.compress(json.dumps(collect(Path(sys.argv[1])),separators=(',',':')).encode(),mtime=0))
