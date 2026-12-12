import json,collections,os,sys
run=sys.argv[1]; arms=sys.argv[2].split(","); who=sys.argv[3]   # who: opponent or candidate (the side whose lost kings are read)
rows=[json.loads(l) for l in open(run+"/rows.jsonl")]
def band(x): return "<1%" if x<.01 else "1-5%" if x<.05 else "5-15%" if x<.15 else "15-40%" if x<.4 else ">=40%"
order=["<1%","1-5%","5-15%","15-40%",">=40%"]
for arm in arms:
    want=1 if who=="opponent" else 0
    lost=[r for r in rows if r["arm"]==arm and r["points"]==want and r["reason"]=="King capturable"]
    own=collections.Counter(); least=collections.Counter(); n=0; val=collections.Counter(); avoid=0; turns=0; risky=0; avoid_live=0
    for r in lost:
        f="%s/metrics/%s-%03d-%s.%s.jsonl"%(run,arm,r["pair"],r["color"],who)
        if not os.path.exists(f): continue
        ms=[json.loads(l) for l in open(f) if l.strip()]
        ms=[m for m in ms if "kingRiskWhole" in m]
        if not ms: continue
        m=ms[-1]; n+=1
        own[band(m["kingRiskWhole"])]+=1; least[band(m.get("kingRiskLeast",0))]+=1
        v=m.get("kingValueSearched",0); val["lost(<-.6)" if v<-.6 else "worse" if v<-.2 else "level" if v<.2 else "better"]+=1
        a=m["kingRiskWhole"]>=.02 and m.get("kingRiskLeast",0)<m["kingRiskWhole"]/3
        avoid+=a; avoid_live+= a and v>=-.6
        turns+=len(ms); risky+=sum(1 for x in ms if x["kingRiskWhole"]>=.02)
    games=sum(1 for r in rows if r["arm"]==arm)
    print(arm,": the",who,"lost its king in",len(lost),"of",games,"games; last decision read in",n)
    print("   risk it gave its fatal move:",[(b,own[b]) for b in order])
    print("   least risk on offer        :",[(b,least[b]) for b in order])
    print("   search value then:",dict(val))
    print("   fatal move at 2% or more with a move at under a third of it:",avoid,"; of them not valued lost:",avoid_live)
    print("   all its turns in those games:",turns,"; chosen move at 2% or more:",risky)
