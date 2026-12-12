"""Look for alternative development orders using only a frozen v7 private belief."""
from collections import Counter, defaultdict
from contextlib import closing
from hashlib import sha256
from math import log2
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from benchmarks.v7_information_cost import clock_cost_forks
from benchmarks.v7_information_cost import private_move_order as earlier, private_order_games as games
from benchmarks.v7_information_cost.verify_scout_exchange import exposure, referee as ref

base, study = earlier.base, earlier.study
OUT = base.ROOT/"results/local-v7-private-order-refinement-2026-11-22-v1"
FIELD = base.ROOT/"results/sketch5-v7-compiled-view-field-2026-11-22-v2"
DESIGN = dict(question="Can an alternative quiet move give v7 a strictly finer private observation before its next decision, while preserving the opponent's reply opportunity and a common route to the same board?",
    enrollment="First four unmodified games per color and opponent ordered by salted ID hash, distinct seeds across groups, 24 games total. Inspect own moves 2 through 6. Deduplicate exact private histories globally. Exclude the previous 9-world Black motif from qualification. Native v7 small, unpruned complete belief of 2-32 boards. Independent of outcomes and subsequent game actions. Native ordinary move vs top six alternatives by current native utility within 0.06 of ordinary. Both moves must be quiet, nonpawn, noncastling, different own pieces, distinct destinations.",
    rule="Across EVERY compatible world require both moves to leave the king safe and produce precisely the same opponent view before its reply, and no newly exposed material loss of at least three under a legal recapture. Enumerate each legal opponent reply on every world using both variations. Require identical reply menus and identical immediate terminal payoffs. Among nonterminal paired paths, compare our two observed diagrams (after our move and their reply). Every alternative information cell must map to one ordinary cell. Require a strict split, at least 0.10 bits conditional gain under an equal-board, uniform-legal-reply reference, and at least 80% of live mass can legally play the complementary move in both orders and reach identical full FEN with kings safe. Histories relevant to future repetition may differ. Do not attribute differences in FEN or chance model to a change in strength. Known earlier repetition histories are not available per native state here, so this is an early-game diagnostic of board geometry; terminal play uses a full referee.",
    scope="Opponent can sometimes learn the difference after it has acted. Report that fraction separately. No actual hidden moves, truth or outcome enter the selector. Choose largest informational gain among passes, then higher native utility, then UCI. Need four distinct opening families and both colors to justify a broader playing proposal. Otherwise close this general selection rule and retain the negative results.")
MARKER='m.set("positions",belief.states.size());'
REPORT='''if(belief.states.size()>=2 && belief.states.size()<=32 && !belief.overflow_updates) {
            Metrics scores; for(size_t i=0;i<actual->actions.size();++i)scores.set(uci(actual->actions[i]),actual->utilities[i]);
            m.fields["orderingScores"]=scores.json();
            std::string worlds="[";
            for(size_t i=0;i<belief.states.size();++i){if(i)worlds+=",";worlds+="\\""+to_fen(belief.states[i])+"\\"";}
            m.fields["orderingBoards"]=worlds+"]";
        }
        '''


def build(dest):
    binary, pins = clock_cost_forks.prepare_engine()
    release = base.read(base.ROOT/"submission/selected/current.json")
    src=dest/"sources"
    src.mkdir()
    with ZipFile(base.ROOT/release["archive"]) as z:
        for name in z.namelist():
            if name.startswith("native/") and not name.endswith("/"):
                (src/Path(name).name).write_bytes(z.read(name))
    h=src/"search.hpp"
    h.write_text(base.replace(h.read_text(),MARKER,REPORT+MARKER))
    subprocess.run(["c++","-O3","-std=c++17","-pthread",src/"brain.cpp","-o",dest/"probe"],check=True)
    base.save(OUT/"build.json",dict(release=pins["archive"],control=base.hash_file(binary),probe=base.hash_file(dest/"probe"),
              source=base.hash_file(h),runner=base.hash_file(Path(__file__))))
    return dest/"probe",binary


def enumerate_games():
    groups=defaultdict(list)
    for r in base.read(FIELD/"match-roster.json"):
        if r["arm"]=="off": groups[r["color"],r["opponent"]].append(r)
    used=set()
    out=[]
    for (side,opp),items in sorted(groups.items()):
        count=0
        for r in sorted(items,key=lambda x:sha256(("private-refinement-v1|"+x["id"]).encode()).digest()):
            if r["seed"] in used: continue
            used.add(r["seed"])
            p=FIELD/"match"/r["id"]/"replay.json.gz"
            out.append(dict(id=r["id"],side=side,opponent=opp,path=str(p.relative_to(base.ROOT)),hash=base.hash_file(p),seed=2728060001+len(out)))
            count+=1
            if count==4: break
    assert len(out)==24
    return out


def outcome(b):
    # At these plies no 50-move draw is possible. Include the arena's automatic
    # capture of a king in sight and positions lacking a legal action.
    return ref.outcome(b,Counter({ref.position_key(b):1}))


def signals(ordinary, alternative, mass):
    """Return exact partition refinement and the expected gain in bits if refined."""
    to_old=defaultdict(set)
    old_mass,new_mass=Counter(),Counter()
    assert len(ordinary)==len(alternative)==len(mass) and mass and min(mass)>0
    for a,b,w in zip(ordinary,alternative,mass,strict=True):
        to_old[b].add(a);old_mass[a]+=w;new_mass[b]+=w
    if any(len(old)!=1 for old in to_old.values()): return False, None
    delta=sum(w*log2(old_mass[a]/new_mass[b]) for a,b,w in zip(ordinary,alternative,mass,strict=True))
    return len(new_mass)>len(old_mass),delta/sum(mass)


def played(b, move):
    b=b.copy(stack=False)
    b.push(move)
    return b


def inspect(worlds, left, right):
    ordinary,alternative=map(ref.chess.Move.from_uci,(left,right))
    if ordinary.from_square==alternative.from_square or ordinary.to_square==alternative.to_square:
        return dict(stage="distinct moves")
    afters=[]
    for b in worlds:
        me=b.turn
        for m in (ordinary,alternative):
            assert m in ref.fow_moves(b)
            if b.piece_type_at(m.from_square)==ref.chess.PAWN or b.is_capture(m) or b.is_castling(m) or m.promotion:
                return dict(stage="quiet pair")
        a,c=played(b,ordinary),played(b,alternative)
        if outcome(a) or outcome(c): return dict(stage="both live")
        if ref.observation(a,not me)!=ref.observation(c,not me): return dict(stage="same opponent sighting")
        if exposure(b,right)[0] and not exposure(b,left)[0]: return dict(stage="no extra exposed material")
        afters.append((a,c))
    sa,sb,mass=[],[],[]
    live_weight=commute=leak=0.
    for a,c in afters:
        replies=ref.fow_moves(a)
        assert set(replies)==set(ref.fow_moves(c))
        weight=1/(len(afters)*len(replies))
        a1,b1=ref.observation(a,me),ref.observation(c,me)
        for reply in replies:
            aa,cc=played(a,reply),played(c,reply)
            wa,wb=outcome(aa),outcome(cc)
            if wa!=wb: return dict(stage="equal terminal replies")
            if wa: continue
            live_weight+=weight
            sa.append((a1,ref.observation(aa,me)));sb.append((b1,ref.observation(cc,me)));mass.append(weight)
            leak+=weight*(ref.observation(aa,not me)!=ref.observation(cc,not me))
            if alternative in ref.fow_moves(aa) and ordinary in ref.fow_moves(cc):
                end_a,end_b=played(aa,alternative),played(cc,ordinary)
                if end_a.fen(en_passant="fen",promoted=True)==end_b.fen(en_passant="fen",promoted=True) and not outcome(end_a):
                    commute+=weight
    if not mass: return dict(stage="no live replies")
    strict,bits=signals(sa,sb,mass)
    metrics=dict(live=live_weight,commute=commute/live_weight,opponentDistinguishesLater=leak/live_weight,bits=bits,
                 ourSignals=[len(set(sa)),len(set(sb))],paths=len(mass))
    if not strict: return dict(stage="strict refinement",**metrics)
    if bits<.1: return dict(stage="minimum gain",**metrics)
    if commute/live_weight<.8: return dict(stage="common endpoint",**metrics)
    return dict(stage="qualified",**metrics)


def run():
    roster=enumerate_games()
    if OUT.exists():
        assert set(p.name for p in OUT.iterdir()) == {"protocol.json", "roster.json"}
        assert base.read(OUT/"protocol.json") == DESIGN and base.read(OUT/"roster.json") == roster
    else:
        OUT.mkdir()
        base.save(OUT/"protocol.json",DESIGN)
        base.save(OUT/"roster.json",roster)
    assert signals(["x","x"],["a","b"],[.5,.5])==(True,1.)
    assert signals(["x","y"],["a","a"],[.5,.5])==(False,None)
    old=base.read(games.OUT/"manifest.json")["snapshot"]
    def key(frames,side,ply):
        own=range(int(side=="black"),ply,2)
        return (side,tuple(f[side] for f in frames[:ply+1]), tuple(frames[i+1]["move"] for i in own))
    seen={key(study.frames_of(old),old["side"],old["ply"])}
    cases=[]
    counts=Counter()
    with TemporaryDirectory() as tmp:
        instrumented,frozen=build(Path(tmp))
        for index,s in enumerate(roster):
            fs=study.frames_of(s)
            def collect(binary):
                with closing(study.private_turns(binary,s["side"],s["seed"],fs,6)) as stream:
                    return dict(stream)
            probes=collect(instrumented)
            if index in (0,12):
                control=collect(frozen)
                assert probes.keys()==control.keys()
                for ply,r in probes.items():
                    assert all(r.get(k)==control[ply].get(k) for k in ("choice","positions","strategy","rootWorlds","iterations","expansions"))
            for ply,r in probes.items():
                counts["observed"]+=1
                if ply<2 or "orderingBoards" not in r: continue
                inputs=key(fs,s["side"],ply)
                if inputs in seen: continue
                seen.add(inputs); counts["distinctSmallBeliefs"]+=1
                worlds=[ref.FowBoard(fen) for fen in r["orderingBoards"]]
                assert len(set(r["orderingBoards"]))==len(worlds)==r["positions"]
                native=r["choice"]
                scores=r["orderingScores"]
                alternatives=sorted((m for m,v in scores.items() if m!=native and v>=scores[native]-.06),
                                    key=lambda m:(-scores[m],m))[:6]
                panel=[]
                for m in alternatives:
                    res=inspect(worlds,native,m)
                    counts[res["stage"]]+=1
                    panel.append(dict(move=m,utility=scores[m],**res))
                passed=[v for v in panel if v["stage"]=="qualified"]
                best=min(passed,key=lambda o:(-o["bits"],-o["utility"],o["move"]))["move"] if passed else native
                cases.append(dict(id=s["id"],ply=ply,side=s["side"],opponent=s["opponent"],positions=len(worlds),
                    key=sha256(repr(inputs).encode()).hexdigest(),native=native,choice=best,utility=scores[native],options=panel,
                    opening=[f["move"] for f in fs[1:5]]))
    base.save(OUT/"cases.json",cases)
    changes=[c for c in cases if c["choice"]!=c["native"]]
    families={tuple(c["opening"]) for c in changes}
    summary=dict(counts=counts,changed=len(changes),families=len(families),colors=sorted({c["side"] for c in changes}),
                 passes=len(families)>=4 and len({c["side"] for c in changes})==2)
    base.save(OUT/"result.json",summary)
    print(summary,flush=True)


if __name__=="__main__":
    with base.compute_slot("Test prospective information refinement across private v7 opening beliefs"):
        run()
