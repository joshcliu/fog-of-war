"""Passive attribution of move changes after search; no engine or true boards.

Changes are descriptive pipeline events, not a judgment that a guard helped or
harmed. All ledger-closed games and both players are included.
"""
import argparse
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def read(path): return json.loads(Path(path).read_text())
def sha(path): return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--plan', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True)
    a = p.parse_args(); plan = read(a.plan); out = ROOT/plan['output']
    progress = read(out/'progress.json'); records = []; groups = {}; hashes = {}
    for game in progress['games']:
        label = f"{game['arm']}-{game['stage']}-{game['seed']}-{game['color']}"
        attempt = next(x for x in progress['attempts'] if x['label'] == label)
        assert attempt['status'] == 'completed' and attempt['returncode'] == 0
        folder = out/label/'game'; audit = read(folder/'audit.json')
        assert audit['passed'] and game['failure'] is None
        for role, suffix in [('candidate', '-metrics.jsonl'), ('parent', '-opponent-metrics.jsonl')]:
            path = folder/f"{game['seed']}-{game['color']}{suffix}"
            rows = [json.loads(line) for line in path.read_text().splitlines()]
            counts = Counter(); changes = []
            for row in rows:
                counts['decisions'] += 1
                if row['source'] == 'emergency':
                    counts['emergencies'] += 1; continue
                counts['searched'] += 1
                guards = row['guards']; king = row['kingGuard']
                # The saved input to the first guard is the actionable search
                # choice. Do not invent an unrecorded pre-guard choice.
                if not guards:
                    counts['missingGuardChain'] += 1; continue
                initial = current = guards[0]['input']; steps = []
                for guard in guards:
                    assert guard['input'] == current
                    if not guard['completed']:
                        assert guard['input'] == guard['output']
                        counts['incomplete:'+guard['name']] += 1
                    if guard['output'] != current:
                        counts['changed:'+guard['name']] += 1
                        steps.append(dict(guard=guard['name'], before=current, after=guard['output']))
                    current = guard['output']
                assert king['completed']
                if king['input'] != current:
                    # pick_move/adapters can normalize promotions or castling
                    # between these saved stages. Keep such changes explicit;
                    # do not misattribute them to either tactical guard.
                    counts['changed:betweenRecordedGuards'] += 1
                    steps.append(dict(guard='betweenRecordedGuards', before=current, after=king['input']))
                    current = king['input']
                if king['output'] != current:
                    counts['changed:kingGuard'] += 1
                    steps.append(dict(guard='kingGuard', before=current, after=king['output']))
                assert king['output'] == row['move']
                if row['move'] != initial: counts['finalDifferentFromSearchChoice'] += 1
                if steps:
                    changes.append(dict(ply=row['ply'], searchChoice=initial, finalMove=row['move'],
                        steps=steps, refreshPublished=bool(row.get('tacticalRefresh', {}).get('refreshedPolicyPublished'))))
            group = game['arm']+':'+game['stage']+':'+role
            groups.setdefault(group, Counter()).update(counts)
            records.append(dict(label=label, role=role, counts=dict(counts), changes=changes))
            hashes[str(path.relative_to(ROOT))] = sha(path)
        hashes[str((folder/'audit.json').relative_to(ROOT))] = sha(folder/'audit.json')
    result = dict(checkedAt=datetime.now(timezone.utc).isoformat(), closedGames=len(progress['games']),
        partial=progress['partial'], sourceProgressAt=progress['checkedAt'], groups=groups,
        records=records, evidenceHashes=hashes, analysisSourceSha256=sha(Path(__file__)),
        engineCalls=0, refereeBoardsRead=False, strengthEvidence=False,
        limitations=['A changed action is not necessarily worse or better.',
            'The first recorded guard input is not a fresh counterfactual or an unguarded-bot outcome.',
            'Different games visit different histories; per-decision counts are correlated.',
            'Policy publication does not prove the selected or overridden action was refreshed.'])
    with a.output.open('x') as stream: json.dump(result, stream, indent=2); stream.write('\n')
    print(json.dumps(dict(closedGames=result['closedGames'], groups=groups), indent=2))


if __name__ == '__main__': main()
