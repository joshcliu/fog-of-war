"""Play both sealed exchange choices against ordinary submitted v7 from one live snapshot."""
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from contextlib import ExitStack
import copy
import os
from pathlib import Path
import random
import runpy
from statistics import mean
import sys
from types import SimpleNamespace
from zipfile import ZipFile

from benchmarks.compute_slot import compute_slot
from benchmarks.greek_gift_model.build_expert_forks import build
from benchmarks.obscuro_transfer.study import audit_frames
from benchmarks.v6_forced_pairs.family import lab
from benchmarks.v6_live_forks import family as live
from benchmarks.v6_live_forks.controller import make_controller, replace
from benchmarks.v6_tactical_sampler.verify_release import check_native, scorer_env
from benchmarks.v7_target_structure import exchange_fork_origins as origins

ROOT, PLAN, read, write, digest = origins.ROOT, origins.PLAN, origins.read, origins.write, origins.digest
OUT = ROOT / "results" / origins.ID
ARMS = ("ordinary", "exchange")


def controller():
    body = Path(live.player.__file__).read_text()
    marker = "            actual='-' if prefix"
    # Feed an intervention back to both native workers through the ordinary release queue.
    return make_controller(replace(body, marker, """            if not prefix and args.intercept is not None:
                choice=args.intercept(seq,actual,tuple(views),choice,info)
""" + marker))


class PrivateFollow:
    def __init__(self, case, turn):
        self.turn = turn
        self.setup = case["selected"]
        self.moves = {tuple(r["sights"]):r["action"] for r in case["policy"]}
        self.receipt = None

    def __call__(self, seq, previous, views, ordinary, info):
        if seq != self.turn:
            return ordinary
        if previous != self.setup or self.receipt is not None:
            raise ValueError("invalid setup feedback or duplicate follow-up")
        # The origin audit covered every nonterminal reply on the actual starting board.
        chosen = self.moves[views]
        self.receipt = dict(seq=seq, previous=previous, sights=list(views), ordinary=ordinary, actual=chosen)
        return chosen


def restore(case, rounds, scope):
    game = live.Game()
    seats = []
    fn = controller()
    for side in range(2):
        args = SimpleNamespace(brain=str(OUT/"brain"), role="candidate", laboratory=True, metrics=None,
            seed=case["seeds"][side], engine=str(OUT/"release/bin/stockfish14"), rounds=rounds, intercept=None)
        seat = live.Seat(fn, args, "wb"[side])
        scope.callback(seat.close)
        seats.append(seat)
    prefix = case["prefix"]
    assert prefix[0] == game.frames[0]
    for ply, before in enumerate(prefix):
        assert before == game.frames[-1] and live.end(game) is None
        side = game.seat
        final = ply == len(prefix)-1
        nxt = case["ordinary"] if final else prefix[ply+1]["move"]
        if ply < len(case["opening"]):
            assert nxt == case["opening"][ply]
            assert seats[side].gen.send("prefix "+nxt) is None
        # For free turns replay the search normally and commit the authentic archived move.
        # The native process sees only its own moves, board views, and the recorded clock.
        observed = {}
        def archived(seq, previous, views, ordinary, info):
            observed.update(proposed=ordinary, positions=info.get("positions"), seq=seq)
            return nxt
        seats[side].args.intercept = archived
        row, failed = live.decide(game,seats)
        if failed or row["move"] != nxt:
            raise ValueError(f"private replay failed at ply {ply}: {failed}")
        after_clocks = case["postClocks"] if final else prefix[ply+1]["clocks"]
        assert after_clocks[1-side]==before["clocks"][1-side] and 0 < after_clocks[side] <= before["clocks"][side]+2.00001
        game.clocks[side] = after_clocks[side]-2
        if final:
            assert side==case["side"] and observed["positions"]==case["privateWorlds"]
            assert all(s.context is not None for s in seats)
            for s in seats:
                s.args.intercept = None
            return game, seats, observed
        assert live.commit(game,row) is None
        assert max(abs(a-b) for a,b in zip(game.clocks,after_clocks,strict=True)) < .00001
        game.clocks[:] = after_clocks
        game.frames[-1]["clocks"] = game.clocks.copy()
    raise ValueError("empty replay")


def play_arm(parent, seats, case, arm, stream, dest, tag, fixed):
    game = copy.deepcopy(parent)
    side = case["side"]
    move = case["selected"] if arm=="exchange" else case["ordinary"]
    with ExitStack() as scope:
        players, signatures = live.clone(seats,scope,side,move)
        probes = []
        for color, seat in enumerate(players):
            for index, worker in enumerate(seat.workers):
                seed = stream + 2*color + index
                reply = lab(worker,f"LABSTREAM {seed}")
                assert reply["seed"] == seed
                probes.append(reply["next"])
        assert live.commit(game,{"move":move}) is None
        assert max(abs(a-b) for a,b in zip(game.clocks,case["postClocks"],strict=True)) < .00001
        game.clocks[:] = case["postClocks"]
        game.frames[-1]["clocks"] = game.clocks.copy()
        start = len(game.trace)
        follow = PrivateFollow(case, start//2+1 if side==1 else (start+1)//2+1)
        # The release supervisor increments seq for this side once per own turn.
        assert follow.turn == signatures[side]["seq"]+1
        players[side].args.intercept = follow if arm=="exchange" else None
        try:
            result = live.play(game, players, start+4 if fixed else 800)
        finally:
            players[side].args.intercept = None
        if arm=="exchange" and len(game.trace)>=start+2:
            assert follow.receipt and game.trace[start+1]["move"]==follow.receipt["actual"]
        if result is None:
            assert fixed and len(game.trace)==start+4
            result = dict(result="*",reason="fixed-work qualification")
        live.log_game(dest,tag,game,result)
        if not fixed:
            audit_frames(dict(frames=game.frames,**result),800)
        return dict(result=result,snapshot=signatures,probes=probes,clocks=game.frames[start]["clocks"],
                    endClocks=game.clocks,follow=follow.receipt,plies=len(game.trace)-start,
                    moves=[r["move"] for r in game.trace[start:]] if fixed else None)


def run_case(case, dest, fixed=False):
    dest.mkdir()
    with ExitStack() as scope:
        parent, seats, receipt = restore(case, 4 if fixed else 0, scope)
        write(dest/"endpoint.json",receipt)
        rows = []
        for i, seed in enumerate([case["parityStream"]] if fixed else case["streams"]):
            order = list(ARMS)
            random.Random(seed).shuffle(order)
            arms = {}
            for tag in order:
                arms[tag] = play_arm(parent,seats,case,"exchange" if fixed else tag,seed,dest,f"{i}-{tag}",fixed)
            a,b = (arms[t] for t in ARMS)
            assert a["clocks"]==b["clocks"] and a["probes"]==b["probes"]
            for x,y in zip(a["snapshot"],b["snapshot"],strict=True):
                assert x["workers"]==y["workers"] and x["seq"]==y["seq"]
            if fixed:
                assert a["moves"]==b["moves"] and a["follow"]==b["follow"] and a["result"]==b["result"]
                assert not a["result"].get("failedSide")
            write(dest/f"pair-{i}.json",dict(seed=seed,order=order,arms=arms))
            rows.append(dict(index=case["index"],side=case["side"],family=case["family"],
                             outcomes={k:v["result"] for k,v in arms.items()}))
        return rows


def summary(rows):
    groups = defaultdict(list)
    colors = {s:{a:0.0 for a in ARMS} for s in ("white","black")}
    records = {a:Counter() for a in ARMS}
    differences = Counter()
    forfeits = []
    for r in rows:
        point = []
        for arm in ARMS:
            end = r["outcomes"][arm]
            if end.get("failedSide"):
                forfeits.append(dict(index=r["index"],arm=arm,outcome=end))
            assert end["result"] in ("1-0","0-1","1/2-1/2")
            pts = .5 if end["result"]=="1/2-1/2" else float(end["result"]==("1-0","0-1")[r["side"]])
            point.append(pts)
            records[arm][{0.:"loss",.5:"draw",1.:"win"}[pts]] += 1
            colors[("white","black")[r["side"]]][arm] += pts
        delta = point[1]-point[0]
        differences[str(delta)] += 1
        groups[tuple(r["family"])].append(delta)
    assert len(rows)==16 and len(groups)==7 and all(sum(1 for r in rows if r["index"]==i)==2 for i in {r["index"] for r in rows})
    rng = random.Random(3874532999)
    families = list(groups.values())
    boot = sorted(mean(x for group in rng.choices(families,k=len(families)) for x in group) for _ in range(10000))
    gain = sum(map(sum,families))
    return dict(pairs=len(rows),records=records,pointsByColor=colors,pointDifference=gain,pairedScoreChanges=differences,
                openingCluster95=[boot[249],boot[9749]],forfeits=forfeits,
                advance=gain>=2 and mean(map(mean,families))>0 and not forfeits)


def lane(cases,cpus):
    os.sched_setaffinity(0,cpus)
    rows=[]
    for case in cases:
        rows.extend(run_case(case,OUT/f"case-{case['index']:02}"))
    return rows


def verify_gates():
    from benchmarks.v7_target_structure import forcing_material as census
    for folder in (origins.native.OUT, census.OUT, origins.panel.OUT):
        if (folder/"failure.json").exists():
            raise RuntimeError(f"upstream failure in {folder.name}")
    qual=read(origins.native.OUT/"qualification.json")
    sweep=read(census.OUT/"result.json")
    panel_result=read(origins.panel.OUT/"result.json")
    assert qual["protocol"]==digest(origins.native.PLAN) and qual["privateWorlds"]==43 and set(qual["parity"])=={"black","white"}
    assert sweep["protocol"]==digest(census.PLAN) and panel_result["protocol"]==digest(origins.panel.PLAN)
    return sweep["panels"]["test"]["passes"] and panel_result["passes"]


def run():
    if sys.platform != "linux":
        raise SystemExit("paired native snapshots require Linux")
    if not verify_gates():
        raise SystemExit("a preregistered upstream gate failed; zero forks admitted")
    plan = read(PLAN)
    assert all(digest(ROOT/k)==v for k,v in plan["pins"].items())
    cases = origins.collect()
    audit = read(origins.LOCAL/"audit.json")
    assert audit["protocol"]==digest(PLAN) and audit["origins"]==digest(origins.LOCAL/"origins.json")
    assert cases==read(origins.LOCAL/"origins.json") and len(cases)==8
    with compute_slot(origins.ID):
        OUT.mkdir()
        try:
            release=OUT/"release"
            with ZipFile(origins.RELEASE) as zipfile:
                zipfile.extractall(release)
            for name in ("brain","stockfish14"):
                (release/"bin"/name).chmod(0o755)
            assert (release/"player.py").read_bytes()==Path(live.player.__file__).read_bytes()
            build(release/"native",OUT)
            thp = runpy.run_path(str(release/"thp_policy.py"))["configure"](allow_unsupported=True)
            env = scorer_env(release, ROOT/".venv-attacker-v1/bin/python")
            os.environ.update(env,OMP_NUM_THREADS="1",MKL_NUM_THREADS="1",OPENBLAS_NUM_THREADS="1")
            checks = {s:check_native(s,[(b,release/"bin/stockfish14",env) for b in (release/"bin/brain",OUT/"brain")]) for s in origins.panel.SIDES}
            for side in range(2):
                case = next(c for c in cases if c["side"]==side)
                run_case(case,OUT/f"qualification-{side}",fixed=True)
            write(OUT/"qualification.json",dict(parity=checks,thp=thp,brain=digest(OUT/"brain")))
            cpus = sorted(os.sched_getaffinity(0))
            available = int(next(l for l in Path("/proc/meminfo").read_text().splitlines() if l.startswith("MemAvailable:")).split()[1])*1024
            limit,usage = (Path("/sys/fs/cgroup")/k for k in ("memory.max","memory.current"))
            if limit.exists() and limit.read_text().strip()!="max":
                available = min(available,int(limit.read_text())-int(usage.read_text()))
            n = min(len(cases),len(cpus)//4,available//(8*1024**3))
            if n<1:
                raise RuntimeError("insufficient memory or CPUs for one declared lane")
            affinity=[cpus[4*i:4*i+4] for i in range(n)]
            write(OUT/"allocation.json",dict(affinity=affinity,freeBytes=available,load=os.getloadavg()))
            with ProcessPoolExecutor(n) as pool:
                batches=pool.map(lane,[cases[i::n] for i in range(n)],affinity)
                rows=[r for batch in batches for r in batch]
            write(OUT/"result.json",summary(rows))
        except BaseException as exc:
            write(OUT/"failure.json",dict(error=repr(exc)))
            raise


if __name__=="__main__":
    run()
