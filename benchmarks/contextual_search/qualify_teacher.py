"""Check the training-facing API against all outputs of the frozen sampling experiment."""
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
from referee import position_key
from research.hidden_history_teacher import sample_training_paths,reset_for_training
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read,save,sha

RUN=ROOT/"results/local-blocked-private-training-resets-2026-11-16-v1"


def parity(record):
    frames=read(ROOT/record["path"])["frames"]
    samples=sample_training_paths(frames,record["ply"],record["side"],record["path"])
    unique=set()
    for path, expected in zip(samples,record["sampled"],strict=True):
        assert tuple(expected["path"])==path
        if path in unique:
            continue
        unique.add(path)
        state=reset_for_training(frames,path)
        assert state.board.fen(en_passant="fen",promoted=True)==expected["fen"]
        assert state.board.move_stack and len(state.board.move_stack)==len(path)
        copy=state.board.copy()
        repetitions=Counter({position_key(copy):1})
        while copy.move_stack:
            copy.pop()
            repetitions[position_key(copy)]+=1
        assert repetitions==state.repetitions
        for i,seat in enumerate(("white","black")):
            info=state.player_input(seat)
            assert set(info)=={"side","clock","observations","ownMoves"}
            assert info["clock"]==frames[len(path)]["clocks"][i] and info["side"]==seat
            assert info["ownMoves"]=={str(j):path[j] for j in range(i,len(path),2)}
            if seat==record["side"]:
                assert info["observations"]==[f[seat] for f in frames[:len(path)+1]]
    return len(unique)


def main():
    reference=read(RUN/"qualification.json")
    assert reference["eligibleForTraining"]
    data=[]
    for name,checksum in reference["files"].items():
        assert sha(RUN/name)==checksum
        data.append(read(RUN/name))
    with ProcessPoolExecutor(max_workers=6) as pool:
        counts=list(pool.map(parity,data))
    result=dict(origins=len(data),matchedDraws=64*len(data),uniqueRestorations=sum(counts),
                reference=sha(RUN/"qualification.json"),api=sha(ROOT/"research/hidden_history_teacher.py"),
                qualified=True)
    save(RUN/"teacher-api.json",result)
    print(result)


if __name__=="__main__":
    with compute_slot("verify portable training teacher and per-seat history restoration"):
        main()
