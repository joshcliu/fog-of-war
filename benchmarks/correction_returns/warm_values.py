"""Exploratory no-extra-search comparator on two closed panels."""
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.belief_value.data import read, save, sha
from benchmarks.compute_slot import compute_slot


def main():
    with compute_slot("warm-native-action-values"):
        history=ROOT/"benchmarks/plans/sketch5-opponent-portfolio-2026-11-14-v1.json"
        outcomes=ROOT/"results/sketch5-opponent-portfolio-2026-11-14-v1/comparison.json"
        families=read(history)["cases"]
        choices={c["index"]:c["searchValues"][c["actions"][1]] > c["searchValues"][c["actions"][0]] for c in families}
        previous=read(outcomes)
        points={}
        for opponent,records in previous["pointsByRepeat"].items():
            original=records["original"]
            gaps=[sum(r["gaps"][opponent][rep] for r in previous["panel"] if choices[r["case"]]) for rep in range(2)]
            points[opponent]=dict(original=original,selected=[a+b for a,b in zip(original,gaps)],gaps=gaps)
        root=ROOT/"results/sketch5-private-search-corrections-2026-11-14-v1"
        fresh=[]
        for r in read(root/"rows.json"):
            if r.get("reason")!="complete paired values":continue
            case=read(root/f"parent-{r['index']:03d}"/"opening.json")
            a,b=case["original"],case["alternative"]
            warm=case["originalValues"][b] > case["originalValues"][a]
            fresh.append(dict(parent=r["index"],warmHigher=warm,control=r["controlChanged"],teacher=r["changed"]))
        summary=dict(archivedFamilies=len(choices),archivedSwitches=sum(choices.values()),archivedPoints=points,
                     freshPaired=len(fresh),warmAlreadyFavored=sum(r["warmHigher"] and r["teacher"] for r in fresh),
                     teacherSwitches=sum(r["teacher"] for r in fresh),fresh=fresh,
                     design="Posthoc attribution control. Use the larger logged original native action value between the two eligible moves; ties keep the submitted move. No thresholds selected. No new strength games.",
                     hashes={str(p.relative_to(ROOT)):sha(p) for p in (history,outcomes,root/"rows.json",Path(__file__))})
        save(ROOT/"results/private-warm-action-value-2026-11-14.json",summary)
        print({k:v for k,v in summary.items() if k in ("archivedPoints","warmAlreadyFavored","teacherSwitches","archivedSwitches")})


if __name__=="__main__":
    main()
