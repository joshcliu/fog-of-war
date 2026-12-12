"""Run the learned continuation search alongside a byte-frozen Fogitos process."""
import argparse
import json
from pathlib import Path
import runpy
import select
import subprocess
import sys
import time
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]


def worker(checkpoint):
    sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]
    import torch
    from research.apprentice_world_search import WorldSearch
    torch.set_num_threads(1)
    model = WorldSearch(checkpoint)
    print(json.dumps({"ready":True}), flush=True)
    for line in sys.stdin:
        packet = json.loads(line)
        out = model.choose(packet)
        print(json.dumps(dict(ply=packet["ply"], **out), allow_nan=False), flush=True)


def attach(parent, python, checkpoint):
    class GuidedController(parent):
        def __init__(self, side, seed, *args, **kwargs):
            self.helper = subprocess.Popen([str(python), "-B", "-u", str(Path(__file__).resolve()),
                                            "--worker", "--model", str(checkpoint)],
                                           stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
            self.pending_ply = None
            self.private_views, self.actual_moves = [], {}
            try:
                super().__init__(side, seed, *args, **kwargs)
                if not select.select([self.helper.stdout], [], [], 8.)[0] or json.loads(self.helper.stdout.readline()) != {"ready":True}:
                    raise RuntimeError("Learned helper failed to start")
            except BaseException:
                self.helper.kill()
                self.helper.wait()
                raise

        def receive(self, timeout):
            if not select.select([self.helper.stdout], [], [], max(0., timeout))[0]:
                return None
            result = json.loads(self.helper.stdout.readline())
            if result["ply"] != self.pending_ply:
                raise RuntimeError("Out-of-order learned response")
            self.pending_ply = None
            return result

        def play(self, observations, clock, increment, fixed_iterations=None):
            import fow_bounded as runtime
            start = time.monotonic()
            allowance = runtime.budget(clock, increment)
            reserve = min(.35, .12 * allowance)
            previous = self.strategy._engine.last_solution
            self.private_views.extend(observations)
            with patch.object(runtime, "budget", return_value=max(0., allowance-reserve)):
                native, row = super().play(observations, clock, increment, fixed_iterations)
            if native is None:
                return native, row
            assert row["ply"] + 1 == len(self.private_views) and self.private_views[-1] == self.history.current
            key = native.uci()
            note = row["learnedWorldSearch"] = dict(original=key, mode="native", totalBudget=allowance)
            end = start + allowance - .018
            if self.pending_ply is not None:
                self.receive(0)
            guard = row.get("kingGuard") or {}
            snap = self.enum.snapshot
            current = (row["endpoint"],row["digest"]) == (snap.endpoint,snap.digest)
            source = row["source"]
            searched = (source in ("search","search_checkpoint") and current
                        and self.decision == (snap,key) and guard.get("completed")
                        and (guard.get("endpoint"), guard.get("digest")) == (snap.endpoint,snap.digest)
                        and not guard.get("changed"))
            emergency = source == "emergency" and not row.get("error")
            sol = self.strategy._engine.last_solution
            if searched and sol is not None and sol is not previous and sol.iterations == row["iterations"]:
                dist = {m.uci():float(p) for m,p in sol.strategy_at_root.items()}
                if dist and set(dist) <= {m.uci() for m in self.history.legal_moves()} and all(p >= 0 for p in dist.values()) and abs(sum(dist.values())-1.) < .0001:
                    note["nativePolicy"] = dist
            if (searched or emergency) and self.pending_ply is None and time.monotonic() + .025 < end:
                packet = dict(white=bool(self.side), views=self.private_views, own=self.actual_moves,
                              ply=row["ply"], native=key, source=source, digest=row["digest"],
                              roots=row["roots"], counts=guard.get("counts",{}), values=guard.get("values",{}))
                self.pending_ply = row["ply"]
                self.helper.stdin.write(json.dumps(packet,allow_nan=False)+"\n")
                self.helper.stdin.flush()
                result = self.receive(end-time.monotonic())
                if result is not None and time.monotonic() <= end:
                    legal = {m.uci():m for m in self.history.legal_moves()}
                    assert self.own == native and result["move"] in legal
                    move = legal[result["move"]]
                    note.update(result)
                    self.own = move
                    if searched:
                        self.decision = (snap,move.uci())
                    row["move"] = move.uci()
                else:
                    note["mode"] = "deadline"
            self.actual_moves[str(row["ply"])] = self.own.uci()
            row["decisionSeconds"] = time.monotonic() - start
            return self.own, row

        def close(self):
            try:
                super().close()
            finally:
                self.helper.stdin.close()
                try:
                    self.helper.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    self.helper.kill()
                    self.helper.wait()
    return GuidedController


def main():
    p = argparse.ArgumentParser(add_help=False, allow_abbrev=False)
    p.add_argument("--worker", action="store_true")
    p.add_argument("--payload", type=Path)
    p.add_argument("--model", type=Path, required=True)
    p.add_argument("--learner-python", type=Path)
    a, rest = p.parse_known_args()
    if a.worker:
        worker(a.model)
        return
    payload, checkpoint = a.payload.resolve(strict=True), a.model.resolve(strict=True)
    # Keep the venv executable path: resolving its symlink discards its site-packages.
    python = a.learner_python.absolute()
    sys.path.insert(0, str(payload))
    import arena_logging
    original = arena_logging.install
    def install(*args, **kwargs):
        from benchmarks.misty_catastrophe_shortcircuit import policy
        policy.Controller = attach(policy.Controller, python, checkpoint)
        return original(*args, **kwargs)
    arena_logging.install = install
    launch = str(payload/"launch.py")
    sys.argv = [launch, *rest]
    runpy.run_path(launch, run_name="__main__")


if __name__ == "__main__":
    main()
