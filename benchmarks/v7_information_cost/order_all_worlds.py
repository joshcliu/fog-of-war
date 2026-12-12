"""Compare a private move order to frozen v7 over the mover's entire information set."""
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
import gzip
from pathlib import Path
from statistics import mean

from benchmarks.v7_information_cost import private_book_roster as book, private_order_games as prior

base, forks = prior.base, prior.games
OUT = base.ROOT/"results/local-v7-order-all-worlds-2026-11-22-v1"
MOVES = ("d5d8","b8c6")
SEEDS = (2728051001,2728051002,2728051003,2728051004)
PROTOCOL = dict(question="Would moving the knight first still improve points if the actual board were any of the nine compatible boards, and what does v7 choose unassisted?",
    enrollment="One known opening, Black fourth turn, all seven previous plies filtered only by Black's views and Black's accepted moves. Enumerate every consistent opponent path, cross-check every distinct complete FEN with archived v7's native enumerator. Stop for review if more than 64 paths; never discard to favor one starting world.",
    design="Each possible private history for White gets all four common seeds. Both seats use frozen Tactical 32, 24 solve rounds plus settlement, reconstructed private histories, equal 180+2 clocks. Force only Black's first action. Always play Qd8 and Nc6. If ordinary Black chooses a third move, play it too; if it chooses one of the two scheduled actions use that same game for its counterfactual. All continuations to terminal from private play, audit clocks and failures.",
    selection="Primary result equal weight per compatible board, then average over its compatible histories and seeds. Also show path-weighted returns, original vs other worlds, ordinary policy and paired discrepancies by seed. A broader test of the principle is warranted if knight-first beats both queen-first and ordinary v7 on average, beats ordinary v7 away from the historical board, improves over ordinary v7 on at least three of four seeds, and has zero forfeits. Do not deploy an opening rule or infer arena strength from this one opening.")


def roster():
    spec=base.read(prior.OUT/"manifest.json")["snapshot"]
    frames=forks.study.frames_of(spec)
    ply=spec["ply"]
    private=book.private_set(frames,spec["side"],ply)
    assert private and len(private["worlds"])==spec["positions"]==9
    original=tuple(f["move"] for f in frames[1:ply+1])
    paths=[(fen,path) for fen,options in sorted(private["worlds"].items()) for path in sorted(options)]
    assert len(paths)<=64 and sum(tuple(p)==original for _,p in paths)==1
    return [dict(index=i,fen=fen,path=path,original=tuple(path)==original,seed=seed)
            for i,(fen,path) in enumerate(paths) for seed in SEEDS]


def evaluate(row):
    folder=OUT/"forks"/f"{row['index']:02}-{row['seed']}"
    folder.mkdir(parents=True)
    sim=forks.live.Game()
    for u in row["path"]:
        sim.clocks[sim.seat]=178.
        assert forks.live.commit(sim,dict(move=u)) is None
    assert sim.seat==1 and sim.clocks==[180.,180.] and sim.board.fen(en_passant="fen",promoted=True)==row["fen"]
    queue=list(MOVES if (row["seed"]+row["index"])%2 else reversed(MOVES))
    ordinary=None
    scores={}
    for move in queue:
        case=dict(side="black",ply=7,prefix=sim.frames,postDecisionClocks=[180.,180.],futureSeeds=[row["seed"]],
                  native=move,expert=MOVES[0] if move!=MOVES[0] else MOVES[1])
        with ExitStack() as scope:
            g,seats,h=forks.replay_private_prefix(dict(stockfish=str(base.ENGINE)),case,forks.study.contested.REFERENCE,24,scope)
            if ordinary is None:
                ordinary=h[-1]
                if ordinary["choice"] not in queue:
                    queue.append(ordinary["choice"])
            assert h[-1]==ordinary and ordinary["positions"]==9 and seats[1].context[1]==move
            assert forks.live.commit(g,dict(move=move)) is None and g.clocks==[180.,180.]
            ending=forks.live.play(g,seats,800)
            assert ending
            forks.live.log_game(folder,move,g,ending)
            forks.audit_frames(dict(frames=g.frames,**ending),800)
            scores[move]=dict(points={"1-0":0.,"1/2-1/2":.5,"0-1":1.}[ending["result"]],outcome=ending,
                              next=[f["move"] for f in g.frames[9:12]],hash=base.hash_file(folder/(move+".json.gz")))
    record=dict(**row,arms=scores,ordinary=ordinary)
    base.save(folder/"record.json",record)
    return record


def summarize(rows):
    def scores(r):
        return [r["arms"][m]["points"] for m in (*MOVES,r["ordinary"]["choice"])]
    def equal_boards(group):
        boards=defaultdict(list)
        for r in group: boards[r["fen"]].append(scores(r))
        return [mean(mean(s[i] for s in items) for items in boards.values()) for i in range(3)]
    for seed in SEEDS:
        hist=[r["ordinary"] for r in rows if r["seed"]==seed]
        assert all(item==hist[0] for item in hist), "Focal receipt changed with hidden history"
    original=next(r["fen"] for r in rows if r["original"])
    by_seed={seed:equal_boards([r for r in rows if r["seed"]==seed]) for seed in SEEDS}
    by_world={fen:equal_boards([r for r in rows if r["fen"]==fen]) for fen in sorted({r["fen"] for r in rows})}
    rates=equal_boards(rows)
    rest=equal_boards([r for r in rows if r["fen"]!=original])
    failures=sum(bool(a["outcome"]["failedSide"]) for r in rows for a in r["arms"].values())
    return dict(order=["Qd8","Nc6","unassisted v7"],terminalGames=sum(len(r["arms"]) for r in rows),
                paths=len(rows)//len(SEEDS),boards=len(by_world),pairedAssignments=len(rows),failures=failures,
                equalBoardRates=rates,otherBoardRates=rest,historicalBoardRates=by_world[original],byBoard=by_world,bySeed=by_seed,
                pathWeightedRates=list(map(mean,zip(*map(scores,rows)))),ordinaryBySeed={s:next(r["ordinary"]["choice"] for r in rows if r["seed"]==s) for s in SEEDS},
                advance=not failures and rates[1]>max(rates[0],rates[2]) and rest[1]>rest[2] and sum(v[1]>v[2] for v in by_seed.values())>=3)


def run():
    OUT.mkdir()
    base.save(OUT/"protocol.json",dict(**PROTOCOL,seeds=SEEDS))
    binary,pins=forks.prepare_engine()
    assert base.hash_file(binary)==base.hash_file(forks.study.contested.REFERENCE)
    en=book.OUT/"enumerate"
    assert base.hash_file(en)==base.read(book.OUT/"build.json")["enumerator"]
    rows=roster()
    base.save(OUT/"roster.json",rows)
    base.save(OUT/"build.json",dict(release=pins["archive"],binary=base.hash_file(binary),enumerator=base.hash_file(en),
              source=base.hash_file(Path(__file__)),engine=base.hash_file(base.ENGINE),models=pins["models"]))
    with ThreadPoolExecutor(max_workers=3) as lanes:
        results=list(lanes.map(evaluate,rows))
    summary=summarize(results)
    base.save(OUT/"result.json",summary)
    print(summary["terminalGames"],summary["equalBoardRates"],summary["advance"])


if __name__=="__main__":
    with base.compute_slot("Test the opening order across all Black-compatible worlds"):
        run()
