"""Bounded mechanics qualification; no arena model fit or strength claim."""
import argparse
from datetime import datetime, timezone
import hashlib
import itertools
import json
from pathlib import Path
import random
import signal
import sys
import time
import traceback

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import chess
import numpy as np
import torch
from benchmarks.compute_slot import compute_slot
from research.selfplay.joint_belief import Constraints, InventoryStream, JointBelief
from research.selfplay.private import CHANNELS
from referee import FowBoard, observation, fow_moves, outcome, position_key
from collections import Counter


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write(path, value):
    path.write_text(json.dumps(value, indent=2, allow_nan=False) + '\n')


def labels(board, side):
    result = torch.zeros(64, dtype=torch.long)
    for sq, piece in board.piece_map().items():
        if piece.color != side:
            result[sq if side else sq ^ 56] = piece.piece_type
    return result


def proposed_observation(tokens, features, stream, side, turn):
    # Audit only: the proposal has no hidden rights/history claims.
    board = FowBoard(None)
    board.turn = turn
    flat = features.reshape(CHANNELS, 64)
    for canonical in range(64):
        square = canonical if side else canonical ^ 56
        own = np.where(flat[:6, canonical] != 0)[0]
        if len(own):
            board.set_piece_at(square, chess.Piece(int(own[0]) + 1, side))
        if int(tokens[canonical]):
            assert not len(own)
            board.set_piece_at(square, chess.Piece(int(tokens[canonical]), not side))
    board.castling_rights = stream.stream.tracker.rights
    if side == turn:
        from uniform_random import infer_en_passant
        tracker = stream.stream.tracker
        board.ep_square = infer_en_passant(tracker.previous, tracker.current, side)
    return observation(board, side)


def private_cases(seed, model):
    fixtures = [
        'e2e4 a7a6 e4e5 d7d5 e5d6',
        'a2a4 h7h5 a4a5 h5h4 a5a6 h4h3 a6b7 h3g2 b7a8q g2h1n',
        'g1f3 a7a6 e2e3 a6a5 f1e2 a5a4 e1g1 h7h6',
    ]
    checked = 0
    samples = 0
    captures = set()
    rng = random.Random(seed)
    generator = torch.Generator().manual_seed(seed)
    for case in range(11):
        board = FowBoard()
        repetitions = Counter({position_key(board): 1})
        streams = {s: InventoryStream(s) for s in (True, False)}
        prefixes = {s: [] for s in streams}
        sequence = fixtures[case].split() if case < 3 else None
        maximum = len(sequence) + 1 if sequence else 128
        for ply in range(maximum):
            if outcome(board, repetitions) is not None:
                break
            for side, stream in streams.items():
                view = observation(board, side)
                event = stream.observe(view)
                prefixes[side].append(event.features)
                expected_total = sum(p.color != side for p in board.piece_map().values())
                assert stream.enemy_total == expected_total
                features = torch.tensor(np.array(event.features))[None]
                constraints = Constraints.from_private(features, [stream.enemy_total])
                target = labels(board, side)[None]
                constraints.masks(target)
                checked += 1
                if event.own_turn and (ply == maximum - 1 or (case >= 3 and ply in (16, 48, 80))):
                    prefix = torch.tensor(np.stack(prefixes[side]))[:, None]
                    with torch.no_grad():
                        states, spatial = model.sequence(prefix)
                        for conditioned in (True, False):
                            count = 8
                            h = states[-1].expand(count, -1)
                            z = spatial[-1].expand(count, -1, -1)
                            cs = Constraints.from_private(features.expand(count, -1, -1, -1), [stream.enemy_total] * count)
                            tokens, lp = model.sample(h, z, cs, conditioned=conditioned, generator=generator)
                            expected = model.log_prob(h, z, tokens, cs, conditioned=conditioned)
                            torch.testing.assert_close(lp, expected, rtol=2e-5, atol=2e-5)
                            for row in tokens:
                                assert proposed_observation(row, event.features, stream, side, board.turn) == view
                            samples += count
            if sequence and ply == len(sequence):
                break
            move = chess.Move.from_uci(sequence[ply]) if sequence else rng.choice(fow_moves(board))
            assert move in fow_moves(board)
            if board.is_en_passant(move):
                captures.add('en_passant')
            if board.is_castling(move):
                captures.add('castling')
            if move.promotion:
                captures.add('promotion')
            streams[board.turn].record_move(move.uci())
            board.push(move)
            repetitions[position_key(board)] += 1
    assert captures >= {'en_passant', 'castling', 'promotion'}
    return dict(privateEvents=checked, placementsAudited=samples, specialMoves=sorted(captures), randomPrefixes=8)


def toy():
    features = torch.zeros((1, CHANNELS, 8, 8))
    features[:, 12] = 1
    flat = features.flatten(2)
    flat[:, 5, 0] = 1
    flat[:, 11, 63] = 1
    flat[:, 12, [27, 28]] = 0
    targets = torch.zeros((2, 64), dtype=torch.long)
    targets[:, 63] = 6
    targets[0, [27, 28]] = 2
    targets[1, [27, 28]] = 4
    return features, targets


def mechanics(model):
    features, targets = toy()
    sequence = features.repeat(4, 1, 1, 1, 1)
    states, spatial = model.sequence(sequence)
    modified = sequence.clone()
    modified[2:, :, 21] = 1
    after, _ = model.sequence(modified)
    torch.testing.assert_close(states[:2], after[:2], rtol=0, atol=0)
    h, z = states[-1].expand(2, -1), spatial[-1].expand(2, -1, -1)
    changed = targets.clone()
    changed[:, 40] = 3
    for conditioned in (True, False):
        before = model.teacher_logits(h, z, targets, conditioned=conditioned)
        after = model.teacher_logits(h, z, changed, conditioned=conditioned)
        torch.testing.assert_close(before[:, :41], after[:, :41], rtol=0, atol=0)
        if not conditioned:
            torch.testing.assert_close(before, after, rtol=0, atol=0)
    constraints = Constraints.from_private(features.expand(2, -1, -1, -1), [3, 3])
    constraints.masks(targets)
    checks = 0
    for bad in ('hidden_piece', 'missing_king', 'fractional_count', 'extra_enemy', 'cold_stream'):
        try:
            if bad == 'cold_stream':
                InventoryStream(True).observe('?' * 64)
            else:
                f = features.clone()
                totals = [3]
                if bad == 'hidden_piece':
                    f.flatten(2)[:, 9, 27] = 1
                elif bad == 'missing_king':
                    f[:, 5] = 0
                elif bad == 'fractional_count':
                    totals = [3.5]
                elif bad == 'extra_enemy':
                    totals = [5]
                Constraints.from_private(f, totals)
        except ValueError:
            checks += 1
        else:
            raise AssertionError('Accepted invalid private input: ' + bad)
    for column in (0, 27):
        target = targets.clone()
        target[0, column] = 6
        try:
            constraints.masks(target)
        except ValueError:
            checks += 1
        else:
            raise AssertionError('Accepted contradiction of known piece')
    # Inference cannot be passed truth, reward or an opponent move.
    for key in ('board', 'targets', 'reward', 'opponent_move'):
        try:
            model.sample(h, z, constraints, **{key: None})
        except TypeError:
            checks += 1
        else:
            raise AssertionError('Inference accepted privileged keyword')
    return dict(causalHistory=True, causalTeacherPrefix=True, controlTargetIndependent=True, negativeChecks=checks)


def learn_toy(plan, folder):
    features, targets = toy()
    features = features.expand(2, -1, -1, -1)
    constraints = Constraints.from_private(features, [3, 3])
    all_targets = torch.zeros((25, 64), dtype=torch.long)
    all_targets[:, 63] = 6
    pairs = list(itertools.product(range(1, 6), repeat=2))
    for row, pair in enumerate(pairs):
        all_targets[row, [27, 28]] = torch.tensor(pair)
    results = {}
    for conditioned in (False, True):
        torch.manual_seed(plan['seed'])
        model = JointBelief()
        optimizer = torch.optim.Adam(model.parameters(), lr=plan['synthetic']['learningRate'])
        losses = []
        for step in range(plan['synthetic']['steps']):
            h, z = model.sequence(features[None])
            loss = -model.log_prob(h[0], z[0], targets, constraints, conditioned=conditioned).mean()
            assert torch.isfinite(loss)
            optimizer.zero_grad()
            loss.backward()
            assert all(p.grad is not None and torch.isfinite(p.grad).all() for p in model.parameters())
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1)
            optimizer.step()
            losses.append(float(loss.detach()))
        with torch.no_grad():
            h, z = model.sequence(features[:1][None])
            cs = Constraints.from_private(features[:1].expand(25, -1, -1, -1), [3] * 25)
            probabilities = model.log_prob(h[0].expand(25, -1), z[0].expand(25, -1, -1), all_targets, cs, conditioned=conditioned).exp()
            assert abs(float(probabilities.sum()) - 1) < 1e-5
            coherent = float(probabilities[pairs.index((2, 2))] + probabilities[pairs.index((4, 4))])
            cs = Constraints.from_private(features[:1].expand(64, -1, -1, -1), [3] * 64)
            generator = torch.Generator().manual_seed(plan['seed'] + 1)
            durations = []
            for trial in range(22):
                begin = time.perf_counter()
                sampled, lp = model.sample(h[0].expand(64, -1), z[0].expand(64, -1, -1), cs, conditioned=conditioned, generator=generator)
                elapsed = time.perf_counter() - begin
                if trial >= 2:
                    durations.append(elapsed)
            a, _ = model.sample(h[0].expand(64, -1), z[0].expand(64, -1, -1), cs, conditioned=conditioned, generator=torch.Generator().manual_seed(123))
            b, _ = model.sample(h[0].expand(64, -1), z[0].expand(64, -1, -1), cs, conditioned=conditioned, generator=torch.Generator().manual_seed(123))
            assert torch.equal(a, b)
        name = 'joint' if conditioned else 'inventory_control'
        torch.save(model.state_dict(), folder / (name + '-synthetic-only.pt'))
        results[name] = dict(coherentMass=coherent, exactJointProbabilities=probabilities.tolist(), losses=losses,
                             batch64P95Seconds=float(np.quantile(durations, .95)), deterministic=True)
    assert results['joint']['coherentMass'] >= .90
    assert .40 <= results['inventory_control']['coherentMass'] <= .60
    return results


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--plan', type=Path, required=True)
    args = parser.parse_args()
    plan = json.loads(args.plan.read_text())
    folder = ROOT / plan['output']
    folder.mkdir(parents=True, exist_ok=False)
    write(folder / 'protocol.json', plan)
    start = time.monotonic()
    def timeout(signum, frame):
        raise TimeoutError('Foundation wall budget exhausted')
    signal.signal(signal.SIGALRM, timeout)
    signal.alarm(plan['wallSeconds'])
    try:
        with compute_slot(plan['id']):
            for name, digest in plan['hashes'].items():
                assert sha(ROOT / name) == digest, name
            torch.set_num_threads(1)
            torch.manual_seed(plan['seed'])
            model = JointBelief()
            first = mechanics(model)
            write(folder / 'mechanics.json', first)
            histories = private_cases(plan['seed'] + 2, model)
            write(folder / 'private-history.json', histories)
            synthetic = learn_toy(plan, folder)
            write(folder / 'synthetic.json', synthetic)
            for name, digest in plan['hashes'].items():
                assert sha(ROOT / name) == digest, name
            assert time.monotonic() - start < plan['wallSeconds']
            write(folder / 'terminal.json', dict(passed=True, seconds=time.monotonic()-start,
                checkedAt=datetime.now(timezone.utc).isoformat(), strengthEvidence=False,
                realGameModelTrained=False, automaticGames=False, defaultChanged=False))
    except BaseException as exc:
        write(folder / 'failure.json', dict(error=repr(exc), traceback=traceback.format_exc(), seconds=time.monotonic()-start))
        raise


if __name__ == '__main__':
    main()
