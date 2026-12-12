"""Reserve the CPU lane for the held-out posterior replay and run its two stages."""
from contextlib import ExitStack
import fcntl
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
SRC = HERE / "benchmarks/arena_route/v11_posterior_replay"
PREVIOUS = HERE.parent / "v11-history-opponent-20261203-v1"
RELEASE = HERE.parent.parent / "release/v11-rc12c"
CPUS = (60,61,62,63,188,189,190,191)
LEASES = Path("/mnt/md0/jcliu/fow-field-lanes-20261129")


def run():
    model = PREVIOUS / "output/best.pt"
    expected = json.loads((PREVIOUS / "output/result.json").read_text())
    if not expected["eligible_for_posterior_replay"] or hashlib.sha256(model.read_bytes()).hexdigest() != expected["model_sha256"]:
        raise ValueError("Checkpoint differs from the independently graded model")
    subprocess.run(["sha256sum", "--quiet", "-c", "sources.sha256"], cwd=HERE, check=True)
    out = HERE.parent / "v11-posterior-replay-20261203-v2/pack"
    subprocess.run([sys.executable,"-Bu",SRC/"v3/run.py","--release",RELEASE,"--archive",RELEASE.with_suffix(".zip"),
                    "--model",model,"--model-result",PREVIOUS/"output/result.json",
                    "--training-src",PREVIOUS/"benchmarks/arena_route/v11_history_opponent",
                    "--games",out/"games.jsonl.gz","--manifest",out/"manifest.json","--out",HERE/"output",
                    "--workers","1"],check=True)


def main():
    with (HERE/"started.json").open("x") as f:
        json.dump({"pid":os.getpid(),"started":time.time()},f)
    while True:
        with ExitStack() as stack:
            try:
                for cpu in CPUS:
                    f = stack.enter_context((LEASES/f"cpu-{cpu}.lock").open("a"))
                    fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
            except BlockingIOError:
                time.sleep(5)
                continue
            os.sched_setaffinity(0,CPUS)
            os.environ.update(OMP_NUM_THREADS="2",MKL_NUM_THREADS="2",OPENBLAS_NUM_THREADS="1",CUDA_VISIBLE_DEVICES="")
            run()
            return


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        with (HERE/"error.json").open("x") as f: json.dump(dict(error=repr(exc)),f)
        raise
