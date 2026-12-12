"""Fork at White's second decision after a common opening and one live Black reply."""
import copy
from contextlib import ExitStack
import os
from pathlib import Path
import random
from types import SimpleNamespace
from unittest.mock import patch

from benchmarks.obscuro_transfer.study import audit_frames
from benchmarks.v6_forced_pairs.family import lab
from benchmarks.v6_live_forks import family as live


def pair(p, spec, dest, opener):
    out = Path(p["output"])
    seed, stream = spec["seed"], spec["stream"]
    assert not any(k in os.environ for k in ("FOW_OPENING_TREE", "FOW_OPENING_CONTROL_MOVE"))
    with ExitStack() as parents:
        def seat(side, extra):
            args = SimpleNamespace(brain=str(out/"brain"), role="candidate", rounds=0,
                                   engine=p["stockfish"], seed=seed+(1000000 if side=="b" else 0),
                                   laboratory=False, metrics=None)
            with patch.dict(os.environ, extra):
                s = live.Seat(live.CONTROL, args, side)
            parents.callback(s.close)
            return s

        arms = ["prepared", "ordinary"]
        random.Random(seed).shuffle(arms)
        white, openings, bank = {}, {}, {}
        black = seat("b", {})
        for arm in arms:
            config = ({"FOW_OPENING_TREE":str(out/"white.tree")} if arm=="prepared"
                      else {"FOW_OPENING_CONTROL_MOVE":opener})
            white[arm] = seat("w", config)
            game = live.Game()
            answer, failed = live.decide(game, [white[arm], black])
            if failed:
                raise RuntimeError(f"opening wire failed: {failed}")
            assert answer["move"] == opener and answer["decisionSource"] == "search"
            if arm=="prepared":
                assert answer.get("preparedTreeNodes",0)>0
            else:
                assert "ordinaryOpeningChoice" in answer
            openings[arm], bank[arm] = answer, game.clocks[0]
        # Both workers already chose the same move. Charge the slower completion
        # to both for the continuation experiment and keep the measured costs.
        game.clocks[0] = min(bank.values())
        assert live.commit(game, openings["ordinary"]) is None
        answer, failure = live.decide(game, [white["ordinary"], black])
        if failure:
            raise RuntimeError(f"common Black opening failed: {failure}")
        assert live.commit(game, answer) is None and game.seat==0
        common_clocks = game.clocks.copy()
        results, black_receipts, probes = {}, {}, {}
        for arm in arms:
            with ExitStack() as copies:
                actors, receipts = live.clone([white[arm],black], copies)
                black_receipts[arm] = receipts[1]
                streams = []
                for i, actor in enumerate(actors):
                    for j, worker in enumerate(actor.workers):
                        streams.append(lab(worker, f"LABSTREAM {stream+2*i+j}")["next"])
                probes[arm] = streams
                branch = copy.deepcopy(game)
                branch.trace[0] = dict(**branch.trace[0])
                branch.trace[0].update(openings[arm])
                end = live.play(branch, actors)
                audit_frames(dict(frames=branch.frames, **end), 800)
                live.log_game(dest, arm, branch, end)
                results[arm] = dict(**end, plies=len(branch.trace), nextMove=branch.trace[2]["move"]
                                    if len(branch.trace)>2 else None,
                                    endClocks=branch.clocks)
        assert black_receipts["prepared"]==black_receipts["ordinary"] and probes["prepared"]==probes["ordinary"]
        return dict(ok=True, spec=spec, openings=openings, firstBank=bank, commonClocks=common_clocks,
                    commonOpponent=black_receipts["ordinary"], streams=probes["ordinary"],
                    blackReply=answer["move"], outcomes=results)


def grade(rows):
    def points(r):
        return {"1-0":1., "1/2-1/2":.5, "0-1":0.}[r["result"]]
    tally = {a:sum(points(r["outcomes"][a]) for r in rows) for a in ["prepared","ordinary"]}
    gains = [points(r["outcomes"]["prepared"])-points(r["outcomes"]["ordinary"]) for r in rows]
    rng = random.Random(2289400000)
    samples = sorted(sum(rng.choices(gains,k=len(gains)))/len(gains) for _ in range(12000))
    interval = [samples[299],samples[11699]]
    forfeits = {a:sum(r["outcomes"][a]["failedSide"] is not None for r in rows) for a in tally}
    return dict(pairs=len(rows), points=tally, gains=sum(gains), interval=interval, forfeits=forfeits,
                higher=sum(x>0 for x in gains), lower=sum(x<0 for x in gains),
                equal=gains.count(0.), secondMoveChanged=sum(r["outcomes"]["prepared"]["nextMove"]!=
                r["outcomes"]["ordinary"]["nextMove"] for r in rows),
                qualifies=sum(gains)>=5 and min(interval)>0 and sum(forfeits.values())==0)
