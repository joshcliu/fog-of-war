import json,sys,glob,os
base=sys.argv[1]
def load(run):
    p=f'{run}/rows.jsonl'
    return {r['id']:r for r in map(json.loads,open(p)) if not r.get('error')} if os.path.exists(p) else {}
B=load(base)
print(f"baseline {base}: {len(B)} positions, unsafe {100*sum(not r['safe'] for r in B.values())/max(len(B),1):.1f}%")
for run in sys.argv[2:]:
    R=load(run); ids=[i for i in R if i in B]
    if not ids: print(run,'no rows yet'); continue
    bu=sum(not B[i]['safe'] for i in ids); ru=sum(not R[i]['safe'] for i in ids)
    ov=[i for i in ids if R[i].get('metrics',{}).get('layerOverride')]
    ov_safe=sum(R[i]['safe'] for i in ov)
    saved=sum((not B[i]['safe']) and R[i]['safe'] for i in ids); broke=sum(B[i]['safe'] and not R[i]['safe'] for i in ids)
    risks=[R[i]['metrics'].get('ownRiskSearched') for i in ids if R[i].get('metrics',{}).get('ownRiskSearched') is not None]
    least=[R[i]['metrics'].get('ownRiskLeast') for i in ids if R[i].get('metrics',{}).get('ownRiskLeast') is not None]
    srt=sorted(risks)
    print(f"\n{run}: {len(ids)} common positions (all rows {len(R)})")
    print(f"  unsafe reply: plain v7 {100*bu/len(ids):.1f}%  ->  this variant {100*ru/len(ids):.1f}%   (plain unsafe -> safe here: {saved}; plain safe -> unsafe here: {broke})")
    print(f"  layer replaced the searched move in {len(ov)} positions; {ov_safe} of those replies were safe")
    if srt: print(f"  searched move's own-king share over all boards: median {srt[len(srt)//2]:.3f}, 25th {srt[len(srt)//4]:.3f}, 75th {srt[3*len(srt)//4]:.3f}; share of positions where some move had zero risk: {100*sum(x<=0 for x in least)/len(least):.0f}%")
    # calibration inside the test set: searched-move risk bucket vs how often the *searched* move was actually unsafe
    buckets={}
    for i in ids:
        m=R[i].get('metrics',{}); x=m.get('ownRiskSearched')
        if x is None: continue
        searched=m.get('layerSearchedMove') if m.get('layerOverride') else R[i]['choice']
        k='0' if x<=0 else '<1%' if x<.01 else '1-5%' if x<.05 else '5-20%' if x<.2 else '20%+'
        b=buckets.setdefault(k,[0,0]); b[0]+=1
        cases_safe=None
    print('  searched-move risk buckets (count):',{k:v[0] for k,v in buckets.items()})
