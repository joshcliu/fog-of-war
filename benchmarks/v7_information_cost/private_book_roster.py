"""Seal actionable alternatives using only moves Fogitos proposed on complete private histories."""
from collections import Counter,defaultdict
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys

from benchmarks.v6_opponent_history import siblings
from benchmarks.v7_information_cost import contested,whole_belief,queen_location

base=contested.base
HERE=Path(__file__).resolve().parent
PLAN=base.read(HERE/"private-book-pilot.json")
OUT=base.ROOT/"results"/PLAN["id"]


class TooManyPaths(Exception):
    pass


class ExactOnly:
    @staticmethod
    def randrange(count):
        raise TooManyPaths(count)


def private_set(frames,side,ply):
    white=side=="white"
    obs=[f[side] for f in frames[:ply+1]]
    own={i:frames[i+1]["move"] for i in range(int(not white),ply,2)}
    try:
        paths=siblings.private_paths(obs,own,white,2048,ExactOnly())
    except TooManyPaths:
        return None
    sets=defaultdict(list)
    for path in paths:
        b,_,hist=siblings.path_record(path)
        sets[b.fen(en_passant="fen",promoted=True)].append(list(path))
    events=[]
    for i,v in enumerate(obs):
        events.append(v)
        if i in own:events.append("move "+own[i])
    audit=subprocess.run([OUT/"enumerate",side],input="\n".join(events)+"\n",text=True,capture_output=True,check=True)
    fens=audit.stdout.splitlines()
    assert len(fens)==len(set(fens)) and set(fens)==set(sets)
    return dict(views=obs,ownMoves=own,worlds=sets)


def enroll():
    selected=base.read(queen_location.CACHE)
    refs={r["id"]:r for r in selected["games"]}
    listing=base.read(queen_location.CACHE.with_name("selection.json"))
    pools=defaultdict(list)
    for g in listing:
        if g["id"] not in refs:continue
        side="white" if g["white"]=="Greek Gift" else "black"
        if g[side+"Version"]!=29:continue
        for actor in ("white","black"):
            pools["Greek Gift" if actor==side else "opponents",actor].append(g["id"])
    assert len(pools)==4
    seen_games=set(); keys=set()
    families={("e2e4","d7d5","e4d5","d8d5")}
    chosen=[];log=[]
    for j,((panel,side),candidates) in enumerate(sorted(pools.items())):
        ids=sorted(set(candidates),key=lambda i:sha256(f"private-action-book-1|{panel}|{side}|{i}".encode()).digest())
        for i,gid in enumerate(ids[:20]):
            ref=refs[gid];fp=base.ROOT/ref["path"]
            assert base.hash_file(fp)==ref["sha256"]
            full=base.read(fp)["frames"]
            family=tuple(f["move"] for f in full[1:5])
            rec=dict(game=gid,panel=panel,side=side)
            log.append(rec)
            if gid in seen_games or len(family)<4 or family in families:
                rec["status"]="duplicate family or game";continue
            frames=full[:12+int(side=="black")]
            seed=2695250000+100*j+i
            a,b=[contested.decisions(contested.REFERENCE,side,s,frames) for s in (seed,seed+500)]
            rec["status"]="no qualifying private disagreement";rec["near"]=[]
            for turn,(x,y) in enumerate(zip(a,b,strict=True),1):
                assert x["ply"]==y["ply"] and x["positions"]==y["positions"]
                if (turn<3 or x["choice"]==y["choice"] or "-" in (x["choice"],y["choice"]) or
                    x.get("samplerExpired") or y.get("samplerExpired") or
                    not 2<=x["positions"]<=8 or x["rootWorlds"]!=x["positions"] or y["rootWorlds"]!=y["positions"]):
                    continue
                ply=x["ply"]
                compatible=private_set(frames,side,ply)
                if compatible is None:
                    rec["near"].append([ply,"private path ceiling"]);continue
                worlds=compatible["worlds"]
                assert len(worlds)==x["positions"]
                key=sha256(json.dumps([side,compatible["views"],compatible["ownMoves"]],sort_keys=True).encode()).hexdigest()
                if key in keys or max(map(len,worlds.values()))>16:
                    rec["near"].append([ply,"duplicate private key or too many paths"]);continue
                keys.add(key);seen_games.add(gid);families.add(family)
                chosen.append(dict(index=len(chosen),key=key,game=gid,replaySha256=ref["sha256"],family=family,side=side,panel=panel,
                                   ply=ply,moves=[x["choice"],y["choice"]],seeds=[seed,seed+500],**compatible))
                rec["status"]="enrolled";break
            if rec["status"]=="enrolled":break
    base.save(OUT/"roster.json",dict(cases=chosen,considered=log,
              passed=len(chosen)>=3 and len({r["side"] for r in chosen})==2 and len({r["panel"] for r in chosen})==2))
    print([(c["side"],c["game"],c["moves"],len(c["worlds"])) for c in chosen])


def main():
    with base.compute_slot(PLAN["id"]):
        OUT.mkdir()
        base.save(OUT/"protocol.json",PLAN)
        old=whole_belief.OUT
        pins=base.read(old/"build.json")
        assert base.hash_file(old/"belief.cpp")==pins["source"]
        # The development enumerator chose White explicitly. Accept either side here.
        src=base.replace(whole_belief.NATIVE,"int main(){","int main(int argc,char** argv){if(argc!=2)return 2;")
        src=base.replace(src,"Pool pool(true,4000000);",'Pool pool(std::string(argv[1])=="white",4000000);')
        (OUT/"enumerate.cpp").write_text(src)
        subprocess.run(["c++","-std=c++17","-O3","-I",old,OUT/"enumerate.cpp","-o",OUT/"enumerate"],check=True)
        assert base.hash_file(contested.REFERENCE)==pins["native"] and base.hash_file(base.ENGINE)==pins["stockfish"]
        os.environ.update(FOW_TACTICAL32="tactical",FOW_STREAMED_SEARCH="0",FOW_PRIOR_MODEL=str(base.MODEL),
                          FOW_PRIOR_SCRIPT=str(contested.queen.refinement.PREVIOUS/"inference/benchmarks/v6_tactical_sampler/server.py"),
                          FOW_PRIOR_PYTHON=sys.executable,MKL_NUM_THREADS="1",OPENBLAS_NUM_THREADS="1",OMP_NUM_THREADS="1")
        base.save(OUT/"build.json",dict(model=pins["models"],release=contested.PLAN["base"],native=pins["native"],engine=pins["stockfish"],
                  enumerator=base.hash_file(OUT/"enumerate"),code=base.hash_file(Path(__file__)),protocol=base.hash_file(HERE/"private-book-pilot.json")))
        enroll()


if __name__=="__main__":main()
