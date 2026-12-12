"""Compose a research-only archive using the already qualified Linux reply solver and NumPy head."""
import ast
from copy import copy
from hashlib import sha256
import json
from pathlib import Path
import sys
from zipfile import ZipFile

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
from benchmarks.compute_slot import compute_slot
from benchmarks.opponent_slip.native import replace
from benchmarks.search_value_checkpoint.package import index
from benchmarks.submission_composition.study import read,save,sha
from benchmarks.strategic_options.residual_origins import ADAPTER

HERE=Path(__file__).resolve().parent
NAME="Fogitos 32+96 Private Search RC1"


def source(file,name):
    text=file.read_text()
    node=next(n for n in ast.parse(text).body if getattr(n,"name",None)==name)
    start=min([node.lineno,*(d.lineno for d in node.decorator_list)])
    return "\n".join(text.splitlines()[start-1:node.end_lineno])+"\n"


def runtime():
    first=(HERE/"first_reply.py").read_text()
    bindings=first[first.index("class FirstReply:"):first.index("        self.net=Apprentice()")]
    bindings=replace(bindings,"self.engine=Options(library,*model_paths())","self.engine=Options(library,ROOT/'odds.json',ROOT/'reply-head.json')")
    implementation=source(HERE/"qualify_portable_replies.py","PortableReuse").split("\n",1)[1]
    core="""from pathlib import Path
from collections import Counter, defaultdict, deque
from ctypes import POINTER, Structure, byref, c_char, c_char_p, c_double, c_int, create_string_buffer
from dataclasses import dataclass, field
from time import monotonic
import json
import chess
import numpy as np
from uniform_random import ObservationTracker
from private_features import private_view
from residual_options import Options, strings, safe_menu
from portable_reply_net import ReplyNet
from benchmarks.conditional_king.policy import FEATURES
from benchmarks.king_posterior.runtime import Instrument
from benchmarks.private_danger.histogram import king_square
ROOT=Path(__file__).resolve().parent
MODEL=ROOT/'king-model.json'
RATES=ROOT/'king-rates.json'
def read(path):
    return json.loads(path.read_text())
LAGS=(0,1,2,4,8,16)
"""
    core+=source(ROOT/"research/joint_history_player.py","PrivateHistory")
    core+=source(HERE/"history_plans.py","tracker")+source(HERE/"history_plans.py","root_weights")
    for name in ("Edge","Group","World"):
        core+=source(HERE/"first_reply.py",name)
    core+=bindings+"        self.reply_net=ReplyNet(weights)\n\n"
    core+=first[first.index("    def expand("):first.index("    @torch.inference_mode()")]+implementation
    core+=first[first.index("    def board_value("):first.index("    def decide(")]
    return (core+source(HERE/"wide_policy_reuse.py","Reuse")).encode()


def build(out=None, weights=None, parameter_hashes=None):
    out=out or ROOT/"results/local-residual-search-player-2026-11-17-v2"
    parent=ROOT/"results/sketch5-fogitos-v5-release-2026-11-07-v1/fogitos-v5.zip"
    portable=ROOT/"results/local-portable-private-replies-2026-11-17-v1"
    review=read(portable/"review.json")["summary"]
    weights=weights or portable/"opponent-replies.npz"
    assert review["passed"]
    if parameter_hashes is None:
        assert review["exportHash"]==sha(weights)
    else:
        with ZipFile(weights) as z:
            assert len(z.namelist())==len(parameter_hashes)
            assert {n:sha256(z.read(n)).hexdigest() for n in z.namelist()}==parameter_hashes
    lib=ROOT/"results/sketch5-wide-policy-reuse-2026-11-17-v1/wide-policy.so"
    assert sha(lib)==read(lib.parent/"runtime.json")["libraryHash"]
    out.mkdir(exist_ok=True)
    archive=out/"fogitos-32-plus-96-private-search-rc1.zip"
    sources={
        "portable_reply_net.py":HERE/"portable_reply_net.py","capture_residual.py":HERE/"capture_residual.py",
        "residual_player.py":HERE/"residual_player.py","residual_options.py":HERE/"policy.py",
        "private_features.py":ROOT/"research/full_menu_player.py","uniform_random.py":ROOT/"vendor/mit-starter/uniform_random.py",
        "wide-policy.so":lib,"opponent-replies.npz":weights,
        "odds.json":ROOT/"results/local-native-persistent-opponent-2026-11-16-v1/odds.json",
        "reply-head.json":ROOT/"results/local-private-context-opponent-2026-11-16-v1/head.json",
        "king-model.json":ROOT/"results/sketch5-conditional-king-2026-11-17-v1/model.json",
        "king-rates.json":ROOT/"results/private-enemy-king-filter-v1/model.json"}
    for n in ("conditional_king/policy","king_posterior/runtime","private_danger/histogram","private_danger/king_filter","private_danger/predict"):
        key="benchmarks/"+n+".py";sources[key]=ROOT/key
    data={k:f.read_bytes() for k,f in sources.items()}
    rules=ROOT/"vendor/mit-starter/referee.py"
    data["residual_rules.py"]=("import chess\n"+source(rules,"FowBoard")+source(rules,"fow_moves")).encode()
    data["uniform_random.py"]=replace(data["uniform_random.py"].decode(),"from referee import FowBoard, fow_moves",
                                      "from residual_rules import FowBoard, fow_moves").encode()
    data["residual_core.py"]=runtime()
    with ZipFile(parent) as old:
        manifest=index(old)
        launch=replace(old.read("launch.py").decode(),"Fogitos v5 — combined correctness repair",NAME)
        adapter=old.read(ADAPTER).decode()
        adapter=replace(adapter,"        self.enum=LedgerEnumerator(side,seed)","""        self.residual=None
        if os.environ.get("FOGITOS_RESIDUAL_OFF")!="1":
            from residual_player import Player
            self.residual=Player(ROOT)
        self.enum=LedgerEnumerator(side,seed)""")
        adapter=replace(adapter,"        self.accept(observations)","""        if self.residual is not None:
            self.residual.views.extend(observations)
        self.accept(observations)""")
        adapter=replace(adapter,"        self.own=chosen","""        if self.residual is not None:
            try:
                report=self.residual.play(self.enum,row,{m.uci() for m in legal},final)
            except (ValueError, ArithmeticError) as error:
                report=dict(move=chosen.uci(), source="native after private search error", error=str(error))
            row["residualSearch"]=report
            if report["move"]!=chosen.uci():
                chosen=chess.Move.from_uci(report["move"])
                self.decision=(self.enum.snapshot,chosen.uci())
            row.update(move=chosen.uci(), decisionSeconds=time.monotonic()-start)
        self.own=chosen""")
        data[ADAPTER]=adapter.encode();data["launch.py"]=launch.encode()
        for name,content in data.items():
            if name.endswith(".py"):compile(content,name,"exec")
            manifest["files"][name]=dict(sha256=sha256(content).hexdigest(),bytes=len(content))
        manifest.update(candidate=NAME,experimental=True,arenaValidated=False,strengthScreenComplete=False,baseArchiveSha256=sha(parent))
        data["package-manifest.json"]=(json.dumps(manifest,indent=2)+"\n").encode()
        with ZipFile(archive,"x") as dest:
            for entry in old.infolist():
                dest.writestr(copy(entry),data[entry.filename] if entry.filename in data else old.read(entry))
            for name in sorted(data.keys()-set(old.namelist())):
                entry=copy(old.getinfo("thp_policy.py"));entry.filename=name
                dest.writestr(entry,data[name])
    with ZipFile(archive) as dest:
        assert dest.testzip() is None and index(dest)==manifest and archive.stat().st_size<=128*1024**2
    save(out/"build.json",dict(archive=sha(archive),bytes=archive.stat().st_size,parent=sha(parent),label=NAME,
         library=sha(lib),replyModel=sha(weights),researchOnly=True,qualifiedForSubmission=False))
    print(archive.name,archive.stat().st_size,sha(archive))


if __name__=="__main__":
    with compute_slot("build optional private search research archive"):
        build()
