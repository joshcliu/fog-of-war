"""Cross-check portable proposal inference against the original PyTorch architecture."""
from collections import Counter
import json
from pathlib import Path
import sys
import warnings

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.correction_returns.public_shortlist import PLAN, Prior, Stream, private_pair
from benchmarks.compute_slot import compute_slot
from benchmarks.public_policy.learning_data import encode
from benchmarks.public_policy.learning_model import Policy
from benchmarks.submission_composition.study import read, save, sha
import torch


def verify():
    torch.set_num_threads(1)
    plan = read(PLAN)
    folder = ROOT/plan["output"]
    result = read(folder/"result.json")
    expected = {r["game"]:r for r in read(folder/"parents.json")}
    state = read(ROOT/plan["model"])
    portable = Prior(ROOT/plan["model"])
    reference = Policy("current").eval().double()
    reference.load_state_dict({k:torch.tensor(v,dtype=torch.float64) for k,v in state["weights"].items()})
    errors, warnings_seen = [], Counter()
    def compared(feature):
        x,actions,desc = encode(feature)
        with torch.inference_mode():
            p = reference(torch.from_numpy(x).double()[None],torch.from_numpy(actions).long()[None],
                          torch.from_numpy(desc).double()[None],torch.ones((1,len(actions)),dtype=torch.bool))[0]
        assert torch.isfinite(p).all()
        with warnings.catch_warnings(record=True) as messages:
            warnings.simplefilter("always",RuntimeWarning)
            native = portable(feature)
        warnings_seen.update(str(m.message) for m in messages)
        scores = dict(zip(feature["legal"],p.tolist()))
        error = max(abs(scores[m]-native[m]) for m in scores)
        assert error < 1e-5
        assert min(scores,key=lambda m:(-scores[m],m)) == min(native,key=lambda m:(-native[m],m))
        errors.append(error)
        return scores
    counts = Counter()
    for name in read(ROOT/plan["input"])["gameFolders"]:
        directory = ROOT/name
        spec = read(directory/"spec.json")
        frames = read(directory/"replay.json")["frames"]
        with (directory/"candidate.jsonl").open() as handle:
            rows = {r["ply"]:r for r in map(json.loads,handle)}
        seat = spec["color"]
        stream = Stream(seat)
        wanted = expected.pop(spec["id"],None)
        for ply,frame in enumerate(frames[:-1]):
            feature = stream.observe(frame[seat],frame["clocks"][int(seat=="black")])
            if feature is None:
                continue
            row = rows[ply]
            pair = private_pair(row,feature,compared,counts)
            if pair:
                assert wanted and ply==wanted["ply"] and all(wanted[k]==pair[k] for k in ("original","alternative"))
                break
            stream.record(row["move"])
        else:
            assert wanted is None
    assert not expected and counts==result["checksUntilFirst"] and len(errors)==counts["modelEvaluated"]
    receipt=dict(positions=len(errors),maximumAbsoluteProbabilityDifference=max(errors),parents=result["parents"],
                 matchedAllModalActions=True,numpyWarnings=warnings_seen, modelSha=sha(ROOT/plan["model"]),
                 parentsSha=sha(folder/"parents.json"),referenceImplementationSha=sha(ROOT/"benchmarks/public_policy/learning_model.py"),
                 verificationSha=sha(Path(__file__)))
    save(folder/"torch-double-parity.json",receipt)
    print(receipt)


if __name__=="__main__":
    with compute_slot("verify private shortlist inference in independent float64 implementation"):
        verify()
