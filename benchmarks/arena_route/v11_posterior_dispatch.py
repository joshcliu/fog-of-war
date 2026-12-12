"""Stage either December 3 study into an immutable Sketch5 run directory."""
import argparse
import ast
import hashlib
import io
import json
from pathlib import Path
import shlex
import subprocess
import sys
import tarfile

HERE = Path(__file__).resolve().parent
RESULTS = HERE.parents[1] / "results/arena-route"
REMOTE = [sys.executable, str(HERE / "tools/remote.py")]
RUNS = "/mnt/md0/jcliu/fow-arena-route/runs"
SOURCES = {"matches": "v11_posterior_roots", "model": "v11_history_opponent", "replay": "v11_posterior_replay"}
FUTURE = RESULTS / "arena-2026-11-29/field/field-games.jsonl.gz"
TRAIN = "/mnt/md0/jcliu/fog-of-war/data/quality-games-2026-11-23/arena-top30-v4plus.jsonl.gz"
RELEASE = "/mnt/md0/jcliu/fow-arena-route/release/v11-rc12c"


def digest(data):
    return hashlib.sha256(data).hexdigest()


def protocol(kind):
    folder = HERE / SOURCES[kind]
    return (folder / "v3" if kind == "replay" else folder) / "protocol.json"


def collect(kind):
    folder = HERE / SOURCES[kind]
    plan = json.loads(protocol(kind).read_text())
    files = {}
    if kind == "matches":
        for name in ("study.py", "protocol.json", "qualify_rosters.py", "grade_rosters.py"):
            files[name] = (folder / name).read_bytes()
        for name in ("install.py", "fixture.cpp", "posterior_roots.inc"):
            files[str(Path(folder.name) / name)] = (folder / name).read_bytes()
        command = ["python3", "-Bu", "study.py"]
        external = {RELEASE + ".zip": plan["baseSHA256"]}
    elif kind == "model":
        prefix = Path("benchmarks/arena_route") / folder.name
        for path in sorted(folder.iterdir()):
            if path.is_file() and path.suffix in (".json", ".cpp", ".hpp", ".py", ".inc"):
                files[str(prefix / path.name)] = path.read_bytes()
        assert str(prefix / "run.py") in files
        files["protocol.json"] = files[str(prefix / "protocol.json")]
        files["input/field-games.jsonl.gz"] = FUTURE.read_bytes()
        if digest(files["input/field-games.jsonl.gz"]) != plan["future_archive"]:
            raise ValueError("Field corpus differs from the registered dataset")
        files["model_slot.py"] = (HERE / "v11_model_slot.py").read_bytes()
        command = ["python3", "-Bu", "model_slot.py",
                   "python3", "-Bu", str(prefix / "run.py"),
                   "--release", RELEASE, "--archive", RELEASE + ".zip",
                   "--train-games", TRAIN, "--future-games", "input/field-games.jsonl.gz", "--out", "output"]
        external = {TRAIN: plan["train_archive"], RELEASE + ".zip": plan["stock_zip"]}
    else:
        prefix = Path("benchmarks/arena_route") / folder.name
        files = {str(prefix / p.relative_to(folder)):p.read_bytes() for p in sorted(folder.rglob("*"))
                 if p.is_file() and p.suffix in (".json",".cpp",".hpp",".py",".inc")}
        files["protocol.json"] = protocol(kind).read_bytes()
        files["slot.py"] = (HERE / "v11_replay_slot.py").read_bytes()
        command = ["python3","-Bu","slot.py"]
        model_run = "v11-history-opponent-20261203-v1"
        model = RESULTS / model_run
        decision = json.loads((model / "output/result.json").read_text())
        if not decision["eligible_for_posterior_replay"]:
            raise ValueError("The model did not pass")
        external = {RELEASE+".zip": "e52e9c333c926f580224cb5f3aeebc6c40a16fb3120261575af5eca85b5497ad",
                    RUNS+"/v11-posterior-replay-20261203-v2/pack/games.jsonl.gz":
                    "2bb3dffe002fb3ede0e15fd253cc54854d3f20a5cf231061906e8b047a128d0d",
                    RUNS+"/rc12c-overnight-belief-20261201-v1/field/verified.jsonl":
                    "fd437fc8692256f42328f1955bdb0f60a031001e7340c747e35a1b46b3642af2"}
        for path in ("output/result.json","output/best.pt","output/split.json"):
            external[RUNS+"/"+model_run+"/"+path] = digest((model/path).read_bytes())
        hashes = json.loads((model/"inputs.json").read_text())
        for path, checksum in hashes.items():
            if path.startswith("benchmarks/"):
                external[RUNS+"/"+model_run+"/"+path] = checksum
    return plan, files, command, external


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("study", choices=SOURCES)
    args = parser.parse_args()
    plan, files, command, external = collect(args.study)
    local = RESULTS / plan["id"]
    local.mkdir(exist_ok=True)
    receipt = local / "dispatch.json"
    if receipt.exists():
        raise FileExistsError(receipt)
    hashes = {name: digest(data) for name, data in files.items()}
    files["inputs.json"] = json.dumps(hashes, sort_keys=True, indent=2).encode()
    all_hashes = {**hashes, "inputs.json": digest(files["inputs.json"]), **external}
    files["sources.sha256"] = "".join(f"{h}  {n}\n" for n,h in all_hashes.items()).encode()
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tar:
        for name, data in files.items():
            if name.endswith(".py"):
                ast.parse(data, name)
            member = tarfile.TarInfo(name)
            member.size = len(data)
            tar.addfile(member, io.BytesIO(data))
    directory = RUNS + "/" + plan["id"]
    live = "nohup " + shlex.join(command) + " </dev/null >controller.log 2>&1 & echo $! | tee controller.pid"
    stages = ["umask 077", "mkdir " + shlex.quote(directory), "cd " + shlex.quote(directory),
              "tar xzf -", "sha256sum --quiet -c sources.sha256", "sh -c " + shlex.quote(live)]
    pid = int(subprocess.check_output([*REMOTE, "--stdin", " && ".join(stages)], input=buf.getvalue()))
    with receipt.open("x") as f:
        json.dump(dict(remote=directory, pid=pid, command=command, inputs=hashes, external=external), f, indent=2)
    print(plan["id"], pid, flush=True)


if __name__ == "__main__":
    main()
