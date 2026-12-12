"""Build the default-off selector and export a qualified model for native inference."""
import json
import math
from pathlib import Path
import shutil
import subprocess

from benchmarks.v6_live_forks.build import BASE
from benchmarks.v6_live_forks.controller import replace
from benchmarks.v6_paired_preference.model import NAMES

HERE = Path(__file__).resolve().parent


def write_weights(path, weights):
    if tuple(weights["features"]) != NAMES or weights["threshold"] != .05:
        raise ValueError("unexpected feature schema or decision threshold")
    rows = list(zip(weights["mean"], weights["scale"], weights["coef"], strict=True))
    if len(rows) != len(NAMES) or not math.isfinite(weights["intercept"]):
        raise ValueError("invalid intercept or feature count")
    if any(not all(map(math.isfinite, row)) or row[1] <= 0 for row in rows):
        raise ValueError("invalid feature normalization or coefficient")
    with path.open("x") as out:
        print("FOGITOS_PREFERENCE_V1", repr(weights["intercept"]), file=out)
        for row in rows:
            print(*map(repr, row), file=out)


def export_qualified(study, destination):
    summary = json.loads((study / "summary.json").read_bytes())
    if summary.get("qualifies") is not True:
        raise ValueError("the prospective terminal-outcome gate has not passed")
    write_weights(destination, json.loads((study / "locked-model.json").read_bytes()))


def build(out):
    src = out / "sources"
    shutil.copytree(BASE, src)
    for name in ("features.hpp", "selector.hpp"):
        shutil.copyfile(HERE / name, src / name)
    shutil.copyfile(HERE.parent / "v6_forced_pairs/pair.hpp", src / "pair.hpp")
    brain = src / "brain.cpp"
    body = replace(brain.read_text(), "int main(", '#include "pair.hpp"\n#include "selector.hpp"\nint main(')
    body = replace(body, "bool empty=false;", '''bool empty=false;
        preference::Selector selector(role=="candidate"?std::getenv("FOW_PREFERENCE_MODEL"):nullptr,opt.seed,side);''')
    body = replace(body, "            if(actual!=\"-\"){", '''            const bool acknowledge=selector.considered && selector.awaiting_feedback;
            if(actual!="-"){''')
    body = replace(body, 'm.set("seq",seq);', '''if(acknowledge){
                m.text("preferenceFeedback",actual);selector.awaiting_feedback=false;
            }
            m.set("seq",seq);''')
    body = replace(body, "choice=uci(result.first);m=std::move(result.second);",
                   '''choice=uci(result.first);m=std::move(result.second);
                        if(selector.enabled && !prefix)
                            choice=selector.choose(*bot,result.first,2*int(seq-1)+int(!side),deadline,m);''')
    brain.write_text(body)
    for input_file, dest in ((brain, out / "brain"), (HERE / "transport.cpp", out / "transport")):
        subprocess.run(["c++", "-O3", "-std=c++17", "-pthread", "-I", src, input_file, "-o", dest], check=True)
