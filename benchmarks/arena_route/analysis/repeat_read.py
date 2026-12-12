import json,glob,sys,collections,statistics as st
run=sys.argv[1]
rows=[json.loads(l) for l in open(run+"/rows.jsonl")]
by=collections.defaultdict(list)
for r in rows: by[r["arm"]].append(r)
for arm,games in sorted(by.items()):
    turns=asked=avoided=failed=noopen=0; cost=[]; per_game=[]; stage=collections.Counter(); plies=[]
    for r in games:
        f="%s/metrics/%s-%03d-%s.candidate.jsonl"%(run,arm,r["pair"],r["color"])
        try: ms=[json.loads(l) for l in open(f) if l.strip()]
        except FileNotFoundError: continue
        g=0
        for k,m in enumerate(ms):
            turns+=1
            if "repeatOpen" in m:
                asked+=1; noopen+= m["repeatOpen"]==0
            if m.get("repeatAvoided"):
                avoided+=1; g+=1; cost.append(m.get("repeatCost",0)); stage["1-20" if k<20 else "21-40" if k<40 else "41-60" if k<60 else "61+"]+=1
            failed+=bool(m.get("repeatFailed"))
        per_game.append(g); plies.append(r["plies"])
    n=len(games); d=sum(1 for r in games if r["points"]==.5)
    reasons=collections.Counter(r["reason"] for r in games if r["points"]==.5)
    print(arm,": games",n,"drawn",d,dict(reasons),"; median plies",st.median(plies) if plies else None)
    print("   own turns",turns,"; rule asked (repeat due, not clearly worse, scan done)",asked,"; replaced",avoided,"= %.2f a game"%(avoided/max(1,n)),"; no move qualified",noopen,"; failures",failed)
    if cost: print("   games with a replacement",sum(1 for g in per_game if g),"; value given up: mean %.3f, median %.3f, largest %.3f"%(sum(cost)/len(cost),st.median(cost),max(cost)),"; by own turn",dict(stage))
