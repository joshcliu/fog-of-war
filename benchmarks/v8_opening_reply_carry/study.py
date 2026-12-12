"""Run and audit the two opening policies against submitted v7."""
from collections import Counter
import gzip
import json
from pathlib import Path
import random
import statistics
import sys
import tempfile
import time
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.v8_root_width import study as wide
from benchmarks.v8_opening_reply_carry.build import build
from benchmarks.v8_wide_white_sighting import storage_rerun as storage

field, grid = wide.field, wide.grid
MODES = ("ordinary", "prepared")


def roster(plan):
    return [dict(s,mode=m,id=s["id"].replace("challenger",m))
            for s in field.fixture(plan,"match") if s["arm"]=="challenger" for m in MODES]


def command(plan,spec,side,out,dest):
    args = wide.command(plan,spec,side,out,dest)
    if side == spec["color"]:
        args.insert(1,"FOGITOS_OPENING_CARRY="+spec["mode"])
    return args


def probe(plan,dest,spec):
    """Default-off parity, then three private decisions per seat and policy."""
    parity = field.jobs.probe(plan,dest,spec)
    side = "white" if spec["white"] else "black"
    seat = field.SIDES.index(side)
    data = {}
    for mode in MODES:
        folder = dest/mode
        folder.mkdir()
        argv = command(plan,dict(color=side,mode=mode,**{side+"Seed":spec["seed"]}),side,ROOT/plan["output"],folder)
        ref = field.ref
        board = ref.FowBoard()
        ctor = field.bank.shared.limited_bot(ref.Bot,ROOT/plan["output"]/"slots",1,folder/"startup.jsonl")
        bot = ctor(argv,spec["white"],180,2)
        own, replies = [], []
        bank = 180.
        try:
            bot.observe(ref.observation(board,spec["white"]),0)
            if seat:
                board.push_uci("d2d4")
                bot.observe(ref.observation(board,False),1)
            for index in range(3):
                move,elapsed = bot.move(bank)
                assert move in {m.uci() for m in ref.fow_moves(board)}
                bank += 2-elapsed
                own.append(move)
                board.push_uci(move)
                if index==2: break
                bot.observe(ref.observation(board,spec["white"]),len(board.move_stack))
                legal = sorted(m.uci() for m in ref.fow_moves(board))
                reply = next((m for m in ("g8f6","g1f3","d7d5","c2c4") if m in legal),legal[0])
                replies.append(reply)
                board.push_uci(reply)
                bot.observe(ref.observation(board,spec["white"]),len(board.move_stack))
            file=folder/(side+".jsonl")
            until=time.monotonic()+2
            while (not file.exists() or len(file.read_bytes().splitlines())<3) and time.monotonic()<until:
                time.sleep(.01)
        finally:
            bot.close()
        turns = [json.loads(l) for l in file.read_text().splitlines()]
        assert [t["move"] for t in turns]==own
        assert all(t["decisionSource"]=="search" and t["openingActive"] and t["openingAllowance"]==4 for t in turns)
        assert not turns[0]["priorViewPaths"]
        assert all(t["priorResponsePaths"]<=t["priorViewPaths"] for t in turns)
        assert all(set(t["priorDeepReplyMoves"].split())<=set(t["priorReplyMoves"].split()) for t in turns)
        assert any(t["priorViewPaths"] for t in turns[1:])
        if mode=="prepared":
            assert any(t.get("preparedNew",0)>0 for t in turns)
        else:
            assert all("preparedNew" not in t for t in turns)
        if spec["white"]:
            # White's initial board is unique. Every branch matching the actual reply
            # on turn two must give exactly the private sighting that the referee sent.
            b=ref.FowBoard()
            b.push_uci(own[0])
            observed={}
            for m in list(ref.fow_moves(b)):
                b.push(m)
                observed[m.uci()]=ref.observation(b,True)
                b.pop()
            assert all(observed[m]==observed[replies[0]] for m in turns[1]["priorReplyMoves"].split())
        data[mode]={"own":own,"replies":replies,"prepared":sum(t.get("preparedNew",0) for t in turns)}
    return dict(parity=parity,privateTrials=data)


def audit_game(plan,dest):
    grid.ready(plan,dest)
    with patch.object(field,"command",command):
        field.play(plan,dest)
    row = field.read(dest/"audited.json")
    side = row["color"]
    color_index = field.SIDES.index(side)
    with gzip.open(dest/"replay.json.gz","rt") as f:
        frames=json.load(f)["frames"]
    file=dest/(side+".jsonl.gz")
    turns={}
    if file.exists():
        with gzip.open(file,"rt") as f:
            turns={t["decision"]:t for t in map(json.loads,f)}
    missing=0
    counts=Counter()
    for n in range(1,12):
        ply=2*n-1+color_index
        if ply>len(frames): break
        # An opportunity exists when the opponent has replied, including a
        # timeout on our return turn. Exclude terminal opponent moves.
        accepted=ply<len(frames)
        returning=accepted or row["forfeit"]==side
        if not returning: break
        t=turns.get(n,{})
        if accepted and t: assert t["move"]==frames[ply]["move"]
        if n<=10 and accepted and 2*n>len(row["opening"]):
            start=frames[ply-1]["clocks"][color_index]
            counts["openingTurns"]+=1
            counts["clockSeconds"]+=start+plan["clock"][1]-frames[ply]["clocks"][color_index]
            if t.get("openingActive"):
                assert t["openingAllowance"]==4 and t["rootTarget"]==256
                counts.update(active=1,searchSeconds=t["openingSearchElapsed"],preparedNew=t.get("preparedNew",0),
                              coverageRefillTurns=int(t["requestedFresh"]>max(0,min(256,t["positions"])-(t["carriedWorlds"]-t["offPathWorlds"]))),
                              addedBoards=t["freshWorlds"],iterations=t["iterations"])
                if row["mode"]=="ordinary":
                    assert t["requestedFresh"]==max(0,min(256,t["positions"])-(t["carriedWorlds"]-t["offPathWorlds"]))
                    assert "preparedNew" not in t
        if n<2 or 2*(n-1)<=len(row["opening"]): continue
        counts["opportunities"]+=1
        if not t: missing+=1
        # Condition on an actually played previous own move, even on emergency.
        # If either decision missed search, the engine did not reuse a prepared response.
        previous=turns.get(n-1,{})
        if previous.get("decisionSource")!="search" or t.get("decisionSource")!="search": continue
        seen=set(t["priorReplyMoves"].split())
        deep=set(t["priorDeepReplyMoves"].split())
        assert deep<=seen and bool(deep)==bool(t["priorResponsePaths"]) and bool(seen)==bool(t["priorViewPaths"])
        reply=frames[ply-1]["move"]
        counts.update(viewHit=int(bool(seen)),responseHit=int(bool(deep)),actualMoveHit=int(reply in seen),
                      actualMoveDeep=int(reply in deep))
    row["openingAudit"]=dict(counts,missingReturnTelemetry=missing)
    field.save(dest/"audited.json",row)
    if row["forfeit"] and (row["plies"]==0 or "startup" in row["reason"].lower()):
        field.save(ROOT/plan["output"]/"startup-failures"/(row["id"]+".json"),row)


def execute(plan,path,stage,specs,lanes):
    out=ROOT/plan["output"]
    games=out/stage
    games.mkdir()
    scratch=Path(tempfile.mkdtemp(prefix=plan["id"]+"-",dir="/dev/shm"))
    assert scratch.stat().st_dev!=games.stat().st_dev
    random.Random(plan["probeSeed"]).shuffle(specs)
    field.save(out/(stage+"-roster.json"),specs)
    field.save(out/"storage.json",dict(live=str(scratch),archive=str(games)))
    minimum=plan["minimumArchiveMiB"]*1024**2
    def worker(spec,lane):
        storage.wait_for_space(games,minimum)
        storage.wait_for_space(scratch,1024**3)
        dest=scratch/spec["id"]
        dest.mkdir()
        field.save(dest/"spec.json",spec)
        try:
            rc=field.jobs.shared.bounded.run_logged([sys.executable,"-Bu",__file__,path,dest],dest/"worker",lane,timeout=3600)
            if rc["returncode"]:
                raise RuntimeError(spec["id"]+" "+(dest/"worker/stderr.txt").read_text()[-1200:])
            row=field.read(dest/"audited.json")
            assert "openingAudit" in row and all(row[k]==v for k,v in spec.items())
        finally:
            storage.publish_game(dest,games/spec["id"],minimum)
        return dict(ok=True,row=row)
    def publish(record):
        with (out/(stage+"-closed.jsonl")).open("a") as f:
            print(json.dumps(record),file=f)
    records=field.jobs.shared.schedule(specs,lanes,worker,publish)
    if len(records)!=len(specs) or not all(r["ok"] for r in records):
        field.save(out/"result.json",dict(status="infrastructure error",errors=[r for r in records if not r["ok"]]))
        raise RuntimeError("Incomplete cohort; see closed ledger")
    scratch.rmdir()
    return [r["row"] for r in records]


def summarize(plan,specs,rows):
    expected={s["id"]:s for s in specs}
    cells={(r["seed"],r["color"],r["mode"]):r for r in rows}
    assert len(cells)==len(expected)==len(rows)==400
    assert all(all(r[k]==v for k,v in expected[r["id"]].items()) for r in rows)
    seeds=sorted({r["seed"] for r in rows})
    strata=[[s for s in seeds if bool(cells[s,"white","prepared"]["opening"])==prescribed] for prescribed in (False,True)]
    assert list(map(len,strata))==[50,50]
    def intervals(values):
        rng=random.Random(plan["bootstrapSeed"])
        samples=sorted(sum(sum(rng.choices([values[s] for s in group],k=len(group))) for group in strata)/len(seeds)
                       for _ in range(20000))
        return [samples[499],samples[19499]]
    def rate(counts):
        return counts["responseHit"]/counts["opportunities"] if counts["opportunities"] else None
    scores={}
    hits={}
    report={}
    for mode in MODES:
        group=[r for r in rows if r["mode"]==mode]
        scores[mode]={s:statistics.mean(cells[s,c,mode]["points"] for c in field.SIDES) for s in seeds}
        counts=Counter()
        for r in group: counts.update(r["openingAudit"])
        hits[mode]={}
        for seed in seeds:
            pair=Counter()
            for c in field.SIDES: pair.update(cells[seed,c,mode]["openingAudit"])
            hits[mode][seed]=rate(pair)
        report[mode]=dict(points=sum(r["points"] for r in group),games=len(group),openingPaired95=intervals(scores[mode]),
            byColor={c:sum(r["points"] for r in group if r["color"]==c) for c in field.SIDES},
            byStart={k:sum(r["points"] for r in group if bool(r["opening"])==bool(i)) for i,k in enumerate(("natural","fourPly"))},
            wdl={k:sum(r["points"]==n for r in group) for k,n in (("W",1),("D",.5),("L",0))},
            forfeits=[r["id"] for r in group if r["forfeit"]],counts=dict(counts),responseRate=rate(counts))
    delta={s:scores["prepared"][s]-scores["ordinary"][s] for s in seeds}
    ci=intervals(delta)
    hit_delta=None
    if all(hits[m][s] is not None for m in MODES for s in seeds):
        values={s:hits["prepared"][s]-hits["ordinary"][s] for s in seeds}
        hit_delta=dict(mean=statistics.mean(values.values()),paired95=intervals(values))
    qc=all(not report[m]["forfeits"] and not report[m]["counts"].get("missingReturnTelemetry",0) for m in MODES)
    return dict(arms=report,pointShareGain=statistics.mean(delta.values()),paired95=ci,replyRateGain=hit_delta,
        nominateForReplication=bool(qc and report["prepared"]["points"]>=120 and ci[0]>0 and hit_delta and hit_delta["mean"]>0
                                    and report["prepared"]["counts"].get("coverageRefillTurns",0) and report["prepared"]["counts"].get("preparedNew",0)))


if __name__=="__main__":
    path=Path(sys.argv[1]).resolve()
    plan=field.read(path)
    limited=field.bank.shared.limited_bot
    with patch.object(field.bank.shared,"limited_bot",lambda parent,d,n,log:limited(parent,d,1,log)):
        if len(sys.argv)==2:
            with (field.bank.compute_slot(plan["id"]),patch.object(field.jobs,"execute",execute),
                  patch.object(field.jobs,"probe",probe),patch.multiple(grid,build=build,roster=roster,summarize=summarize,__file__=__file__)):
                grid.run(plan,path)
        elif sys.argv[2]=="--lane":
            with patch.object(field.prior.isolated_bank_study,"ObservedStops",field.prior.PatientStops):
                field.prior.isolated_bank_study.lane_contract(Path(sys.argv[3]))
        else:
            if len(list((ROOT/plan["output"]/"startup-failures").iterdir()))>=plan["startupFailureHold"]:
                raise RuntimeError("Repeated startup failure; fixture unplayed")
            audit_game(plan,Path(sys.argv[2]))
