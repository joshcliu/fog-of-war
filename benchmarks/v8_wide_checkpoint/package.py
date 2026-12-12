"""Package the two archived Linux workers using the submitted v7 wire protocol."""
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile, ZipInfo

from benchmarks.v8_color_sighting.package import PARENT, ROOT, sha

HERE = Path(__file__).resolve().parent
RESULTS = ROOT / "results"
ARCHIVE = RESULTS / "sketch5-v8-wide-white-sighting-400-2026-11-25-v2"
SOURCES = {
    "black": RESULTS / "sketch5-v8-root-width-time-800-2026-11-25-v1/sources",
    "white": RESULTS / "sketch5-v8-wide-white-sighting-400-2026-11-25-v1/sources",
}
WORKERS = {"white": ARCHIVE / "brain-sighting", "black": ARCHIVE / "brain"}
EXPECTED = {"white": "7b42c036ef59f2a571b3accc53a7b5fc2d2326efd8b5698945a4eabb77fe5c8c",
            "black": "2324f9cc46411be3ce342c527e3ccd11155ccd7f8140d02f56cd30afe83637ad"}
NAME = "fogitos-v8-wide-sighting-rc4.zip"


def build(parent, target):
    if sha(parent.read_bytes()) != PARENT:
        raise ValueError("Unexpected v7 archive")
    with ZipFile(parent) as z:
        files = {k: z.read(k) for k in z.namelist() if k != "SHA256SUMS" and not k.startswith("native/")}
    for side, worker in WORKERS.items():
        data = worker.read_bytes()
        if sha(data) != EXPECTED[side]:
            raise ValueError(f"Unexpected {side} worker")
        files["bin/brain-" + side] = data
        for path in sorted(SOURCES[side].iterdir()):
            if path.is_file():
                files[f"native-{side}/{path.name}"] = path.read_bytes()
    files["bin/brain"] = (HERE / "route.sh").read_bytes()
    for path, anchor, replacement in (
        ("build.sh", b"bin/stockfish14 run.sh", b"bin/stockfish14 bin/brain-white bin/brain-black run.sh"),
        ("launch.py", b'checkpoint="fogitos-tactical32"', b'checkpoint="fogitos-v8-wide-sighting-rc4"'),
    ):
        if files[path].count(anchor) != 1:
            raise ValueError(f"Unexpected parent {path}")
        files[path] = files[path].replace(anchor, replacement)
    files["README.md"] = (HERE / "player.md").read_bytes()
    files["SHA256SUMS"] = "".join(f"{sha(value)}  {key}\n" for key,value in sorted(files.items())).encode()
    target.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=target.parent) as tmp:
        path = Path(tmp) / NAME
        with ZipFile(path, "x") as z:
            for key, value in sorted(files.items()):
                info = ZipInfo(key, (2026,11,27,0,0,0))
                info.create_system = 3
                info.external_attr = (0o100755 if key.startswith("bin/") or key.endswith(".sh") else 0o100644) << 16
                z.writestr(info, value)
        with ZipFile(path) as z:
            if z.testzip() or sum(f.file_size for f in z.infolist()) > 512*1024**2 or path.stat().st_size > 128*1024**2:
                raise ValueError("Unusable submission archive")
        digest = sha(path.read_bytes())
        if target.exists():
            if sha(target.read_bytes()) != digest:
                raise FileExistsError(target)
        else:
            path.replace(target)
    return digest
