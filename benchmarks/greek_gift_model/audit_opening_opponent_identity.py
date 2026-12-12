"""Does knowing the opponent name improve a private-history opening forecast on later games?"""
from collections import Counter, defaultdict
import json
from math import log
from statistics import mean

from benchmarks.greek_gift_model.audit_prepared_repertoire import ARCHIVE, META, ROOT, private_menus
from benchmarks.compute_slot import compute_slot


def audit():
    meta={r["id"]:r for r in json.loads(META.read_bytes())}
    games=sorted(json.loads(ARCHIVE.read_bytes()),key=lambda g:(meta[g["id"]]["createdAt"],g["id"]))
    cut=len(games)//2
    assert len(games)==508 and meta[games[cut-1]["id"]]["createdAt"]<meta[games[cut]["id"]]["createdAt"]
    seats=lambda g:meta[g["id"]]["black" if g["side"]=="white" else "white"]
    menus=private_menus(games)
    pooled,by_team=defaultdict(Counter),defaultdict(Counter)
    for game in games[:cut]:
        for move in game["rows"]:
            key,action=move["key"],move["action"]
            pooled[key][action]+=1
            by_team[key,seats(game)][action]+=1
    rows=[]
    for game in games[cut:]:
        for move in game["rows"]:
            turn,key,action=move["turn"],move["key"],move["action"]
            if turn<2 or key not in pooled:
                continue
            legal=sorted(menus[key])
            counts=pooled[key]
            # One uniform pseudo-observation prevents assigning zero probability to an unplayed legal move.
            base={m:(counts[m]+1/len(legal))/(counts.total()+1) for m in legal}
            team=by_team[key,seats(game)]
            # Give the pooled forecast the weight of eight observations, fixed for both colors and all turns.
            specific={m:(team[m]+8*base[m])/(team.total()+8) for m in legal}
            a,b=(max(legal,key=d.get) for d in (base,specific))
            rows.append(dict(id=game["id"],side=game["side"],turn=turn,team=seats(game),sameTeam=bool(team),
                             pooled=a==action,personalized=b==action,changed=a!=b,logGain=log(specific[action]/base[action])))
    def panel(rs):
        gs={r["id"] for r in rs}
        groups=defaultdict(list)
        for r in rs:groups[r["id"]].append(r["logGain"])
        return dict(games=len(gs),decisions=len(rs),opponents=len({r["team"] for r in rs}),withTeam=sum(r["sameTeam"] for r in rs),
                    pooledCorrect=sum(r["pooled"] for r in rs),withIdentityCorrect=sum(r["personalized"] for r in rs),
                    changed=sum(r["changed"] for r in rs),meanGameLogGain=mean(mean(v) for v in groups.values()))
    result=dict(version=30,trainGames=cut,testGames=len(games)-cut,firstTest=meta[games[cut]["id"]]["createdAt"],
        design="Chronological halves within v30. Predict only at complete private histories seen in training. Compare pooled counts with an opponent-specific count table shrunk toward that forecast with weight eight. Prediction diagnostic only.",
        panels={side+"-"+tag:panel([r for r in rows if r["side"]==side and lo<=r["turn"]<=hi])
                 for side in ("white","black") for lo,hi,tag in [(2,5,"2to5"),(6,8,"6to8")]})
    with (ROOT/"results/local-v7-opening-opponent-identity-2026-11-22-v1.json").open("x") as f:
        json.dump(result,f,indent=2)
        f.write("\n")
    return result


if __name__=="__main__":
    with compute_slot("v7-opening-opponent-identity-archive"):
        print(json.dumps(audit()))
