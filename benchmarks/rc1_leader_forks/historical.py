"""Historical coverage of a second elite decision and repeatability of one-move returns."""
from collections import Counter,defaultdict
from pathlib import Path
import json
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.branch_iteration.private_event_review import branch_records
from benchmarks.paper_clock.study import save,sha


def main():
    archive=ROOT/'results/sketch5-elite-action-returns-2026-11-16-v1'
    read=lambda p:json.loads(p.read_bytes())
    p=read(archive/'protocol.json')
    wire=read(archive/'wire-review.json');assert wire['privateBranches']==544 and wire['cleanExits']==1088
    data=branch_records(p,archive)
    by_panel=defaultdict(Counter);details=[];digests={}
    for case in p['cases'].values():
        source=ROOT/'data/public-top20-2026-11-13-v3/replays'/(case['id']+'.json')
        if not source.is_file():
            source=next((ROOT/'data').glob('public-top20*/replays/'+case['id']+'.json'))
        g=read(source);digests[case['id']]=sha(source)
        f=g['frames'];b=case['ply'];view=case['side']
        prefix=read(ROOT/p['discovery']/case['id']/'prefix.json')
        assert [x['move'] for x in prefix]==[x['move'] for x in f[1:b+1]]
        expert=case['expert'];native=case['policy']['native']
        assert f[b+1]['move']==expert
        if expert==native:continue
        for defender,arms in data[case['id']].items():
            group=by_panel[defender];group['positions']+=1
            deltas=[]
            for i in (0,1):
                row=arms[expert][i];d=row['points']-arms[native][i]['points'];deltas.append(d)
                if len(f)<=b+3 or len(row['line'])<3:category='terminal'
                elif row['views']!=[f[k][view] for k in (b+1,b+2)]:category='differentViews'
                elif row['line'][2]==f[b+3]['move']:category='sameMove'
                else:category='differentMove'
                group[category]+=1
                details.append(dict(game=case['id'],side=view,ply=b,expert=expert,native=native,panel=defender,
                                    repeat=i,advantage=d,followup=category,
                                    nativeContinuation=row['line'][2:3],recordedContinuation=[f[b+3]['move']] if len(f)>b+3 else []))
            if deltas[0]*deltas[1]>0:group['bothFavorSame']+=1
            elif deltas[0]*deltas[1]<0:group['opposite']+=1
            else:group['oneOrBothTie']+=1
            # Select the expert only if better on the other independent run.
            for discover,holdout in ((0,1),(1,0)):
                if deltas[discover]>0:
                    group['apparentImprovements']+=1
                    group['discoveryPoints']+=deltas[discover]
                    group['heldOutPoints']+=deltas[holdout]
    assert all(v['positions']==36 and sum(v[k] for k in ('differentViews','terminal','sameMove','differentMove'))==72 for v in by_panel.values())
    out=ROOT/'results/local-historical-elite-action-repeatability-2026-11-19.json'
    report=dict(summary=by_panel,cases=details,publicReplays=digests,archive=sha(archive/'protocol.json'),
                independentWireAudit=sha(archive/'wire-review.json'),reviewer=sha(Path(__file__)))
    if out.exists():assert read(out)==report
    else:save(out,report)
    print(json.dumps(by_panel))

if __name__=='__main__':main()

