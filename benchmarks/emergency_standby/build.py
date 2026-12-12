"""Build a separate research copy of v5 with the standby move on its normal play path."""
import argparse
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from benchmarks.opponent_slip.native import replace
from benchmarks.submission_composition.study import ROOT, unpack

PARENT = "55b47361933f97323906b4242aed4f0ecff2d9b566791ee57a8a77670d2dc62d"
ADAPTER = "benchmarks/misty_deadline_contract/adapter.py"


def controller(source):
    source = replace(source, "from dataclasses import dataclass",
                     "from dataclasses import dataclass\nfrom collections import deque")
    source = replace(source, "self.history=PrivateHistory(side);self.side=side;self.own=None",
                     "self.history=PrivateHistory(side);self.side=side;self.own=None\n"
                     "        self.standby_seed = seed\n        self.standby_recent = deque(maxlen=12)")
    source = replace(source, "        # An emergency is intentionally simple, current, and explicitly labelled.\n"
                     "        chosen=min(legal,key=lambda m:m.uci());source='emergency';error=None",
                     "        from benchmarks.emergency_standby.policy import prepare\n"
                     "        fallback, standby = prepare(self.history, legal, self.standby_recent, self.standby_seed,\n"
                     "                                    min(search_end, start + min(.020, .02 * allowance)))\n"
                     "        chosen=fallback;source='emergency';error=None")
    source = replace(source, "chosen = min(legal, key=lambda m: m.uci())", "chosen = fallback")
    source = replace(source, "        self.own=chosen", "        self.standby_recent.append(chosen.uci())\n"
                     "        row['standby'] = dict(standby, move=fallback.uci(), used=source=='emergency')\n"
                     "        self.own=chosen")
    compile(source, ADAPTER, "exec")
    return source


def build(target):
    if target.exists():
        raise FileExistsError(target)
    with TemporaryDirectory(dir=target.parent) as temp:
        out = Path(temp) / "candidate"
        manifest = unpack(ROOT/"dist/fogitos-v5.zip", out, PARENT)
        name = "Fogitos private emergency standby (research)"
        changes = {
            ADAPTER: controller((out/ADAPTER).read_text()),
            "benchmarks/emergency_standby/policy.py": Path(__file__).with_name("policy.py").read_text(),
            "benchmarks/misty_resilience/emergency.py": (ROOT/"benchmarks/misty_resilience/emergency.py").read_text(),
            "launch.py": replace((out/"launch.py").read_text(), "candidate='Fogitos v5 — combined correctness repair'",
                                 f"candidate={name!r}"),
            "README.md": "# Fogitos private emergency standby\n\nExperimental v5 derivative. "
                         "Run `./run.sh` with Linux x86-64 and CPython 3.14.\n",
        }
        for path, content in changes.items():
            file = out/path
            data = content.encode()
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_bytes(data)
            manifest["files"][path] = dict(bytes=len(data), sha256=hashlib.sha256(data).hexdigest())
        manifest.update(candidate=name, baseArchiveSha256=PARENT, experimental=True, arenaValidated=False)
        (out/"package-manifest.json").write_text(json.dumps(manifest, indent=2)+"\n")
        out.rename(target)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("target", type=Path)
    build(parser.parse_args().target.resolve())
