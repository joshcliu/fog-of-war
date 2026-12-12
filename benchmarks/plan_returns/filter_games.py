"""Play and audit complete games with a recurrent or stateless private opponent posterior."""
import argparse
from concurrent.futures import ProcessPoolExecutor
import json
from pathlib import Path
import sys
from unittest.mock import patch
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT),str(ROOT/"vendor/mit-starter")]
from benchmarks.compute_slot import compute_slot
from benchmarks.plan_returns import terminal_selfplay as games
from benchmarks.plan_returns.filter_fit import PLAN, weights
from benchmarks.plan_returns.rank_mass import transfer
from benchmarks.plan_returns.terminal_player import Seat
from benchmarks.submission_composition.study import read, save, sha
from research.full_menu_player import Player
from research.private_action_returns import Returns
from research.private_move_filter import MoveFilter
from research.terminal_plan_player import distribution, load
from referee import run_match

ARMS = ("starting", "current", "recurrent")
OPPONENTS = ("imitation", "factored")


class FilterSeat(Seat):
    def __init__(self, white, encoder, rng, learned, policy, arm, p):
        super().__init__(white,encoder,rng,"plan",weights=policy)
        self.filter = MoveFilter(white,learned,arm=="recurrent",p["floorMixture"])
        self.multiplier = p["survivalMultiplier"]
        self.changes = 0
        self.turns = 0
        # The existing game harness sends each private observation and records
        # each chosen own action through these two entry points.
        base_observe = self.history.observe
        base_record = self.history.tracker.record_move
        def observe(view):
            base_observe(view)
            self.filter.observe(view)
        def record(move):
            base_record(move)
            self.filter.record_move(move)
        self.history.observe = observe
        self.history.tracker.record_move = record

    def choose(self):
        h = self.history
        policy = self.policy
        w = policy.w
        moves = sorted(h.tracker.legal_moves(),key=lambda m:m.uci())
        menu = h.menu(moves,self.encoder)
        if policy.turn == 0:
            state = self.encoder.states(h.view,h.memory[:64],True,h.ply)[0]
            options = distribution(w["mix.weight"] @ state + w["mix.bias"])
            policy.option = int(policy.rng.choice(len(options),p=options))
        policy.turn = (policy.turn+1) % 4
        eligible = np.flatnonzero(~menu.certain)
        if not len(eligible):
            eligible = np.arange(len(moves))
        hidden = np.maximum(0.,menu.features @ w["hidden.weight"].T + w["hidden.bias"])
        raw = (menu.prior + hidden @ w["scores.weight"][policy.option] + w["scores.bias"][policy.option])[eligible]
        probs = distribution(raw)
        risk = self.filter.risk(moves)[eligible]
        rank = raw + self.multiplier * np.log(np.maximum(1.-risk,1e-8))
        self.changes += int(np.argmax(rank) != np.argmax(raw))
        self.turns += 1
        index = int(policy.rng.choice(len(eligible),p=transfer(rank,probs)))
        return moves[eligible[index]], moves


def inputs(p):
    folder = ROOT/p["output"]
    parent = read(ROOT/"benchmarks/plans/terminal-plan-selfplay-2026-11-16-v1.json")
    checkpoint = ROOT/"results/local-terminal-plan-selfplay-2026-11-16-v1/170075311/player.json"
    assert sha(checkpoint) == "e09d7cd47de80d37598c375ba84475256ee1001193f888ab94ca0cfda3adc16f"
    assert sha(folder/"model.npz") == read(folder/"seal.json")["modelSha256"]
    for key in ("encoder","initial","returns"):
        assert sha(ROOT/parent[key]) == parent["hashes"][parent[key]]
    return folder, parent, checkpoint


def play_group(arg):
    arm, defender = arg
    p = read(PLAN)
    out, base, path = inputs(p)
    model = weights(out/"model.npz")
    actor = load(path)
    rival = load(ROOT/base["initial"])
    encoder = Player(ROOT/base["encoder"])
    returns = Returns(ROOT/base["returns"])
    with (out/f"{arm}-{defender}.jsonl").open("x") as f:
        for pair in range(32):
            for white in (False,True):
                seed = p["gameSeed"] + 8*pair + int(white) + 4*int(defender=="factored")
                seeds = [seed,seed+2]
                custom = []
                def factory(side, enc, rng, mode, **kw):
                    if side != white or arm == "starting":
                        return Seat(side,enc,rng,mode,**kw)
                    seat = FilterSeat(side,enc,rng,model,actor,arm,p)
                    custom.append(seat)
                    return seat
                with patch.object(games,"Seat",factory):
                    row,_ = games.make_game(encoder,returns,actor,rival,"plan" if defender=="imitation" else "factored",
                                            white,seeds,[],False)
                changes = dict(topChanges=custom[0].changes,turns=custom[0].turns,
                               supportResets=custom[0].filter.fallbacks) if custom else {}
                f.write(json.dumps(dict(pair=pair,white=white,seeds=seeds,**changes,**row))+"\n")
                f.flush()


def wire(arm,seed):
    p = read(PLAN)
    folder, base, path = inputs(p)
    if sys.stdin.readline().strip() != "fow":
        raise ValueError("Invalid handshake")
    side,bank,increment = sys.stdin.readline().split()
    assert side in ("w","b") and float(bank)>0 and float(increment)>=0
    actor = FilterSeat(side=="w",Player(ROOT/base["encoder"]),np.random.default_rng(seed),
                       weights(folder/"model.npz"),load(path),arm,p)
    print("ready",flush=True)
    for line in sys.stdin:
        text = line.strip()
        if text in ("quit",""):
            return
        if len(text)==64:
            actor.history.observe(text)
        else:
            assert float(text)>0
            move,_ = actor.choose()
            actor.history.tracker.record_move(move)
            print("move "+move.uci(),flush=True)


def run():
    p = read(PLAN)
    out, base, _ = inputs(p)
    if not read(out/"review.json")["gate"]:
        print("Offline gate closed")
        return
    for name,digest in read(out/"seal.json")["sources"].items():
        assert sha(ROOT/name) == digest
    with ProcessPoolExecutor(4) as pool:
        list(pool.map(play_group,[(a,d) for a in ARMS for d in OPPONENTS]))
    panels = {}
    vs_start = []
    passed = True
    for d in OPPONENTS:
        paired = {}
        for arm in ARMS:
            score,_ = games.audited_scores(out/f"{arm}-{d}.jsonl")
            assert len(score)==64
            paired[arm] = np.array([(score[i,True]+score[i,False])/2. for i in range(32)])
        delta = {a:paired["recurrent"]-paired[a] for a in ("starting","current")}
        passed &= all(v.mean()>=.05 for v in delta.values())
        vs_start.append(delta["starting"])
        panels[d] = {a:float(2*v.sum()) for a,v in paired.items()}
    rng = np.random.default_rng(p["bootstrapSeed"])
    boot = np.mean([v[rng.integers(32,size=(10000,32))].mean(1) for v in vs_start],axis=0)
    interval = np.quantile(boot,[.025,.975])
    expected = next(json.loads(l) for l in (out/"recurrent-imitation.jsonl").open() if json.loads(l)["white"])
    a,b = expected["seeds"]
    replay = run_match([sys.executable,"-B",str(Path(__file__)),"--actor","recurrent","--seed",str(a)],
           [sys.executable,"-B",str(ROOT/"benchmarks/plan_returns/terminal_player.py"),"--encoder",str(ROOT/base["encoder"]),
            "--checkpoint",str(ROOT/base["initial"]),"--seed",str(b)],base=180,increment=2,max_plies=800,
            match_id="filter-wire",white_name="recurrent",black_name="imitation")
    save(out/"wire-replay.json",replay)
    assert replay["result"]==expected["result"] and not replay.get("failedSide")
    assert [f["move"] for f in replay["frames"][1:]] == expected["moves"]
    save(out/"game-review.json",dict(completed=384,pointsOf64=panels,paired95=interval.tolist(),
         wireVerifiedPlies=len(expected["moves"]),nativeEligible=bool(passed and interval[0]>0)))
    print(read(out/"game-review.json"),flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--actor",choices=("current","recurrent"))
    parser.add_argument("--seed",type=int)
    args = parser.parse_args()
    if args.actor:
        wire(args.actor,args.seed)
    else:
        with compute_slot("compare three whole private policies with matched concentration"):
            run()
