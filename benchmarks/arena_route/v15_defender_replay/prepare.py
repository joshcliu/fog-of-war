"""Extract the private inputs and an independent referee-side grading ledger."""
import json
import sys
from pathlib import Path

values = dict(p=1, n=3, b=3, r=5, q=9, k=0)


def sq(name):
    return ord(name[0]) - ord("a") + 8 * (int(name[1]) - 1)


def extract(game, side):
    frames = game["frames"]
    if isinstance(frames, str):
        frames = json.loads(frames)
    index = int(side == "black")
    turns, labels = [], []
    for k in range(index, len(frames) - 1, 2):
        f, nxt = frames[k:k + 2]
        own = nxt["move"]
        dst = sq(own[2:4])
        man, victim = f["board"][sq(own[:2])].lower(), f["board"][dst].lower()
        visible_capture = f[side][dst].lower() in "pnbrq" and man != "k"
        assert visible_capture == (victim in "pnbrq" and man != "k")
        views = [f[side]] if k == 0 else [frames[k-1][side], f[side]]
        turns.append(dict(views=views, move=own, bank=f["clocks"][index], query=visible_capture))
        if not visible_capture:
            continue
        reply = frames[k+2]["move"] if k+2 < len(frames) else None
        took = bool(reply and reply[2:4] == own[2:4])
        hidden = bool(took and f[side][sq(reply[:2])] == "?")
        net = values[victim] + (values[own[4]] - 1 if len(own) == 5 else 0)
        key = None
        if took:
            key = nxt["board"][sq(reply[:2])].lower() + reply[:2]
            net -= values[nxt["board"][dst].lower()]
            if len(reply) == 5:
                net -= values[reply[4]] - 1
            if k+3 < len(frames) and frames[k+3]["move"][2:4] == own[2:4]:
                takeback = frames[k+3]["move"]
                net += values[frames[k+2]["board"][dst].lower()]
                if len(takeback) == 5:
                    net += values[takeback[4]] - 1
        labels.append(dict(id=game["id"], ply=k+1, move=own, reply=reply, defender=key,
                           hidden=hidden, net=net, costly=hidden and net <= -2,
                           endedAfterReply=took and k+2==len(frames)-1,
                           opponent=game["white" if index else "black"], color=side, result=game["result"]))
    while turns and not turns[-1]["query"]:
        turns.pop()
    return turns, labels


def main():
    out = Path(sys.argv[1])
    private = out / "private"
    private.mkdir(exist_ok=True)
    meta = json.loads((out/"arena/meta.json").read_text())
    labels = []
    for row in meta["games"]:
        if row["opponentRank"] > 20:
            continue
        game = json.loads((out/"arena/games"/(row["id"]+".json")).read_text())
        assert game["id"] == row["id"] and game[row["color"]+"Version"] == 15
        turns, grade = extract(game, row["color"])
        (private/(game["id"]+".json")).write_text(json.dumps(dict(id=game["id"],color=row["color"],turns=turns)))
        labels.extend(grade)
    (out/"labels.json").write_text(json.dumps(labels, indent=1))
    cases = [x for x in labels if x["costly"]]
    print(len(list(private.glob("*.json"))), "games;",len(labels),"captures;",len(cases),"primary cases")
    print([(x["id"],x["ply"],x["move"],x["reply"],x["net"]) for x in cases])
    repeats = {x["id"]: max(c["ply"] for c in cases if c["id"] == x["id"]) for x in cases}
    (out/"repeat-through.json").write_text(json.dumps(repeats))


if __name__ == "__main__":
    main()
