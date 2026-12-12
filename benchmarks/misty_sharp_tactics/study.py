"""Read-only short-tactic diagnostic on exact singleton private beliefs.

No playing controller imports this module. A missed irreversible forcing reply
is conditional on the root move not already ending in a historical repetition.
Absence of a certificate is not a claim that the move is safe or wins.
"""
import argparse
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'vendor/mit-starter')]
from benchmarks.compute_slot import compute_slot
from benchmarks.misty_forcing_proof.proof import certify_move
from benchmarks.sketch5_parallel import run_logged, save, sha
from referee import FowBoard, fow_moves, observation, outcome, position_key
import chess


def read(path):
    return json.loads(Path(path).read_text())


def analyze(context, seconds, nodes):
    board = FowBoard(context['fen'])
    side = context['side'] == 'white'
    assert board.turn == side and observation(board, side) == context['observation']
    assert board.king(side) is not None and board.king(not side) is not None
    assert not board.is_attacked_by(side, board.king(not side)), 'Already terminal private root'
    choices = sorted(fow_moves(board), key=lambda m: m.uci())
    assert context['chosen'] in [m.uci() for m in choices]
    start = time.monotonic(); deadline = start+seconds
    used = 0; actions = []; incomplete = False
    losing = '0-1' if side else '1-0'
    for move in choices:
        if time.monotonic() >= deadline or used >= nodes:
            incomplete = True; break
        child = board.copy(stack=False); child.push(move); used += 1
        terminal = outcome(child, Counter({position_key(child): 1}))
        record = dict(move=move.uci(), irreversible=board.is_irreversible(move),
            immediateTerminal=terminal, forcingReply=None, certificatesTested=0,
            classification='no certified irreversible forcing reply')
        if terminal is not None:
            record['classification'] = 'immediate loss' if terminal[0] == losing else 'terminal nonloss'
        else:
            # This is a derived, single-world calculation from OUR exact belief.
            # It does not assert that the opponent knows the full board.
            child_fen = child.fen(en_passant='fen')
            private = observation(child, not side)
            digest = hashlib.sha256(child_fen.encode()).hexdigest()
            snapshot = dict(coverage='exact', size=1, endpoint=1, generation=1, digest=digest)
            for reply in sorted(fow_moves(child), key=lambda m: m.uci()):
                if not (child.piece_type_at(reply.from_square) == chess.PAWN or child.is_capture(reply)):
                    continue
                result = certify_move(roots=[child_fen], private_observation=private,
                    side=not side, move=reply.uci(), snapshot=snapshot, endpoint=1,
                    digest=digest, generation=1, inherited_truncation=False,
                    dropped_continuations=0, deadline=deadline,
                    max_nodes=max(0, nodes-used), max_worlds=1)
                used += result['nodes']; record['certificatesTested'] += 1
                if result['status'] == 'incomplete':
                    incomplete = True; break
                if result['certified']:
                    record.update(classification='forcing reply certified',
                        forcingReply=reply.uci(), certificate=result,
                        conditionalOnRootNotHistoricallyRepeating=not (
                            board.piece_type_at(move.from_square) == chess.PAWN or board.is_capture(move)))
                    break
            if incomplete:
                break
        actions.append(record)
    complete = not incomplete and len(actions) == len(choices) and time.monotonic() < deadline
    if not complete:
        incomplete = True
    return dict(complete=complete, actions=actions, totalLegalActions=len(choices),
        nodes=used, seconds=time.monotonic()-start, privateOnly=True,
        conditionalGeometry=True, strengthEvidence=False)


def contracts():
    fen = 'k7/8/8/8/8/5N2/4BbP1/4RK1q w - - 0 1'
    results = []
    for mirror in (False, True):
        board = FowBoard(fen)
        if mirror:
            board = FowBoard(board.mirror().fen(en_passant='fen'))
        side = board.turn
        context = dict(fen=board.fen(en_passant='fen'), side='white' if side else 'black',
            observation=observation(board, side), chosen='f6g8' if mirror else 'f3g1')
        result = analyze(context, 15, 250000)
        assert result['complete']
        by_move = {a['move']: a for a in result['actions']}
        assert by_move[context['chosen']]['classification'] == 'forcing reply certified'
        escape = 'f8f7' if mirror else 'f1f2'
        assert by_move[escape]['classification'] == 'no certified irreversible forcing reply'
        immediate = 'e7d8' if mirror else 'e2d1'
        assert by_move[immediate]['classification'] == 'immediate loss'
        expired = analyze(context, -1, 250000)
        assert not expired['complete'] and not expired['actions']
        limited = analyze(context, 15, 0)
        assert not limited['complete'] and not limited['actions']
        results.append(dict(mirror=mirror, nodes=result['nodes'], passed=True))
    return dict(passed=True, cases=results, semantics='Irreversible opponent forcing reply; historical root repetition not inferred.')


def select(plan):
    base = ROOT/plan['sourceOutput']
    groups = read(base/'screen-summary.json')['games']
    chosen = []
    for opponent in plan['opponents']:
        for score, count in ((0., 2), (1., 1)):
            chosen += [g for g in groups[opponent] if g['score'] == score][:count]
    assert [dict(opponent=g['opponent'], seed=g['seed'], color=g['color']) for g in chosen] == plan['selectedGames']
    contexts = []; inventory = []; truth = {}
    for game in chosen:
        replay_path = base/game['replay']; replay = read(replay_path)
        rows_path = replay_path.with_name(replay_path.stem+'-metrics.jsonl')
        rows = [json.loads(line) for line in rows_path.read_text().splitlines()]
        prior_pruned = False; eligible = []
        for index, row in enumerate(rows):
            prior_pruned |= row['truncated'] or row['droppedContinuations'] > 0
            if (index < max(0, len(rows)-plan['lastOwnTurns']) or prior_pruned or
                    row['source'] not in ('search','search_checkpoint') or
                    not row['enumerationComplete'] or row['currentWorlds'] != 1):
                continue
            assert row['snapshot']['coverage'] == 'exact' and len(row['roots']) == 1
            assert row['snapshot']['endpoint'] == row['endpoint'] == row['ply']
            assert row['snapshot']['digest'] == row['digest']
            cid = f"{game['opponent']}-{game['seed']}-{game['color']}-ply{row['ply']}"
            frame = replay['frames'][row['ply']]
            context = dict(id=cid, fen=row['roots'][0], observation=frame[game['color']],
                side=game['color'], chosen=row['move'], ply=row['ply'], snapshot=row['snapshot'],
                guards=row['guards'], policyAction=row['policyAction'],
                inheritedTruncation=False, source=str(rows_path.relative_to(ROOT)))
            contexts.append(context); eligible.append(cid)
            truth[cid] = frame['board']  # Joined only after all private queries finish.
        inventory.append(dict(game=game, eligible=eligible, candidateDecisions=len(rows),
            emergencyDecisions=sum(r['source']=='emergency' for r in rows)))
    return contexts, inventory, truth


def child(plan, out):
    save(out/'contracts.json', contracts())
    contexts, inventory, truth = select(plan)
    save(out/'private-inputs.json', contexts); save(out/'inventory.json', inventory)
    rows = []
    for context in contexts:
        result = analyze(context, plan['caseSeconds'], plan['caseNodes'])
        rows.append(dict(id=context['id'], chosen=context['chosen'], result=result))
        save(out/'private-results.json', rows)
    posthoc = []
    for context, row in zip(contexts, rows, strict=True):
        board = FowBoard(context['fen'])
        text = ''.join(board.piece_at(s).symbol() if board.piece_at(s) else '-' for s in range(64))
        assert observation(board, board.turn) == context['observation']
        actions = {a['move']:a for a in row['result']['actions']}
        move = actions.get(context['chosen'])
        posthoc.append(dict(id=context['id'], exactPrivateBoardMatchesTruth=text == truth[context['id']],
            complete=row['result']['complete'], chosenClass=move['classification'] if move else None,
            uncertifiedAlternatives=[a['move'] for a in actions.values()
                if a['classification'] in ('no certified irreversible forcing reply','terminal nonloss')],
            chosenReply=move.get('forcingReply') if move else None))
    report = dict(passed=True, games=len(inventory), privateContexts=len(contexts),
        completeContexts=sum(r['result']['complete'] for r in rows),
        exactBoardMismatches=sum(not r['exactPrivateBoardMatchesTruth'] for r in posthoc),
        selectedImmediateLosses=sum(r['chosenClass']=='immediate loss' for r in posthoc),
        selectedCertifiedTraps=sum(r['chosenClass']=='forcing reply certified' for r in posthoc),
        comparisons=posthoc, privateInputSha256=sha(out/'private-inputs.json'),
        newGames=0, strengthEvidence=False, defaultChanged=False,
        limitation='Retrospective selected-game diagnostic. No certified reply does not mean safety; quiet root moves may have unknown historical repetition. Derived reply views are from our singleton private root, never referee truth.')
    save(out/'audit.json', report)
    return report


def main():
    parser = argparse.ArgumentParser(); parser.add_argument('--plan', type=Path, required=True)
    parser.add_argument('--child-output', type=Path); args = parser.parse_args(); plan = read(args.plan)
    if args.child_output:
        child(plan, args.child_output); return
    with compute_slot(plan['id']) as fd:
        out = ROOT/plan['output']; out.mkdir(parents=True, exist_ok=False)
        save(out/'protocol.json', plan)
        def verify():
            for name, digest in plan['hashes'].items():
                assert sha(ROOT/name) == digest, name
        try:
            verify(); assert read(ROOT/plan['prerequisite'])['passed']
            save(out/'progress.json', dict(status='running', checkedAt=datetime.now(timezone.utc).isoformat()))
            result = run_logged([sys.executable, __file__, '--plan', args.plan.resolve(),
                '--child-output', out/'analysis'], out/'analysis', 0, timeout=plan['wallSeconds'], slot_fd=fd)
            assert result['returncode'] == 0 and result['peakProcessTreeRssBytes'] < 6*1024**3
            verify(); report = read(out/'analysis/audit.json'); save(out/'audit.json', report)
            save(out/'progress.json', dict(status='completed', privateContexts=report['privateContexts'],
                checkedAt=datetime.now(timezone.utc).isoformat(), newGames=0, strengthEvidence=False))
        except BaseException as exc:
            save(out/'failure.json', dict(passed=False,error=repr(exc))); raise


if __name__ == '__main__':
    main()
