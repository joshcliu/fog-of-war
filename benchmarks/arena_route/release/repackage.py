#!/usr/bin/env python3
"""A release candidate that is an existing release with files replaced and launcher defaults added.

  repackage.py WORKSPACE NAME SOURCE_RELEASE SETTINGS_JSON

SETTINGS_JSON holds {"defaults": {"FOW_...": "value"}, "notes": "README paragraph", "files": {"path/in/package":
"source path"}}. The worker binary, engine, model files and sources are the source release's, byte for byte;
only the listed files, the launcher's name and defaults, the README note and SHA256SUMS change. Writes
WORKSPACE/release/NAME/, NAME.zip and NAME.json in the layout package.py writes.
"""
import hashlib
import json
from pathlib import Path
import shutil
import sys
import zipfile


def sha(path):
    digest = hashlib.sha256()
    with open(path, 'rb') as handle:
        for block in iter(lambda: handle.read(1 << 20), b''):
            digest.update(block)
    return digest.hexdigest()


def main():
    work, name, source = Path(sys.argv[1]).resolve(), sys.argv[2], sys.argv[3]
    settings = json.loads(Path(sys.argv[4]).read_text())
    origin, target = work / 'release' / source, work / 'release' / name
    if target.exists():
        raise SystemExit(f'{target} already exists; refusing to overwrite')
    shutil.copytree(origin, target, ignore=shutil.ignore_patterns('__pycache__', '*.pyc'))
    for relative, path in settings.get('files', {}).items():
        (target / relative).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(path, target / relative)
    launch = (target / 'launch.py').read_text()
    if launch.count(source) != 2 or launch.count('}\n\n\ndef main():') != 1:
        raise SystemExit('launcher of the source release is not in the expected form')
    extra = ''.join(f'    {json.dumps(key)}: {json.dumps(str(value))},\n' for key, value in settings.get('defaults', {}).items())
    launch = launch.replace(source, name).replace('}\n\n\ndef main():', extra + '}\n\n\ndef main():')
    (target / 'launch.py').write_text(launch)
    readme = (target / 'README.md').read_text()
    notes = settings.get('notes', '').strip()
    (target / 'README.md').write_text(readme.rstrip('\n') + f'\n\n## {name}\n\nThis package is {source} with the files and launcher defaults below changed; '
                                      f'the worker binary, engine and model files are the same.\n\n{notes}\n')
    (target / 'SHA256SUMS').unlink(missing_ok=True)
    files = sorted(p for p in target.rglob('*') if p.is_file())
    (target / 'SHA256SUMS').write_text(''.join(f'{sha(p)}  {p.relative_to(target)}\n' for p in files))
    archive = target.with_suffix('.zip')
    with zipfile.ZipFile(archive, 'w', zipfile.ZIP_DEFLATED, compresslevel=6) as bundle:
        for path in sorted(p for p in target.rglob('*') if p.is_file()):
            info = zipfile.ZipInfo.from_file(path, str(path.relative_to(target)))
            info.external_attr = (path.stat().st_mode & 0xFFFF) << 16
            with open(path, 'rb') as handle:
                bundle.writestr(info, handle.read(), zipfile.ZIP_DEFLATED)
    changed = sorted(str(p.relative_to(target)) for p in files if not (origin / p.relative_to(target)).exists()
                     or sha(p) != sha(origin / p.relative_to(target)))
    record = dict(name=name, source=source, changed=changed, files=len(files) + 1, brain=sha(target / 'bin/brain'),
                  stockfish=sha(target / 'bin/stockfish14'), archive=archive.name, archiveBytes=archive.stat().st_size,
                  archiveSha256=sha(archive))
    (target.parent / f'{name}.json').write_text(json.dumps(record, indent=2) + '\n')
    print(json.dumps(record, indent=2))


if __name__ == '__main__':
    main()
