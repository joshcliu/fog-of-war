"""Count indistinguishable White transcripts in frozen top-team archives."""
from collections import Counter,defaultdict
import json
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
from referee import FowBoard,fow_moves,observation
from benchmarks.compute_slot import compute_slot
from benchmarks.checkpoint_rollouts.escape_support import exposed
from benchmarks.opponent_portfolio.rollout_opponent import RolloutOpponent
from benchmarks.submission_composition.study import read,save,sha


def main():
    prefix=["e2e4","d7d5","e4d5","d8d5","d2d4"]
    base=FowBoard()
    for m in prefix:
        base.push_uci(m)
    alt=base.copy(stack=False)
    alt.push_uci("d5a5")
    view=observation(alt,True)
    model=ROOT/"results/sketch5-public-prior-foundation-2026-11-12-v2/current-95110001.json"
    raw=RolloutOpponent(model).probabilities(observation(base,False),sorted(m.uci() for m in fow_moves(base)),False,5)
    worlds={}
    for m in fow_moves(base):
        b=base.copy(stack=False)
        b.push(m)
        if observation(b,True)==view:
            worlds[m.uci()]=dict(raw=raw[m.uci()],be3=exposed(b,"c1e3"),nc3=exposed(b,"b1c3"))
    assert len(worlds)==8
    mass=sum(v["raw"] for v in worlds.values())
    for r in worlds.values():
        r["conditionalProbability"]=r["raw"]/mass
    seen=set()
    counts=Counter()
    games=[]
    pins={}
    for manifest in sorted((ROOT/"data").glob("public-top20-*/manifest.json")):
        pins[str(manifest.relative_to(ROOT))]=sha(manifest)
        for game in read(manifest)["games"]:
            if game["id"] in seen:
                continue
            path=ROOT/game["path"]
            assert sha(path)==game["sha256"]
            replay=read(path)
            seen.add(game["id"])
            fs=replay["frames"]
            n=0
            for i,a in enumerate(prefix,1):
                if len(fs)<=i or fs[i]["move"]!=a:
                    break
                n+=1
                counts[str(n)]+=1
            if n==5 and len(fs)>6 and fs[6]["move"] in worlds:
                # The full move prefix agrees through ply five so all earlier
                # White observations also agree; only ply six needs checking here.
                assert fs[6]["white"]==view
                games.append(dict(id=game["id"],move=fs[6]["move"],opponent=replay["blackPlayerId"],
                                  version=replay["blackVersion"]))
    by_team=defaultdict(Counter)
    for g in games:
        by_team[g["opponent"]][g["move"]]+=1
    stats=dict(games=len(seen),prefixCounts=counts,qualified=len(games),opponents=len(by_team))
    cross=[]
    if len(games)>=20 and len(by_team)>=5:
        for team,held in by_team.items():
            training=Counter(g["move"] for g in games if g["opponent"]!=team)
            cost=lambda action,sum_by:sum(v*worlds[m][action] for m,v in sum_by.items())
            chosen=min(("be3","nc3"),key=lambda a:cost(a,training))
            cross.append(dict(team=team,chosen=chosen,base=cost("be3",held),selected=cost(chosen,held)))
    save(ROOT/"results/hidden-queen-opening-evidence.json",dict(summary=stats,worlds=worlds,moves=games,
        byTeam=by_team,qualification=cross,modelSha256=sha(model),manifests=pins))
    print(json.dumps(dict(summary=stats,modelRisk={a:sum(s["conditionalProbability"]*s[a] for s in worlds.values()) for a in ("be3","nc3")})))


if __name__=="__main__":
    with compute_slot("audit exact hidden opening against cached top twenty games"):
        main()
