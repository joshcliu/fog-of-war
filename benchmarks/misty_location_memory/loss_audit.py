"""Explain sealed emergency losses; never produce or change a bot decision."""
import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'vendor/mit-starter')]
from benchmarks.misty_reachability.local import locked_job, save, sha


def audit(plan, output):
    import chess
    from referee import FowBoard, fow_moves
    from benchmarks.misty_belief_rules_audit.redundancy import private_fixture
    from benchmarks.misty_bridge.adapter import decode
    sealed = json.loads((ROOT/plan['sealedDecisions']).read_text())
    cases = {c['id']: c for c in plan['cases']}
    losses = []
    for record in sealed['cases']:
        case = cases[record['id']]; side = case['color'] == 'white'
        wire, own = private_fixture(ROOT/case['replay'], case['color'])
        decisions = {r['ply']: r for r in record['decisions']}
        replay = json.loads((ROOT/case['replay']).read_text()); board = FowBoard()
        for frame in replay['frames']:
            ply = frame['ply']
            if ply: board.push_uci(frame['move'])
            if ply not in decisions: continue
            selected = decisions[ply]['arms']['off']['move']
            after = board.copy(stack=False); after.push_uci(selected)
            if after.king(not side) is None: continue
            attackers = [m for m in fow_moves(after) if m.to_square == after.king(side)]
            if not attackers: continue
            previous = wire[ply-1]; current = wire[ply]
            _, old = decode(previous); _, new = decode(current)
            vanished = [s for s, p in old.items() if p.color == side and new.get(s) != p]
            missing = [dict(square=chess.square_name(s), piece=old[s].symbol(),
                            hidden=current[s] == '?') for s in vanished]
            # A pawn victim can be displaced from the captor only on the EP
            # victim rank. Do not infer even on that rank when history might
            # exclude EP; this audit deliberately uses the narrower condition.
            target = vanished[0] if len(vanished) == 1 else None
            guaranteed_pawn_capture = target is not None and old[target].piece_type == chess.PAWN and (
                current[target] == '?' and chess.square_rank(target) != (3 if side else 4))
            losses.append(dict(id=case['id'], group=case['group'], color=case['color'], ply=ply,
                move=selected, replay=case['replay'], private=current, previousPrivate=previous,
                lastOwnMove=own.get(ply-2), disappearedOwn=missing,
                attackers=[dict(move=m.uci(), piece=after.piece_at(m.from_square).symbol(),
                                sourceCurrentlyVisible=current[m.from_square] != '?') for m in attackers],
                certainHiddenPawnCaptorOutsideEpRank=guaranteed_pawn_capture,
                actualThreatFromThatCaptor=guaranteed_pawn_capture and any(m.from_square == target for m in attackers)))
    counts = {}
    for group in ('development', 'validation'):
        rows = [r for r in losses if r['group'] == group]
        counts[group] = dict(immediateExposures=len(rows),
            certainPawnCaptorCases=sum(r['certainHiddenPawnCaptorOutsideEpRank'] for r in rows),
            actualThreatFromThatCaptor=sum(r['actualThreatFromThatCaptor'] for r in rows),
            distinctThreatHistories=sorted({r['id'] for r in rows if r['actualThreatFromThatCaptor']}))
    expected = json.loads((ROOT/plan['sealedGate']).read_text())
    assert all(counts[g]['immediateExposures'] == expected['counts'][g]['offImmediateLosses'] for g in counts)
    result = dict(passed=True, diagnosticOnly=True, strengthEvidence=False, counts=counts, losses=losses,
                  sealedDecisionsSha256=sha(ROOT/plan['sealedDecisions']),
                  note='Post-decision explanation of unchanged sealed moves; no new policy or efficacy test.')
    save(output/'losses.json', result)
    print(json.dumps(dict(passed=True, counts=counts)), flush=True)


def main():
    p = argparse.ArgumentParser(); p.add_argument('--plan', type=Path, required=True)
    p.add_argument('--audit', action='store_true'); p.add_argument('--output', type=Path)
    a = p.parse_args(); plan = json.loads(a.plan.read_text())
    if a.audit: audit(plan, a.output); return
    with locked_job(a.plan) as job:
        folder = job.run('audit', [job.runtime['pythonPath'], __file__, '--plan', a.plan.resolve(),
                                   '--audit', '--output', job.out/'audit'], 60)
        save(job.out/'gate.json', json.loads((folder/'losses.json').read_text()))


if __name__ == '__main__': main()
