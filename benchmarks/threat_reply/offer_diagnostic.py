"""Measure whether the frozen search scheduler would offer the observed attack in a private world."""
from collections import Counter, defaultdict
from functools import lru_cache
import json
from pathlib import Path
from random import Random
import sys

ROOT = Path(__file__).resolve().parents[2]
PARENT = ROOT / "results/sketch5-tactical-frontier-2026-11-16-rc1/frontier/package/correctness/source/src"
NATIVE = ROOT / ".build/local-live-belief-native-2026-11-16-rc1/native"
FISH = ROOT / ".build/misty-macos-descendant-diagnostic-v1/stockfish/stockfish/stockfish-macos-m1-apple-silicon"
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter"), str(NATIVE), str(PARENT)]

import chess
import fow_rust
from referee import FowBoard, fow_moves, observation
from fow_chess.cfr.gt_cfr import _rust_expand_and_seed
from fow_chess.cfr.leaf_eval_stockfish import StockfishLeafEval
from fow_chess.engine_profile import PROFILES
from fow_chess.rules import ChessRules
from benchmarks.compute_slot import compute_slot
from benchmarks.misty_fog_rules.repair import install_rules
from benchmarks.search_value_checkpoint.study import metrics
from benchmarks.submission_composition.study import read, save, sha
from benchmarks.tactical_frontier import frontier
from benchmarks.threat_reply import scheduler
from benchmarks.threat_reply.lead_cases import can_take_king


class Offer:
    """Read the move queued by the production callback on first visit."""
    move = None

    def observe(self, index, board, children, values, white):
        queue = scheduler.ThreatReply(frontier.Frontier())
        queue.observe(index, board, children, values, white)
        node = queue.threats.get(index)
        for source, target, promotion, child, *_ in children:
            if node == child:
                self.move = chess.Move(source, target, promotion or None).uci()
                return


def check_study(study, rank):
    output_name, arm = study.split("/")
    output = ROOT / "results" / output_name
    source = output / (arm + "-previous-king-threats.json")
    summary = defaultdict(Counter)
    predictions = []
    for case in read(source)["cases"]:
        folder = output / arm / case["id"] / "game"
        row = next(r for r in metrics(folder / "candidate.jsonl") if r["ply"] == case["priorPly"])
        frame = read(folder / "replay.json")["frames"][row["ply"]]
        side = case["color"] == "white"
        own = chess.Move.from_uci(row["move"])
        offers = Counter()
        live_offers = Counter()
        surviving = 0
        for fen, count in Counter(row["roots"]).items():
            board = FowBoard(fen)
            if board.turn != side or observation(board, side) != frame[case["color"]] or own not in fow_moves(board):
                continue
            board.push(own)
            if can_take_king(board) or board.halfmove_clock >= 100:
                continue
            surviving += count
            move = rank(board.fen(en_passant="xfen"), side)
            if move:
                offers[move] += count
                reply = chess.Move.from_uci(move)
                assert reply in fow_moves(board)
                board.push(reply)
                if board.is_check() and not can_take_king(board) and board.halfmove_clock < 100:
                    live_offers[move] += count
        assert surviving == case["surviving"] and row["move"] == case["move"]
        # Join the held-back outcome only after the complete proposal for this turn.
        top = min(offers, key=lambda move: (-offers[move], move)) if offers else None
        incoming = case["incoming"]
        real = case["actualUnderAttack"]
        represented = case["sameReplyThreatRoots"] > 0 and real
        # Native simulated positions may include checks that leave the attacker
        # capturable. Only count matches independently confirmed by the referee rules.
        eligible_hits = live_offers[incoming] if real else 0
        assert eligible_hits <= case["sameReplyThreatRoots"]
        summary[case["role"]].update(positions=1, anyOffer=bool(offers), real=real,
            exactRepresented=represented, exactOffered=eligible_hits > 0,
            topExact=bool(eligible_hits and top == incoming))
        predictions.append(dict(id=case["id"], role=case["role"], ply=row["ply"], surviving=surviving,
                                actualCheck=real, incoming=incoming, trueCheckRoots=case["sameReplyThreatRoots"],
                                offered=dict(offers), survivingOffers=dict(live_offers), mostFrequent=top, exactOffered=eligible_hits))
    return dict(inputHash=sha(source), summary=summary, rows=predictions)


def run():
    plan_path = Path(__file__).with_name("offer_diagnostic.json")
    plan = read(plan_path)
    PROFILES["v1.6"].apply_process_flags()
    install_rules()
    frontier.reset()
    scheduler.reset()
    rules = ChessRules()
    state = Random(111627).getstate()[1]
    with StockfishLeafEval(path=FISH, threads=1) as evaluator:
        @lru_cache(maxsize=None)
        def rank(fen, white):
            engine = fow_rust.EqEngine(list(state[:624]), state[624])
            engine.set_private_castling(True)
            engine.set_seed_once(True)
            node = engine.add_root_from_fen(fen)
            offer = Offer()
            _rust_expand_and_seed(engine, node, evaluator, white, rules, white, offer, 0)
            return offer.move

        studies = {s:check_study(s, rank) for s in plan["cases"]}
        print(json.dumps({s:d["summary"] for s,d in studies.items()}))
        result = dict(studies=studies, distinctNativeNodes=rank.cache_info().misses,
                      engineRestarts=evaluator.restart_count, stockfish=sha(FISH), plan=sha(plan_path),
                      scheduler=sha(Path(scheduler.__file__)), native=sha(next((NATIVE/"fow_rust").glob("*.so"))),
                      pythonExpansion=sha(PARENT/"fow_chess/cfr/gt_cfr.py"), script=sha(Path(__file__)))
        save_path = ROOT / "results/threat-reply-ranked-private-offers-2026-11-16.json"
        if save_path.exists():
            assert read(save_path) == result
        else:
            save(save_path, result)


if __name__ == "__main__":
    with compute_slot("rank private attacks from archived search worlds"):
        run()
