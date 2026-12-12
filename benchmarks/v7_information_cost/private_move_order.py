"""Find exact transpositions where changing development order improves private information."""
from collections import Counter, defaultdict
from contextlib import closing
from ctypes import c_char_p, c_int, c_size_t, c_void_p
from hashlib import sha256
from itertools import zip_longest
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from benchmarks.v6_opening_plans.transpositions import prefix
from benchmarks.v7_information_cost import clock_cost as study
from benchmarks.v7_information_cost.verify_scout_exchange import exposure, referee
from reference.belief import BeliefLimit
from reference.native import NativeBelief

base = study.base
DESIGN = study.HERE / "private-move-order-protocol.json"
PLAN = base.read(DESIGN)
OUT = base.ROOT / "results" / PLAN["id"]


def quiet_and_risks(actions, slots):
    board = referee.FowBoard()
    results = []
    for i, token in enumerate(actions):
        move = board.parse_uci(token)
        if i in slots:
            if move.promotion or board.is_capture(move) or board.is_castling(move):
                return None
            results.append(exposure(board, token)[0])
        board.push(move)
    return results


def enroll():
    old = base.read(base.ROOT / "results/local-v6-private-transpositions-2026-11-19-v1/selected.json")
    exclude = {r["fen"] for r in old}
    groups = defaultdict(list)
    seen = set()
    stats = Counter()
    sources = {}
    for spec in base.read(study.FIELD / "match-roster.json"):
        if spec["arm"] != "off":
            continue
        replay = study.FIELD / "match" / spec["id"] / "replay.json.gz"
        receipt = dict(path=str(replay.relative_to(base.ROOT)), hash=base.hash_file(replay))
        sources[spec["id"]] = receipt
        frames = study.frames_of(receipt)
        side = spec["color"]
        other = "black" if side == "white" else "white"
        for turn in (5, 6):
            ply = 2 * (turn - 1) + int(side == "black")
            if len(frames) <= ply:
                continue
            actions = tuple(f["move"] for f in frames[1:ply + 1])
            if (side, actions) in seen:
                continue
            seen.add((side, actions))
            stats["uniquePrefixes"] += 1
            slots = (ply - 4, ply - 2)
            alternate = list(actions)
            alternate[slots[0]], alternate[slots[1]] = actions[slots[1]], actions[slots[0]]
            alternate = tuple(alternate)
            factual, swap = prefix(actions), prefix(alternate)
            if factual is None or swap is None or factual["fen"] != swap["fen"] or factual["fen"] in exclude:
                continue
            stats["samePhysicalState"] += 1
            if factual["ledger"] != swap["ledger"] or factual["streams"][other] != swap["streams"][other]:
                continue
            stats["sameOpposingHistory"] += 1
            if factual["streams"][side] == swap["streams"][side]:
                continue
            risks = [quiet_and_risks(route, slots) for route in (actions, alternate)]
            if None in risks:
                continue
            groups[side, spec["opponent"]].append(dict(game=spec["id"], side=side, opponent=spec["opponent"],
                fen=factual["fen"], turn=turn, routes=[actions, alternate], risks=risks))
    chosen = []
    endpoints = set()
    for cases in groups.values():
        cases.sort(key=lambda c: sha256((PLAN["id"] + c["game"] + str(c["turn"])).encode()).digest())
    for interleaved in zip_longest(*(groups[key] for key in sorted(groups))):
        for case in interleaved:
            if case and case["fen"] not in endpoints:
                endpoints.add(case["fen"])
                if len(chosen) < 24:
                    chosen.append(case)
    assert len(sources) == 144
    stats["structuralEndpoints"] = len(endpoints)
    return sources, stats, chosen


def feed(pool, stream):
    for packet in stream:
        if packet.startswith("move "):
            pool.record_move(referee.chess.Move.from_uci(packet[5:]))
        else:
            pool.observe(packet)


def measure(case, library):
    side = case["side"]
    with closing(NativeBelief(side == "white", 1_000_000, library)) as a, closing(NativeBelief(side == "white", 1_000_000, library)) as b:
        try:
            for pool, route in zip((a, b), case["routes"], strict=True):
                feed(pool, prefix(tuple(route))["streams"][side])
        except BeliefLimit:
            return dict(capExceeded=True)
        fn = a.lib.intersection_for_audit
        fn.argtypes = [c_void_p, c_void_p, c_char_p]
        fn.restype = c_size_t
        n, m = len(a.positions), len(b.positions)
        common = fn(a.handle, b.handle, case["fen"].encode())
        assert 0 < common <= min(n, m)
        smaller = int(m < n)
        safe = not any(x and not y for x, y in zip(case["risks"][smaller], case["risks"][1-smaller], strict=True))
        return dict(sizes=[n, m], intersection=common, strictSubset=(n != m and common == min(n,m)),
                    fractionRemoved=1-min(n,m)/max(n,m), narrowerAddsNoExposure=safe,
                    passed=n != m and common == min(n,m) and min(n,m) <= .75 * max(n,m) and safe)


def main():
    with base.compute_slot(PLAN["id"]), TemporaryDirectory() as temp:
        OUT.mkdir()
        base.save(OUT / "protocol.json", PLAN)
        sources, stats, selected = enroll()
        base.save(OUT / "sources.json", sources)
        base.save(OUT / "roster.json", selected)
        cpp = Path(temp) / "audit.cpp"
        lib = Path(temp) / "support.so"
        native = study.OUT / "sources" / "belief.cpp"
        assert base.hash_file(native) == base.read(study.OUT / "build.json")["sources"]["belief.cpp"]
        cpp.write_text("""
#include "belief.cpp"
extern "C" size_t intersection_for_audit(void* a, void* b, const char* fen) {
    const auto& left = static_cast<Pool*>(a)->states;
    const auto& right = static_cast<Pool*>(b)->states;
    std::unordered_set<State,Hash> keys(left.begin(), left.end());
    const State actual = from_fen(fen);
    if (!keys.count(actual) || std::find(right.begin(),right.end(),actual)==right.end()) return 0;
    size_t common = 0;
    for (const auto& s:right) common += keys.count(s);
    return common;
}
""")
        subprocess.run(["c++", "-O3", "-std=c++17", "-shared", "-fPIC", "-I", native.parent, cpp, "-o", lib], check=True)
        rows = [dict(**c, **measure(c, lib)) for c in selected]
        passed = [r for r in rows if r.get("passed")]
        colors = Counter(r["side"] for r in passed)
        styles = sorted({r["opponent"] for r in passed})
        qualified = len(passed) >= 6 and min(colors[s] for s in ("white", "black")) >= 2 and len(styles) >= 2
        summary = dict(stats=stats, selected=len(selected), qualified=qualified, passing=len(passed),
                       passingByColor=colors, passingStyles=styles, capExceeded=sum(bool(r.get("capExceeded")) for r in rows),
                       native=base.hash_file(native), code=base.hash_file(Path(__file__)), plan=base.hash_file(DESIGN))
        base.save(OUT / "cases.json", rows)
        base.save(OUT / "result.json", summary)
        print(summary)


if __name__ == "__main__":
    main()
