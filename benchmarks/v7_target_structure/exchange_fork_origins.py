"""Seal the eight paired forks and audit which historical defender replies can transfer."""
from collections import Counter
import json
from pathlib import Path
import sys

from benchmarks.v7_target_structure import exchange_private_panel as panel
from benchmarks.v7_target_structure import exchange_build as native

ROOT, ref, read, write, digest = panel.ROOT, panel.ref, panel.forcing.read, panel.forcing.write, panel.forcing.digest
ID = "sketch5-v7-private-exchange-forks-2026-11-27-v1"
PLAN = ROOT / "benchmarks/plans" / (ID + ".json")
LOCAL = ROOT / "results" / ID.replace("sketch5-", "local-").replace("-forks-", "-fork-origins-")
HERE = Path(__file__).resolve().parent
RELEASE = ROOT / "dist/fogitos-v7-tactical32.zip"


def collect():
    assessment = read(panel.OUT/"result.json")
    roster = read(panel.OUT/"selection.json")["cases"]
    sealed = read(panel.OUT/"sealed.json")
    assert assessment["passes"] and assessment["sealed"] == digest(panel.OUT/"sealed.json")
    cases = []
    for record in sealed:
        if not record.get("changed"):
            continue
        index = record["case"]
        case = roster[index]
        source = ROOT / case["path"]
        spec = panel.archive.verify(source)
        frames = panel.game(source)["frames"]
        file = panel.OUT / record["file"]
        assert record["sha256"] == digest(file)
        choice = read(file)
        origin, side = case["ply"], case["side"]
        assert origin % 2 == side and frames[origin+1]["move"] == choice["ordinary"] == case["ordinary"]
        assert spec["opening"] == [f["move"] for f in frames[1:1+len(spec["opening"])]]
        seeds = [spec[s+"Seed"] for s in panel.SIDES]
        for cmd, seed in zip(read(source.with_name("receipt.json"))["commands"], seeds, strict=True):
            assert int(cmd[cmd.index("--seed")+1]) == seed
        cases.append(dict(index=index, side=side, source=case["path"], family=case["family"],
                          opening=spec["opening"], seeds=seeds, privateWorlds=case["worlds"],
                          prefix=frames[:origin+1], postClocks=frames[origin+1]["clocks"],
                          ordinary=choice["ordinary"], selected=choice["selected"], policy=choice["plans"],
                          streams=[3874531000 + 16*index + 4*i for i in range(2)],
                          parityStream=3874532000 + 4*index))
    assert Counter(c["side"] for c in cases) == {0:4, 1:4}
    assert len({tuple(c["family"]) for c in cases}) == 7
    return cases


def register():
    from benchmarks.v7_target_structure import exchange_fork_games as games
    from benchmarks.v6_live_forks import controller
    from benchmarks.greek_gift_model import build_expert_forks
    from benchmarks.v6_forced_pairs import family
    from benchmarks.obscuro_transfer.study import audit_frames
    files = [Path(__file__).resolve(), Path(games.__file__), RELEASE, native.PLAN, panel.forcing.PLAN, panel.PLAN,
             panel.OUT/"result.json", panel.OUT/"selection.json", panel.OUT/"sealed.json", Path(controller.__file__),
             Path(family.__file__), Path(family.live.__file__), Path(family.live.player.__file__),
             Path(build_expert_forks.__file__), Path(ref.__file__), Path(family.live.log_game.__code__.co_filename),
             Path(audit_frames.__code__.co_filename), ROOT/"benchmarks/v6_live_forks/snapshot.hpp",
             ROOT/"benchmarks/greek_gift_model/placement_snapshot.hpp", ROOT/"benchmarks/v6_forced_pairs/pair.hpp"]
    priors = read(panel.PLAN)["pins"]
    for case in collect():
        source = ROOT/case["source"]
        for path in (source,source.with_name("replay.json.gz"),source.with_name("receipt.json")):
            assert digest(path) == priors[str(path.relative_to(ROOT))]
            files.append(path)
        files.append(panel.OUT / f"private-{case['index']:02}.json")
    write(PLAN, dict(id=ID, pins={str(f.relative_to(ROOT)):digest(f) for f in files},
        sample="All eight changed decisions from the sealed 16-position private panel, four per color, seven opening families. Two independently seeded paired continuations per case. No reselection, replacements or rerolls.",
        audit="Before Linux play, compare defender views, legal actions and terminal status after both setups on each archived board. Transfer the historical reply only where all match. Certify that every nonterminal possible reply on that board has one legal callback from the sealed actor policy. Give the sealed callback only the actor's private observations and executed setup.",
        design="Restore both release workers in each seat from their original private histories, actual per-seat seeds, public clocks and prescribed opening. Clone their reconstructed state and reseed only future randomness. Archive timing cannot reproduce the original carried tree exactly. Compare the archived ordinary move followed by ordinary v7 against the sealed move plus its one contingent follow-up followed by ordinary v7. All other decisions are unrestricted release v7. Use identical archived clocks after the focal move. This prices the decision intervention; a later live match must charge its online computational cost.",
        qualification="Require the independent 47-game assessment gate, passing private panel, and native build/parity receipt before Linux forks. Verify original release versus fork binary at fixed work, then duplicate the same intervention at fixed work for one origin per color. Compare signatures, RNG probes, first four following actions and branch result. Reject any failed receipt including illegal moves. No simulated terminal results.",
        decision="Report points, W/D/L, same/saved/cost outcomes, clocks and forfeits for all 16 pairs. Resample the seven whole opening families for a paired 95% percentile interval. Support a fresh full-game test only on at least two extra terminal points across the 16 pairs, positive average family difference and zero forfeits in either arm. This selected panel cannot establish a match rate.",
        resources="Linux under the compute slot, up to eight independent pinned lanes of four available logical CPUs, at least 8 GiB available per lane. Each pair runs its arms serially in seeded random order. Keep both clocks at 180+2 from game start. Stop on integrity errors and preserve partial receipts."))


def audit_case(case):
    board = ref.FowBoard()
    positions = Counter({ref.position_key(board):1})
    for frame in case["prefix"][1:]:
        board.push_uci(frame["move"])
        positions[ref.position_key(board)] += 1
    actor = board.turn
    prefix = case["prefix"]
    assert prefix[-1] == ref.make_frame(board, prefix[-1]["clocks"], prefix[-1]["move"])
    assert bool(actor) == (case["side"] == 0)
    policy = {tuple(row["sights"]): row["action"] for row in case["policy"]}
    assert len(policy) == len(case["policy"])
    def after(move):
        b = board.copy()
        b.push_uci(move)
        counts = positions.copy()
        counts[ref.position_key(b)] += 1
        return b, counts, ref.outcome(b,counts)
    orig, _, end_orig = after(case["ordinary"])
    alt, counts, end_alt = after(case["selected"])
    old_view, new_view = (ref.observation(b, not actor) for b in (orig,alt))
    moves_orig, moves_alt = ({m.uci() for m in ref.fow_moves(b)} for b in (orig,alt))
    first_view = ref.observation(alt,actor)
    responses = {}
    if end_alt is None:
        for move in sorted(moves_alt):
            alt.push_uci(move)
            key = ref.position_key(alt)
            counts[key] += 1
            end = ref.outcome(alt, counts)
            follow = None
            if end is None:
                follow = policy[first_view,ref.observation(alt,actor)]
                assert follow in {m.uci() for m in ref.fow_moves(alt)}
            responses[move] = (follow,end)
            counts[key] -= 1
            alt.pop()
    equivalent = old_view == new_view and moves_orig == moves_alt and end_orig == end_alt
    archived = panel.game(ROOT/case["source"])["frames"]
    # Future observations and game results are read only in the audit, after the manifest is sealed.
    assert ref.observation(orig,not actor) == archived[len(prefix)][panel.SIDES[1-case["side"]]]
    reply = archived[len(prefix)+1]["move"] if len(archived) > len(prefix)+1 else None
    return dict(index=case["index"],seat=panel.SIDES[case["side"]], sameView=old_view==new_view,
                changedSightSquares=sum(a!=b for a,b in zip(old_view,new_view,strict=True)),
                sameLegal=moves_orig==moves_alt, equivalent=equivalent, possibleReplies=len(responses),
                liveReplies=sum(end is None for _,end in responses.values()),
                immediateWins=sum(bool(end and end[0]==("1-0" if actor else "0-1")) for _,end in responses.values()),
                transferableReply=reply if equivalent else None,
                transferredFollow=responses[reply][0] if equivalent and reply in responses else None)


def prepare():
    plan = read(PLAN)
    assert all(digest(ROOT/p)==h for p,h in plan["pins"].items())
    cases = collect()
    LOCAL.mkdir()
    write(LOCAL/"origins.json",cases)
    rows = [audit_case(c) for c in cases]
    write(LOCAL/"audit.json",dict(protocol=digest(PLAN),origins=digest(LOCAL/"origins.json"),cases=rows,
                                 sameViews=sum(r["sameView"] for r in rows), equivalent=sum(r["equivalent"] for r in rows),
                                 liveCallbacks=sum(r["liveReplies"] for r in rows)))


if __name__ == "__main__":
    if sys.argv[1:] == ["register"]:
        register()
    elif not sys.argv[1:]:
        prepare()
    else:
        raise SystemExit("use register or no arguments")
