"""Pin the two additional styles and validate their logging contracts before replication."""
import gzip
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

from benchmarks.greek_gift_model.prepare_defense import ROOT, compute_slot, hash_file, read, save
from benchmarks.v7_opening_clocks.field_replication import baseline_text, canonical_aux
from benchmarks.v7_opening_clocks.phase_profile import clocks

HERE=Path(__file__).parent
DESIGN=HERE/"field_replication_protocol.json"


def contracts(previous, instrumented):
    source=ROOT/"vendor/mit-starter/baseline.py"
    games=turns=0
    parity=[]
    with TemporaryDirectory() as tmp:
        base=Path(tmp)
        launcher=base/"baseline.py"
        launcher.write_text(instrumented)
        for folder in sorted((previous/"match").glob("auxiliary-*")):
            spec=read(folder/"spec.json")
            side="white" if spec["color"]=="black" else "black"
            with gzip.open(folder/"replay.json.gz","rt") as f:
                game=json.load(f)
            with gzip.open(folder/(side+".jsonl.gz"),"rt") as f:
                rows=[canonical_aux(json.loads(l)) for l in f]
            observed=clocks(game,side)
            assert len(observed)-1<=len(rows)<=len(observed)
            for move,row in zip(observed,rows):
                assert move["move"]==row["move"] and abs(move["bank"]-row["bank"])<.0001
            games+=1;turns+=len(rows)
            if any(t["side"]==side for t in parity):
                continue
            seat=int(side=="black")
            wire=["fow",side[0]+" 180 2"]
            for ply,frame in enumerate(game["frames"][:16]):
                wire.append(frame[side])
                if ply%2==seat:
                    wire.append(str(frame["clocks"][seat]))
            log=base/(side+".jsonl")
            env=dict(os.environ,OPENING_BASELINE_LOG=str(log),PYTHONPATH=str(source.parent))
            def reply(program):
                return subprocess.run([sys.executable,"-Bu",str(program),"--seed","14791"],input="\n".join(wire)+"\n",
                                      text=True,env=env,capture_output=True,check=True,timeout=15).stdout.splitlines()
            old,new=reply(source),reply(launcher)
            assert old==new and new[0]=="ready" and len(new)==9
            logged=[json.loads(line) for line in log.read_text().splitlines()]
            assert [r["move"] for r in logged]==[r.removeprefix("move ") for r in old[1:]]
            assert [r["bank"] for r in logged]==[f["clocks"][seat] for f in game["frames"][seat:16:2]]
            parity.append(dict(side=side, decisions=len(logged), game=game["id"]))
    assert len(parity)==2 and games>0
    return dict(auxiliaryGames=games, auxiliaryReceipts=turns, baseline=parity)


def main():
    design=read(DESIGN)
    base=ROOT/"benchmarks/plans"/(design["primaryStudy"]+".json")
    p=read(base)
    p.update(design,output="results/"+design["id"])
    previous=ROOT/design["populationSource"]
    rival_plan=read(previous)
    aux=rival_plan["opponents"]["auxiliary"]
    p["auxiliarySpec"]=aux
    p["remoteHashes"].update(aux["runtimePins"])
    assert p["remoteHashes"][aux["binary"]]==aux["binarySha256"]
    p["remoteHashes"][str(previous.relative_to(ROOT))]=hash_file(previous)
    p["remoteHashes"][aux["sourceProtocol"]]=aux["sourceProtocolSha256"]
    p["remoteHashes"][aux["identity"]]=aux["identitySha256"]
    for name in ("benchmarks/v7_opening_clocks/field_replication.py","benchmarks/v7_opening_clocks/register_field_replication.py",
                 "benchmarks/v7_opening_clocks/recount_bank.py","benchmarks/misty_validation/contracts.py",
                 "vendor/mit-starter/baseline.py",str(DESIGN.relative_to(ROOT)),str(base.relative_to(ROOT))):
        p["hashes"][name]=hash_file(ROOT/name)
    text=baseline_text();p["baselineWithMetrics"]=sha256(text.encode()).hexdigest()
    dest=ROOT/"benchmarks/plans"/(design["id"]+".json")
    for old in dest.parent.glob("*.json"):
        if old!=dest:
            raw=old.read_text()
            assert all(str(p[k]) not in raw for k in ("firstSeed","probeSeed","safetySeed"))
    receipt=ROOT/"results/local-v7-clock-field-contracts-2026-11-22-v1.json"
    data=contracts(previous.parent,text)
    data.update(pinnedStarter=hash_file(ROOT/"vendor/mit-starter/baseline.py"),instrumentedStarter=p["baselineWithMetrics"],
                auxiliary=aux["binarySha256"],historicalProtocol=hash_file(previous))
    if receipt.exists():
        assert read(receipt)==data
    else:
        save(receipt,data)
    p["hashes"][str(receipt.relative_to(ROOT))]=hash_file(receipt)
    if dest.exists():
        assert read(dest)==p
    else:
        save(dest,p)
    print(json.dumps(data,indent=2))
    print(dest)


if __name__=="__main__":
    with compute_slot("Verify old opponent traces and exact starter behavior before field replication"):
        main()
