"""Freeze candidate-computation features from a v6 pre-allocation boundary."""
import argparse
import json
import math
from pathlib import Path


def encode(boundary):
    b=boundary["features"]
    rows=b["actions"]
    if len(rows)<2:
        return []
    if any(len(values)!=4 or not all(map(math.isfinite,values)) for values in rows.values()):
        raise ValueError("Invalid native boundary row")
    leader=min(rows,key=lambda m:(-rows[m][0],m))
    challenger=min((m for m in rows if m!=leader),key=lambda m:(-rows[m][1],m))
    mass=sum(row[0] for row in rows.values())
    if not math.isclose(mass,1,rel_tol=1e-6):
        raise ValueError("Incomplete native strategy")
    if any(row[0]<0 or row[2]<0 or row[3]<0 for row in rows.values()):
        raise ValueError("Invalid probability, selection count or variance estimate")
    total_visits=sum(row[2] for row in rows.values())
    entropy=-sum(row[0]*math.log(row[0]) for row in rows.values() if row[0]>0)
    mean_value=sum(row[0]*row[1] for row in rows.values())
    best_value=max(row[1] for row in rows.values())
    common=dict(legalMoves=len(rows),ownPreviousMoves=len(boundary["privateOwnMoves"]),
                clockSeconds=boundary["bank"],remainingLoopSeconds=b["loopRemaining"],
                policyEntropy=entropy,logTotalVisits=math.log1p(total_visits),
                leaderMass=rows[leader][0],challengerMass=rows[challenger][0],
                challengerValueGap=rows[challenger][1]-rows[leader][1])
    samples=[]
    for mode,move in (("leader",leader),("challenger",challenger)):
        probability,value,visits,variance=rows[move]
        features=dict(**common,targetIsLeader=int(mode=="leader"),targetMass=probability,
                      targetValueVsMean=value-mean_value,targetValueVsBest=value-best_value,
                      targetVisitShare=visits/max(1,total_visits),logTargetVisits=math.log1p(visits),
                      targetVisitVariance=variance)
        if not all(map(math.isfinite,features.values())):raise ValueError("Nonfinite model feature")
        samples.append(dict(allocation=mode,targetMove=move,features=features))
    return samples


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("boundaries",type=Path,nargs="+")
    args=parser.parse_args()
    for path in args.boundaries:
        for row in encode(json.loads(path.read_text())):
            print(json.dumps(dict(fixture=path.parent.name,**row)))
