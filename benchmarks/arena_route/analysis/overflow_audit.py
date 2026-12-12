import json,glob,sys,collections,statistics as st
G=collections.defaultdict(list); firsts=[]; samples=[]
for run in sys.argv[1:]:
    for rowf in glob.glob(f'{run}/games/*.row.json'):
        row=json.load(open(rowf)); stem=f"{run}/metrics/{row['arm']}-{row['pair']:03d}-{row['color']}"
        for who in ('candidate','opponent'):
            if who=='candidate' and row['arm'] not in ('off','flat1','cap1'): continue     # only plain v7 behaviour
            try: L=[json.loads(l) for l in open(f'{stem}.{who}.jsonl')]
            except FileNotFoundError: continue
            if not L: continue
            emp=[i for i,x in enumerate(L) if x.get('decisionSource')=='empty' or x.get('empty')]
            ovt=[i for i,x in enumerate(L) if x.get('overflowUpdates',0)>0]
            n_over=max(x.get('overflowUpdates',0) for x in L)
            own=(1-row['points']) if who=='opponent' else row['points']       # score of the side we are describing
            cat='lost track' if emp else ('overflowed 3+ times' if n_over>=3 else 'overflowed 1-2 times' if n_over else 'never overflowed')
            G[cat].append(own)
            if ovt:
                firsts.append(ovt[0]+1)
                # belief size on the turns after the first overflow
                after=[x.get('positions',0) for x in L[ovt[0]:ovt[0]+6]]
                samples.append(after[:1][0] if after else 0)
            G['_all'].append(own)
tot=len(G['_all'])
print('plain-v7 seats analysed:',tot)
for cat in ('never overflowed','overflowed 1-2 times','overflowed 3+ times','lost track'):
    v=G[cat]; print(f"  {cat:22s} {len(v):4d} seats ({100*len(v)/tot:4.1f}%)  that seat's own score {100*sum(v)/max(len(v),1):5.1f}%")
print('first overflow at own move: median',st.median(firsts),'quartiles',st.quantiles(firsts,n=4))
print('boards held right after first overflow: median',st.median(samples))
