"""Find same-board experiments that vary only one player's opening history."""
from collections import Counter, defaultdict
from functools import lru_cache
from hashlib import sha256
from itertools import permutations
import gzip
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]
import referee
from benchmarks.compute_slot import compute_slot
from benchmarks.paper_clock.study import save,sha
from benchmarks.v5_deadline_reserve.study import read
from benchmarks.v6_opening_plans.information_balance import PROBE,worlds

PLAN=ROOT/"benchmarks/plans/local-v6-private-transpositions-2026-11-19.json"


@lru_cache(maxsize=1024)
def prefix(actions):
    board=referee.FowBoard()
    first=referee.position_key(board)
    visited=Counter([first])
    since_reset=[first]
    streams={s:[referee.observation(board,s=="white")] for s in ("white","black")}
    for action in actions:
        legal={m.uci():m for m in referee.fow_moves(board)}
        if action not in legal:
            return None
        move=legal[action]
        side="white" if board.turn else "black"
        streams[side].append("move "+action)
        reset=board.is_capture(move) or board.piece_type_at(move.from_square)==referee.chess.PAWN
        board.push(move)
        key=referee.position_key(board)
        visited[key]+=1
        if visited[key]>1 or referee.outcome(board,visited):
            return None
        if reset:
            since_reset=[]
        since_reset.append(key)
        for side,ops in streams.items():
            ops.append(referee.observation(board,side=="white"))
    return dict(fen=board.fen(en_passant="fen"), streams={s:tuple(v) for s,v in streams.items()},
                ledger=tuple(since_reset), prior=tuple(visited))


def lines(p):
    refs={}
    for case in read(ROOT/p["sources"][0])["games"]:
        refs[case["path"]]=case["sha256"]
    for case in read(ROOT/p["sources"][1]):
        if case["panel"].endswith("-reserve"):
            refs[case["path"]]=case["hash"]
    assert len(refs)==224
    histories=defaultdict(list)
    for name,digest in refs.items():
        path=ROOT/name
        assert sha(path)==digest
        if path.suffix==".gz":
            with gzip.open(path,"rt") as f:
                game=json.load(f)
        else:
            game=read(path)
        for side,amount in (("white",6),("black",7)):
            actions=tuple(f["move"] for f in game["frames"][1:amount+1])
            if len(actions)==amount:
                histories[side,actions].append(name)
    return histories,refs


def diagrams(history,side):
    states=worlds(side,history["streams"][side])
    assert history["fen"] in states
    return {s.split()[0] for s in states}


def main():
    p=read(PLAN)
    out=ROOT/"results"/p["id"]
    out.mkdir(exist_ok=False)
    source,refs=lines(p)
    counts=defaultdict(Counter)
    witnesses=[]
    for (side,actions),names in sorted(source.items()):
        other="black" if side=="white" else "white"
        seat=int(side=="black")
        original=prefix(actions)
        stats=counts[side]
        stats["distinctFactualPrefixes"]+=1
        if original is None:
            continue
        factual_diagrams=None
        for permutation in sorted(set(permutations(actions[seat::2]))):
            if permutation==actions[seat::2]:
                continue
            alt=list(actions)
            alt[seat::2]=permutation
            alt=tuple(alt)
            stats["permutations"]+=1
            alternative=prefix(alt)
            if not alternative or alternative["fen"]!=original["fen"]:
                continue
            stats["sameFen"]+=1
            if alternative["streams"][other]!=original["streams"][other]:
                continue
            stats["identicalOpponent"]+=1
            if factual_diagrams is None:
                factual_diagrams=diagrams(original,side)
            counter=diagrams(alternative,side)
            if counter==factual_diagrams:
                stats["equalSupport"]+=1
                continue
            if counter<factual_diagrams:
                narrow,wide=alt,actions
            elif factual_diagrams<counter:
                narrow,wide=actions,alt
            else:
                stats["incomparableSupport"]+=1
                continue
            stats["nestedSupport"]+=1
            sizes=sorted([len(counter),len(factual_diagrams)])
            if sizes[1]<2*sizes[0]:
                continue
            stats["doubleSupport"]+=1
            if alternative["ledger"]!=original["ledger"]:
                continue
            stats["sameRelevantLedger"]+=1
            witnesses.append(dict(side=side,fen=original["fen"],narrow=narrow,wide=wide,diagrams=sizes,
                                  opponentTranscriptDigest=sha256("\n".join(original["streams"][other]).encode()).hexdigest(),
                                  terminalLedger=original["ledger"],factual=actions,archive=names[0]))
        # The native enumerator may emit many full states. Keep at most one factual family in memory.
        worlds.cache_clear()
    chosen={}
    def order(r):
        return sha256((p["id"]+r["side"]+" ".join(r["narrow"])+" ".join(r["wide"])).encode()).hexdigest()
    for r in sorted(witnesses,key=order):
        chosen.setdefault(r["fen"],r)
    colors=Counter(r["side"] for r in chosen.values())
    passed=len(chosen)>=8 and min(colors[c] for c in ("white","black"))>=3
    save(out/"witnesses.json",witnesses)
    save(out/"selected.json",list(chosen.values()))
    save(out/"source-hashes.json",refs)
    report=dict(sourceGames=len(refs),counts=counts,witnesses=len(witnesses),endpoints=len(chosen),
                bySide=colors,qualifiesForForks=passed,source=sha(Path(__file__)),probe=sha(PROBE),
                protocol=sha(PLAN),selection=sha(out/"selected.json"),database=sha(out/"source-hashes.json"))
    save(out/"report.json",report)
    print(json.dumps(report))


if __name__=="__main__":
    with compute_slot("Opening transpositions with identical opponent history"):
        main()
