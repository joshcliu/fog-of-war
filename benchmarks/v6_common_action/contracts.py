"""Qualify both seats on Linux with the same referee checks used in replay."""
from contextlib import ExitStack
import os
import time
from unittest.mock import patch

from benchmarks.v5_deadline_reserve.player import Worker, wire
from benchmarks.v6_phase_clock import contracts

def verify_witness(referee, witness):
    parents = [referee.FowBoard(witness[key]) for key in ("origin", "companion")]
    assert parents[0].board_fen() != parents[1].board_fen()
    assert parents[0].turn == parents[1].turn
    assert witness["originHistory"] == witness["companionHistory"]
    assert referee.observation(parents[0], parents[0].turn) == referee.observation(parents[1], parents[1].turn)
    menus = [{move.uci() for move in referee.fow_moves(board)} for board in parents]
    assert menus[0] == menus[1] and witness["action"] in menus[0]
    for board in parents:
        board.push_uci(witness["action"])
        assert referee.outcome(board, {referee.position_key(board): 1}) is None


def check(binary, frozen, engine):
    import referee

    with patch.dict(os.environ, {"FOW_COMMON_ACTION": "0"}):
        parity = contracts.check_parity(binary, frozen, engine)
    evidence = []
    for side in (True, False):
        args = contracts.args_for(binary, engine)
        args.rounds = 24
        with ExitStack() as stack:
            workers = []
            for enabled in (False, True):
                with patch.dict(os.environ, {"FOW_COMMON_ACTION": str(int(enabled)), "FOW_PAIR_WITNESS": "1"}):
                    worker = Worker(args, "candidate", "w" if side else "b")
                stack.callback(worker.close)
                workers.append(worker)
            for seq, (previous, views, legal) in enumerate(contracts.history(side), 1):
                if seq > 5:
                    break
                end = time.monotonic() + 90
                for worker in workers:
                    worker.send(wire(seq, previous, "-", 180, end, views))
                ordinary, paired = [worker.read(end) for worker in workers]
                for enabled, row in ((False, ordinary), (True, paired)):
                    assert row and row["choice"] in legal and row["seq"] == seq
                    assert row["commonAction"] is enabled
                    assert 0 <= row["pairedBelowRoot"] <= row["pairedPublications"]
                    assert 0 <= row["pairedValueChanges"] <= row["pairedPublications"]
                    assert bool(row["pairedPublications"]) == ("pairWitness" in row)
                assert not ordinary["pairedPublications"] and ordinary["positions"] == paired["positions"]
                if "pairWitness" in paired:
                    verify_witness(referee, paired["pairWitness"])
                evidence.append(dict(side="white" if side else "black", seq=seq, positions=paired["positions"],
                                     choices=[ordinary["choice"], paired["choice"]], published=paired["pairedPublications"],
                                     witness=paired.get("pairWitness")))
    assert {row["side"] for row in evidence if row["witness"]} == {"white", "black"}
    return dict(parity=parity, turns=evidence)
