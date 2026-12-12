"""Read-only census of completed move histories under results/sketch5-*.

Emits gzipped JSON lines to stdout, including a locator for each record. No
private board data leaves the host. Uses only Python's standard library.
"""
from collections import Counter
import gzip
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import sys

START = "RNBQKBNRPPPPPPPP--------------------------------pppppppprnbqkbnr"
START_FEN = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR"
MOVE = re.compile(r"[a-h][1-8][a-h][1-8][bnrq]?")
REPLAY = re.compile(r"(replay|game|referee|\d+-(?:white|black)|r\d+-[\w-]+|(?:\w+-)?replay-[\w-]+)\.json(?:\.gz)?$")
OUTCOMES = {"1-0","0-1","1/2-1/2","½-½"}
SKIP = {".git","target",".venv","__pycache__","site-packages","node_modules",".cache"}


def digest(moves):
    return sha256(" ".join(moves).encode("ascii")).hexdigest()


def read(path):
    with (gzip.open if path.suffix == ".gz" else open)(path, "rt") as f:
        return json.load(f)


def fingerprint(moves):
    return dict(key=digest(moves), plies=len(moves), opening8=" ".join(moves[:8]) if len(moves)>=8 else None)


def inventory(root, out):
    outcome_counts = Counter()
    issues = Counter()
    sizes = Counter()
    nstudies = 0

    def emit(row):
        out.write(json.dumps(row, separators=(",",":")).encode()+b"\n")

    def report(kind):
        issues[kind] += 1

    def trajectory(path, d, files):
        frames = d.get("frames")
        outcome = d.get("outcome", d)
        if not isinstance(frames, list) or not frames or not isinstance(outcome,dict):
            return False
        result = outcome.get("result")
        if result not in OUTCOMES or d.get("censored"):
            report("frames_without_scored_outcome")
            return False
        if re.fullmatch(r"[a-z0-9]{8}", str(d.get("id",""))):
            report("arena_style_id_excluded")
            return False
        if not isinstance(frames[0],dict):
            return False
        standard = frames[0].get("board") == START or frames[0].get("fen","").split(" ",1)[0] == START_FEN
        moves = d.get("moves")
        if not isinstance(moves,list) or not all(isinstance(m,str) for m in moves):
            moves = [f.get("move") for f in frames[1:]]
        if not standard or frames[0].get("ply",0)!=0 or len(frames)!=len(moves)+1:
            report("frames_without_full_start_prefix")
            return False
        if not all(isinstance(m,str) and MOVE.fullmatch(m) for m in moves) or not all(
                f.get("ply",i) == i for i,f in enumerate(frames)):
            report("noncontiguous_or_bad_moves")
            return False
        if not moves:
            report("scored_zero_move_frame_record")
            return False
        views = all(all(isinstance(f.get(s),str) and len(f[s])==64 for s in ("white","black")) for f in frames)
        truth = all(len(f.get("board",""))==64 or bool(f.get("fen")) for f in frames)
        clocks = all(isinstance(f.get("clocks"),list) and len(f["clocks"])==2 for f in frames)
        trace = d.get("trace",[])
        embedded = isinstance(trace,list) and any(isinstance(t,dict) and
                  any(k in t for k in ("rootWorlds","beliefSeconds","searchSeconds","iterations")) for t in trace)
        # File presence alone does not establish complete or search-internal coverage.
        sidecars = any(s in files for s in ("white.jsonl","white.jsonl.gz","black.jsonl","black.jsonl.gz",
                        "candidate.jsonl","opponent.jsonl","actor.jsonl","student.jsonl")) or any(
                            s.endswith(("metrics.jsonl","metrics.jsonl.gz")) for s in files)
        emit(dict(type="frames", path=str(path.relative_to(root)), result=result, reason=outcome.get("reason"),
                  id=d.get("id"), white=d.get("white") if isinstance(d.get("white"),str) else None,
                  black=d.get("black") if isinstance(d.get("black"),str) else None, views=views, truth=truth,
                  clocks=clocks, sidecars=sidecars, embedded=embedded, **fingerprint(moves)))
        return True

    def batch(path, d, files):
        games = d.get("games")
        if not isinstance(games,list) or not d.get("complete") or not d.get("allInitialGamesFinished"):
            report("batch_without_completion")
            return
        for i,g in enumerate(games):
            if not isinstance(g,dict):
                continue
            term = g.get("terminal")
            moves = g.get("moves")
            if not isinstance(term,(list,tuple)) or not term or term[0] not in OUTCOMES or not isinstance(moves,list) or not moves or len(moves)!=g.get("ply") or not all(isinstance(m,str) and MOVE.fullmatch(m) for m in moves):
                report("batch_game_without_scored_full_sequence")
                continue
            decisions = g.get("learnerDecisions",[])
            emit(dict(type="rl",path=str(path.relative_to(root)),index=i,seed=g.get("seed"),
                      result=term[0],reason=term[1] if len(term)>1 else None,
                      behavior=d.get("behaviorDigest"), learnerRows=len(decisions), tensor="private-histories.npz" in files,
                      **fingerprint(moves)))
            outcome_counts["rl_records"]+=1
        if "private-histories.npz" in files:
            sizes["packedPrivateTensorFileBytes"]+=(path.parent/"private-histories.npz").stat().st_size
            sizes["packedPrivateTensorFiles"]+=1

    for study in sorted(root.glob("sketch5-*")):
        if study.is_symlink() or not study.is_dir():
            continue
        nstudies+=1
        for folder,dirs,names in os.walk(study,followlinks=False):
            dirs[:]=[d for d in dirs if d not in SKIP]
            files=set(names)
            for name in names:
                is_batch = name=="collection.json" and ("private-histories.npz" in files or "request.json" in files)
                is_suffix = name=="moves.jsonl" and "result.json" in files
                is_replay = REPLAY.fullmatch(name) is not None
                if not (is_batch or is_replay or is_suffix):
                    continue
                path=Path(folder)/name
                if path.is_symlink() or not path.is_file():continue
                try:
                    if is_suffix:
                        d=read(path.parent/"result.json")
                        if not isinstance(d,dict) or d.get("result") not in OUTCOMES or d.get("status") not in (None,"complete","completed"):continue
                        with path.open() as f: moves=[json.loads(line).get("move") for line in f if line.strip()]
                        if moves and all(isinstance(m,str) and MOVE.fullmatch(m) for m in moves):
                            emit(dict(type="continuation_log",path=str(path.relative_to(root)),result=d["result"],plies=len(moves),key=digest(moves)))
                        continue
                    d=read(path)
                    if not isinstance(d,dict):continue
                    if is_batch:
                        batch(path,d,files)
                    elif trajectory(path,d,files):
                        sizes["frameReplayFileBytes"]+=path.stat().st_size
                        outcome_counts["frame_records"]+=1
                    elif name=="game.json" and d.get("result") in OUTCOMES and isinstance(d.get("moves"),list) and d["moves"] and isinstance(d["moves"][0],dict):
                        moves=[r.get("move") for r in d["moves"]]
                        if all(isinstance(m,str) and MOVE.fullmatch(m) for m in moves):
                            emit(dict(type="continuation_inline",path=str(path.relative_to(root)),result=d["result"],plies=len(moves),key=digest(moves)))
                except (OSError,EOFError,ValueError,KeyError,TypeError,AttributeError) as exc:
                    report(type(exc).__name__)
                    if issues[type(exc).__name__]<=3:emit(dict(type="error",path=str(path.relative_to(root)),error=type(exc).__name__))
    emit(dict(type="summary",studies=nstudies,records=dict(outcome_counts),sourceFiles=dict(sizes),omissions=dict(issues)))


def supplemental(root, out):
    """Additional known writers of game-level records outside the primary schemas."""
    counts = Counter()
    schemas = ("sketch5-selfplay-*", "sketch5-student-outcomes-*", "sketch5-opponent-portfolio-*")
    def emit(row):
        out.write(json.dumps(row,separators=(",",":")).encode()+b"\n")
    for pattern in schemas:
        for study in sorted(root.glob(pattern)):
            if not study.is_dir() or study.is_symlink():
                continue
            for path in sorted(study.rglob("*.json")):
                if path.is_symlink() or path.name in {"gate.json","protocol.json","progress.json","request.json","update.json","partial.json","training-evidence.json"}:
                    continue
                if pattern!="sketch5-selfplay-*" and path.name!="game.json":
                    continue
                if path.name=="collection.json" and ((path.parent/"request.json").exists() or (path.parent/"private-histories.npz").exists()):
                    continue
                try:
                    d=read(path)
                except (OSError,ValueError):
                    counts["unreadable"]+=1
                    continue
                if not isinstance(d,dict):continue
                rel=str(path.relative_to(root))
                if pattern=="sketch5-student-outcomes-*":
                    moves=d.get("moves")
                    if d.get("result") in OUTCOMES and isinstance(moves,list) and moves and all(isinstance(m,str) and MOVE.fullmatch(m) for m in moves):
                        emit(dict(type="student",path=rel,result=d["result"],reason=d.get("reason"),seed=d.get("spec",{}).get("seed"),**fingerprint(moves)))
                        counts["student"]+=1
                elif pattern=="sketch5-opponent-portfolio-*":
                    log=d.get("log",[])
                    moves=[e.get("move") for e in log if isinstance(e,dict)]
                    if d.get("result") in OUTCOMES and len(moves)==len(log) and moves and all(isinstance(m,str) and MOVE.fullmatch(m) for m in moves):
                        emit(dict(type="continuation_inline",path=rel,result=d["result"],plies=len(moves),key=digest(moves)))
                        counts["continuation_inline"]+=1
                elif isinstance(d.get("games"),list):
                    for i,g in enumerate(d["games"]):
                        if not isinstance(g,dict):continue
                        end=g.get("terminal");moves=g.get("moves")
                        if not isinstance(end,list) or len(end)<2 or end[0] not in OUTCOMES:continue
                        if not moves or not isinstance(moves,list) or len(moves)!=g.get("ply") or not all(isinstance(m,str) and MOVE.fullmatch(m) for m in moves):continue
                        emit(dict(type="rl",path=rel,index=i,seed=g.get("seed"),result=end[0],reason=end[1],
                            behavior=d.get("modelDigest"),learnerRows=len(g.get("candidateDecisions",g.get("learnerDecisions",[]))),
                            tensor=False,**fingerprint(moves)))
                        counts["rl"]+=1
    emit(dict(type="summary",supplementalRecords=dict(counts)))


if __name__=="__main__":
    with gzip.GzipFile(fileobj=sys.stdout.buffer,mode="wb",mtime=0,compresslevel=2) as stream:
        reader = supplemental if sys.argv[2:] == ["supplement"] else inventory
        reader(Path(sys.argv[1]),stream)
