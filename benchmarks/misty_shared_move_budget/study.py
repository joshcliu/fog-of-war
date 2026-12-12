"""Small, self-locked analytical prerequisite; never starts a playing bot."""
import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'vendor/mit-starter')]
from benchmarks.misty_reachability.local import locked_job, save, sha


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--plan', type=Path, required=True)
    parser.add_argument('--mode', choices=('contracts', 'private'))
    parser.add_argument('--output', type=Path)
    args = parser.parse_args(); plan = json.loads(args.plan.read_text())
    if args.mode:
        try:
            from benchmarks.misty_shared_move_budget.probe import contracts, private
            result = contracts(plan) if args.mode == 'contracts' else private(plan, json.loads((ROOT/plan['privateInputs']).read_text()))
            save(args.output/'result.json', result)
        except BaseException as error:
            save(args.output/'failure.json', dict(error=repr(error))); raise
        return
    assert plan['status'] == 'registered'
    with locked_job(args.plan) as job:
        for mode in ('contracts', 'private'):
            folder = job.run(mode, [job.runtime['pythonPath'], __file__, '--plan', args.plan.resolve(),
                                   '--mode', mode, '--output', job.out/mode], plan['childSeconds'])
            result = json.loads((folder/'result.json').read_text()); assert result['passed']
        save(job.out/'gate.json', dict(completed=True, integrityPassed=True, passed=result['useful'],
            rootQueries=result['rootQueries'], individualSurvivors=result['individualSurvivors'],
            additionalRejections=result['additionalRejections'], improvedGames=result['improvedGames'],
            newGames=0, defaultChanged=False, automaticGameLaunch=False, strengthEvidence=False,
            next='Only a pass permits designing a native bounded-replay feasibility comparison; no integration or games.'))


if __name__ == '__main__': main()
