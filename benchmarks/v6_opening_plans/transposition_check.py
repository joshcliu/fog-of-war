"""Independently count both private supports for the smallest archived transposition witness."""
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
import referee
from benchmarks.compute_slot import compute_slot
from benchmarks.paper_clock.study import sha,save
from benchmarks.v5_deadline_reserve.study import read
from benchmarks.v6_opening_plans.information_balance import worlds
from benchmarks.v6_opening_plans.transpositions import prefix


def reference(side,transcript):
    actor=side=="white"
    initial=referee.FowBoard()
    assert referee.observation(initial,actor)==transcript[0]
    support={initial.fen(en_passant="fen"):initial}
    committed=None
    for packet in transcript[1:]:
        if packet.startswith("move "):
            assert committed is None
            committed=packet.split()[1]
            continue
        next_support={}
        for b in support.values():
            if committed is None:
                assert b.turn!=actor
                actions=referee.fow_moves(b)
            else:
                assert b.turn==actor
                actions=[b.parse_uci(committed)]
            for move in actions:
                b.push(move)
                # The transcript covers seven plies. A third repetition and the fifty-move limit are unreachable.
                if not b.is_attacked_by(b.turn,b.king(not b.turn)) and referee.observation(b,actor)==packet and referee.fow_moves(b):
                    fen=b.fen(en_passant="fen")
                    if fen not in next_support:
                        next_support[fen]=b.copy(stack=False)
                b.pop()
        support=next_support
        committed=None
    assert committed is None
    return set(support)


def run():
    root=ROOT/"results/local-v6-private-transpositions-2026-11-19-v1"
    case=min(read(root/"selected.json"),key=lambda c:max(c["diagrams"]))
    side=case["side"]
    checked={}
    for mode in ("narrow","wide"):
        state=prefix(tuple(case[mode]))
        transcript=state["streams"][side]
        alternative=reference(side,transcript)
        assert alternative==worlds(side,transcript)
        checked[mode]={f.split()[0] for f in alternative}
    assert checked["narrow"]<checked["wide"]
    sizes=[len(checked[k]) for k in ("narrow","wide")]
    assert sizes==case["diagrams"]
    report=dict(sameFullStateSetsAsNative=True,nested=True,diagrams=sizes,privateSide=side,
                narrow=case["narrow"],wide=case["wide"],reference=sha(Path(__file__)),
                referee=sha(ROOT/"vendor/mit-starter/referee.py"),selection=sha(root/"selected.json"))
    save(root/"independent-witness.json",report)
    print(sizes)


if __name__=="__main__":
    with compute_slot("Independent private enumeration for the same-board opening witness"):
        run()
