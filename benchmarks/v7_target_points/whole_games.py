"""Three whole-game arms with a single scheduled, private v7 move comparison."""
from collections import Counter
import gzip
import inspect
import json
import math
from pathlib import Path
import random
import shutil
from statistics import mean
import subprocess
import sys
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.v5_deadline_reserve import player
from benchmarks.v6_live_forks.controller import replace
from benchmarks.v6_tactical_sampler.verify_release import check_native, scorer_env
from benchmarks.v7_target_response import policy
from benchmarks.v8_sighting_preparation import study as release

field, grid = release.field, release.grid
ARMS = ("native", "alternative", "points")


def override(menu, native, white, seed, weights, arm):
    alternative, probabilities = propose(menu, native, seed)
    if alternative is None:
        return native, {"status": "single legal move"}
    delta = [a - b for a, b in zip(menu[alternative], menu[native], strict=True)]
    color = 1 if white else -1
    design = [1., *delta, color, *(color * d for d in delta)]
    score = sum(x * y for x, y in zip(weights, design, strict=True))
    if not math.isfinite(score):
        raise ValueError("nonfinite action score")
    chosen = alternative if arm == "alternative" or score > 0 else native
    return chosen, dict(status="priced", native=native, alternative=alternative,
                        probability=probabilities[alternative], score=score)


propose = policy.propose


def build(p, out):
    src = out / "sources"
    shutil.copytree(ROOT / p["frozenExperiment"] / "sources", src)
    shutil.copyfile(ROOT / "benchmarks/v7_target_response/menu.hpp", src / "target_menu.hpp")
    shutil.copyfile(ROOT / "benchmarks/v7_shadow_reply/menu_support.hpp", src / "menu_support.hpp")
    source = src / "brain.cpp"
    code = replace(source.read_text(), "using namespace obscuro;",
                   '#include "target_menu.hpp"\n#include "menu_support.hpp"\nusing namespace obscuro;')
    marker = "choice=uci(result.first);m=std::move(result.second);"
    code = replace(code, marker, marker + """
                        const char* trigger=std::getenv("FOGITOS_OVERRIDE_TURN");
                        if (!prefix && trigger && seq==std::stoul(trigger) && now()+.025<deadline) {
                            auto& search=*bot->search;
                            if (search.actual && search.actual->identity==Identity{search.me,bot->history}
                                && shadow_reply::menu_support(search).mass>0.) {
                                m.fields["targetMenu"]=target_response::menu(*bot).fields.at("menu");
                            } else m.flag("unsupportedMenu",true);
                        }""")
    source.write_text(code)
    subprocess.run(["c++", "-std=c++17", "-O3", "-pthread", source, "-o", out / "brain"], check=True)
    body = Path(player.__file__).read_text()
    body = replace(body, "def play(args):", "import math\nimport random\n" + inspect.getsource(propose)
                   + "\n" + inspect.getsource(override) + "\n\ndef play(args):")
    body = replace(body, "    queued=deque();", """    target=int(os.environ["FOGITOS_OVERRIDE_TURN"])
    config=json.loads(os.environ["FOGITOS_OVERRIDE_CONFIG"])
    queued=deque();""")
    body = replace(body, "            actual='-' if prefix", """            if seq == target:
                if source == 'search' and 'targetMenu' in info:
                    choice,info['override']=override(info['targetMenu'],choice,side=='w',**config)
                else:
                    info['override']={'status': source if source!='search' else 'unsupported or deadline'}
            actual='-' if prefix""")
    publish = "            print('move '+choice,flush=True)"
    metric = "            if metrics:print(json.dumps(row,separators=(',',':')),file=metrics,flush=True)"
    body = replace(body, publish + "\n" + metric, metric + "\n" + publish)
    compile(body, "override-player.py", "exec")
    (out / "override-player.py").write_text(body)


def roster(p):
    return [dict(id=f"{block:03d}-{side}-{arm}", stage="match", block=block, seed=p["firstSeed"]+block,
                 color=side, arm=arm, opponent="v7", opening=line, turn=p["turns"][block],
                 whiteSeed=p["firstSeed"]+block, blackSeed=p["firstSeed"]+10000+block,
                 proposalSeed=p["proposalSeed"]+2*block+seat)
            for block, line in enumerate(p["openings"]) for seat, side in enumerate(field.SIDES) for arm in ARMS]


def command(p, spec, side, out, dest):
    focal = spec["color"] == side and spec["arm"] != "native"
    brain = (out if focal else ROOT / p["frozenExperiment"]) / "brain"
    argv = field.jobs.actor(p, dest / (side + ".jsonl"), spec[side + "Seed"], brain)
    if focal:
        argv[argv.index(str(Path(player.__file__)))] = str(out / "override-player.py")
        config = dict(arm=spec["arm"], seed=spec["proposalSeed"], weights=p["weights"])
        argv[1:1] = ["FOGITOS_OVERRIDE_TURN="+str(spec["turn"]),
                     "FOGITOS_OVERRIDE_CONFIG="+json.dumps(config, separators=(",", ":"))]
    return argv + ["--laboratory"]


def verify_player(p, out, side, arm):
    """Exercise the actual supervisor, then continue after its published move."""
    dest = out / "wire" / (side+"-"+arm)
    dest.mkdir(parents=True)
    spec = dict(color=side, arm=arm, turn=1, proposalSeed=p["probeSeed"],
                whiteSeed=p["probeSeed"], blackSeed=p["probeSeed"]+1)
    argv = command(p, spec, side, out, dest)
    argv[argv.index("--rounds")+1] = "4"
    ref = field.ref
    board = ref.FowBoard()
    white = side == "white"
    bot = ref.Bot(argv,white,180,2)
    played = []
    try:
        bot.observe(ref.observation(board,white),0)
        while len(played) < 3:
            moves = sorted(m.uci() for m in ref.fow_moves(board))
            if board.turn == white:
                move, _ = bot.move(180)
                assert move in moves
                played.append(move)
            else:
                move = moves[0]
            board.push_uci(move)
            bot.observe(ref.observation(board,white),len(board.move_stack))
    finally:
        bot.close()
    turns = [json.loads(line) for line in (dest/(side+".jsonl")).read_bytes().splitlines()]
    event = turns[0]["override"]
    assert event["status"] == "priced" and [t["move"] for t in turns] == played
    expected = override(turns[0]["targetMenu"],event["native"],white,spec["proposalSeed"],p["weights"],arm)
    assert expected == (played[0],event)
    assert all("override" not in t and t["decisionSource"] == "search" for t in turns[1:])
    return dict(moves=played, first=event)


def game(p, dest):
    grid.ready(p, dest)
    with patch.object(field, "command", command):
        field.play(p, dest)
    row = field.read(dest / "audited.json")
    if row["arm"] == "native":
        row["intervention"] = "control"
    else:
        side = row["color"]
        path = dest / (side+".jsonl.gz")
        with gzip.open(dest / "replay.json.gz", "rt") as stream:
            accepted = json.load(stream)["frames"][1+int(side=="black")::2]
        turns = []
        if path.exists():
            with gzip.open(path, "rt") as stream:
                turns = list(map(json.loads, stream))
        target = row["turn"]
        for t in turns:
            assert ("override" in t) == (t["decision"] == target)
            assert "targetMenu" not in t or t["decision"] == target
        row["intervention"] = "unreached"
        if len(accepted) >= target:
            t = turns[target-1]
            assert t["move"] == accepted[target-1]["move"]
            event = t["override"]
            row["intervention"] = event["status"]
            if event["status"] == "priced":
                move, check = override(t["targetMenu"], event["native"], side=="white",
                                       row["proposalSeed"], p["weights"], row["arm"])
                assert check == event and move == t["move"]
                row["changed"] = move != event["native"]
                row["proposal"] = event
    field.save(dest / "audited.json", row)


def summarize(rows, specs, seed):
    expected = {s["id"]: s for s in specs}
    assert len(rows) == len(expected) == 600 and {r["id"] for r in rows} == expected.keys()
    assert all(all(row[k] == v for k,v in expected[row["id"]].items()) for row in rows)
    cells = {(r["block"],r["color"],r["arm"]): r["points"] for r in rows}
    assert len(cells) == 600
    arms = {}
    for arm in ARMS:
        group = [r for r in rows if r["arm"] == arm]
        arms[arm] = dict(games=len(group), points=sum(r["points"] for r in group),
                         wdl=dict(Counter({k:sum(r["points"]==v for r in group) for k,v in (("wins",1),("draws",.5),("losses",0))})),
                         byColor={s:sum(r["points"] for r in group if r["color"]==s) for s in field.SIDES},
                         interventions=dict(Counter(r["intervention"] for r in group)),
                         changes=sum(r.get("changed",False) for r in group))
    comparisons = {}
    for arm, control in (("points","native"),("points","alternative"),("alternative","native")):
        diffs = [mean(cells[b,s,arm]-cells[b,s,control] for s in field.SIDES) for b in range(100)]
        rng = random.Random(seed)
        boot = sorted(mean(rng.choices(diffs,k=100)) for _ in range(10000))
        comparisons[arm+"-"+control] = dict(mean=mean(diffs),openingPaired95=[boot[249],boot[9749]])
    forfeits = [r["id"] for r in rows if r["forfeit"]]
    return dict(arms=arms, comparisons=comparisons, forfeits=forfeits,
                earnsReplication=not forfeits and all(comparisons["points-"+c]["openingPaired95"][0]>0 for c in ("native","alternative")))


def run(p, path):
    def verify():
        for f, h in (p["hashes"] | p["remoteHashes"]).items():
            assert field.sha(ROOT/f) == h, f
    verify()
    out = ROOT / p["output"]
    out.mkdir(exist_ok=False)
    field.save(out / "protocol.json", p)
    build(p, out)
    build_hashes = {n:field.sha(out/n) for n in ("brain","override-player.py")}
    field.save(out / "build.json", build_hashes)
    env = scorer_env(ROOT, ROOT/p["modelPython"]) | {"FOW_PRIOR_MODEL":str(ROOT/p["frozenExperiment"]/"model")}
    parity = {side:check_native(side, [(ROOT/p["frozenExperiment"]/"brain", ROOT/p["stockfish"],env),
                                      (out/"brain", ROOT/p["stockfish"],env | {"FOGITOS_OVERRIDE_TURN":"2"})])
              for side in field.SIDES}
    field.save(out / "parity.json", parity)
    field.save(out / "wire.json", {side:{arm:verify_player(p,out,side,arm) for arm in ARMS[1:]}
                                   for side in field.SIDES})
    with patch.object(release, "__file__", __file__):
        lanes = release.setup_lanes(p, out, path)
    (out / "slots").mkdir()
    (out / "slots/0").touch()
    specs = roster(p)
    with patch.object(field.jobs, "__file__", __file__):
        rows = field.jobs.execute(p,path,"match",specs,lanes)
    result = summarize(rows,specs,p["bootstrapSeed"])
    verify()
    assert all(field.sha(out/n)==h for n,h in build_hashes.items())
    field.save(out/"result.json",result)


if __name__ == "__main__":
    path = Path(sys.argv[1]).resolve()
    p = field.read(path)
    limited = field.bank.shared.limited_bot
    with patch.object(field.bank.shared, "limited_bot", lambda cls,d,n,log: limited(cls,d,1,log)):
        if len(sys.argv) == 2:
            with field.bank.compute_slot(p["id"]):
                run(p,path)
        elif sys.argv[2] == "--lane":
            with patch.object(field.prior.isolated_bank_study, "ObservedStops", field.prior.PatientStops):
                field.prior.isolated_bank_study.lane_contract(Path(sys.argv[3]))
        else:
            game(p,Path(sys.argv[2]))
