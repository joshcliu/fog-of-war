"""Check the opt-in supervisor and action feedback on an actual two-turn private wire."""
from hashlib import sha256
import json
import os
from pathlib import Path
import sys
import time

from benchmarks.greek_gift_model.build_black_repertoire import build
from benchmarks.greek_gift_model.qualify_black_repertoire import DEST, ROOT, compute_slot, hash_file, read, save
from benchmarks.greek_gift_model.opening_book import OpeningBook
from benchmarks.v5_deadline_reserve import player
import referee

PARENT = ROOT/"results/local-v7-prepared-replies-2026-11-22-v1"
OUT = ROOT/"results/local-v7-black-repertoire-wire-2026-11-22-v1"


def play(directory, mode, synthetic):
    side = False
    metrics=directory/(mode+".jsonl")
    path=Path(player.__file__) if mode=="pristine" else directory/"book-player.py"
    argv=["env","FOGITOS_BLACK_REPERTOIRE="+mode,sys.executable,str(path),"--brain",str(PARENT/"pristine"),
          "--engine",str(ROOT/"reference/assets/stockfish14"),"--rounds","8","--seed","2472240000","--metrics",str(metrics)]
    bot=referee.Bot(argv,side,180,2)
    result=[]
    try:
        b=referee.FowBoard()
        bot.observe(referee.observation(b,side),0)
        for i,m in enumerate(("d2d4","a2a3")):
            b.push_uci(m)
            bot.observe(referee.observation(b,side),2*i+1)
            move,_=bot.move(180.)
            assert move in {m.uci() for m in referee.fow_moves(b)}
            if synthetic and i==0:
                assert move=="a7a6"
            b.push_uci(move)
            bot.observe(referee.observation(b,side),2*i+2)
            result.append(move)
        until=time.monotonic()+3
        while time.monotonic()<until and (not metrics.exists() or len(metrics.read_text().splitlines())<2):
            time.sleep(.005)
    finally:
        bot.close()
    rows=[json.loads(l) for l in metrics.read_text().splitlines()]
    assert len(rows)==2 and all(r["decisionSource"]=="search" and not r["empty"] and r["tacticalEnabled"] for r in rows)
    assert [r["move"] for r in rows]==result
    return rows


def main():
    assert read(DEST/"qualification.json")["qualifies"]
    OUT.mkdir(exist_ok=False)
    for sub in ("production","test-only"):
        (OUT/sub).mkdir()
    production = OUT/"production"
    build(production, DEST/"table.json")
    model=ROOT/"results/sketch5-v6-tactical-sampler-games-2026-11-21-v1/model"
    os.environ.update(FOW_TACTICAL32="tactical",FOW_STREAMED_SEARCH="0",FOW_PRIOR_MODEL=str(model),
                      FOW_PRIOR_SCRIPT=str(ROOT/"benchmarks/v6_tactical_sampler/server.py"),FOW_PRIOR_PYTHON=sys.executable,
                      OPENBLAS_NUM_THREADS="1",OMP_NUM_THREADS="1",MKL_NUM_THREADS="1")
    parent,dormant,active=(play(production, setting,False) for setting in ("pristine","off","on"))
    keys=("decision","move","positions","strategy","expansions","iterations","rootWorlds")
    fingerprint=lambda rows:[{k:r[k] for k in keys} for r in rows]
    assert fingerprint(parent)==fingerprint(dormant)
    test=OUT/"test-only"
    book=OpeningBook({},"black",0)
    b=referee.FowBoard()
    views=[referee.observation(b,False)]
    b.push_uci("d2d4")
    views.append(referee.observation(b,False))
    key=book.observe(views)
    book.commit("a7a6")
    b.push_uci("a7a6")
    views=[referee.observation(b,False)]
    b.push_uci("a2a3")
    views.append(referee.observation(b,False))
    second=book.observe(views)
    save(test/"fixture.json",{key:{"move":"a7a6","count":100,"total":100,"teams":5}})
    build(test,test/"fixture.json")
    forced=play(test, "on",True)
    assert forced[0]["move"]!=forced[0]["bookNative"] and forced[1]["openingKey"]==second
    save(OUT/"result.json",dict(binary=hash_file(PARENT/"pristine"), table=hash_file(DEST/"table.json"),
         supervisor=hash_file(production/"book-player.py"), module=hash_file(production/"black_repertoire.py"),
         unchangedParity=fingerprint(dormant),productionMoves=[r["move"] for r in active],
         testOnlyChanged=dict(turnOne=forced[0]["move"],ordinary=forced[0]["bookNative"],
                              nextLegal=forced[1]["move"],nextBoards=forced[1]["positions"],nextHistoryCorrect=True)))
    print(read(OUT/"result.json")["testOnlyChanged"])


if __name__=="__main__":
    with compute_slot("Verify dormant opening parity and accepted Black move feedback"):
        main()
