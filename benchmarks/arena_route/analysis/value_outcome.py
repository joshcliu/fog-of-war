import json,sys,collections
# What a search value is worth: final points of the game by the candidate's search value on its turns (from own turn FROM on).
run,arms,start=sys.argv[1],sys.argv[2].split(","),int(sys.argv[3])
edges=[-1.01,-.75,-.6,-.45,-.3,-.15,0.,.15,.3,.6,1.01]
for arm in arms:
    rows=[json.loads(l) for l in open(run+"/rows.jsonl") if json.loads(l)["arm"]==arm]
    T=collections.defaultdict(lambda:[0,0.,0,0]); allv=[]
    for r in rows:
        f="%s/metrics/%s-%03d-%s.candidate.jsonl"%(run,arm,r["pair"],r["color"])
        try: ms=[json.loads(l) for l in open(f) if l.strip()]
        except FileNotFoundError: continue
        seen=set()
        for k,m in enumerate(ms):
            v=m.get("kingValueSearched")
            if v is None or k<start: continue
            allv.append(v)
            for i in range(len(edges)-1):
                if edges[i]<=v<edges[i+1]:
                    t=T[i]; t[0]+=1; t[1]+=r["points"]
                    if i not in seen: seen.add(i); t[2]+=1; t[3]+=r["points"]==.5
    allv.sort()
    print(run,arm,": own turns from",start,"on:",len(allv),"; median value %.2f, quartiles %.2f and %.2f"%(allv[len(allv)//2],allv[len(allv)//4],allv[3*len(allv)//4]))
    print("   value band        turns   final score   games touching the band (drawn)")
    for i in range(len(edges)-1):
        t=T[i]
        if t[0]: print("   %5.2f to %5.2f  %6d   %5.1f%%        %4d (%d)"%(max(edges[i],-1),min(edges[i+1],1),t[0],100*t[1]/t[0],t[2],t[3]))
