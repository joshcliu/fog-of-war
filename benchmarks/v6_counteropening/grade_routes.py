"""Select a private opening script and cross-check counterfactual endpoints with the referee."""
from collections import Counter, defaultdict
from dataclasses import dataclass
import gzip
import hashlib
import json
from pathlib import Path
import random
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]
import referee
from benchmarks.compute_slot import compute_slot
from benchmarks.v6_counteropening.survey import BRAIN, read

HERE = Path(__file__).resolve().parent
CORPUS = ROOT / "results/local-v6-counteropening-survey-2026-11-21-v1/games.jsonl"
TEST = ROOT / "results/sketch5-v6-opponent-response-2026-11-21-v1"
OUT = ROOT / "results/local-v6-hidden-opening-routes-2026-11-21-v1"
SOURCE = ROOT / "results/sketch5-v5-hard-deadline-reserve-2026-11-19-v1/sources"

def digest(v):
    return hashlib.sha256(v).hexdigest()

def save(name, data):
    with (OUT / name).open("x") as f:
        json.dump(data, f, indent=2, sort_keys=True)
        f.write("\n")

@dataclass
class Game:
    name: str
    seed: int
    defender: str
    frames: list
    original_winner: str
    original_plies: int

    @property
    def attacker(self):
        return "white" if self.defender == "black" else "black"

def load_roster(validation):
    entries = []
    if validation:
        for spec in read(TEST / "match-fixtures.json"):
            defender = "black" if spec["color"] == "white" else "white"
            entries.append((TEST / "match" / spec["id"], defender, spec["seed"], None))
    else:
        for text in CORPUS.read_bytes().splitlines():
            row = json.loads(text)
            folder = ROOT / row["id"]
            entries.append((folder, row["seat"], read(folder / "spec.json")["seed"], row["replay"]))
    representatives = {}
    for folder, defender, seed, checksum in entries:
        gid = str(folder.relative_to(ROOT))
        key = (seed, defender)
        priority = digest(gid.encode())
        if key not in representatives or priority < representatives[key][0]:
            representatives[key] = (priority, folder, checksum)
    games = []
    for (seed, defender), (_, folder, checksum) in sorted(representatives.items()):
        receipt = read(folder / "receipt.json")
        cmd = receipt["commands"][int(defender == "black")]
        assert cmd[cmd.index("--brain")+1].endswith(BRAIN)
        assert cmd[cmd.index("--rounds")+1] == "0" and cmd[cmd.index("--role")+1] == "candidate"
        assert receipt["clock"] == [180, 2]
        data = (folder / "replay.json.gz").read_bytes()
        if checksum is not None:
            assert digest(data) == checksum
        game = json.loads(gzip.decompress(data))
        final = {"1/2-1/2": "draw", "1-0": "white", "0-1": "black", "*":"unfinished"}[game["result"]]
        games.append(Game(str(folder.relative_to(ROOT)), seed, defender, game["frames"][:12],
                          final, len(game["frames"])-1))
    return games

def mine(games):
    binary = OUT / "hidden-routes"
    subprocess.run(["c++", "-std=c++17", "-O3", "-I", str(SOURCE), str(HERE / "hidden_routes.cpp"),
                    "-o", str(binary)], check=True)
    lines = []
    for i, game in enumerate(games):
        lines.append(f"{i} {int(game.attacker == 'white')} {len(game.frames)-1}")
        lines.extend(before[game.defender]+" "+after["move"] for before, after in zip(game.frames, game.frames[1:]))
    proc = subprocess.run([str(binary)], input="\n".join(lines)+"\n", text=True, capture_output=True, check=True)
    wins = defaultdict(set)
    for line in proc.stdout.splitlines():
        gid, *actions = line.split()
        assert 1 <= len(actions) <= 5
        gid = int(gid)
        wins[games[gid].attacker, tuple(actions)].add(gid)
    return wins, int(proc.stderr)

def grade(game, script):
    board = referee.FowBoard()
    counter = Counter({referee.position_key(board): 1})
    horizon = len(script)*2 + int(game.attacker == "black")
    state = "supported"
    moves = []
    original_win = game.original_plies <= horizon and game.original_winner == game.attacker
    original_loss = game.original_plies <= horizon and game.original_winner == game.defender
    for ply in range(horizon):
        if ply >= len(game.frames):
            state = "record ended"
            break
        if referee.observation(board, game.defender == "white") != game.frames[ply][game.defender]:
            state = "different defender view"
            break
        our_turn = board.turn == (game.attacker == "white")
        if our_turn:
            action = script[ply//2]
        elif ply+1 < len(game.frames):
            action = game.frames[ply+1]["move"]
        else:
            state = "record ended"
            break
        move = referee.chess.Move.from_uci(action)
        if move not in referee.fow_moves(board):
            assert our_turn
            state = "illegal script move"
            break
        board.push(move)
        moves.append(action)
        counter[referee.position_key(board)] += 1
        outcome = referee.outcome(board, counter)
        if outcome:
            state = {"1/2-1/2":"draw", "1-0":"white", "0-1":"black"}[outcome[0]]
            break
    gain = int(state == game.attacker) - int(original_win) - int(state == game.defender and not original_loss)
    return dict(game=game.name, seed=game.seed, attacker=game.attacker, status=state, path=moves,
                newWin=state == game.attacker and not original_win, newLoss=state == game.defender and not original_loss,
                missedWin=original_win and state != game.attacker, value=gain)

def train(games, witnesses):
    result = {}
    training = {}
    for side in ("white", "black"):
        scripts = [s for c,s in witnesses if c==side]
        def support(script):
            return set().union(*(witnesses.get((side,script[:n]),set()) for n in range(1,len(script)+1)))
        shortlisted = sorted(scripts, key=lambda s:(-len(support(s)),len(s),s))[:24]
        options = []
        for script in shortlisted:
            rows = [(i,grade(g,script)) for i,g in enumerate(games) if g.attacker==side]
            found = {i for i,r in rows if r["status"]==side}
            assert found == support(script), (side,script,found^support(script))
            options.append((sum(r["value"] for _,r in rows), sum(r["newWin"] for _,r in rows),script))
        ranking = sorted(options, key=lambda t:(-t[0],-t[1],len(t[2]),t[2]))
        result[side] = list(ranking[0][2]) if ranking else []
        training[side] = dict(discovered=len(scripts), graded=len(shortlisted), ranked=ranking)
    return result, training

def main():
    with compute_slot("Mine and independently grade multi-move opening attacks"):
        fitting = load_roster(False)
        OUT.mkdir(exist_ok=True)
        if any(OUT.iterdir()):
            raise FileExistsError("Previous mining artifacts must be preserved")
        witnesses, nodes = mine(fitting)
        scripts, training = train(fitting, witnesses)
        save("locked.json", dict(scripts=scripts,training=training,trainingSeats=len(fitting),nodes=nodes,
                                 protocol=digest((HERE/"hidden_routes.md").read_bytes()),
                                 source={p:digest((HERE/p).read_bytes()) for p in ("hidden_routes.cpp","grade_routes.py")}))
        panel = load_roster(True)
        assert len(panel)==50 and not {g.seed for g in panel} & {g.seed for g in fitting}
        rows = [grade(g,scripts[g.attacker]) if scripts[g.attacker] else
                dict(game=g.name,seed=g.seed,attacker=g.attacker,status="native",path=[],value=0,
                     newWin=False,newLoss=False,missedWin=False) for g in panel]
        save("heldout.json",rows)
        families = defaultdict(list)
        for r in rows:
            families[r["seed"]].append(r["value"])
        assert len(families)==25 and all(len(v)==2 for v in families.values())
        values = [sum(v)/2 for v in families.values()]
        rng = random.Random(2141370001)
        boot = sorted(sum(rng.choices(values,k=len(values)))/len(values) for _ in range(10000))
        gain = sum(values)/len(values)
        new = [r for r in rows if r["newWin"]]
        distinct = len({r["seed"] for r in new})
        report=dict(fittingSeats=len(fitting), heldoutSeats=len(rows), scripts=scripts, nodes=nodes,
                    newWins=len(new), familiesWithNewWins=distinct, newLosses=sum(r["newLoss"] for r in rows),
                    missedWins=sum(r["missedWin"] for r in rows), diagnosticGain=gain,
                    paired95=[boot[249],boot[9749]], endings={s:dict(Counter(r["status"] for r in rows if r["attacker"]==s))
                                                               for s in ("white","black")},
                    qualifies=len(new)>=4 and distinct>=3 and gain>=.06 and boot[249]>0)
        save("summary.json",report)
        print(json.dumps(report))

if __name__=="__main__":
    main()

