"""Preregistered final-selector ablation on saved private small-belief tables.

Seal all policy outputs before loading referee boards for a separate one-ply
audit. This is neither a new search nor a counterfactual game-strength test.
"""
import argparse
from collections import Counter
import copy
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import time
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'vendor/mit-starter')]


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def save(path, value):
    path.write_text(json.dumps(value, indent=2)+'\n')


def verify(plan):
    for path, digest in plan['hashes'].items():
        assert sha(ROOT/path) == digest, path


def worker(plan, out):
    import chess
    from fow_chess.p_enum.enumerator import _obs_piece_bitmasks
    from benchmarks.misty_belief_rules_audit.redundancy import private_fixture
    from benchmarks.misty_bridge.adapter import PrivateHistory, infer_ep
    from benchmarks.misty_resilience.guard import finish
    from benchmarks.misty_checkpoint_replay.tactical import choose
    from benchmarks.misty_checkpoint_replay.recovery import extend_digest

    verify(plan)
    decisions, skipped = [], Counter()
    for case in plan['cases']:
        side = case['color'] == 'white'
        wire, own = private_fixture(ROOT/case['replay'], case['color'])
        metrics = {r['ply']: r for r in map(json.loads, (ROOT/case['metrics']).read_text().splitlines())}
        history = PrivateHistory(side)
        digest = hashlib.sha256(b'uci-misty-v5').hexdigest()
        for ply in range(max(wire)+1):
            obs = history.accept(wire[ply])
            if ply:
                move = chess.Move.from_uci(own[ply-1]) if (ply % 2 == 1) == side else None
                w, b = _obs_piece_bitmasks(obs)
                ev = (move is not None, (move.from_square, move.to_square, move.promotion or 0) if move else (0,0,0),
                      int(obs.visibility_mask), [*w,*b],
                      -1 if obs.own_capture_square is None else int(obs.own_capture_square),
                      -1 if obs.opp_capture_landing_square is None else int(obs.opp_capture_landing_square))
                digest = extend_digest(digest, ev)
            if ply not in metrics:
                continue
            row = metrics[ply]
            assert row['endpoint'] == ply and row['digest'] == digest
            assert own[ply] == row['move']
            table = row.get('kingGuard') or {}
            n = row['currentWorlds']
            if not (0 < n <= 64 and row['enumerationComplete']):
                skipped['not complete small retained support'] += 1
                continue
            if not (table.get('completed') and table['worlds'] == n):
                skipped['no whole-support risk scan'] += 1
                continue
            assert table['endpoint'] == ply and table['digest'] == digest
            assert row['snapshot']['endpoint'] == ply and row['snapshot']['digest'] == digest
            assert row['snapshot']['size'] == n
            legal = history.legal_moves()
            keys = {m.uci() for m in legal}
            assert set(table['counts']) == keys
            assert all(pair[0] == n and 0 <= pair[1] <= n for pair in table['counts'].values())
            guards = row.get('guards') or []
            if not guards or not guards[0].get('input'):
                skipped['no saved pre-guard proposal'] += 1
                continue
            proposed = chess.Move.from_uci(guards[0]['input'])
            home = 0 if side else 56
            if proposed not in legal and wire[ply][proposed.from_square] == ('K' if side else 'k') and proposed.from_square == home+4 and proposed.to_square in (home, home+7):
                proposed = chess.Move(home+4, home+(2 if proposed.to_square == home else 6))
            if proposed not in legal or proposed.uci() not in table['values']:
                skipped['proposal absent from comparable legal values'] += 1
                continue
            royal = tuple(s for s, c in enumerate(wire[ply]) if c == ('k' if side else 'K'))
            turn = SimpleNamespace(endpoint=ply, digest=digest, king_guard=copy.deepcopy(table),
                                   legal_moves=legal, visible_enemy_kings=royal, evidence_guard=[])
            baseline = finish(turn, proposed).uci()
            candidate, reason = choose(proposed.uci(), counts=table['counts'], values=table['values'],
                support_worlds=n, scan_complete=True, support_complete=True, certified_subset=True,
                endpoint=ply, scan_endpoint=table['endpoint'], digest=digest, scan_digest=table['digest'],
                visible_royal_capture=proposed.to_square in royal)
            assert baseline in keys and candidate in keys and row['move'] in keys
            decisions.append(dict(case=case['id'], replay=case['replay'], color=case['color'], ply=ply,
                worlds=n, digest=digest, coverage=row['snapshot']['coverage'], inheritedApproximation=row['truncated'],
                privateObservation=wire[ply], ownRights=history.rights,
                inferredEp=infer_ep(history.previous, history.current, side),
                raw=proposed.uci(), confidence=baseline, conservative=candidate, historical=row['move'],
                reason=reason, counts=table['counts'], values=table['values'],
                baselineReason=turn.evidence_guard, changed=candidate != baseline))

    # Commit all proposals before the post-decision evaluator reads referee truth.
    save(out/'selections.json', decisions)
    sealed = sha(out/'selections.json')
    save(out/'selection-seal.json', dict(sha256=sealed, count=len(decisions),
         createdAt=datetime.now(timezone.utc).isoformat(), refereeTruthUsed=False, skipped=dict(skipped)))
    audits = post_audit(decisions)
    assert sha(out/'selections.json') == sealed
    save(out/'post-decision-audit.json', audits)
    changed = [a for a in audits if a['changed']]
    helped = [a for a in changed if a['risk']['confidence'] and not a['risk']['conservative']]
    harmed = [a for a in changed if not a['risk']['confidence'] and a['risk']['conservative']]
    totals = {arm: sum(a['risk'][arm] for a in audits) for arm in ('raw','confidence','conservative','historical')}
    result = dict(completed=True, integrityPassed=True, games=len(plan['cases']), eligibleDecisions=len(audits),
        skipped=dict(skipped), changedDecisions=len(changed), changedGames=len({a['case'] for a in changed}),
        avoidedImmediateLosses=len(helped), introducedImmediateLosses=len(harmed),
        immediateLosses=totals,
        gatePassed=len(changed)>=2 and len({a['case'] for a in changed})>=2 and len(helped)>0 and not harmed,
        changed=changed, selectionSha256=sealed, strengthEvidence=False, controllerInstalled=False,
        limitations=plan['limitations'])
    verify(plan)
    save(out/'result.json', result)
    print(json.dumps({k:v for k,v in result.items() if k not in ('changed','limitations')}), flush=True)


def post_audit(decisions):
    """Only this phase reads the full board. No feedback to the selectors."""
    import chess
    from referee import FowBoard, fow_moves
    replays, audits = {}, []
    for row in decisions:
        path = row['replay']
        if path not in replays:
            replays[path] = json.loads((ROOT/path).read_text())
        replay = replays[path]; frame = replay['frames'][row['ply']]
        assert frame['ply'] == row['ply'] and frame[row['color']] == row['privateObservation']
        board = FowBoard(None)
        board.set_piece_map({s:chess.Piece.from_symbol(c) for s,c in enumerate(frame['board']) if c in 'PNBRQKpnbrqk'})
        board.turn = row['color'] == 'white'; board.castling_rights = row['ownRights']; board.ep_square = row['inferredEp']
        legal = set(fow_moves(board)); risks, details = {}, {}
        for arm in ('raw','confidence','conservative','historical'):
            move = chess.Move.from_uci(row[arm]); assert move in legal
            after = board.copy(); after.push(move)
            king = after.king(board.turn); enemy = after.king(not board.turn)
            attackers = list(after.attackers(not board.turn, king)) if king is not None and enemy is not None else []
            risks[arm] = king is None or bool(attackers)
            details[arm] = dict(move=row[arm], king=chess.square_name(king) if king is not None else None,
                attackers=[dict(square=chess.square_name(s),piece=after.piece_at(s).symbol(),
                    visibleBefore=row['privateObservation'][s]!='?') for s in attackers],
                modeled=row['counts'][row[arm]], value=row['values'].get(row[arm]))
            if arm == 'historical':
                actual_next = replay['frames'][row['ply']+1]
                encoded = ''.join(after.piece_at(s).symbol() if after.piece_at(s) else '-' for s in range(64))
                assert actual_next['move'] == row[arm] and encoded == actual_next['board']
        audits.append(dict(case=row['case'],ply=row['ply'],worlds=row['worlds'],changed=row['changed'],
            risk=risks,details=details,refereeTruthUsedOnlyAfterSelectionSeal=True))
    return audits


def main():
    p=argparse.ArgumentParser(); p.add_argument('--plan',type=Path,required=True); p.add_argument('--worker',action='store_true')
    a=p.parse_args(); plan=json.loads(a.plan.read_text()); out=ROOT/plan['output']
    if a.worker:
        worker(plan,out); return
    from benchmarks.compute_slot import compute_slot
    from benchmarks.misty_descendant_search.macos_diagnostic import tree_rss
    out.mkdir(parents=True,exist_ok=False)
    with compute_slot(plan['id']) as fd:
        verify(plan); save(out/'protocol.json',plan)
        source=out/'source-snapshot'; source.mkdir()
        for name in plan['hashes']:
            if name.startswith('benchmarks/'):
                dest=source/name; dest.parent.mkdir(parents=True,exist_ok=True); dest.write_bytes((ROOT/name).read_bytes())
        runtime=json.loads((ROOT/plan['manifest']).read_text())
        start=time.monotonic(); peak=0; error=None
        cmd=['nice','-n','10',runtime['pythonPath'],str(Path(__file__).resolve()),'--plan',str(a.plan.resolve()),'--worker']
        with (out/'stdout.txt').open('x') as stdout,(out/'stderr.txt').open('x') as stderr:
            child=subprocess.Popen(cmd,cwd=ROOT,stdout=stdout,stderr=stderr,start_new_session=True,pass_fds=(fd,),
                env=dict(os.environ,OPENBLAS_NUM_THREADS='1',RAYON_NUM_THREADS='1'))
            try:
                while child.poll() is None:
                    peak=max(peak,tree_rss(child.pid))
                    if peak>6*1024**3:raise RuntimeError('memory limit')
                    if time.monotonic()-start>plan['wallSeconds']:raise TimeoutError('wall limit')
                    time.sleep(.2)
            except BaseException as exc:
                error=repr(exc)
                if child.poll() is None:
                    os.killpg(child.pid,signal.SIGTERM)
                    try:child.wait(timeout=5)
                    except subprocess.TimeoutExpired:os.killpg(child.pid,signal.SIGKILL);child.wait()
            rc=child.wait()
        verify(plan)
        save(out/'execution.json',dict(command=cmd,returncode=rc,error=error,seconds=time.monotonic()-start,peakRssBytes=peak))
        assert rc==0 and error is None, 'Failed attempt preserved'
        print((out/'stdout.txt').read_text())


if __name__=='__main__':main()
