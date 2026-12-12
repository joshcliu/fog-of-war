"""Compare a cold-start, borrowed-checkpoint helper with the same exact belief update alone."""
from concurrent.futures import ThreadPoolExecutor
import gzip
import hashlib
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(ROOT), str(ROOT/"vendor/mit-starter")]
import referee
from benchmarks.compute_slot import compute_slot
from benchmarks.continual_search.resources import hardware
from benchmarks.misty_thp.launch import state
from benchmarks.v6_checkpoint_handoff.study import sha, save
from benchmarks.v6_live_forks.controller import replace
from benchmarks.v6_provisional_search.bookmark_study import stage_source


def build(plan, out):
    src = out/"src"
    src.mkdir()
    stage_source(src)
    header = src/"preview.hpp"
    code = header.read_text()
    code = replace(code, "std::vector<State> anchor_states, parents;",
                   "const std::vector<State>* anchor_states=nullptr; std::vector<State> parents;")
    code = replace(code, "if (!anchor_states.empty())", "if (anchor_states)")
    code = replace(code, "anchor_states=source.states;", "anchor_states=&source.states;")
    code = code.replace("anchor_states.size()", "(anchor_states ? anchor_states->size() : 0)")
    code = replace(code, "anchor_states[value]", "anchor_states->at(value)")
    code = replace(code, "anchor_states.front()", "anchor_states->front()")
    header.write_text(code)
    # Resolve the quoted preview.hpp include to the staged borrowed-anchor implementation.
    main = src/"cow_filter.cpp"
    shutil.copyfile(HERE/main.name, main)
    exe = out/"cow-filter"
    subprocess.run(["c++","-std=c++17","-O3","-pthread","-I",src,"-I",ROOT/plan["sources"],
                    main,"-o",exe], check=True)
    return exe


def inputs(case):
    side, turn = case["side"], case["first"]
    offset = int(side == "black")
    ply = 2 * (turn - 1) + offset
    folder = ROOT/case["folder"]
    with gzip.open(folder/"replay.json.gz", "rt") as f:
        frames = json.load(f)["frames"]
    with gzip.open(folder/(side+".jsonl.gz"), "rt") as f:
        rows = {r["decision"]:r for r in map(json.loads,f)}
    prior = rows[turn-1]
    assert prior["decisionSource"]=="search" and not prior.get("reserveSuccesses")
    n = prior["positions"]
    bank = frames[ply]["clocks"][offset]
    assert abs(bank-rows[turn]["bank"])<.002
    events = []
    for i, frame in enumerate(frames[:ply-1]):
        events.append("o:"+frame[side])
        if i%2==offset and i<ply-2:
            events.append("a:"+frames[i+1]["move"])
    assert len(events)==3*(turn-1)-(1 if offset else 2)
    views = [frames[k][side] for k in (ply-1,ply)]
    transcript = "\n".join([f"{len(events)} {n} {turn} {bank}",*events,frames[ply-1]["move"],*views,""])
    board=referee.FowBoard()
    for frame in frames[1:ply+1]:
        board.push_uci(frame["move"])
    assert referee.observation(board,board.turn)==views[-1]
    legal={m.uci() for m in referee.fow_moves(board)}
    seed=json.loads((folder/"spec.json").read_bytes())[side+"Seed"]
    return transcript, seed, bank, views[-1], legal


def run_one(out, plan, i, lane, exe):
    case = plan["cases"][i]
    folder = out/str(i)
    folder.mkdir()
    transcript, seed, bank, view, legal = inputs(case)
    modes = ["helper","serial"] if i%2 else ["serial","helper"]
    trials = {}
    for mode in modes:
        command = [exe,case["side"],str(seed),ROOT/plan["engine"],str(lane[0]),str(lane[2]),mode]
        proc = subprocess.Popen(command,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,
                                env=dict(os.environ,FOW_BOOKMARK="1"),start_new_session=True,text=True)
        try:
            stdout,stderr=proc.communicate(transcript,timeout=1200)
        finally:
            try:
                os.killpg(proc.pid,signal.SIGKILL)
            except ProcessLookupError:
                pass
            proc.wait()
        (folder/(mode+".log")).write_text(stdout+stderr)
        if proc.returncode:
            raise RuntimeError(f"case {i}, {mode} exited {proc.returncode}: {stderr[-500:]}")
        lines=list(map(json.loads,stdout.splitlines()))
        assert len(lines)==(2 if mode=="helper" else 1)
        primary = lines[-1]
        assert primary["activeCount"] > 0
        trial = {"primary":primary}
        if mode=="helper":
            reply=lines[0]
            roots=reply["privateRoots"]
            assert reply["turn"]==case["first"] and reply["rootCount"]==len(roots)
            assert reply["bookmarkBoards"]==int(transcript.split(maxsplit=2)[1])
            assert reply["move"] in legal and reply["iterations"]>0 and 0<len(roots)<=32
            for fen in roots:
                sample=referee.FowBoard(fen)
                assert referee.observation(sample,sample.turn)==view
                assert {m.uci() for m in referee.fow_moves(sample)}==legal
            trial["reply"]=reply
        trials[mode]=trial
    left, right = [trials[m]["primary"] for m in ("serial","helper")]
    for key in ("parentsDigest","activeDigest","reserveDigest","activeCount","reserveCount","overflows"):
        assert left[key]==right[key], (i,key)
    ready = trials["helper"]["reply"]["readySeconds"]
    cutoff = bank-min(2.,bank*.25)
    row=dict(case=case, lanes=[lane[0],lane[2]], order=modes, seed=seed, bank=bank,
             privateTranscriptSHA256=hashlib.sha256(transcript.encode()).hexdigest(), trials=trials,
             withinDeadline=ready+.05<cutoff, beforePrimary=ready<right["primarySeconds"])
    save(folder/"case.json",row)
    return row


def main(path):
    plan=json.loads(path.read_bytes())
    out=ROOT/"results"/plan["id"]
    with compute_slot(plan["id"]):
        assert state()==1,"expected the process-local THP-off launcher"
        for name,pin in (plan["hashes"]|plan["remoteHashes"]).items():
            if sha(ROOT/name)!=pin:
                raise ValueError("pin mismatch for "+name)
        out.mkdir(exist_ok=False)
        save(out/"protocol.json",plan)
        exe=build(plan,out)
        allocation=hardware(plan["resources"],len(plan["cases"]))
        save(out/"allocation.json",allocation)
        lanes=allocation["lanes"]
        rows=[]
        for start in range(0,len(plan["cases"]),len(lanes)):
            indices=range(start,min(start+len(lanes),len(plan["cases"])))
            with ThreadPoolExecutor(len(lanes)) as workers:
                rows.extend(workers.map(lambda i:run_one(out,plan,i,lanes[i%len(lanes)],exe),indices))
        save(out/"summary.json",dict(cases=rows,fullGames=0,binarySHA256=sha(exe),
             timely=sum(r["withinDeadline"] for r in rows),
             timelyAndEarlier=sum(r["withinDeadline"] and r["beforePrimary"] for r in rows)))


if __name__=="__main__":
    main(Path(sys.argv[1]))

