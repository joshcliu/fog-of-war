"""Reserve a free GPU and the four physical cores excluded by the field trial."""
from contextlib import ExitStack
import fcntl
import json
import os
from pathlib import Path
import subprocess
import sys
import time

CPUS = (60, 61, 62, 63, 188, 189, 190, 191)
LOCKS = Path("/mnt/md0/jcliu/fow-field-lanes-20261129")


def lock(stack, name):
    handle = stack.enter_context((LOCKS / name).open("a"))
    fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)


def available_devices():
    busy = subprocess.check_output(["nvidia-smi", "--query-compute-apps=gpu_uuid", "--format=csv,noheader"], text=True).splitlines()
    devices = subprocess.check_output(["nvidia-smi", "--query-gpu=index,uuid,memory.used", "--format=csv,noheader,nounits"], text=True)
    for line in devices.splitlines():
        index, uuid, mib = (field.strip() for field in line.split(","))
        if uuid not in busy and int(mib) < 300:
            yield index, uuid


def main():
    assert set(CPUS).issubset(os.sched_getaffinity(0))
    while True:
        for index, uuid in available_devices():
            with ExitStack() as stack:
                try:
                    lock(stack, f"gpu-{uuid}.lock")
                    for cpu in CPUS:
                        lock(stack, f"cpu-{cpu}.lock")
                except BlockingIOError:
                    continue
                if (index, uuid) not in available_devices():
                    continue
                os.sched_setaffinity(0, CPUS)
                env = dict(os.environ, CUDA_VISIBLE_DEVICES=uuid, OMP_NUM_THREADS="4",
                           MKL_NUM_THREADS="4", OPENBLAS_NUM_THREADS="1", PYTHONUNBUFFERED="1")
                with Path("model-lease.json").open("x") as receipt:
                    json.dump(dict(gpu=index, gpu_uuid=uuid, cpus=CPUS, start=time.time()),receipt)
                result = subprocess.run(sys.argv[1:], env=env)
                with Path("model-exit.json").open("x") as receipt:
                    json.dump(dict(returncode=result.returncode, finish=time.time()),receipt)
                return result.returncode
        time.sleep(15)


if __name__ == "__main__":
    sys.exit(main())
