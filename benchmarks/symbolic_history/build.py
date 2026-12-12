"""Build a host-specific research derivative of frozen v5 with opt-in symbolic standby."""
import argparse
import hashlib
import json
import platform
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from benchmarks.emergency_standby.build import ADAPTER, PARENT
from benchmarks.opponent_slip.native import replace
from benchmarks.submission_composition.study import ROOT, unpack

HERE = Path(__file__).resolve().parent


def controller(source):
    source = replace(source, "        self.decision=None\n\n    def accept", """
        self.standby_mode = os.environ.get("FOGITOS_SYMBOLIC_STANDBY", "off")
        self.symbolic = None
        if self.standby_mode != "off":
            if self.standby_mode not in ("plain", "sight", "history"):
                raise ValueError("unknown symbolic standby mode")
            from collections import deque
            from benchmarks.symbolic_history.policy import Tracker
            self.symbolic = Tracker(side, ROOT/"correctness/symbolic/domains.so")
            self.standby_recent = deque(maxlen=12)
            self.standby_seed = seed
        self.decision=None

    def accept""")
    source = replace(source, "            if self.history.ply==0:continue", """            if self.symbolic is not None:
                own_ply = self.history.ply > 0 and (self.history.ply % 2 == 1) == self.side
                action = self.own.uci() if own_ply and self.own is not None else None
                self.symbolic.observe(text, action)
            if self.history.ply==0:continue""")
    source = replace(source, "        chosen=min(legal,key=lambda m:m.uci());source='emergency';error=None", """
        if self.symbolic is None:
            fallback = min(legal,key=lambda m:m.uci())
        else:
            from benchmarks.symbolic_history.policy import prepare
            fallback, standby = prepare(self.symbolic, self.standby_mode, self.history, legal, self.standby_recent,
                                        self.standby_seed, min(search_end, start + min(.020, .02 * allowance)))
        chosen=fallback;source='emergency';error=None""")
    source = replace(source, "chosen = min(legal, key=lambda m: m.uci())", "chosen = fallback")
    source = replace(source, "        self.own=chosen", """        if self.symbolic is not None:
            self.standby_recent.append(chosen.uci())
            row["symbolicStandby"] = dict(standby, move=fallback.uci(), used=source=="emergency")
        self.own=chosen""")
    source = replace(source, "    def close(self):self.strategy.close()", """    def close(self):
        try:
            self.strategy.close()
        finally:
            if self.symbolic is not None:
                self.symbolic.close()""")
    compile(source,ADAPTER,"exec")
    return source


def build(target, archive=ROOT/"dist/fogitos-v5.zip"):
    if target.exists():raise FileExistsError(target)
    with TemporaryDirectory(dir=target.parent) as temporary:
        out = Path(temporary)/"candidate"
        manifest = unpack(archive,out,PARENT)
        library = out/"correctness/symbolic/domains.so"
        library.parent.mkdir()
        subprocess.run(["c++","-std=c++17","-O3","-fPIC","-shared",HERE/"domains.cpp","-o",library],check=True)
        name = "Fogitos v5 private-history standby (research)"
        files = {
            ADAPTER:controller((out/ADAPTER).read_text()),
            "launch.py":replace((out/"launch.py").read_text(),"candidate='Fogitos v5 — combined correctness repair'",
                                f"candidate={name!r}, symbolicMode=os.environ.get('FOGITOS_SYMBOLIC_STANDBY','off')"),
            "benchmarks/symbolic_history/policy.py":(HERE/"policy.py").read_text(),
            "benchmarks/misty_resilience/emergency.py":(ROOT/"benchmarks/misty_resilience/emergency.py").read_text(),
        }
        for relative,content in files.items():
            path=out/relative
            path.parent.mkdir(parents=True,exist_ok=True)
            path.write_text(content)
        for path in [library, *(out/k for k in files)]:
            data=path.read_bytes()
            manifest["files"][str(path.relative_to(out))]=dict(bytes=len(data),sha256=hashlib.sha256(data).hexdigest())
        manifest.update(candidate=name,baseArchiveSha256=PARENT,experimental=True,arenaValidated=False,
                        symbolicLibraryPlatform=[platform.system(),platform.machine()])
        (out/"package-manifest.json").write_text(json.dumps(manifest,indent=2)+"\n")
        out.rename(target)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("target",type=Path)
    build(p.parse_args().target.resolve())
