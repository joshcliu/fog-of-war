"""Measure the robust-versus-uniform trade on archived frozen release decisions."""
from pathlib import Path
import hashlib
import json
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
from referee import FowBoard,fow_moves,observation
from benchmarks.checkpoint_rollouts.exact_defense import propose
from benchmarks.checkpoint_rollouts.escape_support import exposed
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read,save,sha

OUT=ROOT/"results/local-exact-small-defense-risk-trade"


def main():
    cases=[]
    labels=[]
    coverage={}
    for cohort,folder,pattern in (
            ("development","sketch5-king-escape-2026-11-14-rc1","population-auxiliary-114220005-white"),
            ("openings","sketch5-private-openings-2026-11-14-v1","population-*"),
            ("recovery","sketch5-recovery-confirmation-2026-11-13-v1","confirmation-*")):
        coverage[cohort]=dict(games=0,releaseSeats=0,decisions=0)
        for folder_game in sorted((ROOT/"results"/folder).glob(pattern+"/game")):
            coverage[cohort]["games"]+=1
            commands=read(folder_game/"commands.json")
            frames=read(folder_game/"replay.json")["frames"]
            for side,cmd in zip((True,False),commands):
                if cohort=="development":
                    if not side:
                        continue
                elif not any(a.endswith(("/package/launch.py","/relocated/launch.py")) for a in cmd):
                    continue
                metric=folder_game/Path(cmd[cmd.index("--metrics")+1]).name
                launch=read(metric.with_suffix(".launch.json"))
                if cohort!="development":
                    assert launch["candidate"]=="Fogitos v5 — combined correctness repair"
                coverage[cohort]["releaseSeats"]+=1
                rows={r["ply"]:r for r in map(json.loads,metric.read_text().splitlines()) if 1<=r["ply"]<=20}
                b=FowBoard()
                for i,frame in enumerate(frames[1:22]):
                    r=rows.get(i)
                    if r:
                        coverage[cohort]["decisions"]+=1
                        assert side==b.turn
                        view=frames[i]["white" if side else "black"]
                        action=(r.get("kingEscape") or {}).get("original",r["move"])
                        note=propose(dict(r,move=action),view,{m.uci() for m in fow_moves(b)},side,extra_world=True)
                        if note:
                            signature=json.dumps([side,view,sorted(set(r["roots"])),action])
                            cases.append(dict(cohort=cohort,game=folder_game.parent.name,side=side,ply=i,note=note,
                                              situation=hashlib.sha256(signature.encode()).hexdigest()))
                            labels.append(b.fen(en_passant="fen"))
                    b.push_uci(frame["move"])
    save(OUT/"choices.json",cases)
    for c,fen in zip(cases,labels,strict=True):
        b=FowBoard(fen)
        n=c["note"]
        c["releaseExposure"]=int(exposed(b,n["original"]))
        c["mixedExposure"]=sum(p for m,p in zip(n["moves"],n["probabilities"]) if exposed(b,m))
    for cohort,out in coverage.items():
        matched=[c for c in cases if c["cohort"]==cohort]
        groups={}
        for c in matched:
            groups.setdefault(c["situation"],[]).append(c["releaseExposure"]-c["mixedExposure"])
        out.update(opportunities=len(matched),situations=len(groups),releaseLoss=sum(c["releaseExposure"] for c in matched),
                   mixedLoss=sum(c["mixedExposure"] for c in matched),
                   equalSituationGain=sum(sum(v)/len(v) for v in groups.values())/len(groups) if groups else None)
    save(OUT/"audit.json",dict(coverage=coverage,cases=cases,privateChoiceSha256=sha(OUT/"choices.json")))
    print(json.dumps(coverage))


if __name__=="__main__":
    with compute_slot("small-belief defensive risk trade against historical actors"):
        main()
