"""Test the fast-reply prediction of preparing continuations during 1.d4."""
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path
from statistics import median
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.greek_gift_model.qualify_opening import OUT, compute_slot, read, save
from benchmarks.greek_gift_model.collect_month import OUT as ARCHIVE


def charged(frames, ply):
    return frames[ply-1]["clocks"][0] + 2 - frames[ply]["clocks"][0]


def describe(rows):
    if not rows:
        return {"games": 0}
    times = [row["secondSeconds"] for row in rows]
    return dict(games=len(rows), teams=len({r["opponent"] for r in rows}),
                medianSeconds=median(times), firstMedianSeconds=median(r["firstSeconds"] for r in rows),
                subsecond=sum(s < 1 for s in times), rangeSeconds=[min(times),max(times)],
                answers=Counter(r["answer"] for r in rows))


def main():
    selection = {r["id"]: r for r in read(ARCHIVE/"selection.json")}
    previous = Counter()
    rows = []
    unavailable = Counter()
    for ref in read(ARCHIVE/"manifest.json")["games"]:
        meta = selection[ref["id"]]
        if meta["white"] != "Greek Gift" or meta["whiteVersion"] not in (25, 27, 28, 29, 30):
            continue
        raw = (ROOT/ref["path"]).read_bytes()
        assert sha256(raw).hexdigest() == ref["sha256"]
        game = json.loads(raw)
        assert game["id"] == ref["id"] and game["timeControl"] == {"baseSeconds":180,"incrementSeconds":2}
        f = game["frames"]
        if len(f) < 2 or f[1]["move"] != "d2d4":
            unavailable["absentD4-v"+str(meta["whiteVersion"])] += 1
            continue
        if len(f) < 4:
            unavailable["noSecondMove-v"+str(meta["whiteVersion"])] += 1
            continue
        # After our fixed d4, these two White views determine the visible response.
        branch = sha256((f[1]["white"]+"|"+f[2]["white"]).encode()).hexdigest()
        if meta["whiteVersion"] < 30:
            previous[branch] += 1
        else:
            first, second = charged(f, 1), charged(f, 3)
            assert first >= 0 and second >= 0
            rows.append(dict(id=game["id"], opponent=game["black"], firstSeconds=first,
                             secondSeconds=second, branch=branch, changedView=f[1]["white"]!=f[2]["white"],
                             answer=f[3]["move"], actualBlackReply=f[2]["move"]))
    top = previous.most_common(1)[0][0]
    groups = defaultdict(list)
    for row in rows:
        groups[row["branch"]].append(row)
    summary = dict(all=describe(rows), mostFrequentEarlierView=describe(groups[top]),
                   otherViews=describe([r for r in rows if r["branch"] != top]))
    for branch, group in groups.items():
        assert len({r["changedView"] for r in group}) == 1
    result = dict(question="After Greek Gift v30 plays 1.d4, does it reply quickly on the White view most often reached in earlier versions?",
                  measure="Use all completed White second moves after d4 at 180+2. Rank the private observations using only v25/v27/v28/v29. Report elapsed arena clock including the increment and the count under one second. The opponent's true move is used only to describe which different actions looked identical to White.",
                  trainingGames=previous.total(), mostFrequentEarlierView=top, unavailable=unavailable,
                  summary=summary, branches={k:dict(earlierGames=previous[k], changedView=g[0]["changedView"],
                    blackMoves=Counter(r["actualBlackReply"] for r in g), **describe(g)) for k,g in groups.items()},
                  games=rows)
    save(OUT/"d4-reply-times.json",result)
    print(summary)
    for k,g in result["branches"].items():
        print(g["changedView"],g["earlierGames"],g["games"],g["medianSeconds"],g["subsecond"],len(g["blackMoves"]))


if __name__ == "__main__":
    with compute_slot("Measure next-turn latency on frequent and rare private replies to d4"):
        main()
