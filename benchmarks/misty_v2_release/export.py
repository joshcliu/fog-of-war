"""Export a frozen payload under the remote compute/source locks; never upload.

New user-authorized Idle Budget checkpoint. Export is not runtime or arena validation.
"""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path, PurePosixPath
import shutil
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'benchmarks')]
from compute_slot import compute_slot
from run_depth_eval import verify_files


def read(path):
    return json.loads(path.read_text())


def sha(path):
    digest = hashlib.sha256()
    with path.open('rb') as handle:
        for block in iter(lambda: handle.read(1024*1024), b''):
            digest.update(block)
    return digest.hexdigest()


def save(path, value):
    with path.open('x') as handle:
        json.dump(value, handle, indent=2)
        handle.write('\n')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--plan', type=Path, required=True)
    args = parser.parse_args()
    plan = read(args.plan)
    assert plan['status'] == 'registered' and sys.platform == 'linux'
    out = ROOT / plan['output']
    assert out.resolve().is_relative_to(ROOT/'results') and not out.exists()
    with compute_slot(plan['id']):
        verify_files(plan)
        # No competing export, rebuild, or validation while timed matches run.
        prior = read(ROOT/'results/remote-jobs'/plan['afterJob']/'state.json')
        assert prior['status'] == 'completed' and prior['exitCode'] == 0
        process = Path('/proc')/str(prior['pid'])/'cmdline'
        assert not process.exists() or plan['afterJob'].encode() not in process.read_bytes()
        idle = read(ROOT/plan['idleIdentity'])
        locked = read(ROOT/plan['releaseIdentity'])
        assert locked['flags'] == idle['flags'] and locked['manifest'] == idle['manifest']
        assert locked['candidateFiles'] == idle['candidateFiles']
        totals = read(ROOT/plan['idleOutput']/'screen-summary.json')['results']
        assert set(totals) == {'incumbent', 'parent'}
        assert all(t['games'] == 24 and t['cleanAudits'] and t['screenPassed'] for t in totals.values())
        # New user-authorized checkpoint preparation. It neither changes nor
        # relaxes the failed provisional-v1 other-opponent selection rule.
        package = read(ROOT/plan['packageInventory'])
        supplement = read(ROOT/plan['dependencySupplement'])
        inventory = read(ROOT/plan['runtimeInventory'])
        identity = read(ROOT/package['frozenIdentity'])
        assert sha(ROOT/package['frozenIdentity']) == package['frozenIdentitySha256']
        assert identity['flags'] == package['flags']
        assert identity['manifestSha256'] == inventory['manifestSha256'] == package['manifestSha256']
        verify_files(dict(expectedFilesSha256=identity['candidateFiles']))
        verify_files(identity['manifest'])
        verify_files(dict(expectedFilesSha256=inventory['metadataSha256']))
        out.mkdir(parents=True, exist_ok=False)
        payload = out/'payload'
        payload.mkdir()
        provenance = {}

        def copy(source_name, destination_name, expected=None, expected_size=None):
            rel = PurePosixPath(destination_name)
            assert not rel.is_absolute() and '..' not in rel.parts and str(rel) not in provenance
            assert not any(p in ('.git','.venv','.secrets','__pycache__') or p.startswith('.env') for p in rel.parts)
            source = ROOT/source_name
            assert source.is_file() and not source.is_symlink() and source.resolve().is_relative_to(ROOT)
            digest = sha(source)
            if expected is not None:
                assert digest == expected, source_name
            if expected_size is not None:
                assert source.stat().st_size == expected_size, source_name
            target = payload/str(rel)
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, target)
            assert sha(target) == digest
            executable = str(rel) in ('run.sh','runtime/stockfish')
            target.chmod(0o755 if executable else 0o644)
            provenance[str(rel)] = dict(source=source_name, sha256=digest, bytes=target.stat().st_size)

        try:
            relocation = supplement['existingExtensionDestinationChange']
            for source, asset in package['assets'].items():
                destination = asset['destination']
                if destination == relocation['old']:
                    destination = relocation['proposed']
                copy(source, destination, asset['sha256'])
            for source, asset in supplement['additionalPayloads'].items():
                copy(source, asset['destination'], asset['sha256'], asset['bytes'])
            # Retain only inventoried public metadata/notices, never installation
            # receipts such as direct_url.json or RECORD with build-host paths.
            site = ROOT/inventory['sitePackages']
            assert site.resolve().is_relative_to(ROOT/'.build')
            for distribution in inventory['distributions'].values():
                directory = (ROOT/distribution['metadata']).parent
                entries = distribution['metadataFiles']
                assert entries and any(e['path'] == distribution['metadata'] for e in entries)
                for entry in entries:
                    path = ROOT/entry['path']
                    rel = path.relative_to(directory)
                    assert (str(rel) in ('METADATA','WHEEL','top_level.txt') or
                            rel.parts[0].lower() == 'licenses' or
                            path.name.lower().startswith(('license','copying','notice','authors')))
                    assert entry['sha256'] == inventory['metadataSha256'][entry['path']]
                    copy(entry['path'], 'runtime/site-packages/'+str(path.relative_to(site)),
                         entry['sha256'], entry['bytes'])
            sf_folder = Path(identity['manifest']['stockfish']).parent
            for source, digest in inventory['stockfishSourceSha256'].items():
                destination = 'sources/stockfish/'+str((ROOT/source).relative_to(sf_folder))
                copy(source, destination, digest)
            for name in ('launch.py','run.sh','thp_policy.py'):
                source = 'submission/misty_v2/'+name
                copy(source, name, plan['expectedFilesSha256'][source])
            for source, destination in plan['additionalNotices'].items():
                copy(source, destination, plan['expectedFilesSha256'][source])
            # The bundle contains relative destinations and public identities,
            # not SSH configuration, private games, local paths or credentials.
            manifest = dict(candidate='Misty v2 RC1 — frozen Idle Budget',
                frozenIdentitySha256=package['frozenIdentitySha256'],
                runtimeManifestSha256=package['manifestSha256'], flags=identity['flags'],
                upstreamCommit=identity['manifest']['upstreamCommit'],
                dependencies={k:v['version'] for k,v in inventory['distributions'].items()},
                files={name:{k:v for k,v in item.items() if k!='source'} for name,item in provenance.items()},
                runtimeValidated=False, arenaValidated=False)
            save(payload/'package-manifest.json', manifest)
            paths = sorted(p for p in payload.rglob('*') if p.is_file())
            expanded = sum(p.stat().st_size for p in paths)
            assert len(paths) <= plan['limits']['entries']
            assert expanded <= plan['limits']['expandedMiB']*1024**2
            archive_path = out/'misty-v2-rc1-unvalidated.zip'
            with zipfile.ZipFile(archive_path, 'x', compression=zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
                for path in paths:
                    name = str(path.relative_to(payload))
                    info = zipfile.ZipInfo(name, date_time=(2026,1,1,0,0,0))
                    info.compress_type = zipfile.ZIP_DEFLATED
                    info.external_attr = (0o100755 if name in ('run.sh','runtime/stockfish') else 0o100644) << 16
                    with path.open('rb') as source, archive.open(info, 'w') as target:
                        shutil.copyfileobj(source, target, 1024*1024)
            assert archive_path.stat().st_size <= plan['limits']['zipMiB']*1024**2
            with zipfile.ZipFile(archive_path) as archive:
                assert archive.testzip() is None
                assert sorted(archive.namelist()) == sorted(str(p.relative_to(payload)) for p in paths)
            verify_files(plan)
            verify_files(identity['manifest'])
            save(out/'provenance.json', provenance)
            save(out/'summary.json', dict(exportPassed=True, createdAt=datetime.now(timezone.utc).isoformat(),
                protocolSha256=sha(args.plan), files=len(paths), expandedBytes=expanded,
                zipBytes=archive_path.stat().st_size, zipSha256=sha(archive_path),
                bootstrapExecuted=False, runtimeValidated=False, arenaValidated=False,
                uploaded=False, defaultChanged=False))
        except BaseException as error:
            save(out/'failure.json', dict(error=repr(error), exportPassed=False,
                partialFiles=len(provenance), uploaded=False))
            raise


if __name__ == '__main__':
    main()
