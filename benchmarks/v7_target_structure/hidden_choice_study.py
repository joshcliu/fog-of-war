"""Compare private versus revealed tactical randomization on frozen-v7 private histories."""
from collections import Counter
import hashlib
from pathlib import Path
import sys
import time

from benchmarks.v7_target_structure import hidden_choice as tactic
from benchmarks.v7_target_structure import exchange_private_panel as panel

ROOT, read, write, digest = panel.ROOT, panel.forcing.read, panel.forcing.write, panel.forcing.digest
ID="local-v7-hidden-choice-tactics-2026-11-27-v1"
PLAN=ROOT/"benchmarks/plans"/(ID+".json")
OUT=ROOT/"results"/ID
history=panel.search.parity.fixture.history


def order(text):
    return hashlib.sha256((ID+"|"+text).encode()).digest()


def enroll(development):
    used={tuple(c["family"]) for c in development}
    groups,_=panel.archive.sources()
    pool=[[],[]]
    for family in sorted(groups):
        if not family or family in used:
            continue
        for name in groups[family]:
            path=ROOT/name
            spec=panel.archive.verify(path)
            frames=panel.game(path)["frames"]
            for side in (0,1):
                c=panel.identify(path,side,frames,spec,Counter())
                if c:
                    pool[side].append(c)
    for side,cases in enumerate(pool):
        cases.sort(key=lambda c:order(str(side)+c["path"]))
    selected=[]
    # Only eleven remaining families have an eligible Black decision. Assign these
    # first, then take eleven distinct White families without inspecting outcomes.
    for side in (1,0):
        for c in pool[side]:
            if tuple(c["family"]) in used:
                continue
            used.add(tuple(c["family"]))
            selected.append(c)
            if sum(r["side"]==side for r in selected)==11:
                break
    return selected


def register():
    development=read(panel.OUT/"selection.json")["cases"]
    assessment=enroll(development)
    assert len(assessment)==22 and Counter(c["side"] for c in assessment)=={0:11,1:11}
    cases={"development":development,"assessment":assessment}
    files=[Path(__file__).resolve(), Path(tactic.__file__), Path(panel.__file__), Path(panel.archive.__file__),
           Path(tactic.forcing.__file__), Path(tactic.forcing.material.__file__), Path(history.__file__),
           Path(history.private_turns.__code__.co_filename),history.LIBRARY,Path(tactic.ref.__file__),
           panel.PLAN,panel.OUT/"selection.json",ROOT/"dist/fogitos-v7-tactical32.zip"]
    for c in development+assessment:
        path=ROOT/c["path"]
        files.extend([path,path.with_name("receipt.json"),path.with_name("replay.json.gz"),
                      path.with_name(panel.SIDES[c["side"]]+".jsonl.gz"),path.parents[2]/"protocol.json"])
    write(PLAN,dict(id=ID,cases=cases,pins={str(f.relative_to(ROOT)):digest(f) for f in files},
        population="Development uses the prior 16 capture-trigger positions. Assessment takes all eleven available separate Black opening families, then eleven private White positions on other families, for 22 distinct two-ply opening families, never present in development. Earlier work has used these historical games for other questions. Enrollment depends only on private capture, exact small support, peak replay capacity, and salted opening selection; include all refusals.",
        search="At each complete information set test every pair of legal setup moves. Flip a private fair coin, with one contingent cash-out policy per executed move keyed to our subsequent private sightings. In each possible root the defender can know the whole pre-move board and its private history. After our move it knows the resulting private observation and legal menu. Identical signals within a root must give one reply distribution. Price every possible defense, including a target that knows our entire policy.",
        score="A success is a king-capture or other winning terminal outcome by the end of their reply, or a nonterminal capture of a non-pawn yielding at least three net material points over all three plies after charging their largest immediate material response anywhere. Losing the king immediately on either setup disqualifies the pair. Count a draw as failure. Every accepted support has zero halfmove clocks at origin. Follow-ups share one legal action per pair of private sights. Break ties by frequency of successful branches and lexicographic UCI, without using the true board or target reply.",
        comparator="Release the coin outcome to the same defender. For a pair to qualify, its private-coin guaranteed success must be >=1/2 in every world and its worst-world guarantee must strictly exceed the revealed-coin guarantee. Exclude origins where even one pure setup could guarantee the event throughout the support for a clairvoyant continuator. Use cheap per-world upper bounds first; once no pair can meet the minimum on all worlds, stop. Equal root counts are not posterior probabilities.",
        gate="Score all 22 assessment positions even if the development panel has no hits. Pursue same-clock v7 continuations only after certificates on at least three assessment families with at least two additional terminal points available in previously nonwinning seats. This gate concerns opportunities; only terminal comparison can establish game strength. No trace rerolls. A miss stops this <=16-board after-capture version.",
        resources="One serial, offline local process for private support reconstruction and short tactical enumeration. Keep time measurements diagnostic. No timed bots, solver workers, parameter fitting, or changed release artifacts."))


def fixture():
    # The two hidden knight landings threaten opposite rooks. A bishop between
    # the rooks blocks mutual protection. Moving that bishop changes the private history.
    ref=tactic.ref
    fen="r1b1k2r/8/p6p/8/N6N/8/2PPP3/3K4 w - - 0 30"
    board=ref.FowBoard(fen)
    second=ref.FowBoard("r3kb1r/8/p6p/8/N6N/8/2PPP3/3K4 w - - 0 30")
    assert board.is_valid() and second.is_valid()
    proof=tactic.certify([board,second],"d2d3")
    assert proof["selected"]==["a4b6","h4g6"] and proof["halfPointFloors"]==[(1,0),(1,0)]
    receipt=[]
    for setup in proof["selected"]:
        arm=tactic.turn(board,setup,private=True)
        policy={tuple(r["sights"]):r["action"] for r in proof["followups"][setup]}
        vals=tactic.response_values(arm,policy)
        receipt.append(dict(move=setup,losingDefenses=[m for m in vals if vals[m]],avoidingDefenses=[m for m in vals if not vals[m]]))
    assert set(receipt[0]["avoidingDefenses"]).isdisjoint(receipt[1]["avoidingDefenses"])
    revealed=ref.FowBoard(fen.replace("b1k","n1k"))
    assert tactic.certify([board,revealed],"d2d3")["selected"] is None
    runtime=tactic.HiddenChoice(18)
    played=set()
    for i in range(32):
        seq=2*i+1
        chosen=runtime.setup(proof,"d2d3",seq)
        played.add(chosen)
        branch=proof["followups"][chosen][0]
        actual=runtime.follow(seq+1,chosen,branch["sights"],{branch["action"],"ordinary"},"ordinary")
        assert actual==branch["action"] and runtime.follow(seq+1,chosen,branch["sights"],{actual},"ordinary")=="ordinary"
    assert played==set(proof["selected"])
    return dict(constructed=True,fen=fen,second=second.fen(),proof=proof,defenses=receipt,exposedControlRejected=True)


def run():
    plan=read(PLAN)
    assert all(digest(ROOT/k)==h for k,h in plan["pins"].items())
    OUT.mkdir()
    try:
        write(OUT/"fixture.json",fixture())
        summary={}
        for split,cases in plan["cases"].items():
            sealed=[]
            for i,c in enumerate(cases):
                path=ROOT/c["path"]
                frames=panel.game(path)["frames"]
                side=panel.SIDES[c["side"]]
                turns=history.private_turns(frames,side,c["ply"]//2+1)
                try:
                    _,boards,sha=history.support(side,[(prev,views) for _,prev,views,_ in turns])
                except panel.BeliefLimit:
                    sealed.append(dict(index=i,capacity=True))
                    continue
                assert len(boards)==c["worlds"] and all(b.halfmove_clock==0 for b in boards)
                start=time.monotonic()
                result=tactic.certify(boards,c["ordinary"])
                result.update(support=sha,seconds=time.monotonic()-start)
                file=OUT/f"{split}-{i:02}.json"
                write(file,result)
                sealed.append(dict(index=i,file=file.name,sha256=digest(file),qualifies=bool(result["selected"])))
            write(OUT/(split+"-sealed.json"),sealed)
            hits=[]
            aggregate=Counter()
            for receipt in sealed:
                if receipt.get("capacity"):
                    aggregate["capacityRefusals"]+=1
                    continue
                c=cases[receipt["index"]]
                r=read(OUT/receipt["file"])
                aggregate["positions"]+=1
                aggregate["legalPairs"]+=r["pairs"]
                aggregate["positionsWithIndistinguishablePairsOnFirstBoard"]+=bool(r["firstWorld"]["indistinguishableSafePairs"])
                aggregate["firstBoardIndistinguishablePairs"]+=r["firstWorld"]["indistinguishableSafePairs"]
                aggregate["firstBoardComplementaryPairs"]+=r["firstWorld"]["complementaryPairs"]
                aggregate["positionsWithRelaxedPairs"]+=bool(r["relaxedPairs"])
                if r["selected"]:
                    g=panel.game(ROOT/c["path"])
                    points=.5 if g["result"]=="1/2-1/2" else float(g["result"]==("1-0","0-1")[c["side"]])
                    hits.append(dict(index=receipt["index"],family=c["family"],side=c["side"],originalPoints=points,pair=r["selected"]))
            families=len({tuple(h["family"]) for h in hits})
            spare=sum(1-h["originalPoints"] for h in hits)
            summary[split]=dict(enrolled=len(cases),counts=aggregate,hits=hits,families=families,spare=spare,
                                passes=families>=3 and spare>=2)
            write(OUT/(split+"-summary.json"),summary[split])
            print(split, len(hits), "certified opportunities out of",len(cases),flush=True)
        write(OUT/"result.json",dict(protocol=digest(PLAN),splits=summary,advance=summary["assessment"]["passes"]))
    except BaseException as exc:
        write(OUT/"failure.json",dict(error=repr(exc)))
        raise


if __name__=="__main__":
    if sys.argv[1:]==["register"]: register()
    elif not sys.argv[1:]: run()
    else: raise SystemExit("use register or no arguments")
