import json,collections,os,sys,statistics as st
run=sys.argv[1]; arms=sys.argv[2].split(","); who=sys.argv[3]
rows=[json.loads(l) for l in open(run+"/rows.jsonl")]
back=[1,2,3,4,6,8,12,16,24]
for arm in arms:
    want=1 if who=="opponent" else 0
    lost=[r for r in rows if r["arm"]==arm and r["points"]==want and r["reason"]=="King capturable"]
    vals={b:[] for b in back}; risks={b:[] for b in back}; first_bad=[]; lens=[]
    for r in lost:
        f="%s/metrics/%s-%03d-%s.%s.jsonl"%(run,arm,r["pair"],r["color"],who)
        if not os.path.exists(f): continue
        ms=[json.loads(l) for l in open(f) if l.strip()]
        ms=[m for m in ms if "kingValueSearched" in m]
        if len(ms)<3: continue
        lens.append(len(ms))
        for b in back:
            if len(ms)>=b:
                vals[b].append(ms[-b]["kingValueSearched"]); risks[b].append(ms[-b].get("kingRiskWhole",0))
        # how many own turns before the end the value last stood at -0.3 or better
        k=0
        for i in range(len(ms)-1,-1,-1):
            if ms[i]["kingValueSearched"]>=-.3: break
            k+=1
        first_bad.append(k)
    print(arm,": the",who,"lost its king in",len(lost),"games; median own turns",st.median(lens) if lens else None)
    print("   own turns before the end :  "+"  ".join("%5d"%b for b in back))
    print("   median search value      :  "+"  ".join("%5.2f"%st.median(vals[b]) if vals[b] else "    -" for b in back))
    print("   share valued -0.6 or less:  "+"  ".join("%4.0f%%"%(100*sum(v<=-.6 for v in vals[b])/len(vals[b])) if vals[b] else "    -" for b in back))
    print("   share valued -0.2 or more:  "+"  ".join("%4.0f%%"%(100*sum(v>=-.2 for v in vals[b])/len(vals[b])) if vals[b] else "    -" for b in back))
    print("   median own-move king risk:  "+"  ".join("%5.3f"%st.median(risks[b]) if risks[b] else "    -" for b in back))
    fb=sorted(first_bad); n=len(fb)
    if n: print("   own turns at the end spent below -0.3: median",fb[n//2],"; 1 or 2:",sum(x<=2 for x in fb),"; 3 to 5:",sum(3<=x<=5 for x in fb),"; 6 to 12:",sum(6<=x<=12 for x in fb),"; more:",sum(x>12 for x in fb))
