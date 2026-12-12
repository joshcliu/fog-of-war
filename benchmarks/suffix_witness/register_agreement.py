"""Seal only the private acting stream for the first empty turn of each submitted-release game."""
from pathlib import Path
from datetime import datetime,timezone
import json
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
from benchmarks.compute_slot import compute_slot
from benchmarks.public_policy.private_stream import Stream
from benchmarks.submission_composition.study import read,save,sha

NAME="sketch5-recovery-agreement-2026-11-14-v1"
INPUT="results/local-recovery-agreement-2026-11-14-v1"
OLD="benchmarks/plans/sketch5-banked-recovery-2026-11-14-v1.json"
ORIGINS=("sketch5-recovery-confirmation-2026-11-13-v1","sketch5-private-danger-origins-2026-11-14-v1",
         "sketch5-promotion-edge-origins-2026-11-14-rc1","sketch5-slider-rays-origins-2026-11-14-rc1")


def identity(record):
    return (record["side"],tuple(record["observations"]),tuple(sorted(record["ownMoves"].items())))


def main():
    previous=read(ROOT/OLD)
    seen={identity(read(ROOT/x["private"])) for x in previous["cases"]}
    files=[OLD,"benchmarks/suffix_witness/agree_review.py","benchmarks/suffix_witness/register_agreement.py",
           "benchmarks/suffix_witness/agreement.py","benchmarks/suffix_witness/agreement_study.py",
           "benchmarks/private_reply_value/probe.py","benchmarks/belief_value/data.py","benchmarks/public_policy/private_stream.py"]
    pins={f:sha(ROOT/f) for f in files}
    pins.update({f:h for f,h in previous["hashes"].items() if f.endswith(".py")})
    remote={f:h for f,h in previous["remoteHashes"].items() if f.endswith(".so")}
    assert len(remote)==1
    cases=[]; counts={}
    for index,origin in enumerate(ORIGINS):
        planfile="benchmarks/plans/"+origin+".json"
        origin_plan=read(ROOT/planfile)
        pins[planfile]=sha(ROOT/planfile)
        if index:
            assert origin_plan["archiveSha256"]=="55b47361933f97323906b4242aed4f0ecff2d9b566791ee57a8a77670d2dc62d"
            games=[g for g in origin_plan["games"] if g["stage"]=="population"]
        else:
            assert origin_plan["opponent"]["root"].endswith("sketch5-fogitos-v5-release-2026-11-07-v1/relocated")
            games=origin_plan["confirmation"]
        counts[origin]=len(games)
        for g in games:
            d=ROOT/origin_plan["output"]/g["id"]/"game"
            metrics=d/("candidate.jsonl" if index else "opponent-metrics.jsonl")
            assert read(d/"audit.json")["passed"]
            assert read(metrics.with_suffix(".launch.json"))["candidate"]=="Fogitos v5 — combined correctness repair"
            rows=list(map(json.loads,metrics.read_text().splitlines()))
            row=next((r for r in rows if r["currentWorlds"]==0),None)
            if row is None:continue
            side="black" if rows[0]["ply"]%2 else "white"
            t=row["ply"]; frames=read(d/"replay.json")["frames"]; actor=Stream(side)
            own={}; legal=None
            for ply,frame in enumerate(frames[:t+1]):
                state=actor.observe(frame[side],frame["clocks"][int(side=="black")])
                if state is not None:
                    if ply==t:
                        legal=sorted(state["legal"]);break
                    action=frames[ply+1]["move"];actor.record(action);own[str(ply+1)]=action
            assert row["source"]=="emergency" and legal and row["move"]==min(legal)
            checkpoints=[r for r in rows if r["ply"]<t and r["snapshot"]["coverage"]=="exact" and 0<r["currentWorlds"]<=4096]
            cp,n=(checkpoints[-1]["ply"],checkpoints[-1]["currentWorlds"]) if checkpoints else (0,1)
            request=dict(side=side,observations=[f[side] for f in frames[:t+1]],ownMoves=own,legal=legal,
                         original=row["move"],clock=row["inputClockSeconds"],checkpointPly=cp,checkpointWorlds=n,
                         mode="finished" if row["enumerationComplete"] else "unfinished")
            ident=identity(request)
            if ident in seen:continue
            seen.add(ident)
            key=f"{index}-{g['id']}"; folder=ROOT/INPUT/key
            assert len([r for r in rows if r["ply"]<t and r["currentWorlds"]==0])==0
            follow=[]
            for j,later in enumerate(r for r in rows if t<r["ply"]<=t+6):
                k=t+2*j
                assert later["ply"]==k+2
                follow.append(dict(fromPly=k,views=[f[side] for f in frames[k:k+3]],own={str(k+1):frames[k+1]["move"]}))
            save(folder/"private.json",request);save(folder/"follow.json",follow)
            for f in folder.glob("*.json"):pins[str(f.relative_to(ROOT))]=sha(f)
            for f in (d/"replay.json",metrics,d/"audit.json",metrics.with_suffix(".launch.json")):
                remote[str(f.relative_to(ROOT))]=sha(f)
            cases.append(dict(id=key,cohort="historical-confirmation" if not index else "population",
                              seed=120512000+len(cases),private=INPUT+"/"+key+"/private.json",follow=INPUT+"/"+key+"/follow.json",
                              sourceReplay=str((d/"replay.json").relative_to(ROOT))))
    plan=dict(id=NAME,status="registered",registeredAt=datetime.now(timezone.utc).isoformat(),output="results/"+NAME,
              python=previous["python"],nativeBuild=previous["nativeBuild"],hashes=pins,remoteHashes=remote,cases=cases,
              originGames=counts,
              design="First genuine empty turn per submitted-binary game, excluding prior private histories and duplicates. Compare stopping at the first four/eight/sixteen/thirty-two-world snapshot whose two ancestry-disjoint groups (>=2 per group) agree on an unexposed unique move with at least half a pawn over the next equally safe move. Score all legal actions within the private root support using two capture-policy continuations. Full-bank comparison continues the identical cursor and uses the same score and reconstruction ceiling. Charge prefix rebuild, witness discovery, scoring and publication. If unsupported retain the ordinary legal emergency. Future private observations and actual board labels are opened only after sealing actions. Require >=2 meaningful early stops (at least 0.5 s saved after subtracting all tactical scoring overhead) per cohort, >=20% reduction in summed time on those stops in each cohort (conservative saved seconds divided by full charged seconds), no more than one lost two-turn persistence per cohort, and zero newly introduced one-ply exposures on actual boards compared with full-bank. Record baseline and both alternatives, no retries. These selected positions qualify the mechanism only; fresh full matches are necessary for strength.")
    save(ROOT/"benchmarks/plans"/(NAME+".json"),plan)
    print(counts,len(cases))

if __name__=="__main__":
    with compute_slot("register fresh exhaustion events without joining any outcomes"):
        main()
