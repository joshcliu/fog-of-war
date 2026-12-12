"""On the same held-out opportunities, compare private history to knowing only move number."""
from collections import Counter, defaultdict
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.private_openings.study import decisions, load_games, qualify
from benchmarks.submission_composition.study import read, save
from benchmarks.compute_slot import compute_slot


def main():
    diagnostic = ROOT / "results/local-private-opening-policy-2026-11-14-v2"
    split = read(diagnostic / "split.json")
    plan = read(ROOT / "benchmarks/plans/local-private-opening-policy-2026-11-14-v2.json")
    source = load_games(plan)
    n = len(split["train"])
    assert [r[1] for r in source[:n]] == split["train"] and [r[1] for r in source[n:]] == split["test"]
    inside = defaultdict(lambda:defaultdict(Counter))
    outside = defaultdict(lambda:defaultdict(Counter))
    for _,_,_,teams,frames in source[:n]:
        for side,team in teams.items():
            for ply,key,_,move,_,_ in decisions(frames,side):
                inside[key][team][move] += 1
                outside[ply][team][move] += 1
    def unconditional(voters, exclude):
        votes = Counter()
        for team,hist in voters.items():
            if team != exclude and hist.total() >= 3:
                for move, count in hist.items():
                    votes[move] += count / hist.total()
        return [move for move,_ in sorted(votes.items(), key=lambda kv:(-kv[1],kv[0]))]

    rows = defaultdict(Counter)
    for _,_,_,teams,frames in source[n:]:
        for side,team in teams.items():
            for ply,key,legal,actual,_,_ in decisions(frames,side):
                if ply < 2:
                    continue
                entry = qualify(inside.get(key,{}), exclude=team)
                if not entry:
                    continue
                blind = next((m for m in unconditional(outside[ply],team) if m in legal),None)
                tally = rows[team]
                tally["hits"] += 1
                tally["private"] += int(entry["move"] == actual)
                tally["blind"] += int(blind == actual)
                tally["different"] += int(blind != entry["move"])
    assert sum(r["hits"] for r in rows.values())==1162
    score = {key:sum(r[key]/r["hits"] for r in rows.values())/len(rows) for key in ("private","blind")}
    save(diagnostic/"context-comparison.json", dict(teams=rows, equalTeamAgreement=score, hits=1162,
         differentChoices=sum(r["different"] for r in rows.values()),
         purpose="Posthoc diagnostic only. Same admitted later-turn positions and leave-one-team-out votes. Baseline ranks by ply with legal-move masking, without using the private history for votes."))
    print(score, "different choices", sum(r["different"] for r in rows.values()))


if __name__ == "__main__":
    with compute_slot("private opening versus move-number prior"):
        main()
