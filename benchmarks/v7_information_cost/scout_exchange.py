"""Measure geometry on the full possible-board set before each costly scouting decision."""
from contextlib import closing
import ctypes
from pathlib import Path
import subprocess

from benchmarks.v7_information_cost import clock_cost as study

base=study.base
PLAN=base.read(study.HERE/"scout-exchange-protocol.json")
OUT=base.ROOT/"results"/PLAN["id"]


def run():
    with base.compute_slot(PLAN["id"]):
        OUT.mkdir()
        pins=base.read(study.OUT/"build.json")
        src=study.OUT/"sources"
        assert base.hash_file(src/"belief.cpp")==pins["sources"]["belief.cpp"]
        inp=study.HERE/"scout_exchange.cpp";so=OUT/"exchange.so"
        subprocess.run(["c++","-O3","-std=c++17","-shared","-fPIC","-I",src,inp,"-o",so],check=True)
        terminal=base.read(base.ROOT/"results/local-v7-clock-cost-forks-2026-11-22-v1/terminal.json")
        rows=[]
        for case in base.read(study.OUT/"sealed.json")["cases"]:
            if case["native"]==case["choice"]:continue
            fs=study.frames_of(case);ply=case["ply"];side=case["side"]
            with closing(study.expert_work.pool_from_private(case,fs,so)) as pool:
                fn=pool.lib.compare_exchanges
                ptr=ctypes.POINTER(ctypes.c_uint64)
                fn.argtypes=[ctypes.c_void_p,ctypes.c_char_p,ctypes.c_char_p,ptr];fn.restype=ctypes.c_int
                counts=(ctypes.c_uint64*9)()
                assert fn(pool.handle,case["native"].encode(),case["choice"].encode(),counts)==0 and counts[0]==case["positions"]
                assert counts[2]-counts[1]==counts[3]-counts[4]
            moves=[case["native"],case["choice"]]
            actual=[]
            for ar in moves:
                board=study.price.referee.FowBoard()
                for frame in fs[1:ply+1]:board.push(board.parse_uci(frame["move"]))
                mv=board.parse_uci(ar);before=study.price.referee.observation(board,side=="white");board.push(mv)
                after=study.price.referee.observation(board,side=="white")
                replies=[]
                for r in terminal["rows"]:
                    if r["id"]!=case["id"]:continue
                    first=r["arms"][ar]["firstReply"]
                    if not first:continue
                    m=board.parse_uci(first)
                    replies.append(dict(opponent=r["opponent"],seed=r["seed"],uci=first,
                            piece=board.piece_at(m.from_square).symbol(),wasHidden=before[m.from_square]=="?",
                            visibleAfter=after[m.from_square]!="?",takesMover=m.to_square==mv.to_square and board.is_capture(m)))
                actual.append(replies)
            rows.append(dict(id=case["id"],actions=moves,worlds=counts[0],any=list(counts[1:3]),
                        introduced=counts[3],removed=counts[4],movedPiece=list(counts[5:7]),hiddenOrigin=list(counts[7:9]),
                        actualReplies=actual))
        base.save(OUT/"result.json",dict(cases=rows,scope="Post-hoc; uniform private support",library=base.hash_file(so),
                  nativeSource=pins["sources"]["belief.cpp"],definition=base.hash_file(inp),protocol=base.hash_file(study.HERE/"scout-exchange-protocol.json")))
        print([(r["id"],r["worlds"],r["any"],r["movedPiece"]) for r in rows])


if __name__=="__main__":run()
