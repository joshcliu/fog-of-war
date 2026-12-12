"""How often do many fresh search roots meet an opponent who demonstrably still has private uncertainty?"""
import gzip
import json
from collections import Counter
from pathlib import Path
from statistics import median
import sys
ROOT=Path(__file__).resolve().parents[2]

def trace(directory, side):
    with gzip.open(directory/(side+".jsonl.gz"),"rt") as f:
        return {r["decision"]:r for r in map(json.loads,f)}

def evaluate(dataset):
    totals=Counter();examples=[];eligible_games=set();marked_games=set();uncertainty=[]
    for i,game in enumerate(dataset["games"]):
        directory=ROOT/("results/sketch5-v6-"+game["cohort"]+"-2026-11-21-v1/match")/game["id"]
        sides=[trace(directory,s) for s in ("white","black")]
        for row in (r for r in dataset["rows"] if r["game"]==i and 15<=r["ply"]<=64 and abs(r["u"])<=.4):
            ply=row["ply"];s=(ply-1)%2;t=(ply+1)//2
            focal=sides[s].get(t);opponent=sides[1-s].get(t+s)
            if not focal or not opponent or focal["decisionSource"]!="search" or opponent["decisionSource"]!="search":continue
            assert focal["seq"]==t and opponent["seq"]==t+s
            totals["balancedPairedDecisions"]+=1;eligible_games.add(i)
            if opponent["positions"]<256:continue
            totals["opponentAtLeast256"]+=1
            if 2*focal["freshWorlds"]<focal["rootWorlds"] or not focal["rootWorlds"]:continue
            totals["atLeastHalfFresh"]+=1
            if focal["offPathWorlds"]!=0:continue
            totals["noOffPath"]+=1;marked_games.add(i);uncertainty.append(opponent["positions"])
            if len(examples)<15:
                examples.append(dict(game=game["id"],cohort=game["cohort"],ply=ply,move=focal["move"],fresh=focal["freshWorlds"],
                                     rootPaths=focal["rootWorlds"],offPath=focal["offPathWorlds"],opponentBoards=opponent["positions"]))
    return dict(totals=dict(totals),eligibleGames=len(eligible_games),markedGames=len(marked_games),
                medianOpponentBoards=median(uncertainty) if uncertainty else None,examples=examples)
if __name__=="__main__":
    data=json.loads(Path(sys.argv[1]).read_bytes());print(json.dumps(evaluate(data),indent=2))
