"""Only the referee sees a witness board. Each native worker sees its own private transcript."""
from contextlib import ExitStack
import gzip
import hashlib
import json
import os
from pathlib import Path
import random
import runpy
import subprocess
import sys

HERE=Path(__file__).resolve().parent
BASE=Path("/mnt/md0/jcliu/fow-arena-route")
LEGACY=BASE/"runs/rc13-clock-risk-live-forks-20261130-v1/legacy"
sys.path.insert(0,str(LEGACY))
import fork_lab as fork

P=json.loads((HERE/"protocol.json").read_text())
f=fork.family
fork.HERE=HERE
fork.ARENA=HERE
ORIGINAL=BASE/"runs/rc12c-white-belief-confirmation-20261201-v1/field/v10-rc19/games/stock-333-white.json.gz"

def sha(raw):
    return hashlib.sha256(raw).hexdigest()

def archive():
    raw=ORIGINAL.read_bytes()
    assert sha(raw)==P["originalGameSHA256"]
    return json.loads(gzip.decompress(raw))

def save(p,obj):
    fork.save(p,obj)

def build():
    src={"v10-rc19":BASE/"release/v10-rc19","v11-rc18":BASE/"runs/rc18-quiet-frontier-20261202-v1/v11-rc18"}
    (HERE/"release").mkdir()
    parity=BASE/"runs/rc13-castling-leaf-repair-20261130-v1"
    builds={}
    for name,source in src.items():
        assert sha(source.with_suffix(".zip").read_bytes())==P["packages"][name]
        (HERE/"release"/name).symlink_to(source,target_is_directory=True)
        pkg=fork.build(name)
        reports=[json.loads(subprocess.check_output([sys.executable,"-B",parity/"parity.py",x,parity/"parity"])) for x in (source,pkg)]
        if reports[0]!=reports[1]: raise RuntimeError(("fork parity",name))
        builds[name]=dict(brainSHA256=sha((pkg/"bin/brain").read_bytes()),fixture=reports[0])
    save(HERE/"build.json",builds)

def witnesses():
    return json.loads((HERE/"witnesses.json").read_text())["boards"]

def fen(b):
    return b.fen(en_passant="fen",promoted=True)

def collect_paths():
    replay=archive()
    captured=set()
    priors={}
    reaches={}
    for line in (HERE/"roots.tsv").read_text().splitlines():
        r=line.split("\t")
        if r[0]=="root":
            priors[r[1]]=(r[4],float(r[2]));reaches[r[1]]=float(r[3])
        elif r[0]=="reply" and r[2]=="c8d8":
            captured.add(r[1])
    assert len(priors)==14 and len(captured)==2
    witness_data=json.loads((HERE/"witnesses.json").read_text())
    model={row["fen"]:row for row in json.loads((HERE/"model-analysis.json").read_text())["boards"]}
    rows=witnesses()
    byfen={r["fen"]:r for r in rows}
    if len(rows)!=len(byfen) or not 12<=len(byfen)<=14: raise ValueError("Duplicate or missing witness")
    result=[]
    for ident,(target,prior) in priors.items():
        if ident in captured: continue
        row=byfen[target]
        moves=row["moves"]
        assert len(moves)==82
        game=f.Game(); observations=[[],[]]
        for i in range(83):
            assert game.frames[-1]["white"]==replay["frames"][i]["white"]
            assert f.referee.outcome(game.board,game.repetitions) is None
            for j,color in enumerate(f.COLORS): observations[j].append(game.frames[-1][color])
            if i==82: break
            if i%2==0: assert moves[i]==replay["frames"][i+1]["move"]
            assert f.commit(game,{"move":moves[i]}) is None
        assert fen(game.board)==target
        for move in P["moves"].values():
            assert f.referee.chess.Move.from_uci(move) in f.referee.fow_moves(game.board)
        copy=game.board.copy();copy.push_uci("d7d8")
        assert f.referee.chess.Move.from_uci("c8d8") not in f.referee.fow_moves(copy)
        digests=[sha("\n".join(views).encode()) for views in observations]
        assert digests==[witness_data["whiteViewsSHA256"],row["blackViewsSHA256"]]
        policy=model[target]["d7d8"]["positiveReplies"]
        predicted=bool(policy) and all(reply["terminal"] and reply["leaf"]>0.999 for reply in policy)
        black_views=[]
        for action in P["moves"].values():
            branch=game.board.copy();branch.push_uci(action)
            black_views.append(f.referee.observation(branch,False))
        assert (black_views[0]==black_views[1])==(int(ident) not in (13,14))
        result.append(dict(identicalBlackView=black_views[0]==black_views[1],modelPredictsImmediateWin=predicted,policyReplies=[v["move"] for v in policy],id=int(ident),fen=target,prior=prior,reach=reaches[ident],moves=moves,
            observationsSHA256=digests))
    assert len(result)==12 and abs(sum(x["prior"] for x in result)-.8661984911827805)<1e-9
    assert sum(r["modelPredictsImmediateWin"] for r in result)==7
    save(HERE/"panel.json",result)

def run_pair(ident,seed,fixture,dest):
    panel=json.loads((HERE/"panel.json").read_text())
    row=next(v for v in panel if v["id"]==ident)
    replay=archive()
    frows=replay["frames"]
    endpoint=4 if fixture else 82
    with ExitStack() as scope:
        agents=[fork.seat(n,c,seed+i*P["opponentSeedOffset"],4 if fixture else 0,scope)
                for i,(n,c) in enumerate(zip(("v11-rc18","v10-rc19"),f.COLORS))]
        g=f.Game();agreements=[0,0]
        for ply in range(endpoint+1):
            assert g.frames[-1]["white"]==frows[ply]["white"] and g.frames[-1]["clocks"]==frows[ply]["clocks"]
            assert f.referee.outcome(g.board,g.repetitions) is None
            side=g.seat
            prior_move=row["moves"][ply] if ply < endpoint else None
            agents[side].args.archive_feedback=prior_move
            decision,failure=f.decide(g,agents)
            if failure: raise RuntimeError(("private prefix failure",ply,failure))
            after=frows[ply+1]["clocks"]; before=frows[ply]["clocks"]
            assert after[1-side]==before[1-side] and 0<=after[side]-2<=before[side]+1e-6
            g.clocks[side]=after[side]-2
            if prior_move:
                agreements[side]+=prior_move==decision["move"]
                assert f.commit(g,decision,prior_move) is None
        for agent in agents:
            agent.args.archive_feedback=None
            if agent.context is None: raise RuntimeError("nonquiescent snapshot")
        post=frows[endpoint+1]["clocks"]
        if not fixture:
            assert g.seat==0 and fen(g.board)==row["fen"] and post==[75.644234,75.485486]
        moves=dict.fromkeys(P["moves"],frows[endpoint+1]["move"]) if fixture else P["moves"]
        order=list(moves)
        random.Random(f"{P['armOrderSeed']}/{ident}/{seed}").shuffle(order)
        save(dest/"origin.json",dict(id=ident,seed=seed,fen=fen(g.board),observationsSHA256=row["observationsSHA256"],
             clocksBefore=frows[endpoint]["clocks"],clocksAfter=post,prefixMoveAgreement=agreements,
             originalChoice=decision["move"],arms=moves,order=order,workersSeated=["v11-rc18","v10-rc19"]))
        outcomes={}; signatures=None; twins=[]
        for arm in order:
            tail=fork.continuation(g,agents,decision,moves[arm],post,2 if fixture else None)
            with gzip.open(dest/(arm+".json.gz"),"xt") as out:json.dump(tail,out,separators=(",",":"))
            if signatures is not None and signatures!=tail["signatures"]:raise ValueError("Snapshot mismatch")
            signatures=tail["signatures"]
            assert tail["clocks"]==post
            ending=tail["ending"]
            black_reply=tail["moves"][0] if tail["moves"] else None
            exposes=bool(len(tail["moves"])==1 and ending["result"]=="1-0" and ending["reason"]=="King capturable")
            outcomes[arm]=dict(ending=ending,blackReply=black_reply,blackLeavesKingCapturable=exposes,
                               remaining=tail["finalClocks"],pliesAfterForce=len(tail["moves"]))
            if fixture:twins.append((tail["moves"],ending))
        if fixture: assert twins[0]==twins[1] and len(twins[0][0])==2
        save(dest/"result.json",dict(id=ident,seed=seed,arms=outcomes,order=order,clocks=post,
             signaturesSHA256=sha(json.dumps(signatures).encode())))

if __name__=="__main__":
    task=sys.argv[1]
    if task=="validate":collect_paths()
    elif task=="build":build()
    else:
        assert runpy.run_path(str(HERE/"release/v11-rc18/thp_policy.py"))["configure"](allow_unsupported=False)["disabled"]
        run_pair(int(sys.argv[2]),int(sys.argv[3]),task=="fixture",Path(sys.argv[4]))
