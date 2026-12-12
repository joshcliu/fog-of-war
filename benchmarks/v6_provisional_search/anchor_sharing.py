"""Stage the shared-checkpoint prototype and compare it to the original native helper."""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.v6_live_forks.build import BASE
from benchmarks.v6_live_forks.controller import replace
from benchmarks.v6_phase_clock.contracts import history
from benchmarks.v6_provisional_search import bookmark_study

HERE = Path(__file__).resolve().parent
OUTPUT = ROOT / "results/local-v6-two-core-shared-anchor-2026-11-21-v1"


def stage(dest, shared):
    src = dest / "sources"
    shutil.copytree(BASE, src)
    bookmark_study.stage_source(src)
    preview = src / "preview.hpp"
    source = preview.read_text()
    # Introspection for this ownership contract. Neither method changes the RNG.
    source = replace(source, "    Shadow(bool side,", """    const std::vector<State>& sample() const { return pool.states; }
    Bookmark& refill() { return bookmark; }
    Shadow(bool side,""")
    if shared:
        source = replace(source, "std::vector<State> anchor_states, parents;",
                         "std::shared_ptr<const std::vector<State>> anchor_states; std::vector<State> parents;")
        source = source.replace("anchor_states.size()", "anchor_states->size()")
        source = source.replace("anchor_states[value]", "anchor_states->at(value)")
        source = source.replace("anchor_states.front()", "anchor_states->front()")
        source = replace(source, "void anchor(const Pool& source,const std::vector<size_t>& indices)", """void anchor(
        std::shared_ptr<const std::vector<State>> boards,const std::vector<size_t>& indices)""")
        source = replace(source, "if (!anchor_states.empty())", "if (anchor_states)")
        source = replace(source, "anchor_states=source.states;", "anchor_states=std::move(boards);")
        source = replace(source, "while (now()<stop)", "if (!anchor_states) return {};\n        while (now()<stop)")
        source = replace(source, "size_t anchor_size() const { return anchor_states->size(); }",
                         "size_t anchor_size() const { return anchor_states ? anchor_states->size() : 0; }\n"
                         "    const State* anchor_data() const { return anchor_states ? anchor_states->data() : nullptr; }")
        source = replace(source, "void anchor(const Pool& source)", """void anchor(
        bool started, bool pending, std::shared_ptr<const std::vector<State>> boards)""")
        source = replace(source, "sample_indices(source.states.size(),parent_count", "sample_indices(boards->size(),parent_count")
        source = replace(source, "source.states.at(i)", "boards->at(i)")
        source = replace(source, "bookmark.anchor(source,indices)", "bookmark.anchor(std::move(boards),indices)")
        source = replace(source, "pool.pending = source.pending;", "pool.pending = pending;")
        source = replace(source, "pool.started = source.started;", "pool.started = started;")
        belief = src / "belief.cpp"
        body = belief.read_text()
        a = body.index("int fb_move(void* p,const char* text)")
        b = body.index("// Rules oracle endpoint", a)
        move = body[a:b]
        move = replace(move, "int fb_move(void* p,const char* text)", "int fb_move_from(Pool& pool, const std::vector<State>& input,const char* text)")
        move = replace(move, "    auto& pool=*static_cast<Pool*>(p);\n", "")
        move = move.replace("pool.states.size()", "input.size()").replace("s:pool.states)", "s:input)")
        move += """int fb_move(void* p,const char* text) {
    auto& pool=*static_cast<Pool*>(p);
    return fb_move_from(pool,pool.states,text);
}
"""
        belief.write_text(body[:a] + move + body[b:])
    preview.write_text(source)
    cpp = src / "anchor_contract.cpp"
    shutil.copy(HERE / cpp.name, cpp)
    exe = dest / "contract"
    flags = ["-DSHARE_ANCHOR"] if shared else []
    subprocess.run(["c++", "-std=c++17", "-O2", "-pthread", *flags, str(cpp), "-o", exe], check=True)
    return exe


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run(out):
    out.mkdir(exist_ok=False)
    engine = ROOT / "reference/assets/stockfish14"
    binaries = {mode: stage(out / mode, mode == "shared") for mode in ("copy", "shared")}
    records = []
    for color in ("white", "black"):
        frames = list(history(color == "white"))
        for decision in (4, 5):
            previous = []
            for actual, views, _ in frames[:decision-1]:
                if actual != "-":
                    previous.append("a:" + actual)
                previous.extend("o:" + view for view in views)
            move, views, _ = frames[decision-1]
            packet = "\n".join([str(len(previous)), *previous, move, *views]) + "\n"
            pair = {}
            for mode, exe in binaries.items():
                proc = subprocess.run([exe, color, str(decision), engine], input=packet, text=True,
                                      capture_output=True, timeout=120)
                if proc.returncode:
                    raise RuntimeError(f"{color} turn {decision} {mode}: {proc.stderr}")
                pair[mode] = json.loads(proc.stdout)
            if pair["copy"] != pair["shared"]:
                raise RuntimeError(f"Ownership changed a private endpoint: {pair}")
            records.append(dict(color=color, decision=decision, **pair["shared"]))
    pins = {str(path.relative_to(ROOT)): digest(path) for path in
            [*binaries.values(), engine, HERE/"shared_anchor.md", HERE/"anchor_contract.cpp",
             HERE/"anchor_sharing.py", HERE/"bookmark_study.py", HERE/"bookmark.inc", HERE/"preview.hpp",
             ROOT/"benchmarks/v6_phase_clock/contracts.py", ROOT/"vendor/mit-starter/referee.py",
             *[file for mode in binaries for file in sorted((out/mode/"sources").iterdir()) if file.is_file()]]}
    record = dict(cases=records, equalNativeReceipts=True, fullGames=0, pins=pins)
    with (out/"summary.json").open("x") as f:
        json.dump(record, f, indent=2)
        f.write("\n")
    print(json.dumps(records))


if __name__ == "__main__":
    with compute_slot("Private checkpoint ownership across native belief and helper threads"):
        run(Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else OUTPUT)
