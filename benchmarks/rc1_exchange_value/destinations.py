"""Predict quiet landing squares in material-neutral games with only the mover's private view."""
from collections import Counter,defaultdict
from concurrent.futures import ProcessPoolExecutor
from hashlib import sha256
from pathlib import Path
import gzip,json,sys
import numpy as np
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
import chess,referee
from benchmarks.submission_composition.study import read,save,sha
from benchmarks.rc1_exchange_value.trades import material,UNITS,SIDES

ID="local-rc1-hidden-destinations-2026-11-19-v1"
PLAN=ROOT/"benchmarks/plans"/(ID+".json")
OUT=ROOT/"results"/ID

def order(*s):
    return sha256("|".join(map(str,(ID,*s))).encode()).hexdigest()

def get(path):
    with (gzip.open if path.suffix==".gz" else open)(path,"rt") as f:return json.load(f)

def inventory(p):
    rows=read(ROOT/p["input"]);used=set();groups=defaultdict(list)
    for r in rows:
        path=ROOT/r["path"];assert sha(path)==r["digest"]
        g=get(path);opening=" ".join(f["move"] for f in g["frames"][1:9])
        if r["panel"]=="top5":
            test=int(order("matchup",g["whitePlayerId"],g["blackPlayerId"]),16)%4==0
            groups["test" if test else "fit"].append(dict(r,opening=opening))
        else:
            used.add(opening);groups["linux"].append(dict(r,opening=opening))
    kept=list(groups["linux"])
    for stage,cap in (("test",250),("fit",600)):
        count=0
        for r in sorted(groups[stage],key=lambda r:order("roster",r["game"])):
            if r["opening"] in used:continue
            used.add(r["opening"]);kept.append(dict(r,panel=stage));count+=1
            if count==cap:break
    return kept

def features(view,side,origin,choices):
    b=chess.BaseBoard(None)
    for sq,p in enumerate(view):
        if p not in "-?":b.set_piece_at(sq,chess.Piece.from_symbol(p))
    mover=b.piece_at(origin);assert mover is not None and mover.color==side
    weights=(*UNITS[:6],12)
    former=b.attacks_mask(origin)&b.occupied_co[not side]
    b.remove_piece_at(origin);result=[]
    for dest in choices:
        assert view[dest]=="-"
        b.set_piece_at(dest,mover)
        new=b.attacks_mask(dest)&b.occupied_co[not side]&~former
        threat=max([0]+[1+weights[b.piece_type_at(q)]-weights[mover.piece_type] for q in chess.scan_forward(new)])/5.
        file,rank=chess.square_file(dest),chess.square_rank(dest)
        result.append([(7-abs(file-3.5)-abs(rank-3.5))/7,
                       (rank-chess.square_rank(origin))*(1 if side else -1)/7,
                       int(b.is_attacked_by(side,dest)),int(b.is_attacked_by(not side,dest)),threat])
        b.remove_piece_at(dest)
    return result

def selected(r):
    g=get(ROOT/r["path"]);b=referee.FowBoard();opts=defaultdict(list)
    for i,fr in enumerate(g["frames"][:-1][:100]):
        act=b.parse_uci(g["frames"][i+1]["move"]);side=SIDES[i%2]
        if i>=8 and abs(material(b))<=2 and b.piece_type_at(act.from_square) in (2,3,4,5) and not b.is_capture(act):
            options=sorted([m for m in referee.fow_moves(b) if m.from_square==act.from_square and not b.is_capture(m)],key=lambda m:m.uci())
            if len(options)>=2:
                view=fr[side];assert view==referee.observation(b,b.turn)
                choices=[m.uci() for m in options];squares=[m.to_square for m in options]
                x=features(view,b.turn,act.from_square,squares)
                opts[side].append(dict(ply=i,side=side,choices=choices,actual=choices.index(act.uci()),x=x))
        b.push(act)
    return [row for group in opts.values() for row in sorted(group,key=lambda m:order(r["game"],m["ply"]))[:8]]


def fit(data,width):
    # The only variable length is the number of legal destinations per piece.
    sizes=[len(r["x"]) for rows in data for r in rows]
    n=len(sizes);maxsize=max(sizes)
    x=np.zeros((n,maxsize,width));mask=np.zeros((n,maxsize),bool);truth=[];w=[];i=0
    for rows in data:
        for r in rows:
            k=len(r["x"]);mask[i,:k]=True;x[i,:k]=np.array(r["x"])[:,:width]
            truth.append(r["actual"]);w.append(1/len(rows));i+=1
    w=np.array(w);w/=w.sum();beta=np.zeros(width)
    for _ in range(50):
        z=x@beta;z[~mask]=-1.e9;z-=z.max(axis=1)[:,None]
        prob=np.exp(z);prob/=prob.sum(axis=1)[:,None]
        center=np.einsum("ij,ijk->ik",prob,x)
        grad=(center-x[np.arange(n),truth]).T@w+.01*beta
        if abs(grad).max()<1e-9:return beta
        dx=x-center[:,None,:]
        fisher=np.einsum("ij,ijk,ijl->kl",w[:,None]*prob,dx,dx,optimize=True)+np.eye(width)*.01
        beta-=np.linalg.solve(fisher,grad)
    raise RuntimeError("nonconverged destination fit")

def forecast(x,beta):
    z=np.asarray(x)[:,:len(beta)]@beta;p=np.exp(z-z.max())
    p=p/p.sum();assert np.isfinite(p).all() and abs(p.sum()-1)<1e-10
    return p.tolist()

def stationary(frames,i,src):
    prior=frames[i-1];last=frames[i]["move"];a=chess.parse_square(last[:2]);b=chess.parse_square(last[2:4])
    return src!=b and not(prior["board"][a].lower()=="k" and abs(a-b)==2 and src==(a+b)//2)

def push(board,move,reps):
    board.push(move);k=referee.position_key(board);reps[k]+=1;return k

def pop(board,k,reps):
    reps[k]-=1;board.pop()

def danger(b,move,reps,view,frames,i):
    actor=b.turn
    victor="0-1" if actor else "1-0"
    victim=UNITS[b.piece_type_at(move.from_square)]
    k=push(b,move,reps)
    try:
        if referee.outcome(b,reps):return []
        threats=[]
        for m in b.generate_pseudo_legal_moves(to_mask=chess.BB_SQUARES[move.to_square]):
            if view[m.from_square]!="?" or not stationary(frames,i,m.from_square):continue
            piece=b.piece_type_at(m.from_square)
            gain=victim+(UNITS[m.promotion]-1 if m.promotion else 0)
            replykey=push(b,m,reps)
            endpoint=referee.outcome(b,reps);secured=bool(endpoint and endpoint[0]==victor)
            if endpoint is None:
                secured=gain>=3
                for a in b.generate_pseudo_legal_moves(to_mask=chess.BB_SQUARES[m.to_square]):
                    # Pawn promotion gain and capturing piece revaluation enter the net balance.
                    if not b.is_capture(a):continue
                    counter=UNITS[m.promotion or piece]+(UNITS[a.promotion]-1 if a.promotion else 0)
                    endkey=push(b,a,reps);end=referee.outcome(b,reps);pop(b,endkey,reps)
                    if (end is not None and end[0]!=victor) or (end is None and gain-counter<3):
                        secured=False;break
            pop(b,replykey,reps)
            if secured:threats.append(m.uci())
        return sorted(threats)
    finally:pop(b,k,reps)

def labels(args):
    r,forecasts=args; targets={f["ply"]:f for f in forecasts};out=[]
    g=get(ROOT/r["path"]);b=referee.FowBoard();rep=Counter({referee.position_key(b):1})
    for i,frame in enumerate(g["frames"][:-1][:100]):
        if i in targets:
            row=targets[i];side=SIDES[i%2];assert frame[side]==referee.observation(b,b.turn)
            opts=[danger(b,b.parse_uci(a),rep,frame[side],g["frames"],i) for a in row["choices"]]
            hazard=np.array([bool(v) for v in opts],dtype=float)
            actual=row["choices"].index(g["frames"][i+1]["move"]);v=hazard[actual]
            signal={}
            for label in ("base","augmented"):
                prob=np.array(row[label]);q=float(prob@hazard)
                signal[label]=[float(-np.log(prob[actual])),float((q-v)**2),q]
            reply=g["frames"][i+2]["move"] if i+2<len(g["frames"]) else None
            out.append(dict(game=r["game"],ply=i,side=side,mixed=bool(0<hazard.sum()<len(hazard)),
                   actual=row["choices"][actual],actualDanger=bool(v),takers=opts[actual],taken=reply in opts[actual],
                   label=signal,panel=r["panel"] if r["panel"]=="test" else ("rc1" if side==r["side"] else "opponent"),
                   group=r["opening"] if r["panel"]=="test" else r["group"]))
        push(b,b.parse_uci(g["frames"][i+1]["move"]),rep)
    assert len(out)==len(targets);return out


def grade(rows,panel,seed):
    group=[r for r in rows if r["panel"]==panel];games=defaultdict(list)
    for r in group:games[r["game"]].append(r)
    clusters=defaultdict(list);avg=[]
    for game in games.values():
        values=[np.mean([r["label"][name][:2] for r in game],axis=0) for name in ("base","augmented")]
        avg.append(values);clusters[game[0]["group"]].append(values[1]-values[0])
    vals=list(clusters.values());sums=np.array([np.sum(v,axis=0) for v in vals]);sizes=np.array(list(map(len,vals)))
    rng=np.random.default_rng(seed);draw=rng.integers(len(vals),size=(5000,len(vals)));interval=sums[draw].sum(axis=1)/sizes[draw].sum(axis=1)[:,None]
    return dict(menus=len(group),games=len(games),clusters=len(clusters),mixed=sum(r["mixed"] for r in group),
                dangerChosen=sum(r["actualDanger"] for r in group),actuallyTaken=sum(r["taken"] for r in group),
                means=np.mean(avg,axis=0).tolist(),gain95=np.quantile(interval,[.025,.975],axis=0).T.tolist())

def main():
    p=read(PLAN);out=OUT;out.mkdir(exist_ok=False);save(out/"protocol.json",p);roster=inventory(p)
    save(out/"roster.json",roster)
    with ProcessPoolExecutor(6) as pool:data=list(pool.map(selected,roster,chunksize=4))
    fitdata=[ex for spec,ex in zip(roster,data) if spec["panel"]=="fit" and ex]
    models={name:fit(fitdata,n) for name,n in (("base",4),("augmented",5))}
    save(out/"model.json",dict(trainingGames=len(fitdata),trainingActions=sum(map(len,fitdata)),weights={k:v.tolist() for k,v in models.items()}))
    jobs=[]
    for spec,records in zip(roster,data):
        if spec["panel"]=="fit":continue
        fs=[dict(ply=r["ply"],choices=r["choices"],**{k:forecast(r["x"],v) for k,v in models.items()}) for r in records]
        jobs.append((spec,fs))
    save(out/"forecasts.json",jobs);save(out/"seal.json",dict(forecasts=sha(out/"forecasts.json"),model=sha(out/"model.json")))
    score(out,jobs)


def score(out,jobs):
    with ProcessPoolExecutor(6) as pool:scored=[r for rs in pool.map(labels,jobs,chunksize=4) for r in rs]
    save(out/"labels.json",scored)
    panels={k:grade(scored,k,21478421) for k in ("test","opponent","rc1")}
    passed=all(v["gain95"][0][1]<0 and v["means"][1][1]<v["means"][0][1] and v["mixed"]>=25 and v["clusters"]>=8
               for k,v in panels.items() if k!="rc1")
    save(out/"summary.json",dict(panels=panels,advance=passed))
    print(json.dumps(dict(panels=panels,advance=passed)))

if __name__=="__main__":main()
