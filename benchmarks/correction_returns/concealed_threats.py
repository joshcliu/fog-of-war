"""Measure defended and missed king threats from the defender's private view."""
from collections import Counter, defaultdict
import hashlib
from pathlib import Path
import random
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]
from referee import FowBoard, fow_moves, observation, outcome, position_key
from benchmarks.belief_value.data import read, save, sha
from benchmarks.compute_slot import compute_slot

PLAN = ROOT / "benchmarks/plans/local-concealed-threats-2026-11-14.json"


def digest(text):
    return hashlib.sha256(text.encode()).hexdigest()


def attacked(board, defender):
    king = board.king(defender)
    return king is None or board.is_attacked_by(not defender, king)


def losing_replies(board):
    side = board.turn
    options = fow_moves(board)
    losing = set()
    for reply in options:
        board.push(reply)
        if attacked(board, side):
            losing.add(reply.uci())
        board.pop()
    return len(options), losing


def difficulty(n, lost):
    assert 0 < lost < n
    return min(3, (4 * lost) // n)


def played_events(game):
    board = FowBoard()
    reps = Counter({position_key(board): 1})
    frames = game["frames"]
    events = []
    for ply, frame in enumerate(frames):
        assert frame["ply"] == ply
        actual_board = "".join(board.piece_at(s).symbol() if board.piece_at(s) else "-" for s in range(64))
        assert frame["board"] == actual_board
        assert all(frame[k] == observation(board, k=="white") for k in ("white", "black"))
        end = outcome(board, reps)
        if ply + 1 == len(frames):
            if end:
                assert (game["result"], game["reason"]) == end
            else:
                assert game["reason"] not in ("King capturable", "Threefold repetition", "50-move rule", "No legal moves")
            break
        assert end is None
        reply = frames[ply+1]["move"]
        if ply and attacked(board, board.turn):
            side = "white" if board.turn else "black"
            n, lost = losing_replies(board)
            king = board.king(board.turn)
            origins = list(board.attackers(not board.turn, king))
            before, after = frames[ply-1][side], frame[side]
            events.append(dict(ply=ply, defender=side, move=frame["move"], reply=reply,
                               sameView=before==after, changedSquares=sum(x!=y for x,y in zip(before,after)),
                               attackersVisible=sum(after[s]!="?" for s in origins), attackers=len(origins),
                               options=n, losing=len(lost), lost=reply in lost))
        board.push_uci(reply)
        reps[position_key(board)] += 1
        if events and events[-1]["ply"] == ply:
            assert events[-1]["lost"] == (outcome(board, reps) == ("1-0" if board.turn else "0-1", "King capturable"))
    return events


def dataset(plan):
    manifest = read(ROOT / plan["data"])
    assert manifest["bothTop20"] and manifest["activeVersionsOnly"]
    ranked = sorted(manifest["games"], key=lambda g: digest(plan["salt"]+g["id"]))
    games, sequences = [], set()
    for entry in ranked:
        path = ROOT / entry["path"]
        assert sha(path)==entry["sha256"]
        game = read(path)
        assert game["id"] == entry["id"]
        seq = tuple(f["move"] for f in game["frames"][1:])
        if seq in sequences: continue
        sequences.add(seq)
        matchup = "/".join(sorted([entry["whitePlayerId"], entry["blackPlayerId"]]))
        games.append(dict(id=entry["id"], sha256=entry["sha256"], matchup=matchup,
                          teams=[game["white"],game["black"]], plies=len(seq), reason=game["reason"],
                          events=played_events(game)))
        if len(games)==256: break
    assert len(games)==256
    matchups = sorted({g["matchup"] for g in games}, key=lambda k:digest(plan["salt"]+k))
    calibration = set(matchups[:len(matchups)//2])
    for g in games: g["split"] = "calibration" if g["matchup"] in calibration else "held-out"
    return games


def rates(train):
    result = []
    for level in range(4):
        sub = [r for r in train if difficulty(r["options"],r["losing"])==level]
        control = (1 + sum(r["lost"] for r in sub))/(2+len(sub))
        rates_by_view = []
        for same in (False,True):
            one = [r for r in sub if r["sameView"]==same]
            rates_by_view.append((8*control+sum(r["lost"] for r in one))/(8+len(one)))
        result.append(dict(control=control, byView=rates_by_view))
    return result


def evaluate(games):
    flat = [dict(**row, matchup=g["matchup"], split=g["split"], game=g["id"]) for g in games for row in g["events"]]
    escapable = [r for r in flat if 0<r["losing"]<r["options"]]
    train = [r for r in escapable if r["split"]=="calibration"]
    test = [r for r in escapable if r["split"]=="held-out"]
    fitted = rates(train)
    clusters = defaultdict(list)
    metrics = [0.,0.]
    bins = {}
    for level in range(4):
        for same in (False,True):
            rows = [r for r in test if difficulty(r["options"],r["losing"])==level and r["sameView"]==same]
            bins[f"{level}-{'unchanged' if same else 'changed'}"] = [sum(r["lost"] for r in rows),len(rows)]
    for r in test:
        tab = fitted[difficulty(r["options"],r["losing"])]
        scores = [(p-int(r["lost"]))**2 for p in [tab["control"],tab["byView"][int(r["sameView"])]]]
        for i,v in enumerate(scores): metrics[i]+=v
        clusters[r["matchup"]].append(scores[1]-scores[0])
    grouped = [(sum(x),len(x)) for x in clusters.values()]
    rng = random.Random(2111570151)
    bootstrap = []
    if grouped:
        for _ in range(4000):
            sample = rng.choices(grouped,k=len(grouped))
            bootstrap.append(sum(r[0] for r in sample)/sum(r[1] for r in sample))
    bootstrap.sort()
    ci = [bootstrap[99],bootstrap[3899]] if bootstrap else [None,None]
    return dict(games=len(games),matchups=len({g["matchup"] for g in games}),threats=len(flat),
                forced=sum(r["losing"]==r["options"] for r in flat),allRepliesSafe=sum(r["losing"]==0 for r in flat),
                training=len(train),heldOut=len(test),testMatchups=len(grouped),heldOutBins=bins,
                rateTable=fitted,brier=[v/len(test) for v in metrics] if test else [],differenceInterval=ci,
                predictionPassed=len(test)>=24 and len(grouped)>=8 and metrics[1]<metrics[0] and ci[1]<0)


def predicted_score(board, move, fitted):
    side = board.turn
    before = observation(board, not side)
    board.push_uci(move)
    try:
        if attacked(board,side): return [-1.,-1.]
        if board.halfmove_clock>=100: return [0.,0.]
        if not fow_moves(board): return [1.,1.]
        if not attacked(board,not side): return [0.,0.]
        n,lost = losing_replies(board)
        if not lost: return [0.,0.]
        if len(lost)==n: return [1.,1.]
        tab = fitted[difficulty(n,len(lost))]
        return [tab["control"], tab["byView"][int(before==observation(board,not side))]]
    finally:
        board.pop()


def paired_choices(plan, fitted):
    choices = []
    for c in read(ROOT / plan["paired"])["cases"]:
        boards = {tuple(f.split()[:4]):FowBoard(f) for f in c["roots"]}
        values = [[0.,0.],[0.,0.]]
        for b in boards.values():
            assert observation(b,b.turn)==c["view"] and sorted(m.uci() for m in fow_moves(b))==sorted(c["legal"])
            for i,move in enumerate(c["actions"]):
                for j,y in enumerate(predicted_score(b,move,fitted)): values[i][j]+=y/len(boards)
        choices.append(dict(index=c["index"],parent=c["parent"],actions=c["actions"],values=values,
                            choice=[values[1][j]-values[0][j]>=.10 for j in range(2)]))
    return choices


def score_choices(choices, previous):
    idx={c["index"]:c for c in choices}
    assert len(idx)==len(previous["panel"])==16
    report={}
    for opponent, scores in previous["pointsByRepeat"].items():
        gains=[[sum(r["gaps"][opponent][rep] for r in previous["panel"] if idx[r["case"]]["choice"][arm])
                for rep in range(2)] for arm in range(2)]
        report[opponent]=dict(original=scores["original"],gains=gains)
    control,hidden=report["release"]["gains"]
    switches=sum(c["choice"][1] for c in choices)
    return dict(switches=switches,styles=report,
                passed=switches>=3 and min(hidden)>=0 and sum(hidden)>0 and sum(hidden)>sum(control))


def main():
    plan=read(PLAN)
    with compute_slot("concealed king threat conversion"):
        out=ROOT/plan["output"]
        out.mkdir(exist_ok=False)
        games=dataset(plan)
        save(out/"games.json",games)
        result=evaluate(games)
        save(out/"prediction.json",result)
        if result["predictionPassed"]:
            choices=paired_choices(plan,result["rateTable"])
            save(out/"choices.json",choices)
            save(out/"paired.json",score_choices(choices,read(ROOT/plan["scoring"])))
        save(out/"pins.json",{str(path.relative_to(ROOT)):sha(path) for path in (
             PLAN,Path(__file__),ROOT/plan["data"],ROOT/plan["paired"],ROOT/"vendor/mit-starter/referee.py",
             out/"games.json",out/"prediction.json")})
        print(result,flush=True)


if __name__=="__main__": main()
