"""Immutable, ordered stages for independent training runs; no optimizer resume."""
import hashlib
import json
from pathlib import Path


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def read(path):
    return json.loads(Path(path).read_text())


def completed_row(root, output, plan, plan_sha, spec):
    folder = output / 'stages' / ('train-' + spec['id'])
    gate = read(folder / 'gate.json')
    if gate.get('passed') is not True or gate.get('stage') != 'train' or gate.get('planSha256') != plan_sha:
        raise ValueError('Preceding training stage did not pass this protocol')
    row = gate['row']
    if any(row[k] != spec[k] for k in ('id', 'family', 'arm')):
        raise ValueError('Wrong preceding run identity')
    if row.get('targetReached') is not True or row['decisions'] < plan['training']['targetLearnerDecisions']:
        raise ValueError('Incomplete training budget')
    if row['warmStartSha256'] != spec['warmStart']['sha256']:
        raise ValueError('Changed warm start')
    if row['games'] != row['updates'] * plan['training']['gamesPerBatch'] or row['updates'] < 1:
        raise ValueError('Incomplete batch ledger')
    final = row['final']; path = root / final['path']
    expected_path = output / spec['id'] / 'final.pt'
    if path.resolve() != expected_path.resolve() or sha(path) != final['sha256']:
        raise ValueError('Changed or misplaced final checkpoint')
    if final['decisions'] != row['decisions'] or final['updates'] != row['updates']:
        raise ValueError('Final checkpoint accounting mismatch')
    if read(output / spec['id'] / 'summary.json') != row:
        raise ValueError('Changed completed summary')
    return row


def begin_stage(root, plan_path, stage, run_id):
    """Check every predecessor before creating a new, non-overwritable stage.

    Parent source/compute/GPU locks serialize mutation. A failed or interrupted
    stage is terminal for this cohort; a new stage never resumes its optimizer.
    """
    root = Path(root); plan_path = Path(plan_path); plan = read(plan_path)
    if plan.get('status') != 'registered':
        raise ValueError('Unregistered cohort')
    specs = plan['runs']; ids = [r['id'] for r in specs]
    if not ids or len(set(ids)) != len(ids) or any('/' in k or k in ('.', '..') for k in ids):
        raise ValueError('Invalid run IDs')
    if stage == 'train':
        if run_id not in ids: raise ValueError('Unknown training run')
        index = ids.index(run_id); selected = [specs[index]]; key = 'train-' + run_id
    elif stage == 'evaluate' and run_id is None:
        index = len(ids); selected = []; key = 'evaluate'
    else:
        raise ValueError('Invalid stage or evaluation run ID')
    output = root / plan['output']
    if not output.resolve().is_relative_to((root / 'results').resolve()):
        raise ValueError('Output must be inside results')
    if output.exists():
        if read(output / 'protocol.json') != plan:
            raise ValueError('Changed cohort protocol')
        if (output / 'gate.json').exists():
            raise ValueError('Cohort already terminal; never reopen it')
    else:
        if index != 0: raise ValueError('Earlier stages have not run')
        output.mkdir(parents=True, exist_ok=False)
        (output / 'protocol.json').write_text(json.dumps(plan, indent=2) + '\n')
    completed = [completed_row(root, output, plan, sha(plan_path), spec) for spec in specs[:index]]
    stages = output / 'stages'; stages.mkdir(exist_ok=True)
    expected = {'train-' + s['id'] for s in specs[:index]}
    observed = {p.name for p in stages.iterdir()}
    if observed != expected:
        raise ValueError('Existing, interrupted, out-of-order or unrecognized stage; do not duplicate')
    stage_dir = stages / key; stage_dir.mkdir(exist_ok=False)
    return output, stage_dir, completed, selected
