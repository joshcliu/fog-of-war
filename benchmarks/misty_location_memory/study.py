"""Separate private-only decision sealing and post-decision truth audit."""
import argparse
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'vendor/mit-starter')]
from benchmarks.misty_reachability.local import locked_job, save, sha


def private_pass(plan, out):
    from benchmarks.misty_bridge.adapter import PrivateHistory
    from benchmarks.misty_belief_rules_audit.redundancy import private_fixture
    from benchmarks.misty_location_memory.ledger import Ledger
    from benchmarks.misty_location_memory.policy import choose
    records = []
    for case in plan['cases']:
        wire, own = private_fixture(ROOT/case['replay'], case['color'])
        h = PrivateHistory(case['color'] == 'white'); ledger = Ledger(h.side)
        recent = []; rows = []; facts = []; update_cost = 0.; update_rows = []
        for ply, view in sorted(wire.items()):
            h.accept(view); start = time.monotonic()
            update = ledger.observe(view, ply, end=start+.02)
            elapsed = time.monotonic()-start; update_cost += elapsed
            assert update['completed'] and elapsed <= .02
            update_rows.append(dict(ply=ply, seconds=elapsed, report=update))
            if ledger.fact is not None: facts.append(dict(ply=ply, fact=ledger.snapshot(), seconds=elapsed))
            if ply in case['emergencyPlies']:
                legal = h.legal_moves(); arms = {}
                for enabled in ((False, True) if ply % 4 < 2 else (True, False)):
                    charged = update_cost if enabled else 0.
                    start = time.monotonic()
                    move, row = choose(h, legal, ledger, recent, enabled=enabled, end=start+.02-charged)
                    elapsed = time.monotonic()-start+charged
                    assert move in legal and row['completed'] and row['shieldGuard']['completed'] and row['hiddenCaptor']['completed'] and elapsed <= .02
                    if enabled: assert row['locationMemory']['completed']
                    arms['on' if enabled else 'off'] = dict(move=move.uci(), seconds=elapsed, result=row)
                assert h.current == view and arms['off']['result']['scores'] == arms['on']['result']['scores']
                rows.append(dict(ply=ply, original=own[ply], legal=[m.uci() for m in legal], arms=arms))
            if (ply % 2 == 0) == h.side: update_cost = 0.
            if ply in own: recent = (recent+[own[ply]])[-12:]
        assert len(rows) == len(case['emergencyPlies'])
        records.append(dict(id=case['id'], group=case['group'], color=case['color'], decisions=rows, facts=facts, updates=update_rows))
    save(out/'private-results.json', dict(cases=records, refereeTruthUsedForDecisions=False, strengthEvidence=False))
    print(json.dumps(dict(passed=True, histories=len(records), decisions=sum(len(r['decisions']) for r in records),
                         certifiedFactSnapshots=sum(len(r['facts']) for r in records))), flush=True)


def audit_pass(plan, private, out):
    from referee import FowBoard, fow_moves
    data = json.loads(private.read_text()); cases = {c['id']: c for c in plan['cases']}
    changes = []; counts = {}; fact_count = 0
    def attacks(board, uci, side):
        after = board.copy(stack=False); after.push_uci(uci)
        if after.king(not side) is None: return []
        return [dict(piece=after.piece_at(m.from_square).symbol(), move=m.uci())
                for m in fow_moves(after) if m.to_square == after.king(side)]
    for record in data['cases']:
        case = cases[record['id']]; replay = json.loads((ROOT/case['replay']).read_text())
        board = FowBoard(); side = case['color'] == 'white'
        decisions = {r['ply']: r for r in record['decisions']}; facts = {r['ply']: r['fact'] for r in record['facts']}
        summary = counts.setdefault(case['group'], dict(histories=0, facts=0, emergencies=0, changed=0,
            offImmediateLosses=0, onImmediateLosses=0, additionalAvoidances=0, newImmediateLosses=0,
            avoidanceHistories=[], regressionHistories=[]))
        summary['histories'] += 1
        for frame in replay['frames']:
            ply = frame['ply']
            if ply: board.push_uci(frame['move'])
            assert ''.join(board.piece_at(s).symbol() if board.piece_at(s) else '-' for s in range(64)) == frame['board']
            if ply in facts:
                fact = facts[ply]; actual = board.piece_at(fact['square'])
                assert actual and actual.color != side and actual.piece_type in fact['types'], (case['id'], ply, fact)
                assert fact['certifiedThroughPly'] == ply
                fact_count += 1; summary['facts'] += 1
            if ply not in decisions: continue
            r = decisions[ply]; assert set(r['legal']) == {m.uci() for m in fow_moves(board)}
            off, on = r['arms']['off'], r['arms']['on']
            before, after = attacks(board, off['move'], side), attacks(board, on['move'], side)
            saved, regressed = bool(before) and not after, bool(after) and not before
            summary['emergencies'] += 1; summary['changed'] += off['move'] != on['move']
            summary['offImmediateLosses'] += bool(before); summary['onImmediateLosses'] += bool(after)
            summary['additionalAvoidances'] += saved; summary['newImmediateLosses'] += regressed
            for condition, key in ((saved, 'avoidanceHistories'), (regressed, 'regressionHistories')):
                if condition and case['id'] not in summary[key]: summary[key].append(case['id'])
            if off['move'] != on['move']:
                changes.append(dict(id=case['id'], group=case['group'], ply=ply, color=case['color'],
                    replay=case['replay'], private=frame[case['color']], off=off['move'], on=on['move'],
                    offAttackers=before, onAttackers=after, inference=on['result']['locationMemory'], scores=on['result']['scores']))
    assert fact_count == sum(len(c['facts']) for c in data['cases'])
    dev, val = counts['development'], counts['validation']
    passed = val['additionalAvoidances'] >= 2 and len(val['avoidanceHistories']) >= 2 and not val['newImmediateLosses'] and not dev['newImmediateLosses']
    result = dict(passed=passed, integrityPassed=True, conservativeFactsChecked=fact_count, counts=counts,
        changes=changes, privateResultsSha256=sha(private), strengthEvidence=False,
        selectionRule=plan['selectionRule'], limitation='Historical one-ply exposure comparison; no posterior probabilities or game-strength claim')
    save(out/'gate.json', result)
    print(json.dumps(dict(passed=True, efficacyGatePassed=passed, conservativeFactsChecked=fact_count, counts=counts)), flush=True)


def main():
    p = argparse.ArgumentParser(); p.add_argument('--plan', type=Path, required=True)
    p.add_argument('--stage', choices=('private', 'audit')); p.add_argument('--private', type=Path)
    p.add_argument('--output', type=Path); a = p.parse_args(); plan = json.loads(a.plan.read_text())
    if a.stage == 'private': private_pass(plan, a.output); return
    if a.stage == 'audit': audit_pass(plan, a.private, a.output); return
    with locked_job(a.plan) as job:
        python = job.runtime['pythonPath']
        regression = job.run('checks', [python, ROOT/'benchmarks/misty_location_memory/checks.py', '--seed', plan['seed']], 120)
        assert json.loads((regression/'stdout.txt').read_text().splitlines()[-1])['passed']
        private = job.run('private-replay', [python, __file__, '--plan', a.plan.resolve(), '--stage', 'private', '--output', job.out/'private-replay'], 180)
        audit = job.run('post-decision-audit', [python, __file__, '--plan', a.plan.resolve(), '--stage', 'audit', '--private', private/'private-results.json', '--output', job.out/'post-decision-audit'], 180)
        save(job.out/'gate.json', json.loads((audit/'gate.json').read_text()))


if __name__ == '__main__': main()
