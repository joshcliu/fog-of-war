"""Independently audit commands, frozen archives, clocks, rosters and game scores."""
import gzip
import hashlib
import json
from pathlib import Path
import sys
from zipfile import ZipFile

ROOT=Path(__file__).resolve().parents[2]
PARENT="sketch5-v7-hidden-reply-field-2026-11-23-v1"
TARGET="sketch5-v7-pressure-gate-2026-11-22-v1"
def read(p):return json.loads(p.read_bytes())
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()

def verify(out,stages=("safety","match")):
    p=read(out/"protocol.json");receipt=read(out/"build.json");special="variantNames" in p
    assert p==read(ROOT/"benchmarks/plans"/(p["id"]+".json"))
    release=ROOT/"dist/fogitos-v7-tactical32.zip"
    assert sha(release)==receipt["parent"]==p["release"]
    pins=p["remoteHashes"]|p["hashes"]
    for path,h in pins.items():
        if path!=p["stockfish"] or (ROOT/path).exists():assert sha(ROOT/path)==h,path
    assert sha(out/"brain")==receipt["brain"]
    for name,h in receipt["sources"].items():assert sha(out/"sources"/name)==h
    with ZipFile(release) as z:
        for embedded,local in [("bin/brain",p["frozenExperiment"]+"/brain"),("bin/stockfish14",p["stockfish"]),
                *[(f"model/{i}.npz",p["frozenExperiment"]+f"/model/{i}.npz") for i in range(2)]]:
            assert hashlib.sha256(z.read(embedded)).hexdigest()==pins[local]
    summary={}
    for stage in stages:
        specs=read(out/(stage+"-roster.json"))
        assert len({s["id"] for s in specs})==len(specs)
        blocks={};points={};failures=[]
        for s in specs:
            d=out/stage/s["id"];r=read(d/"audited.json");setup=read(d/"receipt.json")
            assert all(r[k]==v for k,v in s.items())
            assert setup["clock"]==[180,2] and setup["opening"]==s["opening"]
            with gzip.open(d/"replay.json.gz","rt") as f:g=json.load(f)
            assert g["frames"][0]["clocks"]==[180,180] and g["frames"][0]["ply"]==0
            assert [fr["move"] for fr in g["frames"][1:5]]==s["opening"]
            v=s["variant"];focal=s["color"]
            block=s["seed"],s["opponent"],focal
            blocks.setdefault(block,{})[v]=(s["opening"],s["whiteSeed"],s["blackSeed"])
            for i,side in enumerate(("white","black")):
                argv=setup["commands"][i];ours=side==focal;rival=s["opponent"]
                mobility=ours and (v in ("mobility","combined") or special and v=="threat")
                threat=ours and v in ("threat","combined")
                assert ("FOGITOS_HIDDEN_REPLY=1" in argv)==threat
                assert ("FOGITOS_HIDDEN_MOBILITY=1" in argv)==mobility
                assert int(argv[argv.index("--seed")+1])==s[side+"Seed"]
                if not ours and rival in ("greedy","misty"):
                    assert "--brain" not in argv;continue
                assert ("FOW_TACTICAL32=tactical" in argv)==(ours or rival=="v7")
                brain=p["frozenExperiment"]+"/brain"
                if ours and v=="mobility":brain=f"results/{TARGET}/brain"
                if threat:brain=f"results/{PARENT}/brain" if special and v=="threat" else p["output"]+"/brain"
                if not ours and rival=="v6":brain=p["reserveBrain"]
                assert argv[argv.index("--brain")+1].endswith("/"+brain)
                assert argv[argv.index("--engine")+1].endswith("/"+p["stockfish"])
            pts=.5 if g["result"]=="1/2-1/2" else float((g["result"]=="1-0")==(focal=="white"))
            assert r["points"]==pts and g.get("failedSide")==r["forfeit"]
            if r["forfeit"]:failures.append(s["id"])
            group=points.setdefault(s["opponent"],{})
            group[v]=group.get(v,0)+pts
        assert all(set(z)==set(p["variants"]) and all(value==z["ordinary"] for value in z.values()) for z in blocks.values())
        official=read(out/(stage+"-summary.json"))
        assert set(official["forfeits"])==set(failures)
        for rival,x in points.items():assert official["panels"][rival]["points"]==x
        summary[stage]=dict(games=len(specs),matchedSeatOpponentBlocks=len(blocks),forfeits=failures)
    return dict(protocol=sha(out/"protocol.json"),parent=p["release"],binary=receipt["brain"],verified=summary)
if __name__=="__main__":
    print(json.dumps(verify(Path(sys.argv[1])),indent=2))
