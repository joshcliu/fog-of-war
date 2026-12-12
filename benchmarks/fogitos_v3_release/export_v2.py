"""Relocate the exact tested combined build; called under the study's locks."""
import hashlib
import json
from pathlib import Path, PurePosixPath
import shutil
import stat
import zipfile


def sha(path):
    with Path(path).open('rb') as handle:
        return hashlib.file_digest(handle, 'sha256').hexdigest()


def read(path):
    return json.loads(Path(path).read_text())


def export(root, plan, out):
    base = root/plan['baseArchive']
    assert sha(base) == plan['baseArchiveSha256']
    combined = read(root/plan['combinedManifest'])
    assert combined['flags'] == ['FOW_EQ_SEED_ONCE=1', 'FOW_EQ_CF_REACH=1']
    for name, digest in combined['hashes'].items():
        assert sha(root/name) == digest, name
    payload = out/'payload'; payload.mkdir()
    provenance = {}

    def put(name, data, source):
        rel = PurePosixPath(name)
        assert not rel.is_absolute() and '..' not in rel.parts
        assert name not in provenance
        assert not any(x in ('.git','.secrets','__pycache__') or x.startswith('.env') for x in rel.parts)
        target = payload/name; target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        target.chmod(0o755 if name in ('run.sh','runtime/stockfish') else 0o644)
        provenance[name] = dict(sha256=hashlib.sha256(data).hexdigest(), bytes=len(data), source=source)

    with zipfile.ZipFile(base) as archive:
        old = json.loads(archive.read('package-manifest.json'))
        assert set(archive.namelist()) == set(old['files']) | {'package-manifest.json'}
        assert len(archive.namelist()) == len(set(archive.namelist()))
        for info in archive.infolist():
            assert not stat.S_ISLNK(info.external_attr >> 16)
            if info.filename == 'package-manifest.json': continue
            data = archive.read(info)
            assert hashlib.sha256(data).hexdigest() == old['files'][info.filename]['sha256']
            name = info.filename
            # Remove obsolete engine/source copies, retaining unchanged runtime dependencies.
            if (name in ('launch.py','run.sh','README.md') or name.startswith('src/')
                or name.startswith('sources/misty/fow_rust/')
                or name.startswith('runtime/site-packages/fow_rust')): continue
            put(name, data, 'verified-v2-archive')
    build = Path(plan['combinedBuild'])
    for name, digest in combined['hashes'].items():
        rel = Path(name).relative_to(build)
        if rel.parts[0] == 'source':
            if rel.name.startswith('.'): continue
        elif rel.parts[0] == 'native':
            if rel.name == 'RECORD' or 'sboms' in rel.parts: continue
        else: raise ValueError(name)
        destination = ('sources/misty/'+str(rel.relative_to('source'))
                       if rel.parts[:2] == ('source','fow_rust') else 'correctness/'+str(rel))
        put(destination, (root/name).read_bytes(), name)
    for name in ('launch.py','run.sh','README.md'):
        source = plan['launcherDirectory']+'/'+name
        assert sha(root/source) == plan['expectedFilesSha256'][source]
        put(name, (root/source).read_bytes(), source)
    adapter = 'benchmarks/misty_seed_once/adapter.py'
    assert sha(root/adapter) == plan['expectedFilesSha256'][adapter]
    put(adapter, (root/adapter).read_bytes(), adapter)
    config = dict(arms=dict(combined=dict(build='correctness', combined=True)))
    put('correctness-plan.json', (json.dumps(config,indent=2)+'\n').encode(), 'relative deployment paths only')
    manifest = dict(candidate='Fogitos v3 — Combined Correctness Repair',
        baseArchiveSha256=plan['baseArchiveSha256'], combinedManifestSha256=sha(root/plan['combinedManifest']),
        flags=plan['flags'], featureFlags=combined['flags'], dependencies=old['dependencies'],
        upstreamCommit=old['upstreamCommit'],
        files={n:{k:v for k,v in d.items() if k!='source'} for n,d in provenance.items()},
        runtimeValidated=False, arenaValidated=False, strengthScreenComplete=False)
    (payload/'package-manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
    paths = sorted(p for p in payload.rglob('*') if p.is_file())
    expanded = sum(p.stat().st_size for p in paths)
    assert len(paths) < 10000 and expanded < 512*1024**2
    target = out/'fogitos-v3.zip'
    with zipfile.ZipFile(target,'x',compression=zipfile.ZIP_DEFLATED,compresslevel=6) as archive:
        for path in paths:
            name = str(path.relative_to(payload))
            info = zipfile.ZipInfo(name,date_time=(2026,1,1,0,0,0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = (0o100755 if name in ('run.sh','runtime/stockfish') else 0o100644)<<16
            with path.open('rb') as source, archive.open(info,'w') as dest:
                shutil.copyfileobj(source,dest,1024*1024)
    assert target.stat().st_size < 128*1024**2
    # Verify the delivered ZIP independently and run subsequent checks from its extraction.
    relocated = out/'relocated'; relocated.mkdir()
    with zipfile.ZipFile(target) as archive:
        assert archive.testzip() is None
        assert set(archive.namelist()) == set(provenance)|{'package-manifest.json'}
        for info in archive.infolist():
            name = info.filename; data = archive.read(name)
            assert data == (payload/name).read_bytes()
            p = relocated/name; p.parent.mkdir(parents=True,exist_ok=True); p.write_bytes(data)
            p.chmod((info.external_attr>>16)&0o777)
    (out/'provenance.json').write_text(json.dumps(provenance,indent=2)+'\n')
    result = dict(exportPassed=True, zipSha256=sha(target),zipBytes=target.stat().st_size,
        expandedBytes=expanded,files=len(paths),nativeRebuilt=False,policyChanged=False,
        sourceStudy='sketch5-misty-seed-once-v3 combined',arenaValidated=False,uploaded=False)
    (out/'export.json').write_text(json.dumps(result,indent=2)+'\n')
    return result
