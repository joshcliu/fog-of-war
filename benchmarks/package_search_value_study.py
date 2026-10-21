"""Archive this research round without evaluating or displaying held-out reports.

All scientific artifacts are stored as exact, content-addressed bytes, including
complete feature tables and both evaluator versions. Only match plans/summaries
and snapshot manifests are parsed to validate complete paired-color batches.
Pending/incomplete/invalid batches are indexed but their game files are excluded.
Packaging always acquires the shared compute slot; no outer wrapper is needed.
"""
from __future__ import annotations

import argparse
import base64
from collections import Counter
import gzip
import hashlib
import json
import os
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from benchmarks.compute_slot import compute_slot

ROUND = ROOT / 'results/research-round-2026-10-20'
OUTPUT = ROOT / 'benchmarks/studies/search-value-2026-10-20.json.gz'
EXACT_ARTIFACTS = {
    'coordinator.json', 'default-equivalence.json', 'default-equivalence.log',
    'integration-checks.log', 'final-native-checks.log',
}
ARTIFACT = re.compile(
    r'(?:root-budget|threat)(?:-[a-z0-9]+)*\.(?:json(?:\.gz)?|md)'
    r'|fog-value(?:-[a-z0-9]+)*(?:\.[a-z_]+)?\.(?:json(?:\.gz)?|model|md|py|cpp|hpp)'
)
PLAN = re.compile(r'(?:root-budget|threat|fog-value)(?:-[a-z0-9]+)*-plan\.json')
SNAPSHOT = re.compile(r'arena-openings-v1|search-value-v[0-9]+')
EXACT_SOURCES = {
    'benchmarks/package_search_value_study.py', 'benchmarks/compute_slot.py',
    'benchmarks/run_match_plan.py', 'benchmarks/reference_match.py',
    'benchmarks/simulate.py', 'benchmarks/freeze.py', 'benchmarks/analyze_games.py',
    'scripts/build_native.py', 'vendor/mit-starter/referee.py',
    'requirements-research.txt', 'requirements.txt', 'Makefile',
    'pyproject.toml', 'pytest.ini', 'tox.ini', '.github/workflows/check.yml',
    'reference/assets/obscuro-manifest.json', 'reference/assets/native-manifest.json',
}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def repo_path(path):
    path = Path(path)
    resolved = (path if path.is_absolute() else ROOT / path).resolve()
    resolved.relative_to(ROOT)
    return resolved


def relative(path):
    return str(repo_path(path).relative_to(ROOT))


def artifact_allowed(name):
    return name in EXACT_ARTIFACTS or bool(ARTIFACT.fullmatch(name))


def source_allowed(name):
    path = Path(name)
    return (name in EXACT_SOURCES
            or len(path.parts) == 2 and path.parts[0] == 'native' and path.suffix in ('.cpp', '.hpp')
            or len(path.parts) == 2 and path.parts[0] == 'benchmarks'
            and path.name.startswith(('fog_value_', 'root_budget_', 'threat_'))
            and path.suffix in ('.py', '.cpp', '.hpp')
            or len(path.parts) == 2 and path.parts[0] in ('agent', 'reference', 'research')
            and path.suffix == '.py'
            or name in ('reference/assets/obscuro-manifest.json', 'reference/assets/native-manifest.json'))


def snapshot_model_allowed(name):
    path = Path(name)
    return (len(path.parts) == 3 and path.parts[:2] == ('reference', 'assets')
            and path.name.startswith('fog-value-') and path.suffix == '.model'
            and artifact_allowed(path.name))


def stable_read(path):
    path = repo_path(path)
    before = path.stat()
    data = path.read_bytes()
    after = path.stat()
    if (before.st_size, before.st_mtime_ns) != (after.st_size, after.st_mtime_ns):
        raise ValueError('File changed while packaging: ' + relative(path))
    return data


class ByteArchive:
    def __init__(self):
        self.files = {}
        self.blobs = {}

    def add(self, path, data=None):
        path = repo_path(path)
        data = stable_read(path) if data is None else data
        digest = sha(data)
        key = relative(path)
        entry = {'sha256': digest, 'bytes': len(data)}
        if key in self.files and self.files[key] != entry:
            raise ValueError('Input changed during packaging: ' + key)
        self.files[key] = entry
        self.blobs.setdefault(digest, {'encoding': 'base64', 'data': base64.b64encode(data).decode('ascii')})
        return key


def snapshot(path, archive):
    path = repo_path(path)
    if path.parent != ROOT / 'results' or not SNAPSHOT.fullmatch(path.name):
        raise ValueError('Snapshot is outside the study whitelist: ' + relative(path))
    raw = stable_read(path / 'snapshot.json')
    manifest = json.loads(raw)
    archive.add(path / 'snapshot.json', raw)
    sources, runtime, models = [], {}, []
    # Verify every manifest entry, including runtime binaries, but archive only
    # whitelisted source/build-manifest bytes. No executable or shared library.
    for name, expected in sorted(manifest['files'].items()):
        target = repo_path(path / name)
        target.relative_to(path)
        data = stable_read(target)
        if sha(data) != expected:
            raise ValueError('Frozen snapshot changed: ' + relative(target))
        if source_allowed(name):
            sources.append(archive.add(target, data))
        if snapshot_model_allowed(name):
            models.append(archive.add(target, data))
        if name in ('reference/assets/obscuro', 'reference/assets/stockfish14',
                    'reference/assets/libfogbelief.so'):
            runtime[name] = {'sha256': expected, 'bytes': len(data), 'archived': False}
    build = json.loads(stable_read(path / 'reference/assets/obscuro-manifest.json'))
    if build['binarySha256'] != manifest['files']['reference/assets/obscuro']:
        raise ValueError('Snapshot/build binary hash mismatch: ' + relative(path))
    for name, expected in build['sourceSha256'].items():
        if manifest['files'].get(name) != expected:
            raise ValueError('Snapshot/build source hash mismatch: ' + relative(path / name))
    return {'manifest': relative(path / 'snapshot.json'), 'sources': sources, 'modelAssets': models,
            'verifiedRuntimeFiles': runtime, 'fileHashes': manifest['files'],
            'buildSourceHashes': build['sourceSha256']}


def validate_batch(config, snapshots, archive):
    errors = []
    for root_key, binary_key, source_key in (
        ('candidate_root', 'cppSha256', 'sourceSha256'),
        ('baseline_root', 'opponentCppSha256', 'opponentSourceSha256'),
    ):
        frozen = repo_path(config[root_key])
        key = relative(frozen)
        if key not in snapshots:
            snapshots[key] = snapshot(frozen, archive)
        saved = snapshots[key]
        if config.get(binary_key) != saved['fileHashes']['reference/assets/obscuro']:
            errors.append('Batch native binary differs from snapshot: ' + root_key)
        for name, expected in saved['buildSourceHashes'].items():
            if config.get(source_key, {}).get(name) != expected:
                errors.append('Batch source differs from compiled snapshot: ' + name)
        if root_key == 'candidate_root':
            for field, name in [('engineSha256', 'stockfish14'), ('nativeSha256', 'libfogbelief.so')]:
                if config.get(field) != saved['fileHashes']['reference/assets/' + name]:
                    errors.append('Batch runtime hash differs from snapshot: ' + field)
    for side, arg_key in [('candidate', 'candidate_arg'), ('opponent', 'opponent_arg')]:
        arguments = config.get(arg_key, [])
        expected_assets = config.get('modelAssetsSha256', {}).get(side, {})
        requested = []
        for i, value in enumerate(arguments):
            if value == '--fog-model':
                if i + 1 >= len(arguments):
                    errors.append('Missing model argument: ' + side)
                else:
                    requested.append(repo_path(arguments[i + 1]))
        normalized = {repo_path(path): digest for path, digest in expected_assets.items()}
        for path in requested:
            if path not in normalized:
                errors.append('Missing recorded model hash: ' + side)
        for path, expected in normalized.items():
            # Live matches must reference immutable snapshot coefficients, never
            # editable round outputs. The originals remain archived separately.
            frozen = path.parents[2]
            model_name = str(path.relative_to(frozen))
            if (frozen.parent != ROOT / 'results' or not SNAPSHOT.fullmatch(frozen.name)
                    or not snapshot_model_allowed(model_name)):
                errors.append('Match model is outside an accepted frozen snapshot: ' + relative(path))
                continue
            frozen_key = relative(frozen)
            if frozen_key not in snapshots:
                snapshots[frozen_key] = snapshot(frozen, archive)
            if snapshots[frozen_key]['fileHashes'].get(model_name) != expected:
                errors.append('Match model differs from its snapshot manifest: ' + relative(path))
            key = relative(path)
            if not path.exists():
                errors.append('Missing model: ' + key)
                continue
            archive.add(path)
            if archive.files[key]['sha256'] != expected:
                errors.append('Model differs from recorded match hash: ' + key)
    return errors


def batch_status(job, snapshots, archive):
    directory = repo_path(job['output'])
    if directory.parent != ROUND:
        raise ValueError('Match output outside this round: ' + relative(directory))
    state = {key: job[key] for key in ('name', 'variant', 'seed', 'games') if key in job}
    state['output'] = relative(directory)
    path = directory / 'summary.json'
    if not path.exists():
        return {**state, 'status': 'pending_started' if directory.exists() else 'pending_not_started'}
    raw = stable_read(path)
    try:
        batch = json.loads(raw)
    except json.JSONDecodeError:
        return {**state, 'status': 'pending_summary_write'}
    games = batch.get('games', [])
    errors = [error for game in games for error in game.get('provenanceErrors', [])]
    if errors:
        return {**state, 'status': 'invalid_provenance', 'errors': errors, 'summarySha256': sha(raw)}
    if len(games) != job['games']:
        return {**state, 'status': 'pending_incomplete_pair', 'recordedGames': len(games)}
    if any(game.get('result') not in ('1-0', '0-1', '1/2-1/2') for game in games):
        return {**state, 'status': 'pending_unfinished_game', 'recordedGames': len(games)}
    colors = {}
    for game in games:
        colors.setdefault(game['seed'], []).append(game['color'])
    if not colors or any(sorted(value) != ['black', 'white'] for value in colors.values()):
        return {**state, 'status': 'invalid_pairing', 'summarySha256': sha(raw)}
    config = batch['config']
    errors = validate_batch(config, snapshots, archive)
    if errors:
        return {**state, 'status': 'invalid_provenance', 'errors': errors, 'summarySha256': sha(raw)}
    files = [archive.add(path, raw)]
    config_path = directory / 'config.json'
    config_raw = stable_read(config_path)
    if json.loads(config_raw) != config:
        raise ValueError('Standalone config differs from summary config: ' + relative(directory))
    files.append(archive.add(config_path, config_raw))
    # Exact replay bytes preserve every public field. Candidate metrics are also
    # in summary.json; keep the original JSONL logs where they exist for audit.
    missing_metrics = []
    for game in games:
        replay = repo_path(directory / game['replay'])
        if replay.parent != directory:
            raise ValueError('Replay path escapes its batch')
        files.append(archive.add(replay))
        for suffix in ('metrics.jsonl', 'opponent-metrics.jsonl'):
            metric = directory / f"{game['seed']}-{game['color']}-{suffix}"
            if metric.exists():
                files.append(archive.add(metric))
            else:
                missing_metrics.append(metric.name)
    return {**state, 'status': 'complete', 'completedGames': len(games),
            'files': files, 'missingMetricFiles': missing_metrics}


def atomic_write(path, data):
    temporary = path.with_name(path.name + f'.{os.getpid()}.tmp')
    temporary.write_bytes(data)
    temporary.replace(path)


def verify_output(output):
    """Read back exact archive bytes and verify every stored file/blob hash."""
    metadata = json.loads(output.with_suffix('').read_bytes())
    packed = output.read_bytes()
    if sha(packed) != metadata['sha256'] or len(packed) != metadata['bytes']:
        raise ValueError('Archive/index readback mismatch')
    payload = json.loads(gzip.decompress(packed))
    sizes = {}
    for digest, blob in payload['blobs'].items():
        data = base64.b64decode(blob['data'], validate=True)
        if blob['encoding'] != 'base64' or sha(data) != digest:
            raise ValueError('Blob failed readback validation: ' + digest)
        sizes[digest] = len(data)
    for name, entry in payload['files'].items():
        if sizes.get(entry['sha256']) != entry['bytes']:
            raise ValueError('File failed readback validation: ' + name)
        if Path(name).name in ('obscuro', 'stockfish14', 'libfogbelief.so'):
            raise ValueError('Runtime binary was unexpectedly archived: ' + name)
    if (len(payload['files']) != metadata['archivedFiles']
            or payload['completedGames'] != metadata['completedGames']):
        raise ValueError('Archive/index counts differ on readback')
    return {'verifiedFiles': len(payload['files']), 'verifiedUniqueBlobs': len(sizes),
            'completedGamesByPlan': {Path(name).name: value['completedGames']
                                     for name, value in payload['experiments'].items()}}


def package(output):
    archive = ByteArchive()
    artifact_paths = sorted(path for path in ROUND.iterdir()
                            if path.is_file() and artifact_allowed(path.name))
    artifacts = [archive.add(path) for path in artifact_paths]
    sources = []
    for path in sorted(path for folder in ('native', 'benchmarks', 'agent', 'reference', 'research')
                       for path in (ROOT / folder).iterdir() if path.is_file()):
        if source_allowed(relative(path)):
            sources.append(archive.add(path))
    for name in sorted(EXACT_SOURCES):
        path = ROOT / name
        if path.is_file() and relative(path) not in sources:
            sources.append(archive.add(path))
    # Preserve pre-correction training/probe sources from every frozen version,
    # including versions that have not yet been used by a completed match.
    snapshots = {}
    for path in sorted((ROOT / 'results').iterdir()):
        if path.is_dir() and SNAPSHOT.fullmatch(path.name) and (path / 'snapshot.json').is_file():
            snapshots[relative(path)] = snapshot(path, archive)
    experiments = {}
    all_states = []
    for path in artifact_paths:
        if not PLAN.fullmatch(path.name):
            continue
        plan_raw = stable_read(path)
        plan = json.loads(plan_raw)
        if 'jobs' not in plan:
            continue
        archive.add(path, plan_raw)
        states = [batch_status(job, snapshots, archive) for job in plan['jobs']]
        experiments[relative(path)] = {'jobs': states,
                                     'expectedGames': sum(job['games'] for job in plan['jobs']),
                                     'completedGames': sum(state.get('completedGames', 0) for state in states)}
        all_states.extend(states)
    if not experiments:
        raise ValueError('No whitelisted match plans found')
    # The same batch may appear in a resume/confirmation plan. Count once.
    unique = {}
    for state in all_states:
        key = state['output']
        if key in unique and unique[key] != state:
            raise ValueError('Conflicting plan entries for batch: ' + key)
        unique[key] = state
    statuses = dict(sorted(Counter(state['status'] for state in unique.values()).items()))
    pending = [{k: value for k, value in state.items() if k != 'files'}
               for _, state in sorted(unique.items()) if state['status'] != 'complete']
    total_games = sum(state.get('completedGames', 0) for state in unique.values())
    payload = {
        'schema': 'search-value-study-v1', 'studyDirectory': relative(ROUND),
        'qualification': 'Whitelisted local experiment data and public replay-derived features; no credentials or runtime binaries.',
        'byteStorage': 'files map paths to SHA256; blobs store exact base64 bytes deduplicated by SHA256. JSON/JSON.GZ feature tables and held-out reports are not summarized or evaluated.',
        'artifacts': artifacts, 'currentProducerSources': sources,
        'snapshots': snapshots, 'experiments': experiments,
        'completedGames': total_games, 'batchStatuses': statuses, 'pendingOrInvalidBatches': pending,
        'files': archive.files, 'blobs': archive.blobs,
    }
    # No generated timestamp: identical inputs yield identical compressed bytes.
    packed = gzip.compress(json.dumps(payload, sort_keys=True, separators=(',', ':')).encode(),
                           compresslevel=6, mtime=0)
    metadata = {
        'schema': payload['schema'], 'archive': output.name, 'sha256': sha(packed), 'bytes': len(packed),
        'completedGames': total_games, 'batchStatuses': statuses,
        'pendingOrInvalidBatches': pending, 'archivedFiles': len(archive.files),
        'uniqueBlobs': len(archive.blobs),
        'artifacts': {name: archive.files[name] for name in artifacts},
        'snapshots': {name: {'manifest': value['manifest'], 'verifiedRuntimeFiles': value['verifiedRuntimeFiles'],
                             'modelAssets': {path: archive.files[path] for path in value['modelAssets']}}
                      for name, value in snapshots.items()},
        'sourceFiles': len(set(sources + [name for value in snapshots.values() for name in value['sources']])),
        'qualification': payload['qualification'],
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    atomic_write(output, packed)
    atomic_write(output.with_suffix(''), (json.dumps(metadata, sort_keys=True, indent=2) + '\n').encode())
    verification = verify_output(output)
    print(json.dumps({**{key: metadata[key] for key in ('archive', 'sha256', 'bytes', 'completedGames', 'batchStatuses')},
                      **verification}, indent=2))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=OUTPUT)
    args = parser.parse_args()
    output = repo_path(args.output)
    if output.parent != ROOT / 'benchmarks/studies' or not output.name.endswith('.json.gz'):
        parser.error('Output must be a .json.gz file in benchmarks/studies')
    with compute_slot('package search-value-2026-10-20'):
        package(output)


if __name__ == '__main__':
    main()
