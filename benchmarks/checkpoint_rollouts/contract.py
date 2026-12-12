"""Exercise packaged action publication and private-history handling on a native-turn fixture."""
from pathlib import Path
import json
import sys
import tempfile
import types
from unittest.mock import patch
import zipfile

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/"vendor/mit-starter")]
from benchmarks.checkpoint_rollouts.build import OUTPUT, CONFIG
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read, save, sha


def main():
    import chess
    with tempfile.TemporaryDirectory() as tmp, zipfile.ZipFile(OUTPUT) as archive:
        here = Path(tmp)
        for name in ["rollout_choice.py", "rollout-model.json", "rollout-config.json"]:
            (here/name).write_bytes(archive.read(name))
        sys.path.insert(0, tmp)
        import rollout_choice
        snap = types.SimpleNamespace(digest="test", endpoint=16)
        a, b = map(chess.Move.from_uci, ("a2a3", "a2a4"))
        class Parent:
            def __init__(self):
                self.side = True
                self.history = types.SimpleNamespace(ply=14, current="?"*64, legal_moves=lambda: [a,b])
                self.enum = types.SimpleNamespace(snapshot=snap)
            def play(self, observations, clock, increment, fixed_iterations):
                self.own, self.decision = a, (snap, a.uci())
                self.history.ply += len(observations)
                return a, dict(move=a.uci(), endpoint=16, digest=snap.digest, ply=16, source="search", error=None,
                               budgetSeconds=2, decisionSeconds=0., roots=[], kingGuard=dict(completed=True,
                               endpoint=16,digest=snap.digest,worlds=2,counts={a.uci():[2,0],b.uci():[2,0]},
                               values={a.uci():.5,b.uci():.45}))
        from benchmarks.misty_catastrophe_shortcircuit import policy
        with patch.object(policy,"Controller",Parent), patch.dict(sys.modules, {"fow_bounded":types.SimpleNamespace(budget=lambda c,i:2.)}):
            rollout_choice.install(here, 7)
            switched = policy.Controller()
            with patch.object(rollout_choice, "compare", return_value=(b.uci(), dict(applied=False))):
                got,row = switched.play(["x","y"],20,2)
            assert got == switched.own == b and row["move"] == b.uci() and switched.decision==(snap,b.uci())
            assert row["rolloutChoice"]["applied"] and switched.rollout_reserve_seconds==.12
            for clock,fixed in ((.4,None),(20,1)):
                ctl=policy.Controller()
                with patch.object(rollout_choice,"compare",side_effect=AssertionError("unexpected simulation")):
                    got,row = ctl.play(["x","y"],clock,2,fixed)
                assert ctl.rollout_reserve_seconds==0 and got==a and "rolloutChoice" not in row
            cfg=read(CONFIG)
            assert rollout_choice.challenger(row,cfg)==b.uci()
            row["kingGuard"]["counts"][b.uci()]=[2,1]
            assert rollout_choice.challenger(row,cfg) is None
            row["kingGuard"]["counts"][b.uci()]=[1,0]
            assert rollout_choice.challenger(row,cfg) is None
            row["kingGuard"]["counts"][b.uci()]=[2,0]
            row["kingGuard"]["digest"]="stale"
            assert rollout_choice.challenger(row,cfg) is None
            assert rollout_choice.branch(chess.Board(),a.uci(),None,0,0,48,0.) is None
    result=dict(passed=True,archiveSha256=sha(OUTPUT),atomicPublishedMove=True, shortClockSkipped=True,
                fixedWorkUnchanged=True, staleGuardRejected=True, higherRiskRejected=True, unsupportedRejected=True,
                deadlineAbortsBranch=True)
    save(ROOT/"results/local-paired-rollouts-rc1-contract.json",result)
    print(json.dumps(result))

if __name__=="__main__":
    with compute_slot("paired rollout checkpoint publication and guard contracts"):
        main()

