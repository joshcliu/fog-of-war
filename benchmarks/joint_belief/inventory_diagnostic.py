"""Training-only mechanism study: do fixed proposals violate private inventories?"""
import argparse
from collections import Counter
from dataclasses import asdict
from pathlib import Path
import platform
import random
import signal
import sys
import time
import traceback

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'vendor/mit-starter')]
import chess
import numpy as np
import torch
from benchmarks.compute_slot import compute_slot
from benchmarks.joint_belief.data import audit_export
from benchmarks.joint_belief.evaluate import context_indices, draw
from benchmarks.joint_belief.fit import setup
from benchmarks.joint_belief.learning_data import read, save, sha
from research.selfplay.inventory_feasibility import (
    HistoryInventory, InventoryFacts, analyze_placement, inventory_reasons)
from research.selfplay.joint_belief import JointBelief
from referee import FowBoard, fow_moves, observation


def compositions(total, bins):
    if bins == 1:
        yield (total,)
    else:
        for first in range(total + 1):
            for rest in compositions(total - first, bins - 1):
                yield (first,) + rest


def synthetic_checks(seed):
    checked = 0
    for p, n, r, q, b0, b1 in compositions(8, 6):
        # Start with eight real pawn identities; each either stays a pawn or
        # promotes once. Native pieces persist as living OR captured units.
        counts = [p, 2+n, 1+b0, 1+b1, 2+r, 1+q, 1]
        result = inventory_reasons(counts, 5 * (8-p))
        assert not result['reasons'] and result['minimumPromotions'] == 8-p
        checked += 1
    assert checked == 1287
    negatives = [
        ([9, 1, 1, 1, 2, 1, 1], 100, 'pawn_promotion_inventory'),
        ([8, 1, 1, 1, 2, 2, 1], 100, 'pawn_promotion_inventory'),
        ([8, 2, 2, 0, 2, 1, 1], 100, 'pawn_promotion_inventory'),
        ([7, 2, 1, 1, 2, 2, 1], 4, 'promotion_move_lower_bound'),
        ([8, 2, 1, 1, 2, 1, 0], 100, 'unit_conservation'),
        ([8, 1, 1, 1, 2, 1, 2], 100, 'king_conservation'),
    ]
    for counts, moves, reason in negatives:
        assert reason in inventory_reasons(counts, moves)['reasons']
    for bad in ([8., 2, 1, 1, 2, 1, 1], [-1, 2, 1, 1, 2, 1, 1], [1]):
        try:
            inventory_reasons(bad, 10)
        except ValueError:
            pass
        else:
            raise AssertionError('Accepted malformed inventory')
    fixtures = [
        'e2e4 a7a6 e4e5 d7d5 e5d6',
        'a2a4 h7h5 a4a5 h5h4 a5a6 h4h3 a6b7 h3g2 b7a8q g2h1n',
        'g1f3 a7a6 e2e3 a6a5 f1e2 a5a4 e1g1 h7h6',
        'e2e4 e7e5 f1c4 b8c6 c4f7 e8f7',
    ]
    observations = 0
    specials = set()
    for sequence in fixtures:
        board = FowBoard()
        streams = {side: HistoryInventory(side) for side in (True, False)}
        moves = sequence.split()
        for ply in range(len(moves)+1):
            for side, stream in streams.items():
                stream.observe(observation(board, side))
                facts = stream.facts()
                assert facts.enemy_moves == (ply//2 if side else (ply+1)//2)
                tokens = [0] * 64
                for square, piece in board.piece_map().items():
                    if piece.color != side:
                        tokens[square if side else square ^ 56] = piece.piece_type
                assert not analyze_placement(tokens, facts)['reasons']
                observations += 1
            if ply == len(moves):
                break
            move = chess.Move.from_uci(moves[ply])
            assert move in fow_moves(board)
            if board.is_en_passant(move):
                specials.add('en_passant')
            if board.is_castling(move):
                specials.add('castling')
            if move.promotion:
                specials.add('promotion')
            victim = board.piece_at(move.to_square)
            if victim and victim.piece_type == chess.BISHOP:
                specials.add('bishop_capture')
            streams[board.turn].record_move(move.uci())
            board.push(move)
    assert specials == {'en_passant', 'castling', 'promotion', 'bishop_capture'}
    # Assign living/captured splits to generated lawful inventories. Moving a
    # bishop or capturing it preserves its color; Black's canonical flip does not.
    rng = random.Random(seed)
    split_checks = 0
    for side in (True, False):
        for composition in compositions(8, 6):
            p, n, r, q, b0, b1 = composition
            units = [('p', None)]*p + [('n', None)]*(2+n) + [('r', None)]*(2+r)
            units += [('q', None)]*(1+q) + [('b', 0)]*(1+b0) + [('b', 1)]*(1+b1)
            squares = list(range(64)); rng.shuffle(squares)
            tokens = [0]*64; captures = []
            for piece, color in units:
                if rng.randrange(2):
                    captures.append((piece, color if color is not None else rng.randrange(2)))
                else:
                    sq = next(s for s in squares if color is None or (s%8+s//8)%2 == color)
                    squares.remove(sq)
                    tokens[sq if side else sq ^ 56] = 'pnbrqk'.index(piece)+1
            tokens[squares[0] if side else squares[0]^56] = 6
            facts = InventoryFacts(side, 80, 16-len(captures), tuple(captures))
            assert not analyze_placement(tokens, facts)['reasons']
            split_checks += 1
    return dict(promotionCompositions=checked, captureSplits=split_checks,
                negativeControls=len(negatives)+3, fixtureEvents=observations,
                specialMoves=sorted(specials))


def private_ledger(replay, side, stop=None):
    stream = HistoryInventory(side == 'white')
    facts, features = {}, []
    for ply, frame in enumerate(replay['frames'][:-1]):
        event = stream.observe(frame[side])
        features.append(event.features)
        if event.own_turn:
            facts[ply] = stream.facts()
        if stop == ply:
            break
        if event.own_turn:
            stream.record_move(replay['frames'][ply+1]['move'])
    return facts, np.asarray(features, dtype=np.bool_)


def prepare(entry, folder):
    from copy import deepcopy
    replay = read(ROOT / entry['path'])
    streams, ledgers = [], []
    for side in ('white', 'black'):
        facts, features = private_ledger(replay, side)
        # Extra ledger must remain identical after truth/opponent-action redaction.
        sanitized = deepcopy(replay)
        for ply, frame in enumerate(sanitized['frames']):
            frame['board'] = '!'; frame['black' if side == 'white' else 'white'] = '!'
            if ply and (((ply-1) % 2 == 0) != (side == 'white')):
                frame['move'] = '!'
        clean_facts, clean_features = private_ledger(sanitized, side)
        assert clean_facts == facts and np.array_equal(clean_features, features)
        for ply in sorted(facts)[::max(1, len(facts)//3)]:
            prefix_facts, prefix_features = private_ledger(sanitized, side, ply)
            assert prefix_facts == {k: v for k, v in facts.items() if k <= ply}
            assert np.array_equal(prefix_features, features[:ply+1])
        # Seal facts before using truth for a soundness audit.
        fact_path = folder / f'{entry["id"]}-{side}-facts.json'
        save(fact_path, {k: asdict(v) for k, v in facts.items()})
        private, targets, audit = audit_export(replay, side)
        assert np.array_equal(private['features'], features)
        assert set(private['decisions']) == set(facts)
        for index, ply in enumerate(private['decisions']):
            result = analyze_placement(targets[index], facts[int(ply)])
            assert not result['reasons'], (entry['id'], side, int(ply), result)
        streams.append(dict(**private, side=side))  # Deliberately omit labels.
        ledgers.append(facts)
        save(folder / f'{entry["id"]}-{side}-audit.json', dict(**audit,
            truePlacementsPassed=len(targets), typedLedgerRedactionPassed=True,
            typedLedgerPrefixPassed=True, factsSha256=sha(fact_path)))
    return streams, ledgers


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--plan', type=Path, required=True)
    args = parser.parse_args()
    plan = read(args.plan)
    output = ROOT / plan['output']
    output.mkdir(exist_ok=False)
    started = time.monotonic()
    def expired(*_):
        raise TimeoutError('Registered inventory diagnostic wall budget exceeded')
    signal.signal(signal.SIGALRM, expired)
    signal.alarm(plan['wallSeconds'])
    try:
        with compute_slot(plan['id']):
            setup()
            for name, expected in plan['hashes'].items():
                assert sha(ROOT / name) == expected, name
            save(output / 'protocol.json', plan)
            save(output / 'environment.json', dict(python=sys.version, executable=sys.executable,
                platform=platform.platform(), torch=torch.__version__, numpy=np.__version__,
                chess=chess.__version__, threads=torch.get_num_threads(), device='cpu'))
            qualification = synthetic_checks(plan['qualificationSeed'])
            save(output / 'synthetic.json', qualification)
            prepared = []
            for entry in plan['games']:
                assert entry['split'] == 'train'
                streams, facts = prepare(entry, output)
                prepared.append((entry, streams, facts))
            save(output / 'data-audit.json', dict(passed=True, games=len(prepared),
                groups=len({x[0]['group'] for x in prepared}), testOrValidationOpened=False))
            # All soundness/private-data gates precede any model sampling.
            summaries = {}
            for name, selected in sorted(plan['models'].items()):
                checkpoint = torch.load(ROOT / selected['checkpoint'], map_location='cpu', weights_only=True)
                assert name == f'{checkpoint["arm"]}-{checkpoint["seed"]}'
                model = JointBelief().eval(); model.load_state_dict(checkpoint['state'])
                rows = []; arrays = {}; counts = Counter(); invalid = 0; total = 0; context_number = 0
                arm_started = time.monotonic()
                for entry, streams, ledgers in prepared:
                    for stream, facts in zip(streams, ledgers):
                        for index in context_indices(stream):
                            ply = int(stream['decisions'][index])
                            seed = plan['samplingSeed'] + context_number
                            tokens = draw(model, stream, index, name.startswith('joint-'), seed)
                            identifier = f'{entry["id"]}-{stream["side"]}-{ply}'
                            arrays[identifier] = tokens.astype(np.int8)
                            audits = [analyze_placement(row, facts[ply]) for row in tokens]
                            bad = [i for i, audit in enumerate(audits) if audit['reasons']]
                            reasons = Counter(reason for audit in audits for reason in audit['reasons'])
                            counts.update(reasons); invalid += len(bad); total += len(tokens)
                            rows.append(dict(game=entry['id'], group=entry['group'], side=stream['side'],
                                ply=ply, seed=seed, samples=len(tokens), invalid=len(bad), reasons=dict(reasons),
                                firstInvalid=dict(index=bad[0], **audits[bad[0]]) if bad else None))
                            context_number += 1
                assert context_number and total == 64 * context_number
                with (output / (name+'-draws.npz')).open('xb') as f:
                    np.savez_compressed(f, **arrays)
                save(output / (name+'-contexts.json'), rows)
                summaries[name] = dict(contexts=context_number, draws=total, invalid=invalid,
                    invalidFraction=invalid/total, reasons=dict(counts),
                    contextsWithInvalid=sum(r['invalid'] > 0 for r in rows),
                    seconds=time.monotonic()-arm_started)
                print(name, summaries[name], flush=True)
            for name, expected in plan['hashes'].items():
                assert sha(ROOT / name) == expected, name
            investigate = all(summaries[f'joint-{seed}']['invalidFraction'] >= plan['minimumFraction']
                              for seed in plan['modelSeeds'])
            save(output / 'review.json', dict(integrityPassed=True, summaries=summaries,
                mechanismGatePassed=investigate, seconds=time.monotonic()-started,
                next='Separately design a feasibility-constrained proposal model' if investigate else 'Defer inventory constraint hypothesis',
                strengthEvidence=False, improvesPrediction=False, training=False,
                fullHistoryCertificate=False, defaultChanged=False, automaticGames=False))
    except BaseException as exc:
        save(output / 'failure.json', dict(error=repr(exc), traceback=traceback.format_exc()))
        raise
    finally:
        signal.alarm(0)


if __name__ == '__main__':
    main()
