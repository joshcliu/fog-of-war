"""Choose a frozen search scheduler from an opening visible to the acting player."""
from collections import Counter

OPPONENTS=("frozen","auxiliary","misty-opening")


def prediction(opening,side,model):
    distances=[]
    for item in model["examples"]:
        if item["side"]!=side:
            continue
        other=item["opening"]
        if len(opening["views"])!=len(other["views"]) or len(opening["moves"])!=len(other["moves"]):
            raise ValueError("opening transcript length mismatch")
        dist=sum(a!=b for left,right in zip(opening["views"],other["views"]) for a,b in zip(left,right))
        dist+=sum(a!=b for a,b in zip(opening["moves"],other["moves"]))
        distances.append((dist,item["op"]))
    distances.sort()
    radius=distances[4][0]
    votes=Counter(op for d,op in distances if d<=radius)
    probabilities={op:(votes[op]+1)/(sum(votes.values())+len(OPPONENTS)) for op in OPPONENTS}
    gain=sum(probabilities[op]*model["gains"][op] for op in OPPONENTS)
    return dict(probabilities=probabilities,route="tactical" if gain>1e-12 else "live",expectedGain=gain)
