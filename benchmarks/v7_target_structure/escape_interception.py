"""Price a hidden alternative to a slider check against every orthodox-looking king escape in fog."""
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
import sys

from benchmarks.v7_target_structure import hidden_choice_study as source
from benchmarks.v7_target_structure import twin_histories as archive

ROOT, ref, chess = source.ROOT, source.tactic.ref, source.tactic.chess
read, write, digest = source.read, source.write, source.digest
ID="local-v7-hidden-escape-interception-2026-11-27-v1"
PLAN, OUT=ROOT/"benchmarks/plans"/(ID+".json"),ROOT/"results"/ID
push,pop=source.tactic.push,source.tactic.pop


@dataclass
class Replies:
    signal: tuple
    checking: bool
    king_steps: set
    wins: set
    defenses: set


def after_setup(board,counts,move):
    us=board.turn
    key=push(board,move,counts)
    try:
        if ref.outcome(board,counts) is not None:
            return None
        their_king=board.king(not us)
        checking=board.is_attacked_by(us,their_king)
        menu=sorted(ref.fow_moves(board),key=chess.Move.uci)
        signal=ref.observation(board,not us),tuple(m.uci() for m in menu)
        wins,defenses,steps=set(),set(),set()
        for m in menu:
            k=push(board,m,counts)
            try:
                end=ref.outcome(board,counts)
                if end is not None and end[0]==("1-0" if us else "0-1"):
                    wins.add(m.uci())
                else:
                    defenses.add(m.uci())
                    if m.from_square==their_king:
                        steps.add(m.uci())
            finally:
                pop(board,k,counts)
        return Replies(signal,checking,steps,wins,defenses)
    finally:
        pop(board,key,counts)


def direction(m):
    dx=chess.square_file(m.to_square)-chess.square_file(m.from_square)
    dy=chess.square_rank(m.to_square)-chess.square_rank(m.from_square)
    return (dx>0)-(dx<0),(dy>0)-(dy<0)


def alternate_rows(board,counts,native):
    move=chess.Move.from_uci(native)
    if board.piece_type_at(move.from_square) not in (chess.ROOK,chess.QUEEN,chess.BISHOP):
        return None,{}
    us=board.turn
    # The check must come from the slider that actually moved.
    board.push(move)
    try:
        k=board.king(not us)
        if k is None or move.to_square not in board.attackers(us,k):
            return None,{}
    finally:
        board.pop()
    base=after_setup(board,counts,move)
    if base is None or not base.checking or not base.king_steps:
        return None,{}
    proposals={}
    for other in ref.fow_moves(board):
        if other==move or other.from_square!=move.from_square or direction(other)!=direction(move):
            continue
        alt=after_setup(board,counts,other)
        if alt is None or alt.checking or alt.signal!=base.signal or not base.king_steps<=alt.wins:
            continue
        proposals[other.uci()]=alt
    return base,proposals


def recommend(worlds,native):
    """Worlds and their repetition counts must be derived from the actor's private history."""
    common=None
    profiles=[]
    for board,counts in worlds:
        baseline,alts=alternate_rows(board,counts,native)
        if not alts:
            return None
        common=set(alts) if common is None else common.intersection(alts)
        if not common:
            return None
        profiles.append((baseline,alts))
    if not common:
        return None
    def rank(move):
        # First guard against nonking blocks and counterplay. Prefer alternatives
        # that also win against other replies, without a behavioral model of v7.
        return (min(len(base.defenses & alts[move].wins)/len(base.defenses) for base,alts in profiles),
                min(len(alts[move].wins)/len(alts[move].signal[1]) for _,alts in profiles))
    move=min(sorted(common),key=lambda m:tuple(-v for v in rank(m)))
    return move,sorted(common),profiles


def register():
    parent=read(source.PLAN)
    origin=read(source.OUT/"result.json")
    assert origin["protocol"]==digest(source.PLAN) and not origin["advance"]
    used=sorted({tuple(c["family"]) for split in parent["cases"].values() for c in split})
    files=[Path(__file__).resolve(),source.PLAN,source.OUT/"result.json",archive.OUTPUT,Path(archive.__file__),
           Path(ref.__file__),Path(source.tactic.forcing.material.__file__),ROOT/"dist/fogitos-v7-tactical32.zip"]
    write(PLAN,dict(id=ID,pins={str(f.relative_to(ROOT)):digest(f) for f in files},priorFamilies=used,
        question="When v7 has committed to an actual check with a bishop, rook or queen, could the same piece stop at another square on the same ray, produce the identical defender view and menu, and attack every safe king move that the original check allowed? Require the feint itself to be nonchecking and nonterminal. Other defenses can include blocks and countercaptures.",
        population="Use both seats of all 600 previously pinned Linux v7 self-play games at 180+2, including all support sizes and phases. Retain all free plies after prescribed openings. Primary assessment excludes all 35 opening families in the previous hidden-choice study and all natural starts. Report those two populations separately. These archives have previously been used for other hypotheses.",
        information="The archive census gives the proposer the exact board and repetition counts. For each actual slider check compute every legal same-ray alternative before reading the recorded reply. Select by maximum worst-world fraction of ordinary viable defenses defeated, then maximum worst-world fraction of all replies defeated, then ascending UCI. The same routine can take several compatible worlds and requires a common legal feint, identical signals within each world, and interception of all viable king moves across every world. Never transfer the opposing reply between different sights or menus.",
        scoring="Seal origin choices, menus and winning replies before grading. Report all checked plies, candidates and actually played replies. For a policy estimate use only the first nomination per seat per game. Measure newly immediate wins, prior immediate wins given up, and spare terminal points computed as one minus original points for newly immediate wins. In a separate all-turn opportunity count allow any qualifying alternative from any later turn and cap by unique seat. This is same-reply retrospective accounting, not a full-game win rate.",
        gate="Proceed to private replay of fresh origins only if in the primary assessment the first-choice intervention creates immediate wins with at least four available game points across at least six opening families and available points exceed the number of formerly immediate wins given up. Stop this rule on a miss. No timed games or repeat seeds in this protocol.",
        resources="One serial local static archive reader, no running engine, capture all terminal adjudications and stop on provenance or sight mismatch."))


def inputs():
    idx=read(archive.OUTPUT)
    files=sorted(ROOT/f for f in idx["pins"] if f.endswith("/spec.json"))
    assert len(files)==600 and idx["release"]==digest(ROOT/"dist/fogitos-v7-tactical32.zip")
    for file in files:
        for p in (file,file.with_name("replay.json.gz"),file.parents[2]/"protocol.json"):
            if p.name=="protocol.json":
                assert read(p)["release"]==idx["release"]
            else:
                assert digest(p)==idx["pins"][str(p.relative_to(ROOT))]
    return files


def scan(path):
    spec=read(path)
    assert spec["arm"]==spec["opponent"]=="v7"
    g=source.panel.game(path)
    assert g["white"]==g["black"]=="v7" and g["timeControl"]=={"baseSeconds":180,"incrementSeconds":2}
    board=ref.FowBoard()
    counts=Counter([ref.position_key(board)])
    tally=Counter()
    choices=[]
    for ply,frame in enumerate(g['frames'][1:]):
        move=frame["move"]
        if ply>=len(spec["opening"]):
            tally["freeDecisions"]+=1
            base,alts=alternate_rows(board,counts,move)
            if base:
                tally["checksWithKingEscapes"]+=1
                if alts:
                    selected,options,_=recommend([(board,counts)],move)
                    assert set(options)==set(alts)
                    assert base.signal[0]==frame[("black","white")[ply%2]]
                    choices.append(dict(ply=ply,side=ply%2,original=move,selected=selected,options=options,
                        nativeWins=sorted(base.wins),kingEscapes=sorted(base.king_steps),
                        ordinaryDefenses=sorted(base.defenses),wins={m:sorted(alts[m].wins) for m in options}))
        push(board,chess.Move.from_uci(move),counts)
    return dict(source=str(path.relative_to(ROOT)),family=spec["opening"][:2],counts=tally,choices=choices)


def grade(rows):
    counts,first=Counter(),Counter()
    changed_families,beneficiary_families=set(),set()
    any_spare=0.
    examples=[]
    for case in rows:
        counts.update(case["counts"])
        if not case["choices"]:
            continue
        g=source.panel.game(ROOT/case["source"])
        seen,any_wins=set(),set()
        for nom in case["choices"]:
            side,ply=nom["side"],nom["ply"]
            pts=.5 if g["result"]=="1/2-1/2" else float(g["result"]==("1-0","0-1")[side])
            reply=g["frames"][ply+2]["move"]
            old=reply in nom["nativeWins"]
            new=reply in nom["wins"][nom["selected"]]
            assert reply in nom["ordinaryDefenses"] or old
            counts["nominations"]+=1
            if not old and any(reply in w for w in nom["wins"].values()) and side not in any_wins:
                any_spare+=1-pts
                any_wins.add(side)
            if side in seen:
                continue
            seen.add(side)
            first["nominations"]+=1
            first["actualKingEscapes"]+=reply in nom["kingEscapes"]
            first["newImmediateWins"]+=new and not old
            first["formerlyImmediateWinsGivenUp"]+=old and not new
            first["bothImmediate"]+=old and new
            first["neitherImmediate"]+=not old and not new
            if new and not old:
                changed_families.add(tuple(case["family"]))
                first["availableGamePoints"]+=1-pts
                if pts<1:
                    beneficiary_families.add(tuple(case["family"]))
            examples.append(dict(source=case["source"],ply=ply,side=side,ordinary=nom["original"],feint=nom["selected"],
                                 actualReply=reply,oldImmediate=old,newImmediate=new,originalPoints=pts))
    gate=first["availableGamePoints"]>=4 and len(beneficiary_families)>=6 and first["availableGamePoints"]>first["formerlyImmediateWinsGivenUp"]
    return dict(games=len(rows),allTurns=counts,firstNominationPerSeat=first,allTurnAvailablePoints=any_spare,
                newImmediateFamilies=len(changed_families),nonwinningBeneficiaryFamilies=len(beneficiary_families),passes=gate,
                examples=examples)


def run():
    p=read(PLAN)
    assert all(digest(ROOT/k)==v for k,v in p["pins"].items())
    prior={tuple(f) for f in p["priorFamilies"]}
    OUT.mkdir()
    try:
        strata={"assessment":[],"prior":[],"natural":[]}
        for path in inputs():
            row=scan(path)
            f=tuple(row["family"])
            strata["natural" if not f else "prior" if f in prior else "assessment"].append(row)
        write(OUT/"sealed.json",strata)
        graded={k:grade(v) for k,v in strata.items()}
        write(OUT/"result.json",dict(protocol=digest(PLAN),sealed=digest(OUT/"sealed.json"),strata=graded,
                                     advance=graded["assessment"]["passes"]))
        for k,s in graded.items():print(k,s["games"],s["firstNominationPerSeat"],flush=True)
    except BaseException as exc:
        write(OUT/"failure.json",dict(error=repr(exc)))
        raise


if __name__=="__main__":
    if sys.argv[1:]==["register"]: register()
    elif not sys.argv[1:]: run()
    else: raise SystemExit("use register or no arguments")
