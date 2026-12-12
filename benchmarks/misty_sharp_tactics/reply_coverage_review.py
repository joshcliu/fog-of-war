"""Pure JSON/accounting repair for the sealed V1 reply forecasts.

V1 supplied `decisions` twice when assembling its final dictionary. Preserve
that failure and every prediction; independently reconstruct the join without
importing the bot, chess, referee, or V1 execution code.
"""
import argparse
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def read(p):
    return json.loads(p.read_text())


def sha(p):
    h = hashlib.sha256()
    with p.open('rb') as f:
        for block in iter(lambda: f.read(1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()


def review(plan):
    for name, digest in plan['hashes'].items():
        assert sha(ROOT / name) == digest, name
    original = read(ROOT / plan['originalProtocol'])
    for name, digest in original['hashes'].items():
        assert sha(ROOT / name) == digest, name
    base = ROOT / original['output']; out = base / 'analysis'
    assert read(base / 'protocol.json') == original
    failure = read(base / 'failure.json')
    assert [(a['stage'], a['returncode']) for a in failure['attempts']] == [
        ('select', 0), ('forecast', 0), ('join', 1)]
    error_text = (base / 'join/stderr.txt').read_text()
    assert "TypeError: dict() got multiple values for keyword argument 'decisions'" in error_text
    for a in failure['attempts']:
        assert a['elapsedSeconds'] <= original['stageWallSeconds'] + 2
        assert a['peakProcessTreeRssBytes'] < 6 * 1024 ** 3
    assert read(out / 'contracts.json') == dict(passed=True, contracts=6)
    seal = read(out / 'forecast-seal.json')
    assert seal['sealedBeforeReplyAudit']
    assert sha(out / 'private-inputs.json') == seal['privateInputsSha256']
    assert sha(out / 'private-forecasts.json') == seal['privateForecastsSha256']
    inputs = read(out / 'private-inputs.json')
    assert inputs['refereeTruthIncluded'] is False
    fs = read(out / 'private-forecasts.json')
    assert len(inputs['cases']) == len(fs) == seal['decisions'] == original['expectedDecisions']
    forecasts = {}
    for c, f in zip(inputs['cases'], fs, strict=True):
        assert c['id'] == f['id'] and c['id'] not in forecasts
        assert f['privateInputsOnly'] and not f['historicalRepetitionReconstructed']
        for k in ('game', 'ply', 'move', 'source', 'reportedWorlds', 'truncated', 'enumerationComplete'):
            assert c[k] == f[k]
        assert len(c['roots']) == f['rootCount']
        for reply in f['negativeMaterialReplies'].values():
            n = len(reply['roots'])
            assert n == len(set(reply['roots']))
            assert all(0 <= i < f['rootCount'] for i in reply['roots'])
            assert len(reply['deltasCp']) == len(reply['attackerTypes']) == len(reply['victimTypes']) == n
            assert all(v < 0 for v in reply['deltasCp'])
        forecasts[c['id']] = f
    inventory = read(ROOT / original['materialInventory'])
    events = []
    for game in inventory['games']:
        gid = f"{game['opponent']}-{game['seed']}-{game['color']}"
        for e in game['events']:
            f = forecasts[f"{gid}-{e['ply']}"]
            reply = f['negativeMaterialReplies'].get(e['reply'], dict(deltasCp=[], attackerTypes=[]))
            count = sum(delta <= -300 and attacker == e['attacker'] for delta, attacker in
                        zip(reply['deltasCp'], reply['attackerTypes'], strict=True))
            category = ('no sampled roots' if not f['rootCount'] else
                        'actual material reply represented' if count else
                        'other material replies represented; actual reply absent' if f['rootsWithLargeMaterialReply'] else
                        'no large material reply represented')
            events.append(dict(game=gid, score=game['score'], ply=e['ply'], move=e['move'],
                actualReply=e['reply'], classification=category, matchingRoots=count,
                rootCount=f['rootCount'], reportedWorlds=f['reportedWorlds'],
                forecastedLargeReplyRoots=f['rootsWithLargeMaterialReply'],
                currentTerminalRoots=f['currentTerminalRoots'], afterOwnTerminalRoots=f['afterOwnTerminalRoots'],
                persistent=e['fourPlyDeltaCp'] is not None and e['fourPlyDeltaCp'] <= -300,
                twoPlyDeltaCp=e['twoPlyDeltaCp'], fourPlyDeltaCp=e['fourPlyDeltaCp'],
                source=e['source'], guardIncomplete=e['guardIncomplete'],
                actualAttackerAlreadyVisible=e['previouslyVisible'], promotion=e['opponentPromotion']))
    assert events == read(out / 'event-audit.json'), 'Previously written join must remain identical'
    groups = {}
    for label, score in [('loss', 0), ('draw', .5), ('win', 1)]:
        es = [e for e in events if e['score'] == score]
        persistent = [e for e in es if e['persistent']]
        groups[label] = dict(events=len(es), classifications=dict(Counter(e['classification'] for e in es)),
            persistentEvents=len(persistent), persistentClassifications=dict(Counter(e['classification'] for e in persistent)),
            persistentRepresentedPromotions=sum(e['promotion'] and e['matchingRoots'] > 0 for e in persistent))
    return dict(checkedAt=datetime.now(timezone.utc).isoformat(), passed=True,
        accountingRepairOnly=True, originalRunFailed=True, originalFailurePreserved=True,
        verifiedOriginalPins=len(original['hashes']), verifiedRepairPins=len(plan['hashes']),
        games=len(inventory['games']), groups=groups, **seal,
        currentTerminalRootReasons=dict(sum((Counter(r['currentTerminalRoots']) for r in fs), Counter())),
        afterOwnTerminalRootReasons=dict(sum((Counter(r['afterOwnTerminalRoots']) for r in fs), Counter())),
        searchedDecisionsWithNoRoots=sum(r['source']=='search' and r['rootCount']==0 for r in fs),
        newGames=0, newForecasts=0, strengthEvidence=False, defaultChanged=False,
        limitations=original['limitations'])


def main():
    parser = argparse.ArgumentParser(); parser.add_argument('--plan', type=Path, required=True)
    args = parser.parse_args(); plan = read(args.plan); result = review(plan)
    result['protocolSha256'] = sha(args.plan)
    with (ROOT / plan['output']).open('x') as f:
        json.dump(result, f, indent=2); f.write('\n')
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
