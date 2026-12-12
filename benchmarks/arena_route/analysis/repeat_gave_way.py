import json,sys,collections,statistics as st
run,arm,need=sys.argv[1],sys.argv[2],float(sys.argv[3])
rows=[json.loads(l) for l in open(run+"/rows.jsonl") if json.loads(l)["arm"]==arm]
why=collections.Counter(); vals=[]; drawn_last=collections.Counter(); dv=[]
for r in rows:
    f="%s/metrics/%s-%03d-%s.candidate.jsonl"%(run,arm,r["pair"],r["color"])
    try: ms=[json.loads(l) for l in open(f) if l.strip()]
    except FileNotFoundError: continue
    last=None
    for m in ms:
        if m.get("repeatSeen",0)>=need:
            v=m.get("kingValueSearched")
            if m.get("repeatAvoided"): k="replaced"
            elif "repeatOpen" in m: k="no move qualified"
            elif v is not None and v<-.15: k="value below the floor"
            else: k="other (no time, single move, no value)"
            why[k]+=1; last=(k,v)
            if k=="value below the floor": vals.append(v)
    if r["reason"]=="Threefold repetition":
        drawn_last[last[0] if last else "never due"]+=1
        if last and last[1] is not None: dv.append(last[1])
print(run,arm,"turns on which the chosen move would repeat our placement:",dict(why))
if vals:
    vals.sort(); n=len(vals)
    print("   search value where the floor stopped the rule: median %.2f; above -0.3: %d, -0.3 to -0.6: %d, below -0.6: %d"%(vals[n//2],sum(v>=-.3 for v in vals),sum(-.6<=v<-.3 for v in vals),sum(v<-.6 for v in vals)))
print("   games drawn by repetition, by what the rule did on the last such turn:",dict(drawn_last))
if dv:
    dv.sort(); print("   search value on that turn: median %.2f, quartiles %.2f and %.2f"%(dv[len(dv)//2],dv[len(dv)//4],dv[3*len(dv)//4]))
