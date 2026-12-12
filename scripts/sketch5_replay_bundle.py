"""Stream only the closed replay paths in an inventory roster plus adjacent evidence."""
import gzip
import json
from pathlib import Path
import sys
import tarfile

EVIDENCE = {"spec.json","score.json","audit.json","audited.json","receipt.json","isolation.json",
            "white.jsonl","black.jsonl","actor.jsonl","student.jsonl","candidate.jsonl","opponent.jsonl",
            "white-metrics.jsonl","black-metrics.jsonl","candidate-metrics.jsonl","opponent-metrics.jsonl"}


def write_bundle(root):
    root = Path(root).resolve()
    paths = json.load(sys.stdin)
    with gzip.GzipFile(fileobj=sys.stdout.buffer, mode="wb", compresslevel=1) as compressed, \
         tarfile.open(fileobj=compressed, mode="w|") as bundle:
        for rel in paths:
            path = Path(rel)
            if (path.is_absolute() or ".." in path.parts or not path.parts[0].startswith("sketch5-")
                    or path.name not in ("replay.json","replay.json.gz")):
                raise ValueError("Unexpected replay path")
            source = root / path
            if source.resolve()!=source or not source.is_file():
                raise ValueError("Missing or linked replay")
            names = {p.name for p in source.parent.iterdir() if p.is_file() and not p.is_symlink()}
            selected = [path.name]
            for name in sorted(EVIDENCE):
                if name+".gz" in names:
                    selected.append(name+".gz")
                elif name in names:
                    selected.append(name)
            for name in selected:
                bundle.add(source.parent/name, arcname=str(path.parent/name), recursive=False)


if __name__ == "__main__":
    write_bundle(sys.argv[1])
