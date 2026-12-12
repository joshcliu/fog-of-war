"""Check whether the 49-versus-95 opening survives alternative legal White replies."""
from collections import Counter
from contextlib import ExitStack
from ctypes import c_void_p, c_size_t, c_char_p
from pathlib import Path
from statistics import median
import subprocess
from tempfile import TemporaryDirectory
from benchmarks.v7_information_cost import private_move_order as old
from reference.native import NativeBelief

base, ref, prefix = old.base, old.referee, old.prefix
OUT=base.ROOT/"results/local-v7-private-order-replies-2026-11-22-v1"
DESIGN=dict(selection="The one previously qualified 95/49 Black move order. Retain original common prefix. Enumerate every legal intervening White move across both branches, and every legal next White move after the planned second Black move. Report inaccessible branches and compare all common legal nonterminal endpoints. This is a census on one underlying board, without an assumed opponent distribution.",
    grouping="First test equality of board, draw ledger and White's complete transcript. In those pairs compare the intersection of the exact complete Black states to both marginals, with a one-million-state failure recorded. Report strict subsets in each direction, equality and incomparable supports. Report clock work separately from points; this enumeration supplies no terminal strength score.")


def legal(p):
    board=ref.FowBoard(p["fen"])
    return {m.uci() for m in ref.fow_moves(board)}


def run():
    case,=[r for r in base.read(old.OUT/"cases.json") if r["passed"]]
    base.save(OUT/"protocol.json",dict(**DESIGN,case=case))
    wide,narrow=map(tuple,case["routes"])
    assert case["sizes"]==[95,49] and wide[:-4]==narrow[:-4]
    starts=[wide[:-3],narrow[:-3]]
    replies=[legal(prefix(s)) for s in starts]
    assert prefix(starts[0])["streams"]["white"]==prefix(starts[1])["streams"]["white"] and replies[0]==replies[1]
    counts=Counter()
    measured=[]
    with TemporaryDirectory() as temp:
        path=Path(temp)
        native=old.study.OUT/"sources"/"belief.cpp"
        assert base.hash_file(native)==base.read(old.study.OUT/"build.json")["sources"]["belief.cpp"]
        (path/"measure.cpp").write_text('''#include "belief.cpp"
extern "C" size_t support_overlap(void* a,void* b,const char* fen) {
    const auto& left=static_cast<Pool*>(a)->states;
    const auto& right=static_cast<Pool*>(b)->states;
    std::unordered_set<State,Hash> kept(left.begin(),left.end());
    const State truth=from_fen(fen);
    if (!kept.count(truth) || std::find(right.begin(),right.end(),truth)==right.end()) return 0;
    size_t n=0;
    for (const auto& state:right) n+=kept.count(state);
    return n;
}
''')
        lib=path/"check.so"
        subprocess.run(["c++","-O3","-std=c++17","-fPIC","-shared","-I",native.parent,path/"measure.cpp","-o",lib],check=True)
        for first in sorted(replies[0]):
            counts["firstLegalReplies"]+=1
            sequences=[s+(first,order[-2]) for s,order in zip(starts,[wide,narrow],strict=True)]
            inter=[prefix(s) for s in sequences]
            if not all(inter):
                counts["plannedSecondMoveUnavailableOrExcluded"]+=1
                continue
            counts["completedSecondMove"]+=1
            following=[legal(p) for p in inter]
            counts["onlyOneRouteLegalLastReply"]+=len(following[0]^following[1])
            for second in sorted(following[0]&following[1]):
                endpoints=[prefix(s+(second,)) for s in sequences]
                counts["commonSecondReplies"]+=1
                if not all(endpoints):
                    counts["terminalOrRepeat"]+=1
                    continue
                a,b=endpoints
                if a["fen"]!=b["fen"] or a["ledger"]!=b["ledger"]:
                    counts["differingBoardOrLedger"]+=1
                    continue
                if a["streams"]["white"]!=b["streams"]["white"]:
                    counts["differingOpponentHistory"]+=1
                    continue
                with ExitStack() as stack:
                    pools=[NativeBelief(False,1_000_000,lib) for _ in endpoints]
                    for pool in pools: stack.callback(pool.close)
                    try:
                        for pool,e in zip(pools,endpoints,strict=True): old.feed(pool,e["streams"]["black"])
                    except old.BeliefLimit:
                        counts["overCap"]+=1
                        continue
                    fn=pools[0].lib.support_overlap
                    fn.argtypes=[c_void_p,c_void_p,c_char_p];fn.restype=c_size_t
                    n,m=[len(p.positions) for p in pools]
                    overlap=fn(pools[0].handle,pools[1].handle,a["fen"].encode())
                    assert 0<overlap<=min(n,m)
                    kind=("equal" if n==m==overlap else "knightFirstSubset" if overlap==m else
                          "queenFirstSubset" if overlap==n else "incomparable")
                    counts[kind]+=1
                    measured.append(dict(first=first,second=second,queenFirst=n,knightFirst=m,overlap=overlap,kind=kind))
    original,=[r for r in measured if (r["first"],r["second"])==(wide[-3],wide[-1])]
    assert [original["queenFirst"],original["knightFirst"]]==case["sizes"]
    base.save(OUT/"endpoints.json",measured)
    base.save(OUT/"result.json",dict(counts=counts,measured=len(measured),original=original,
              uniqueFirstRepliesWithNarrowerKnight=sorted({r["first"] for r in measured if r["kind"]=="knightFirstSubset"}),
              medianSizes=[median(r[k] for r in measured) for k in ("queenFirst","knightFirst")],
              source=base.hash_file(Path(__file__)),originalCases=base.hash_file(old.OUT/"cases.json")))
    print(counts,flush=True)


if __name__=="__main__":
    with base.compute_slot("Enumerate reply robustness of the private move order"):
        OUT.mkdir();run()
