import json,glob,sys,collections,statistics as st
F=[];N=[]
for run in sys.argv[1:]:
    for rowf in glob.glob(f'{run}/games/*.row.json'):
        row=json.load(open(rowf))
        try: mets=[json.loads(l) for l in open(f"{run}/metrics/{row['arm']}-{row['pair']:03d}-{row['color']}.candidate.jsonl")]
        except FileNotFoundError: continue
        white=row['color']=='white'; plies=row['plies']
        cand_lost=(row['points']==0 and row['reason']=='King capturable'); last_is_ours=((plies-1)%2==0)==white
        for i,m in enumerate(mets):
            x=m.get('ownRiskSearched')
            if x is None or m.get('attackOverride') or m.get('layerOverride'): continue
            ply=2*i+(0 if white else 1)
            rec=(x,m.get('ownRiskLeast',0),m.get('ownRiskSafeMoves',0),m.get('legalMoves',0),ply,m.get('positions',0))
            (F if (cand_lost and last_is_ours and ply==plies-1) else N).append(rec)
print('fatal turns',len(F),'other turns',len(N))
gap=[a-b for a,b,*_ in F]
print('fatal turns: searched share median %.3f; least-risk move share median %.3f; reduction available median %.3f'%(st.median([f[0] for f in F]),st.median([f[1] for f in F]),st.median(gap)))
for lo,hi in ((0,.02),(.02,.05),(.05,.1),(.1,1.01)):
    S=[f for f in F if lo<=f[0]-f[1]<hi]; print(f"   risk reduction available {lo:.2f}-{hi:.2f}: {len(S)} fatal turns ({100*len(S)/len(F):.0f}%)")
print('fatal turns where the least-risk move had under 1%% risk: %d of %d'%(sum(f[1]<.01 for f in F),len(F)))
print('fatal turn ply: median',st.median([f[4] for f in F]),' boards tracked median',st.median([f[5] for f in F]))
H=[n for n in N if n[0]>=.05]
print(f"non-fatal turns with searched share >=5%: {len(H)} ({100*len(H)/len(N):.1f}% of turns); there the least-risk share median {st.median([h[1] for h in H]):.3f}, reduction median {st.median([h[0]-h[1] for h in H]):.3f}")
