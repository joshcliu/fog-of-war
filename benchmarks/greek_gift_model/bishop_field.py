"""Isolate White's second-move bishop development on a single exact private history."""
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
import gzip
from hashlib import sha256
import json
from pathlib import Path
import random
from statistics import mean
import sys
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.greek_gift_model.opening_book import OpeningBook
from benchmarks.public_policy.private_stream import Stream
from benchmarks.v7_information_cost import sighting_field as field

bank,infra,jobs=field.bank,field.infra,field.jobs
save,read,digest=field.save,field.read,field.digest
TARGET="97d07896b472e3323d08bea6832b665af8f4e9ebc2165778a9891fb4d63b7c05"


class BishopOpening:
    def __init__(self, side, enabled):
        self.history=sha256(("white" if side=="w" else "black").encode())
        self.white=side=="w"
        self.enabled=enabled
        self.turn=0

    def propose(self, views, native, source):
        self.turn+=1
        for view in views:
            self.history.update(b"v"+view.encode("ascii"))
        key=self.history.hexdigest()
        eligible=self.white and self.turn==2 and key==TARGET and native=="c2c4" and source=="search"
        played="c1f4" if self.enabled and eligible else native
        self.history.update(b"m"+played.encode("ascii")+b"|")
        return played,dict(bishopKey=key,bishopEligible=eligible,bishopNative=native)


def supervisor():
    import inspect
    src=Path(jobs.player.__file__).read_text()
    src=bank.replace(src,"def play(args):","from hashlib import sha256\nTARGET="+repr(TARGET)+"\n"+inspect.getsource(BishopOpening)+"\ndef play(args):")
    src=bank.replace(src,"    brain=Worker(args,args.role,side)","    bishop=BishopOpening(side,os.environ.get('FOGITOS_BISHOP_SECOND')=='on')\n    brain=Worker(args,args.role,side)")
    src=bank.replace(src,"            actual='-' if prefix or not standby else choice","""            if seq<=2 and not prefix:
                choice,receipt=bishop.propose(views,choice,source)
                info.update(receipt)
            actual='-' if prefix or not standby else choice""")
    compile(src,"bishop-player.py","exec")
    return src


def private_contract():
    # Enumerate the legal Black replies after d4, with the independent course referee's views.
    ref=bank.matches.referee
    initial=ref.FowBoard()
    first=ref.observation(initial,True)
    initial.push_uci("d2d4")
    intermediate=ref.observation(initial,True)
    hits=[]
    count=0
    for response in initial.legal_moves:
        after=initial.copy()
        after.push(response)
        legal=[m.uci() for m in after.legal_moves]
        for enabled in (True,False):
            b=BishopOpening("w",enabled)
            assert b.propose([first],"d2d4","search")[0]=="d2d4"
            move,rec=b.propose([intermediate,ref.observation(after,True)],"c2c4","search")
            assert move in legal
            oracle=OpeningBook({},"white",0)
            oracle.observe([first]);oracle.commit("d2d4")
            key=oracle.observe([intermediate,ref.observation(after,True)])
            assert key==rec["bishopKey"]
            assert (move=="c1f4")==bool(enabled and key==TARGET)
            if enabled and key==TARGET:hits.append(response.uci())
        count+=1
    assert count==20 and hits==["d7d5"]
    return dict(legalReplies=count,enablingReplies=hits)


def launch(p,spec,focal,seed,log):
    if not focal:
        return infra.launch(p,spec,False,seed,log)
    argv=jobs.actor(p,log,seed,ROOT/p["frozenExperiment"]/"brain")
    argv[argv.index(str(Path(jobs.player.__file__)))]=str(ROOT/p["output"]/"bishop-player.py")
    argv.insert(1,"FOGITOS_BISHOP_SECOND="+("on" if spec["arm"]=="bishop" else "off"))
    return argv


def play(p,dest):
    base=bank.audit_game
    def audit(plan,folder,s,table):
        result=base(plan,folder,s,table)
        with gzip.open(folder/"replay.json.gz","rt") as f:
            frames=json.load(f)["frames"]
        turns=bank.traces(folder/"white.jsonl.gz") if (folder/"white.jsonl.gz").exists() else []
        key=OpeningBook({},"white",0)
        stream=Stream("white")
        eligible=changed=False
        keys=[]
        for i,t in enumerate(turns):
            if 2*i+1>=len(frames):break
            played=frames[2*i+1]["move"]
            assert played==t["move"]
            if i>=2:
                assert "bishopEligible" not in t
                continue
            views=[v["white"] for v in frames[max(0,2*i-1):2*i+1]]
            curr=key.observe(views)
            for view in views:
                obs=stream.observe(view,180.)
            assert t["bishopKey"]==curr and t["bishopNative"] in obs["legal"] and played in obs["legal"]
            can=i==1 and curr==TARGET and t["decisionSource"]=="search" and t["bishopNative"]=="c2c4"
            assert t["bishopEligible"]==can
            assert played==("c1f4" if can and s["arm"]=="bishop" else t["bishopNative"])
            if can:eligible=True
            if played!=t["bishopNative"]:changed=True
            keys.append(curr)
            key.commit(played)
            stream.record(played)
        return dict(result,bishopEligible=eligible,bishopChanged=changed,privateKeys=keys)
    with patch.object(field,"launch",launch),patch.object(bank,"audit_game",audit):
        field.play(p,dest)


def roster(p):
    return [s for s in infra.roster(p,"match") if s["color"]=="white"]


def summary(p,rows):
    specs={s["id"]:s for s in roster(p)}
    assert len(rows)==len(specs)==len({r["id"] for r in rows})
    pairs=defaultdict(dict)
    for r in rows:
        assert all(r[k]==v for k,v in specs[r["id"]].items())
        pairs[r["opponent"],r["seed"]][r["arm"]]=r
    panels={}
    paired={}
    for o in p["opponents"]:
        group=[v for (opponent,seed),v in sorted(pairs.items()) if opponent==o]
        assert len(group)==p["pairsPerOpponent"] and all(set(v)=={"ordinary","bishop"} for v in group)
        paired[o]=[v["bishop"]["points"]-v["ordinary"]["points"] for v in group]
        both=[v for v in group if all(r["bishopEligible"] for r in v.values())]
        panels[o]=dict(points={a:sum(v[a]["points"] for v in group) for a in p["arms"]},
            eligible={a:sum(v[a]["bishopEligible"] for v in group) for a in p["arms"]},
            matchedExposure=len(both),conditionalDifference=sum(v["bishop"]["points"]-v["ordinary"]["points"] for v in both),
            gain=mean(paired[o]))
    failures=[r["id"] for r in rows if r["forfeit"] or r["missingTrace"]]
    rng=random.Random(p["bootstrapSeed"])
    boots=sorted(mean(mean(rng.choices(a,k=len(a))) for a in paired.values()) for _ in range(10000))
    gain=mean(mean(a) for a in paired.values())
    qualifies=bool(not failures and all(q["matchedExposure"]>=12 and q["gain"]>=0 for q in panels.values())
                   and panels["v7"]["gain"]>0 and gain>=.05 and boots[249]>0)
    return dict(games=len(rows),panels=panels,failures=failures,pairedGain=gain,paired95=[boots[249],boots[9749]],
                qualifiesForReplication=qualifies)


def run(p,path):
    pins=p["hashes"]|p["remoteHashes"]
    assert bank.state()==1
    for f,h in pins.items():assert digest(ROOT/f)==h,f
    out=ROOT/p["output"]
    out.mkdir(exist_ok=False)
    save(out/"protocol.json",p)
    actor=out/"bishop-player.py"
    actor.write_text(supervisor())
    assert digest(actor)==p["supervisorSHA256"]
    contract=private_contract()
    folder=ROOT/".build"/p["id"]
    bank.unpack(ROOT/p["mistyArchive"],folder,pins[p["mistyArchive"]])
    adapter=folder/"benchmarks/misty_deadline_contract/adapter.py"
    adapter.write_text(bank.replace(adapter.read_text(),"        self.own=chosen\n",
                    '        row["decisionSource"]=row["source"]\n        self.own=chosen\n'))
    save(out/"build.json",dict(contract=contract,brain=pins[p["frozenExperiment"]+"/brain"],supervisor=digest(actor),v4Adapter=digest(adapter)))
    alloc=bank.shared.hardware(p["resources"],p["resources"]["maximumWorkers"])
    lanes=bank.shared.bounded.LANES=alloc["lanes"]
    save(out/"allocation.json",alloc)
    def qualify(i):
        dest=out/"qualification"/str(i)
        dest.mkdir(parents=True)
        r=bank.shared.bounded.run_logged([sys.executable,"-Bu",__file__,path,"--lane",dest],dest/"worker",i,timeout=120)
        assert r["returncode"]==0,(dest/"worker/stderr.txt").read_text()[-1500:]
        return True
    with ThreadPoolExecutor(max_workers=len(lanes)) as pool:
        save(out/"qualification.json",list(pool.map(qualify,range(len(lanes)))))
    (out/"slots").mkdir()
    for i in range(6):(out/"slots"/str(i)).touch()
    with patch.object(jobs,"__file__",__file__):
        rows=jobs.execute(p,path,"match",roster(p),lanes)
    for f,h in pins.items():assert digest(ROOT/f)==h,f
    assert digest(actor)==p["supervisorSHA256"]
    save(out/"result.json",summary(p,rows))


if __name__=="__main__":
    path=Path(sys.argv[1]).resolve()
    plan=read(path)
    if len(sys.argv)==2:
        with bank.compute_slot(plan["id"]):run(plan,path)
    elif sys.argv[2]=="--lane":
        from benchmarks.greek_gift_model.bishop_wire_check import check, check_override
        directory=Path(sys.argv[3])
        with patch.object(infra.isolated_bank_study,"ObservedStops",infra.PatientStops):
            infra.isolated_bank_study.lane_contract(directory)
        if directory.name in ("0","1"):
            save(directory/"acknowledgement.json",check_override(plan,directory,ROOT/plan["output"]/"bishop-player.py"))
            save(directory/"wire.json",check(plan,directory,ROOT/plan["output"]/"bishop-player.py",
                 ROOT/plan["frozenExperiment"]/"brain",plan["probeSeed"]+int(directory.name)))
    else:
        play(plan,Path(sys.argv[2]))
