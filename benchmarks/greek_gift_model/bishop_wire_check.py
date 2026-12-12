"""Verify the one-decision override using a live supervisor and native worker for three own turns."""
from pathlib import Path
import json
import sys
import time

from benchmarks.greek_gift_model import bishop_field as field


def check_override(p,folder,supervisor):
    # Exercise the live wire even on machines whose fixed-work opening is always e4.
    fixture=folder/"scripted-native"
    fixture.write_text("#!"+sys.executable+"\n"+"""import json,sys
print("READY",flush=True)
with open(sys.argv[0]+"."+sys.argv[1],"w") as log:
    while line:=sys.stdin.readline():
        seq,ack,forced,bank,deadline,n=line.split()
        for _ in range(int(n)):sys.stdin.readline()
        print(ack,file=log,flush=True)
        move=["d2d4","c2c4","g1f3"][int(seq)-1]
        print(json.dumps(dict(seq=int(seq),choice=move)),flush=True)
""")
    fixture.chmod(0o700)
    ref=field.bank.matches.referee
    observed={}
    for mode,expected in (("off","c2c4"),("on","c1f4")):
        log=folder/(mode+"-scripted.jsonl")
        argv=field.jobs.actor(p,log,123,fixture)
        argv[argv.index(str(Path(field.jobs.player.__file__)))]=str(supervisor)
        argv.insert(1,"FOGITOS_BISHOP_SECOND="+mode)
        board=ref.FowBoard()
        bot=ref.Bot(argv,True,180,2,startup_timeout=45)
        try:
            bot.observe(ref.observation(board,True),0)
            for i,accepted in enumerate(("d2d4",expected,"g1f3")):
                move,_=bot.move(180.)
                assert move==accepted and move in {m.uci() for m in board.legal_moves}
                board.push_uci(move)
                if i<2:
                    bot.observe(ref.observation(board,True),2*i+1)
                    board.push_uci(("d7d5","g8f6")[i])
                    bot.observe(ref.observation(board,True),2*i+2)
            for role in ("candidate","standby"):
                acks=Path(str(fixture)+"."+role).read_text().splitlines()
                assert acks==["-","d2d4",expected]
            observed[mode]=expected
        finally:
            bot.close()
    return observed


def check(p, folder, supervisor, native, seed):
    ref=field.bank.matches.referee
    records={}
    for arm in ("frozen","off","on"):
        board=ref.FowBoard()
        log=folder/(arm+".jsonl")
        argv=field.jobs.actor(p,log,seed,native,rounds=12)
        if arm!="frozen":
            argv[argv.index(str(Path(field.jobs.player.__file__)))]=str(supervisor)
            argv.insert(1,"FOGITOS_BISHOP_SECOND="+arm)
        bot=ref.Bot(argv,True,180,2,startup_timeout=45)
        moves=[]
        try:
            bot.observe(ref.observation(board,True),0)
            for i in range(3):
                move,_=bot.move(180.)
                assert move in {m.uci() for m in board.legal_moves}
                moves.append(move)
                board.push_uci(move)
                if i<2:
                    bot.observe(ref.observation(board,True),2*i+1)
                    reply=("d7d5","g8f6")[i]
                    board.push_uci(reply)
                    bot.observe(ref.observation(board,True),2*i+2)
            end=time.monotonic()+3
            while (not log.exists() or len(log.read_bytes().splitlines())!=3) and time.monotonic()<end:
                time.sleep(.01)
            rows=[json.loads(row) for row in log.read_bytes().splitlines()]
        finally:
            bot.close()
        assert len(rows)==3 and [r["move"] for r in rows]==moves
        assert all(r["decisionSource"]=="search" for r in rows)
        if arm!="frozen":
            assert all("bishopNative" in r for r in rows[:2]) and "bishopNative" not in rows[2]
        records[arm]=rows
    for f,c in zip(records["frozen"],records["off"],strict=True):
        assert all(f[k]==c[k] for k in ("move","choice","strategy","positions","iterations","expansions","rootWorlds"))
    for off,on in zip(records["off"][:2],records["on"][:2],strict=True):
        assert off["bishopNative"]==on["bishopNative"] and off["bishopEligible"]==on["bishopEligible"]
    second=records["on"][1]
    assert second["move"]==("c1f4" if second["bishopEligible"] else second["bishopNative"])
    return dict(defaultParity=True,triggered=second["bishopEligible"],moves={k:[r["move"] for r in rs] for k,rs in records.items()})
