"""Package the exact frozen Tactical 32 Linux player used in the 200-game match."""
import argparse
import ast
import hashlib
import json
from pathlib import Path
import tempfile
from zipfile import ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[2]
JOB = "sketch5-v6-tactical-sampler-200-2026-11-21-v1"
NAME = "fogitos-v7-tactical32.zip"


def digest(data):
    return hashlib.sha256(data).hexdigest()


def inference_data(source):
    # Keep the exact inference definitions. The rest of data.py builds referee
    # labels for training and imports the unrelated historical training stack.
    tree = ast.parse(source)
    names = {"START","ALPHABET","PIECES","CURRENT","ENEMY","canonical","Sightings"}
    sections = {}
    for stmt in tree.body:
        name = getattr(stmt, "name", None)
        if isinstance(stmt, ast.Assign) and len(stmt.targets) == 1:
            name = getattr(stmt.targets[0], "id", None)
        if name in names:
            sections[name] = ast.get_source_segment(source, stmt)
    if set(sections) != names:
        raise ValueError("Missing inference source")
    return ("import numpy as np\n\n" + "\n\n".join(sections.values()) + "\n").encode()


def build(output):
    plan = json.loads((ROOT/"benchmarks/plans"/(JOB+".json")).read_bytes())
    pins = plan["remoteHashes"]
    parent = ROOT/plan["release"]
    if digest(parent.read_bytes()) != pins[plan["release"]]:
        raise ValueError("Parent release changed")
    with ZipFile(parent) as archive:
        data = {n:archive.read(n) for n in archive.namelist() if n!="SHA256SUMS" and not n.startswith("native/")}
    def pinned(name):
        raw = (ROOT/name).read_bytes()
        if digest(raw) != pins[name]:
            raise ValueError("Frozen input changed: "+name)
        return raw
    base = plan["frozenExperiment"]
    data["bin/brain"] = pinned(base+"/brain")
    for n in ("model/0.npz","model/1.npz"):
        data[n] = pinned(base+"/"+n)
    for n in ("benchmarks/v6_tactical_sampler/server.py","benchmarks/v6_tactical_sampler/cpu_model.py"):
        data[n] = pinned(n)
    for n in ("benchmarks","benchmarks/v6_tactical_sampler","benchmarks/v6_simulated_belief"):
        data[n+"/__init__.py"] = b""
    src = "benchmarks/v6_simulated_belief/data.py"
    data[src] = inference_data(pinned(src).decode())
    for source in sorted((ROOT/base/"sources").iterdir()):
        if source.suffix in (".cpp",".hpp",".inc"):
            data["native/"+source.name] = source.read_bytes()
    if data["player.py"] != pinned("benchmarks/v5_deadline_reserve/player.py") or digest(data["bin/stockfish14"]) != pins[plan["stockfish"]]:
        raise ValueError("Parent player or Stockfish differs from the match")
    for n in ("launch.py","README.md"):
        data[n] = (ROOT/"submission/tactical32"/n).read_bytes()
    data["SHA256SUMS"] = "".join(f"{digest(raw)}  {n}\n" for n,raw in sorted(data.items())).encode()
    with tempfile.TemporaryDirectory(dir=output.parent) as tmp:
        path = Path(tmp)/NAME
        with ZipFile(path,"w") as archive:
            for n,raw in sorted(data.items()):
                entry = ZipInfo(n,(2026,11,21,0,0,0))
                entry.create_system = 3
                entry.external_attr = (0o100755 if n.startswith("bin/") or n.endswith(".sh") else 0o100644)<<16
                archive.writestr(entry,raw)
        with ZipFile(path) as archive:
            assert not archive.testzip() and len(archive.infolist()) < 10000
            assert sum(i.file_size for i in archive.infolist()) <= 512*1024**2
        assert path.stat().st_size <= 128*1024**2
        sha = digest(path.read_bytes())
        if output.exists():
            if digest(output.read_bytes()) != sha:
                raise ValueError(f"Different archive exists at {output}")
        else:
            path.replace(output)
        return sha


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output",type=Path,default=ROOT/"dist"/NAME)
    print(build(parser.parse_args().output))
