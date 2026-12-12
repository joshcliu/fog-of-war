"""Bind ordinary display labels to both release commands before grading the same archive."""
from collections import Counter
import gzip
import json
from pathlib import Path

from benchmarks.v7_target_structure import pinned_recaptures as study, verified_target_archive as verified


ROOT = study.ROOT
PLAN = study.PLAN.with_name(study.PLAN.name.replace('-v1.', '-v2.'))
OUT = study.OUT.with_name(study.OUT.name.replace('-v1.', '-v2.'))
digest = study.archive.archive.digest


def load_panel(path, cohort):
    if cohort == 'train':
        return study.archive.load_game(str(path.relative_to(ROOT))), None
    spec = json.loads(path.read_bytes())
    receipt_path = path.with_name('receipt.json')
    receipt = json.loads(receipt_path.read_bytes())
    panel = json.loads((path.parents[2] / 'protocol.json').read_bytes())
    assert panel['release'] == digest(ROOT / 'dist/fogitos-v7-tactical32.zip')
    assert panel['frozenExperiment'] == verified.FROZEN and panel['clock'] == receipt['clock'] == [180, 2]
    assert spec['arm'] == 'ordinary' and spec['opponent'] == spec['mode'] == 'v7'
    assert spec['id'] == path.parent.name and spec['opening'] == receipt['opening']
    for side, command in zip(('white','black'), receipt['commands'], strict=True):
        expected = verified.expected_command(path, spec, side)
        index = expected.index(verified.REMOTE + '.build/misty-system-allocator-v1/venv/bin/python')
        expected[index] = verified.REMOTE + '.venv-attacker-v1/bin/python'
        assert command == expected
    with gzip.open(path.with_name('replay.json.gz'), 'rt') as stream:
        game = json.load(stream)
    assert game['timeControl'] == {'baseSeconds':180, 'incrementSeconds':2}
    assert all(game[s] == ('ordinary' if s == spec['color'] else 'v7') for s in ('white','black'))
    assert spec['opening'] == [f['move'] for f in game['frames'][1:len(spec['opening'])+1]]
    return (spec, game['frames']), digest(receipt_path)


def run():
    p = json.loads(PLAN.read_bytes())
    assert digest(study.PLAN) == p['parentSha256']
    original = json.loads(study.PLAN.read_bytes())
    assert digest(Path(study.__file__)) == original['sourceSha256']
    assert digest(study.archive.PLAN) == original['rosterSha256']
    roster = json.loads(study.archive.PLAN.read_bytes())
    cohorts = {}
    receipts = {}
    for cohort in original['splits']:
        events = []
        eligible = 0
        paths = roster['splits'][cohort]
        for rel in paths:
            path = ROOT / rel
            for f in (path, path.with_name('replay.json.gz')):
                assert digest(f) == roster['pins'][str(f.relative_to(ROOT))]
            (spec, frames), receipt = load_panel(path, cohort)
            if receipt:
                receipts[rel] = receipt
            n, rows = study.inspect(spec, frames)
            eligible += n
            events.extend(rows)
        totals = Counter(games=len(paths), eligiblePlies=eligible, offers=len(events),
            gamesWithOffer=len({r['game'] for r in events}), accepted=sum(r['accepted'] for r in events),
            avoidableHiddenWins=sum(r['acceptedHidden'] and r['safeReply'] for r in events),
            offersWithHiddenOption=sum(any(o['hidden'] for o in r['legalPinnedTakes']) for r in events))
        cohorts[cohort] = dict(counts=totals, events=events)
    passes = (cohorts['train']['counts']['avoidableHiddenWins'] >= 5 and
              sum(cohorts[k]['counts']['avoidableHiddenWins'] for k in ('validation','test')) >= 3)
    study.archive.archive.write(OUT, dict(protocol=digest(PLAN), source=digest(Path(__file__)),
        verifiedReceipts=receipts, qualifiesForPrivateProposal=passes, cohorts=cohorts))


if __name__ == '__main__':
    run()
