"""Full deployment smoke against the official baseline, never a strength score."""
import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'vendor/mit-starter')]
from referee import run_match
from benchmarks.misty_idle_budget.match import audit_idle
from benchmarks.misty_v1_opponents.decision_contract import audit_decision
from benchmarks.misty_soft_selection.startup_contract import audit_startup


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--plan', type=Path, required=True)
    p.add_argument('--color', choices=('white','black'), required=True)
    p.add_argument('--output', type=Path, required=True)
    a = p.parse_args()
    plan = json.loads(a.plan.read_text())
    manifest = json.loads((ROOT/plan['manifest']).read_text())
    payload = ROOT/plan['output']/'relocated'
    a.output.mkdir(exist_ok=False, parents=True)
    metrics = a.output/'candidate.jsonl'
    candidate = [manifest['python'], '-I', '-S', '-B', str(payload/'launch.py'),
                 '--seed', str(plan['smokeSeed']), '--metrics', str(metrics)]
    opponent = [manifest['python'], str(ROOT/'vendor/mit-starter/baseline.py'),
                '--seed', str(plan['smokeSeed']+1000000)]
    commands = [candidate, opponent] if a.color == 'white' else [opponent, candidate]
    (a.output/'commands.json').write_text(json.dumps(commands, indent=2)+'\n')
    replay = run_match(*commands, base=180., increment=2., max_plies=1000,
        white_name='Fogitos v5 diagnostics' if a.color == 'white' else 'Official baseline',
        black_name='Fogitos v5 diagnostics' if a.color == 'black' else 'Official baseline')
    (a.output/'replay.json').write_text(json.dumps(replay, indent=2)+'\n')
    result = dict(passed=False, result=replay['result'], reason=replay['reason'],
                  failure=replay.get('failedSide'), color=a.color, strengthEvidence=False)
    try:
        assert not replay.get('failedSide') and replay['result'] != '*'
        assert not replay.get('warnings') and not replay['protocol'].get('truncated')
        result['startup'] = audit_startup(replay)
        rows = [json.loads(line) for line in metrics.read_text().splitlines()]
        frames = replay['frames']
        plies = list(range(0 if a.color == 'white' else 1, len(frames)-1, 2))
        assert len(rows) == len(plies) and rows
        for row, ply in zip(rows, plies):
            assert row['ply'] == ply and row['move'] == frames[ply+1]['move']
            audit_decision(row, frames[ply][a.color], a.color)
            audit_idle(row)
            assert row['catastropheShortcircuit']['enabled']
            assert row['arenaLogging']['droppedRecords'] == 0
            assert row['arenaLogging']['seconds'] < .05
            side = ply % 2
            charged = frames[ply]['clocks'][side]+2.-frames[ply+1]['clocks'][side]
            assert row['decisionSeconds'] <= charged+.002
            assert row['decisionSeconds'] <= row['budgetSeconds']+.1
            assert min(frames[ply+1]['clocks']) > 0
        sys.path.insert(0, str(payload))
        from arena_logging import decode_line
        private = replay.get('privateDiagnostics', {})
        from_log = []
        for side_log in private.values():
            if isinstance(side_log, str):
                for line in side_log.splitlines():
                    if line.startswith('FOWTRACE '):
                        try: from_log.append(decode_line(line))
                        except (ValueError, KeyError): pass  # tail may start mid-line
        result['decodedTailRecords'] = len(from_log)
        assert any(r.get('event') == 'decision' for r in from_log), 'No private diagnostic decisions'
        launch = json.loads(metrics.with_suffix('.launch.json').read_text())
        assert launch['flags'] == plan['flags'] and launch['isolated']
        assert launch['featureFlags'] == ['FOW_EQ_SEED_ONCE=1','FOW_EQ_CF_REACH=1']
        assert launch['thp']['disabled'] is True  # This specific native-Linux test.
        result.update(passed=True, decisions=len(rows),
            emergencies=sum(r['source']=='emergency' for r in rows),
            idleRecoveries=sum(bool(r['idleBeliefBudget']['recovered']) for r in rows),
            maxVirtualBytes=max(r['virtualBytes'] for r in rows),
            writableLogBytes=sum(p.stat().st_size for p in a.output.rglob('*') if p.is_file()),
            arenaValidated=False)
    except Exception as error:
        result['error'] = repr(error)
    (a.output/'result.json').write_text(json.dumps(result, indent=2)+'\n')
    if not result['passed']:
        raise SystemExit('Preserved failed deployment smoke')


if __name__ == '__main__':
    main()
