"""Roll out a learned private policy on hypotheses from the native enumerator."""
from copy import deepcopy
from collections import Counter
from hashlib import sha256
import math
import numpy as np
import torch
import chess

from referee import FowBoard, fow_moves, observation, outcome, position_key
from research.joint_history_player import PrivateHistory
from research.search_apprentice import Apprentice


class WorldSearch:
    def __init__(self, checkpoint):
        self.model = Apprentice().eval()
        self.model.load_state_dict(torch.load(checkpoint, map_location="cpu", weights_only=True))

    @torch.inference_mode()
    def evaluate(self, queries):
        """Rows differ only in their own private history and current legal menu."""
        if not queries:
            return []
        rows = [history.encode(moves) for history, moves in queries]
        width = max(len(row[2]) for row in rows)
        actions = np.zeros((len(rows), width, 4), dtype=np.int64)
        for i, row in enumerate(rows):
            actions[i, :len(row[2])] = row[2]
        tensors = [torch.from_numpy(np.stack([row[j] for row in rows])) for j in (0, 1)]
        policy, risk, value = self.model(*tensors, torch.from_numpy(actions))
        scores = self.model.played(policy, risk, torch.ones_like(risk, dtype=torch.bool))
        if not torch.isfinite(scores).all() or not torch.isfinite(value).all():
            raise ValueError("Nonfinite search evaluation")
        return [(scores[i, :len(moves)].tolist(), float(value[i].sigmoid()))
                for i, (_, moves) in enumerate(queries)]

    def choose(self, packet):
        side = packet["white"]
        history = PrivateHistory(side)
        for ply, view in enumerate(packet["views"]):
            history.observe(view)
            if str(ply) in packet["own"]:
                history.record_move(chess.Move.from_uci(packet["own"][str(ply)]))
        menu = sorted(history.tracker.legal_moves(), key=lambda m: m.uci())
        keys = [m.uci() for m in menu]
        native = packet["native"]
        assert native in keys and len(packet["views"]) == packet["ply"] + 1
        scores, _ = self.evaluate([(history, menu)])[0]
        order = sorted(range(len(menu)), key=lambda i: -scores[i])
        if packet["source"] == "emergency":
            return dict(move=keys[order[0]], mode="private-policy")

        counts, values = packet["counts"], packet["values"]
        if any(k not in counts or k not in values or counts[k][0] <= 0 for k in keys):
            return dict(move=native, mode="incomplete-search")
        risk = {k: counts[k][1] / counts[k][0] for k in keys}
        assert all(0 <= risk[k] <= 1 and math.isfinite(values[k]) for k in keys)
        permitted = [keys[i] for i in order if risk[keys[i]] <= risk[native]]
        best_native_value = max(permitted, key=values.get)
        candidates = list(dict.fromkeys([native, *permitted[:2], best_native_value]))
        ranked = sorted(set(packet["roots"]), key=lambda fen: sha256((packet["digest"] + fen).encode()).digest())
        boards = []
        view = packet["views"][-1]
        for fen in ranked:
            board = FowBoard(fen)
            if (board.turn == side and observation(board,side) == view and
                    sorted(m.uci() for m in fow_moves(board)) == keys and
                    outcome(board, Counter({position_key(board):1})) is None):
                boards.append(board)
                if len(boards) == 4:
                    break
        if not boards or len(candidates) == 1:
            return dict(move=native, mode="no-comparison", worlds=len(boards))
        branches = []
        for root in boards:
            opponent = PrivateHistory(not side)
            opponent.tracker.rights = root.castling_rights & root.occupied_co[not side]
            opponent.observe(observation(root, not side))
            for action in candidates:
                b = root.copy(stack=False)
                heroes = {side:deepcopy(history), not side:deepcopy(opponent)}
                branches.append(dict(action=action, board=b, heroes=heroes, counts=Counter({position_key(b):1}), value=None))
                advance(branches[-1], chess.Move.from_uci(action), side)

        # Model opponent, our second move, and opponent again. Each seat sees its own stream.
        for _ in range(3):
            live = [br for br in branches if br["value"] is None]
            options = [sorted(fow_moves(br["board"]), key=lambda m:m.uci()) for br in live]
            queries = [(br["heroes"][br["board"].turn], moves) for br,moves in zip(live,options)]
            for br, moves, (logits, _) in zip(live, options, self.evaluate(queries)):
                advance(br, moves[np.argmax(logits)], side)
        live = [br for br in branches if br["value"] is None]
        queries = [(br["heroes"][side], sorted(fow_moves(br["board"]), key=lambda m:m.uci())) for br in live]
        assert all(br["board"].turn == side for br in live)
        for br, (_, value) in zip(live, self.evaluate(queries)):
            br["value"] = value
        roll = {k:float(np.mean([b["value"] for b in branches if b["action"] == k])) for k in candidates}
        # Equal weights on native root utility and the apprentice's continuation estimate, in game points.
        combined = {k:.5 * ((1 + max(-1., min(1., values[k]))) / 2 + roll[k]) for k in candidates}
        chosen = max(candidates, key=combined.get)
        return dict(move=chosen, mode="world-search", worlds=len(boards), roll=roll,
                    nativeValues={k:values[k] for k in candidates}, sampledRisk={k:risk[k] for k in candidates},
                    combined=combined)


def advance(branch, move, side):
    board, histories = branch["board"], branch["heroes"]
    histories[board.turn].record_move(move)
    board.push(move)
    key = position_key(board)
    branch["counts"][key] += 1
    end = outcome(board, branch["counts"])
    if end:
        result = end[0]
        branch["value"] = .5 if result == "1/2-1/2" else float((result == "1-0") == side)
    else:
        for color, history in histories.items():
            history.observe(observation(board, color))
