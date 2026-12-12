"""Frozen public-game response probabilities usable on an opponent's simulated private view."""
from math import isclose


class CaptureRates:
    def __init__(self, model):
        counts = model["overall"]
        self.prior = (counts[1] + 1)/(sum(counts)+2)
        self.buckets = model["static"]

    def probability(self, ply, maximum, top_count, legal_count):
        share = top_count/legal_count
        key = f"{min(ply//24,3)}|{maximum}|{0 if share<.1 else 1 if share<.25 else 2}"
        reject,take = self.buckets.get(key,(0,0))
        return (take + 40*self.prior)/(reject+take+40)

    def distribution(self, ply, worth):
        maximum = max(worth.values())
        total = len(worth)
        top = sum(v==maximum for v in worth.values())
        if maximum==0 or top==total or ply<12:
            return dict.fromkeys(worth,1/total)
        if maximum>=32:
            probability=1.
        else:
            probability=self.probability(ply,maximum,top,total)
        mass={a: (probability/top if v==maximum else (1-probability)/(total-top)) for a,v in worth.items()}
        assert isclose(sum(mass.values()),1.,abs_tol=1e-10)
        return mass
