"""Development-only material/king-risk frontier around first persistent losses.

Enumerates each privately legal own move and every hypothetical immediate reply.
No new bot choices, search, Stockfish, posterior fitting or strength games.
"""
import argparse
from collections import Counter
from datetime import datetime, timezone
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'vendor/mit-starter')]
import chess
from referee import FowBoard, fow_moves, observation, outcome, position_key
from benchmarks.compute_slot import compute_slot
from benchmarks.sketch5_parallel import run_logged, save, sha


def read(path):
    return json.loads(Path(path).read_text())


def balance(board, side):
    # Independent bitboard accounting; no engine or material guard dependency.
    return sum(value * ((board.pieces_mask(piece, side)).bit_count() -
                       (board.pieces_mask(piece, not side)).bit_count())
               for piece, value in [(1, 100), (2, 320), (3, 330), (4, 500), (5, 900)])


def select(plan, out):
    base = ROOT / plan['sourceOutput']
    summaries = read(base / 'screen-summary.json')
    events = read(ROOT / plan['materialInventory'])
    first = {}
    for g in events['games']:
        e = next((e for e in g['events'] if e['fourPlyDeltaCp'] is not None and e['fourPlyDeltaCp'] <= -300), None)
        if e:
            first[(g['opponent'], g['seed'], g['color'])] = e['ply']
    cases, metadata = [], []
    for opponent in plan['opponents']:
        for g in summaries['games'][opponent]:
            key = opponent, g['seed'], g['color']
            if key not in first:
                continue
            path = base / g['replay']; replay = read(path)
            rows = [json.loads(l) for l in path.with_name(path.stem + '-metrics.jsonl').read_text().splitlines()]
            center = next(i for i, row in enumerate(rows) if row['ply'] == first[key])
            for i in range(max(0, center - 2), center + 1):
                row = rows[i]; gid = f"{opponent}-{g['seed']}-{g['color']}"
                case = dict(id=f"{gid}-{row['ply']}", game=gid, side=g['color'], ply=row['ply'],
                    observation=replay['frames'][row['ply']][g['color']], chosen=row['move'],
                    roots=row['roots'], source=row['source'],
                    values=(row.get('kingGuard') or {}).get('values', {}),
                    reportedWorlds=row['currentWorlds'], enumerationComplete=row['enumerationComplete'],
                    truncated=row['truncated'])
                cases.append(case)
                metadata.append(dict(id=case['id'], score=g['score'], offsetOwnTurns=i-center))
    save(out / 'private-inputs.json', dict(cases=cases, outcomeSelectedDevelopmentOnly=True,
         refereeTruthIncluded=False))
    save(out / 'selection-metadata.json', metadata)
    save(out / 'selection.json', dict(games=len(first), cases=len(cases)))


def action_matrix(case):
    if not case['roots']:
        return dict(id=case['id'], source=case['source'], roots=0, actions={}, chosen=case['chosen'])
    side = case['side'] == 'white'
    boards = [FowBoard(f) for f in case['roots']]
    legal = sorted(m.uci() for m in fow_moves(boards[0]))
    assert case['chosen'] in legal
    for b in boards:
        assert b.turn == side and observation(b, side) == case['observation']
        assert sorted(m.uci() for m in fow_moves(b)) == legal
        assert outcome(b, Counter({position_key(b): 1})) is None
    actions = {}
    for key in legal:
        mv = chess.Move.from_uci(key); loss = []; king = 0; terminal_other = 0
        for b in boards:
            start = balance(b, side); b.push(mv)
            terminal = outcome(b, Counter({position_key(b): 1}))
            if terminal:
                king += terminal[1] == 'King capturable'
                terminal_other += terminal[1] != 'King capturable'
                loss.append(0); b.pop(); continue
            worst = 0
            for reply in fow_moves(b):
                if not b.is_capture(reply) and not reply.promotion:
                    continue
                b.push(reply); worst = max(worst, start - balance(b, side)); b.pop()
            loss.append(worst); b.pop()
        actions[key] = dict(used=len(boards), king=king, otherTerminal=terminal_other,
            lossPerRootCp=loss, sumWorstReplyLossCp=sum(loss),
            rootsWithLargeLoss=sum(x>=300 for x in loss), value=case['values'].get(key))
    return dict(id=case['id'], source=case['source'], roots=len(boards), chosen=case['chosen'],
        reportedWorlds=case['reportedWorlds'], enumerationComplete=case['enumerationComplete'],
        truncated=case['truncated'], actions=actions)


def analyze(plan, out):
    inputs = read(out / 'private-inputs.json'); results = []
    assert inputs['refereeTruthIncluded'] is False
    original = {r['id']: r for r in read(ROOT / plan['sealedForecasts'])}
    for c in inputs['cases']:
        result = action_matrix(c)
        previous = original[c['id']]
        assert len(c['roots']) == previous['rootCount']
        if c['roots']:
            chosen = result['actions'][c['chosen']]
            oracle_loss = [0] * len(c['roots'])
            for r in previous['negativeMaterialReplies'].values():
                for index, delta in zip(r['roots'], r['deltasCp'], strict=True):
                    oracle_loss[index] = max(oracle_loss[index], -delta)
            assert chosen['lossPerRootCp'] == oracle_loss
            assert chosen['king'] == previous['afterOwnTerminalRoots'].get('King capturable', 0)
        results.append(result)
    save(out / 'private-matrices.json', results)
    save(out / 'matrix-seal.json', dict(privateMatricesSha256=sha(out / 'private-matrices.json'),
        privateInputsSha256=sha(out / 'private-inputs.json'), cases=len(results),
        chosenActionAgreesWithSealedForecast=True))


def join(plan, out):
    seal = read(out / 'matrix-seal.json')
    assert seal['privateMatricesSha256'] == sha(out / 'private-matrices.json')
    assert seal['privateInputsSha256'] == sha(out / 'private-inputs.json')
    metadata = {m['id']: m for m in read(out / 'selection-metadata.json')}
    rows = []
    for r in read(out / 'private-matrices.json'):
        m = metadata[r['id']]
        row = dict(**m, chosen=r['chosen'], roots=r['roots'], source=r['source'],
                   lowerLossWithoutHigherKingRisk=[], noLargeLossWithoutHigherKingRisk=[],
                   lowerLossWithinExistingValueBand=[])
        if r['actions']:
            chosen = r['actions'][r['chosen']]
            row['chosenRisk'] = chosen
            finite_values = [a['value'] for a in r['actions'].values() if a['value'] is not None]
            best_value = max(finite_values) if finite_values else None
            for key, a in r['actions'].items():
                if a['king'] > chosen['king']:
                    continue
                if a['sumWorstReplyLossCp'] < chosen['sumWorstReplyLossCp']:
                    row['lowerLossWithoutHigherKingRisk'].append(key)
                    if a['value'] is not None and best_value is not None and best_value-a['value']<=.2:
                        row['lowerLossWithinExistingValueBand'].append(key)
                if a['rootsWithLargeLoss'] == 0:
                    row['noLargeLossWithoutHigherKingRisk'].append(key)
        rows.append(row)
    groups = {}
    for label, score in [('loss', 0), ('draw', .5), ('win', 1)]:
        groups[label] = {}
        for offset in (-2, -1, 0):
            selected = [r for r in rows if r['score']==score and r['offsetOwnTurns']==offset]
            groups[label][str(offset)] = dict(cases=len(selected), empty=sum(r['roots']==0 for r in selected),
                strictMaterialAlternative=sum(bool(r['lowerLossWithoutHigherKingRisk']) for r in selected),
                noLargeLossAlternative=sum(bool(r['noLargeLossWithoutHigherKingRisk']) for r in selected),
                materialAlternativeInExistingValueBand=sum(bool(r['lowerLossWithinExistingValueBand']) for r in selected))
    save(out / 'joined.json', rows)
    save(out / 'audit.json', dict(passed=True, **seal, groups=groups, newGames=0,
        strengthEvidence=False, defaultChanged=False, limitations=plan['limitations']))


def main():
    p = argparse.ArgumentParser(); p.add_argument('--plan', type=Path, required=True)
    p.add_argument('--stage', choices=('select', 'matrix', 'join')); a = p.parse_args()
    plan = read(a.plan); out = ROOT / plan['output']
    if a.stage:
        {'select':select, 'matrix':analyze, 'join':join}[a.stage](plan, out/'analysis'); return
    with compute_slot(plan['id']) as fd:
        out.mkdir(parents=True, exist_ok=False); save(out/'protocol.json', plan); attempts=[]
        def verify():
            for name, digest in plan['hashes'].items(): assert sha(ROOT/name)==digest, name
        try:
            verify(); assert read(ROOT/plan['prerequisite'])['passed']
            for stage in ('select', 'matrix', 'join'):
                save(out/'progress.json', dict(status='running', active=stage, attempts=attempts,
                    checkedAt=datetime.now(timezone.utc).isoformat()))
                result=run_logged([sys.executable,__file__,'--plan',a.plan.resolve(),'--stage',stage],
                    out/stage,0,timeout=plan['stageWallSeconds'],slot_fd=fd)
                attempts.append(dict(stage=stage,**result))
                assert result['returncode']==0 and result['peakProcessTreeRssBytes']<6*1024**3
                verify()
            save(out/'audit.json',read(out/'analysis/audit.json'))
            save(out/'progress.json',dict(status='completed',attempts=attempts,
                checkedAt=datetime.now(timezone.utc).isoformat()))
        except BaseException as exc:
            save(out/'failure.json',dict(error=repr(exc),attempts=attempts)); raise


if __name__=='__main__': main()
