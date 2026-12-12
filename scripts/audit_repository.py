"""Read-only repository audit. No imports of bot modules, builds, games or network."""
from __future__ import annotations
import ast
import hashlib
import json
from pathlib import Path
import re
import subprocess
from urllib.parse import unquote, urlsplit
from research_archive import SECRET, checked_archive, DEFAULT

ROOT = Path(__file__).resolve().parents[1]
MAINTAINED_DOCS = ['README.md', 'AGENTS.md', 'docs/README.md', 'docs/architecture.md',
                  'docs/development.md', 'docs/research-status.md', 'docs/artifacts.md',
                  'benchmarks/README.md', 'benchmarks/studies/README.md', 'report/README.md',
                  'releases/README.md', 'experimental/README.md']


def main():
    names = sorted(set(subprocess.check_output(
        ['git', 'ls-files', '--cached', '--others', '--exclude-standard'],
        cwd=ROOT, text=True).splitlines()))
    errors, counts = [], {'pythonSources': 0, 'jsonFiles': 0, 'documentationLinks': 0}
    for name in names:
        path = ROOT / name
        if not path.is_file():
            errors.append('Missing indexed file: ' + name)
            continue
        # The frozen learning protocol embeds its original training manifest.
        if path.stat().st_size > 25 * 1024 * 1024 and not (
            name == 'benchmarks/plans/sketch5-paired-advantage-learning-2026-11-12-v1.json'
            and hashlib.sha256(path.read_bytes()).hexdigest()
            == '1af5b183347775e52a83fa68f7d520909518a9b68bb5d4be0c6920e5fe102d60'
        ):
            errors.append('Oversized Git file (use reviewed artifact shards): ' + name)
        if path.suffix not in {'.py', '.json', '.md', '.cpp', '.hpp', '.sh', '.js', '.yml', '.txt'}:
            continue
        data = path.read_bytes()
        if SECRET.search(data):
            errors.append('Possible credential literal (value withheld): ' + name)
        try:
            text = data.decode('utf-8')
            if path.suffix == '.py':
                ast.parse(text, filename=name)
                counts['pythonSources'] += 1
            if path.suffix == '.json':
                json.loads(text)
                counts['jsonFiles'] += 1
        except (UnicodeError, SyntaxError, ValueError) as error:
            errors.append(f'{name}: {type(error).__name__}')
    for name in MAINTAINED_DOCS:
        path = ROOT / name
        for target in re.findall(r'\[[^\]\n]+\]\(([^)\n]+)\)', path.read_text()):
            target = target.strip('<>')
            url = urlsplit(target)
            if url.scheme or url.netloc or not url.path:
                continue
            counts['documentationLinks'] += 1
            if not (path.parent / unquote(url.path)).exists():
                errors.append(f'Broken local documentation link in {name}: {target}')
    # Verify both the generated index and every archived blob, without restoration.
    files, blobs = checked_archive(DEFAULT)
    counts.update(archivedFiles=len(files), archivedBlobs=len(blobs))
    print(json.dumps({'checks': counts, 'errors': errors,
                      'scope': 'Static source/evidence audit only; no runtime or strength claim'}, indent=2))
    if errors:
        raise SystemExit(1)


if __name__ == '__main__':
    main()
