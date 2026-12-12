"""Copy the verified Linux release unchanged, preserving health-check metadata."""
from datetime import datetime, timezone
import hashlib
import os
from pathlib import Path
import zipfile

from benchmarks.misty_catastrophe_shortcircuit.patch import ENGINE_SHA256

ROOT = Path(__file__).resolve().parents[2]


def extract(plan):
    archive_path = ROOT/plan['parentArchive']
    assert hashlib.sha256(archive_path.read_bytes()).hexdigest() == plan['parentSha256']
    parent = ROOT/plan['build']/'parent'
    parent.mkdir(parents=True, exist_ok=False)
    hashes = {}
    with zipfile.ZipFile(archive_path) as archive:
        for info in archive.infolist():
            if info.is_dir():
                continue
            dest = None
            for prefix, target in (
                ('sources/misty/fow_rust/', 'source/fow_rust/'),
                ('correctness/source/src/', 'source/src/'),
                ('correctness/native/', 'native/'),
            ):
                if info.filename.startswith(prefix):
                    dest = parent/(target+info.filename.removeprefix(prefix))
                    break
            if dest is None:
                continue
            assert dest.resolve().is_relative_to(parent.resolve())
            dest.parent.mkdir(parents=True, exist_ok=True)
            data = archive.read(info)
            dest.write_bytes(data)
            timestamp = datetime(*info.date_time, tzinfo=timezone.utc).timestamp()
            os.utime(dest, (timestamp, timestamp))
            hashes[str(dest.relative_to(ROOT))] = hashlib.sha256(data).hexdigest()
    engine = parent/'source/src/fow_chess/engine_v2.py'
    assert hashlib.sha256(engine.read_bytes()).hexdigest() == ENGINE_SHA256
    assert list((parent/'native/fow_rust').glob('*.so'))
    assert (parent/'source/fow_rust/src/lib.rs').is_file()
    return hashes
