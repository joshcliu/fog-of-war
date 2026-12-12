"""Census of quiet tactical opportunities, followed by a private two-action search."""
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
from pathlib import Path
import shutil
import subprocess
import sys
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/"vendor/mit-starter")]
import referee
from benchmarks.paper_clock.study import save, sha
from benchmarks.rc1_defense_hazard.study import read_game, opening
from benchmarks.rc1_repertoire.routes import material

def read(path):
    return json.loads(path.read_bytes())

def stable(*fields):
    return sha256("/".join(map(str,fields)).encode()).hexdigest()

def select(p):
    manifest = read(ROOT/p["manifest"])
    teams = [row["id"] for row in read(ROOT/p["ranking"])["players"][:5]]
    assert manifest["bothTop20"]
    sources = manifest["games"]
    seen, rows = set(), []
    ids = set()
    # Round-robin stops the first team from exhausting all shared openings.
    pools = {}
    for team in teams:
        for side in ("white","black"):
            eligible = [r for r in sources if r[side+"PlayerId"]==team]
            pools[team,side] = iter(sorted(eligible,key=lambda r:stable(p["id"],team,side,r["id"])))
    for _ in range(24):
        for (team,side),games in pools.items():
            for r in games:
                if r["id"] in ids:continue
                g=read_game(ROOT/r["path"]);key=opening(g)
                if key in seen or len(key.split())<8 or g["timeControl"]!={"baseSeconds":180,"incrementSeconds":2}:continue
                assert sha(ROOT/r["path"])==r["sha256"] and g[side+"PlayerId"]==team
                rows.append(dict(id=r["id"],side=side,panel="public",team=g[side],version=g[side+"Version"],
                                 path=r["path"],sha=r["sha256"],opening=key))
                seen.add(key);ids.add(r["id"]);break
    for name in p["linux"]:
        games=sorted((ROOT/"results"/name/"match").glob("*-reserve/spec.json"))
        assert len(games)==72
        for f in games:
            spec=read(f);replay=f.parent/"replay.json.gz"
            rows.append(dict(id=spec["id"],side=spec["color"],seed=spec["seed"],panel=name,team="RC1",version="RC1",
                             path=str(replay.relative_to(ROOT)),sha=sha(replay),opening=opening(read_game(replay))))
    return rows

def census(row, exe):
    g=read_game(ROOT/row["path"]); frames=g["frames"]; side=row["side"]
    b=referee.FowBoard();positions=[]
    for ply,frame in enumerate(frames[:64]):
        if ply:b.push_uci(frame["move"])
        if ply<8 or ply+1>=len(frames) or b.turn!=(side=="white") or b.halfmove_clock>5:continue
        assert referee.observation(b,b.turn)==frame[side]
        positions.append((ply,b.fen(en_passant="fen",promoted=True)))
    raw=subprocess.run([exe,"census"],input="".join(f+"\n" for _,f in positions),text=True,capture_output=True,check=True)
    records=[]
    for (ply,fen),line in zip(positions,raw.stdout.splitlines(),strict=True):
        label,*moves=line.split();assert label in ("immediate","searched")
        played=frames[ply+1]["move"]
        # Do not use any of these physical columns in private planning.
        delta={h:(1 if side=="black" else -1)*(material(frames[ply+h])-material(frames[ply]))
               for h in (4,8) if ply+h<len(frames)}
        records.append(dict(ply=ply,immediate=label=="immediate",moves=sorted(moves),played=played,materialChange=delta))
    return dict(**row,turns=records)

def private_roster(rows,p):
    pool=[(g,e) for g in rows if g["panel"]!="public" for e in g["turns"]
          if e["ply"]<=40 and not e["immediate"] and e["played"] not in e["moves"]]
    key=lambda v:stable(p["id"],v[0]["id"],v[1]["ply"])
    ordered=sorted(pool,key=key);used=set();selected=[]
    def pick(group,r,tag):
        g,e=r;used.add(g["seed"])
        group.append(dict(**{k:v for k,v in g.items() if k!="turns"},ply=e["ply"],tag=tag))
    targets=[]
    for r in ordered:
        if r[0]["seed"] not in used and r[1]["moves"]:
            pick(targets,r,"miss")
            if len(targets)==18:break
    controls=[r for r in ordered if not r[1]["moves"]]
    for c in targets:
        eligible=[r for r in controls if r[0]["seed"] not in used]
        if not eligible:break
        r=min(eligible,key=lambda r:(abs(r[1]["ply"]-c["ply"]),key(r)))
        pick(selected,r,"control")
    return targets+selected

def plan(case,exe,out):
    frames=read_game(ROOT/case["path"])["frames"];side=case["side"];ply=case["ply"]
    stream=[]
    for i,frame in enumerate(frames[:ply+1]):
        stream.append("view "+frame[side])
        if i%2==int(side=="black") and i<ply:stream.append("move "+frames[i+1]["move"])
    # The packet contains no hidden enemy moves, material balances or physical labels.
    folder=out/"private"/(case["id"]+"-"+str(ply));folder.mkdir(parents=True)
    data="\n".join(stream)+"\n";(folder/"input.txt").write_text(data)
    seed=int(stable("draw",case["id"],ply)[:16],16)
    try:
        result=subprocess.run([exe,"private",side,str(seed)],input=data,text=True,capture_output=True,timeout=35)
    except subprocess.TimeoutExpired:
        receipt=dict(censored="runtime")
    else:
        if result.returncode==2 and result.stderr.strip() in ("capacity","deadline","empty"):
            receipt=dict(censored=result.stderr.strip())
        else:
            result.check_returncode()
            header,*lines=result.stdout.splitlines()
            full,sample,instant,covered,choice=header.split()
            policy=dict(line.split() for line in lines)
            assert len(policy)==len(lines) and all(len(k)==128 for k in policy)
            receipt=dict(positions=int(full),draw=int(sample),immediate=int(instant),covered=int(covered),choice=choice,policy=policy)
    receipt.update(inputHash=sha(folder/"input.txt"),seed=seed)
    save(folder/"sealed.json",receipt)
    return folder

def run(path):
    p=read(path);out=ROOT/"results"/p["id"];out.mkdir(exist_ok=False);shutil.copyfile(path,out/"protocol.json")
    assert sha(ROOT/p["release"])==p["releaseDigest"]
    with ZipFile(ROOT/p["release"]) as z:
        for f in ("belief.cpp","runtime.hpp","fog_evaluator.hpp"):
            z.extract("native/"+f,out)
    src=Path(__file__).with_name("probe.cpp");exe=out/"probe"
    subprocess.run(["c++","-O3","-std=c++17","-pthread","-I",out/"native",src,"-o",exe],check=True)
    roster=select(p);save(out/"roster.json",roster)
    save(out/"build.json",dict(worker=sha(exe),source=sha(src),driver=sha(Path(__file__)),protocol=sha(path),release=sha(ROOT/p["release"]),ranking=sha(ROOT/p["ranking"]),manifest=sha(ROOT/p["manifest"])))
    with ThreadPoolExecutor(4) as workers:
        rows=list(workers.map(lambda r:census(r,exe),roster))
        save(out/"census.json",rows)
        selected=private_roster(rows,p);save(out/"private-selection.json",selected)
        folders=list(workers.map(lambda r:plan(r,exe,out),selected))
    panels=defaultdict(Counter)
    for r in rows:
        s=panels[r["panel"]];s["games"]+=1;s["turns"]+=len(r["turns"])
        for turn in r["turns"]:
            s["immediate"]+=turn["immediate"]
            s["setup"]+=bool(turn["moves"])
            s["converted"]+=turn["played"] in turn["moves"]
    save(out/"sealed-manifest.json",dict(sealed=[{"path":str(f.relative_to(out)),"digest":sha(f/"sealed.json")} for f in folders],panels=panels))
    print(json.dumps(panels),flush=True)

if __name__=="__main__":run(Path(sys.argv[1]))
