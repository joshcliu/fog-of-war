"""Estimate the next private filtering load of a move and check it on played branches."""
from collections import Counter, defaultdict
from hashlib import sha256
import json
from math import floor, isfinite, log2
from pathlib import Path
import random
from statistics import mean, median

from benchmarks.greek_gift_model.concealment_forks import STUDY, grade, load_replay
from benchmarks.greek_gift_model.prepare_defense import DATA, OUT, compute_slot, hash_file, read, save
from referee import FowBoard, fow_moves, observation

DESIGN = Path(__file__).with_name("next_belief_protocol.json")


def quiet_move(board, move):
    actor = board.turn
    quiet = not board.is_capture(move) and not move.promotion
    board.push(move)
    quiet = quiet and board.king(not actor) is not None and not (
        board.is_attacked_by(actor, board.king(not actor)) or board.is_attacked_by(not actor, board.king(actor)))
    board.pop()
    return bool(quiet)


def next_paths(worlds, moves):
    counts = [Counter(), Counter()]
    probabilities = [Counter(), Counter()]
    joint_quiet = 0.
    for fen, weight in worlds:
        board = FowBoard(fen)
        actor = board.turn
        parsed = [board.parse_uci(m) for m in moves]
        if all(quiet_move(board, m) for m in parsed):
            joint_quiet += weight
        for arm, action in enumerate(parsed):
            board.push(action)
            if board.king(not actor) is not None and not board.is_attacked_by(not actor, board.king(actor)):
                own = observation(board, actor)
                replies = fow_moves(board)
                for reply in replies:
                    board.push(reply)
                    if board.king(actor) is not None and not board.is_attacked_by(actor, board.king(not actor)):
                        key = own, observation(board, actor)
                        counts[arm][key] += 1
                        probabilities[arm][key] += weight / len(replies)
                    board.pop()
            board.pop()
    continuing = [sum(p.values()) for p in probabilities]
    expected = [sum(p[k]*v for k,v in c.items())/s if s else None
                for c,p,s in zip(counts, probabilities, continuing)]
    return expected, continuing, joint_quiet


def sample(roots, origin):
    weights = Counter()
    for fen, weight in roots:
        assert isfinite(weight) and weight >= 0
        if weight:
            weights[fen] += weight
    keys = sorted(weights)
    total = sum(weights.values())
    assert total > 0
    offset = (int.from_bytes(sha256(origin.encode()).digest()[:7], "big") + .5) / 2**56
    picks = Counter()
    i, cumulative = 0, weights[keys[0]]
    for j in range(32):
        mark = (j + offset)*total/32
        while i+1 < len(keys) and cumulative < mark:
            i += 1
            cumulative += weights[keys[i]]
        picks[keys[i]] += 1/32
    return sorted(picks.items())


def propose(packet, case):
    moves = [packet["row"][k] for k in ("move","pairAlternative")]
    roots = sample(packet["weightedSearchRoots"],case)
    paths, continuation, quiet = next_paths(roots,moves)
    use = quiet >= .9 and min(continuation) >= .80 and paths[1] <= paths[0]*2/3
    return dict(moves=moves, ply=packet["ply"], unique=len(roots), paths=paths, continuation=continuation,
                quiet=quiet, useAlternative=use)


def interval(values, seed):
    rng = random.Random(seed)
    draws = sorted(mean([x for v in values for x in rng.choices(v,k=len(v))]) for _ in range(4000))
    return [draws[99],draws[3899]]


def observed_style(frozen, refs):
    result = {}
    for panel, batch in frozen["panels"].items():
        games = []
        for g in batch["games"]:
            path = DATA/"replays"/(g["id"]+".json")
            assert hash_file(path) == refs[g["id"]]["sha256"]
            frames = read(path)["frames"]
            board = FowBoard()
            charges = []
            events = {r["ply"]:r for r in g["events"]}
            for ply, (before, after) in enumerate(zip(frames,frames[1:])):
                event = events.get(ply)
                if event and all(event[k+"Metrics"]["quiet"] for k in ("actual","native")):
                    assert after["move"]==event["actual"] and before["ply"]==ply and (g["side"]=="white")==board.turn
                    if event["actual"]==event["native"]:
                        gain=0.
                    else:
                        costs, _, quiet=next_paths([(board.fen(en_passant="fen"),1.)],[event["actual"],event["native"]])
                        assert quiet==1.
                        if min(c or 0 for c in costs)==0:
                            board.push(board.parse_uci(after["move"]))
                            continue
                        gain=log2(costs[1]/costs[0])
                    charges.append(gain)
                board.push(board.parse_uci(after["move"]))
            games.append(dict(id=g["id"],side=g["side"],cases=len(charges),mean=mean(charges) if charges else None))
        sides=[[g["mean"] for g in games if g["cases"] and g["side"]==s] for s in ("white","black")]
        result[panel]=dict(games=games, cases=sum(g["cases"] for g in games), gainBits=mean(sides[0]+sides[1]),
                           interval=interval(sides,2472948001))
    return result


def next_turn(path, ply, action, side):
    g = load_replay(path)
    assert g["frames"][ply+1]["move"]==action
    if len(g["frames"])<=ply+3:
        return "terminal", None
    frame = g["frames"][ply+2]
    line = next((r for r in g["trace"] if r["ply"]==ply+2),None)
    if line is None:
        return "missing", None
    assert line["side"]==side and line["move"]==g["frames"][ply+3]["move"]
    seat = int(side=="black")
    assert abs(line["bank"]-frame["clocks"][seat])<.001
    if line["decisionSource"]!="search" or not line.get("positions"):
        return "other", None
    charge=line["bank"]+2-g["frames"][ply+3]["clocks"][seat]
    return "complete",[line["positions"],line["beliefSeconds"],charge]


def evaluate(rows):
    groups=defaultdict(list)
    for r in rows:
        groups[r["opening"]].append(r)
    changed=[r for r in rows if r["useAlternative"]]
    effects=[mean((r["points"][int(r["useAlternative"])]-r["points"][0])/4 for r in family) for family in groups.values()]
    by_family=defaultdict(list)
    reasons=Counter()
    for r in changed:
        for trial in r["work"]:
            reason=[arm[0] for arm in trial]
            reasons["/".join(reason)]+=1
            if reason==["complete","complete"]:
                a,b=[arm[1] for arm in trial]
                by_family[r["opening"]].append((log2(b[0]/a[0]),b[1]-a[1],b[2]-a[2]))
    medians=[median(mean(v[i] for v in family) for family in by_family.values()) if by_family else None for i in range(3)]
    ci=interval([effects],2472948002)
    scores=[sum(r["points"][i] for r in changed) for i in (0,1)]
    passed=(len({r["opening"] for r in changed})>=6 and reasons["complete/complete"]>=12 and len(by_family)>=4
            and medians[0]<0 and medians[1]<0 and mean(effects)>=.03 and ci[0]>0)
    return dict(decisions=len(rows),families=len(groups),changed=len(changed),changedFamilies=len({r["opening"] for r in changed}),
                scoredNext=reasons, eligibleFamilies=len(by_family), nextMedianFamily=medians, changedPoints=scores,
                gain=mean(effects),interval=ci,advance=passed)


def main():
    dest=OUT/"next-belief"
    dest.mkdir(exist_ok=False)
    paths=sorted((STUDY/"pilot").glob("*/decision.json"))
    assert len(paths)==186
    proposals={p.parent.name:propose(read(p),p.parent.name) for p in paths}
    save(dest/"sealed.json",proposals)
    evaluation={r["id"]:r["key"] for r in read(STUDY/"sealed-choices.json")}
    panels={"earlier":[],"evaluation":[]}
    for p in paths:
        folder=p.parent
        proposal=proposals[folder.name]
        opening=read(folder/"enrollment.json")["opening"]
        row=grade(folder,proposal,opening)
        side="black" if proposal["ply"]%2 else "white"
        row["work"]=[[next_turn(folder/f"r{i}-{arm}.json.gz",row["ply"],action,side)
                      for arm,action in zip(("a","b"),row["moves"])] for i in range(4)] if row["useAlternative"] else []
        key="evaluation" if row["id"] in evaluation else "earlier"
        if key=="evaluation":assert evaluation[row["id"]]==opening
        panels[key].append(row)
    assert len(panels["evaluation"])==78 and len(panels["earlier"])==108
    assert {r["opening"] for r in panels["earlier"]}.isdisjoint(r["opening"] for r in panels["evaluation"])
    summaries={k:evaluate(v) for k,v in panels.items()}
    save(dest/"forks.json",panels)
    refs={r["id"]:r for r in read(DATA/"manifest.json")["games"]}
    source=OUT/"private-scouting.json"
    style=observed_style(read(source),refs)
    result=dict(protocol=hash_file(DESIGN),source=hash_file(Path(__file__)),styleSource=hash_file(source),
                choices=hash_file(dest/"sealed.json"),terminal=hash_file(dest/"forks.json"),style=style,scores=summaries,
                advance=summaries["evaluation"]["advance"])
    save(dest/"result.json",result)
    print(json.dumps(summaries))


if __name__=="__main__":
    with compute_slot("Test whether Fogitos can choose moves whose next belief is easier to track"):
        main()
