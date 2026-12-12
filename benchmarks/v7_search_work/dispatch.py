"""Queue after the already registered fresh-board sweep with its source lock."""
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.v7_fresh_grid import dispatch as worker

worker.PREVIOUS = worker.JOB
worker.JOB = "sketch5-v7-refine-reply-grid-2026-11-23-v1"
worker.QUEUE = ROOT/"results/local-dispatch"/worker.JOB
worker.PLAN = Path("benchmarks/plans")/(worker.JOB+".json")

if __name__ == "__main__":
    if sys.argv[1:] == ["--worker"]:
        try:
            worker.dispatch()
        except Exception as exc:
            worker.save("stopped; inspect before dispatch",error=str(exc))
            raise
    elif not sys.argv[1:]:
        worker.QUEUE.mkdir(parents=True,exist_ok=False)
        (worker.QUEUE/"registered-plan.json").write_bytes((ROOT/worker.PLAN).read_bytes())
        worker.save("starting dispatcher")
        with (worker.QUEUE/"dispatch.log").open("x") as log:
            child=subprocess.Popen([sys.executable,"-Bu",__file__,"--worker"],cwd=ROOT,stdin=subprocess.DEVNULL,
                                   stdout=log,stderr=log,start_new_session=True)
        print("Dispatcher PID",child.pid)
    else:
        raise SystemExit("Unexpected arguments")
