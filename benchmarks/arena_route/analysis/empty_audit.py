import json,glob,sys,collections,statistics as st
T=collections.Counter(); firsts=[]; sizes_before=[]; ov=collections.Counter()
rows=[]
for run in sys.argv[1:]:
    for rowf in glob.glob(f'{run}/games/*.row.json'):
        row=json.load(open(rowf)); stem=f"{run}/metrics/{row['arm']}-{row['pair']:03d}-{row['color']}"
        info={}
        for who in ('candidate','opponent'):
            try: L=[json.loads(l) for l in open(f'{stem}.{who}.jsonl')]
            except FileNotFoundError: L=[]
            emp=[i for i,x in enumerate(L) if x.get('decisionSource')=='empty' or x.get('empty')]
            info[who]=dict(turns=len(L),empty=len(emp),first=emp[0] if emp else None,
                           maxpos=max([x.get('positions',0) for x in L] or [0]),
                           overflow=max([x.get('overflowUpdates',0) for x in L] or [0]),
                           approx=any(x.get('approximateBelief') for x in L),
                           pos_before=(L[emp[0]-1].get('positions') if emp and emp[0]>0 else None),
                           peak_before=max([x.get('beliefPeak',0) for x in L[:emp[0]]] or [0]) if emp else None,
                           deadline=sum(x.get('decisionSource') in ('deadline','searchDeadline') for x in L))
        rows.append((row,info))
n=len(rows); print('games',n)
for who,sign in (('opponent',1),('candidate',-1)):
    E=[(r,i) for r,i in rows if i[who]['empty']>0]; N=[(r,i) for r,i in rows if i[who]['empty']==0]
    pts=lambda S:(sum((r['points'] if who=='opponent' else 1-r['points']) for r,i in S)/max(len(S),1))
    print(f"\n{who} (v7{' stock' if who=='opponent' else ' variant'}) lost track of the position in {len(E)}/{n} games ({100*len(E)/n:.0f}%)")
    print(f"  other side's score when that happened: {100*pts(E):.0f}%   when it never happened: {100*pts(N):.0f}%")
    if E:
        f=[i[who]['first'] for r,i in E]; print(f"  first lost at own move: median {st.median(f)}, quartiles {st.quantiles(f,n=4) if len(f)>3 else f}")
        print(f"  share of its remaining turns played without a position: {100*sum(i[who]['empty'] for r,i in E)/sum(i[who]['turns']-i[who]['first'] for r,i in E):.0f}%")
        pb=[i[who]['pos_before'] for r,i in E if i[who]['pos_before'] is not None]; pk=[i[who]['peak_before'] for r,i in E if i[who]['peak_before']]
        print(f"  boards tracked on the turn before: median {st.median(pb) if pb else None}; peak boards earlier in those games: median {st.median(pk) if pk else None}, max {max(pk) if pk else None}")
        print(f"  games with overflow before/at loss: {sum(i[who]['overflow']>0 for r,i in E)}/{len(E)}; overflow in games that never lost track: {sum(i[who]['overflow']>0 for r,i in N)}/{len(N)}")
    mp=[i[who]['maxpos'] for r,i in rows]; print(f"  largest board count in a game: median {st.median(mp):.0f}, 90th pct {sorted(mp)[int(.9*len(mp))]}, max {max(mp)}")
