"""Audit closed games using exact archived identities of later-edited sources.

The original replay/clock/price checks are unchanged. This resolves two source
identities to their pre-run snapshots; it does not qualify today's controller
as the one that produced the historical results.
"""
import argparse
import json
from pathlib import Path
import sys
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.misty_reachability.local import locked_job, save, sha


def review(plan):
    from benchmarks.misty_information_cost import wire_review_v2 as original
    wire = json.loads((ROOT/plan['wireProtocol']).read_text())
    mapping = plan['archivedSources']
    changed = {name for name, digest in wire['hashes'].items() if sha(ROOT/name) != digest}
    assert changed == set(mapping), 'Unexpected source drift must be reviewed explicitly'
    evidence = []
    for name, archive in mapping.items():
        assert Path(archive) == Path(wire['output'])/'source-snapshot'/name
        assert sha(ROOT/archive) == wire['hashes'][name]
        evidence.append(dict(originalPath=name, archivedPath=archive,
            runSha256=wire['hashes'][name], currentSha256=sha(ROOT/name)))

    def archived_sha(path):
        path = Path(path)
        relative = str(path.relative_to(ROOT)) if path.is_relative_to(ROOT) else None
        return sha(ROOT/mapping[relative]) if relative in mapping else sha(path)

    # Only identity lookup changes; all private-state, replay, price, clock,
    # publication and deliberate corruption checks execute unchanged.
    with patch.object(original, 'sha', archived_sha):
        result = original.review(plan)
    result.update(archivedSourceIdentities=evidence, currentSourceRuntimeQualified=False,
        next='Historical safety audited. A new ordinary-history qualification is required for later controller repairs before strength games; do not silently reuse the old source identity.')
    return result


def main():
    parser = argparse.ArgumentParser(); parser.add_argument('--plan',type=Path,required=True)
    parser.add_argument('--child',action='store_true'); args = parser.parse_args()
    plan = json.loads(args.plan.read_text())
    if args.child:
        save(ROOT/plan['output']/'audit.json', review(plan)); return
    with locked_job(args.plan) as job:
        job.run('review',[job.runtime['pythonPath'],__file__,'--plan',args.plan.resolve(),'--child'],180)
        result = json.loads((job.out/'audit.json').read_text())
        assert result['passed'] and result['safetyGatePassed']
        job.record(auditPassed=True, safetyGatePassed=True, currentRuntimeQualified=False)


if __name__ == '__main__':
    main()
