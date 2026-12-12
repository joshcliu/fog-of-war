#!/usr/bin/env python3
"""Run the registered one-update posterior counterfactual from the sealed replay pack."""
import argparse
import concurrent.futures
import gzip
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import zipfile

EXPERIMENT=Path(__file__).resolve().parent
HERE=EXPERIMENT.parent
sys.path.insert(0,str(HERE))
import torch
from anchored import AnchoredNetwork,self_check
from grade import grade_game,summarize
from runtime import TURNS,Policy,private_events,private_replay



def sha(p):
    h=hashlib.sha256()
    with p.open("rb") as f:
        for b in iter(lambda:f.read(1<<20),b""):
            h.update(b)
    return h.hexdigest()


def inputs(args,p):
    for file,expected in [(args.archive,p["v11_zip"]),(args.model,p["model_weights"]),(args.model_result,p["prior_result"])]:
        if sha(file)!=expected:
            raise ValueError("Unexpected model or archive digest: "+str(file))
    for name,digest in p["model_sources"].items():
        if sha(args.training_src/name)!=digest:
            raise ValueError("Frozen model source mismatch "+name)
    if not json.loads(args.model_result.read_text())["eligible_for_posterior_replay"]:
        raise ValueError("Original model did not pass")
    manifest=json.loads(args.manifest.read_text())
    if (manifest["sourceLedgerSHA256"]!=p["field_ledger"] or manifest["modelSplitSHA256"]!=p["model_split"] or
        manifest["archiveSHA256"]!=sha(args.games) or manifest["selectedGames"]!=28 or manifest["study"]!=p["cohort_protocol"] or
        manifest["selection"]!="v11-posterior-replay-20261203-v1" or manifest["requiredPairs"]!={"v10-rc19":8,"v9-rc3":6}):
        raise ValueError("Unrecognized source roster")
    with zipfile.ZipFile(args.archive) as z:
        for n in z.namelist():
            if n.endswith("/") or not (n.startswith("native/") or n in {"model/policy.bin","model/book.bin","bin/stockfish14"}):
                continue
            if sha(args.release/n)!=hashlib.sha256(z.read(n)).hexdigest():
                raise ValueError("Unfrozen native release: "+n)
    with gzip.open(args.games,"rt") as f:
        games=[json.loads(line) for line in f]
    expected={(m["key"],m["replaySHA256"],m["panel"],m["pair"],m["observer"]) for m in manifest["accepted"]}
    actual={(g["key"],g["replaySHA256"],g["panel"],g["pair"],g["studyObserver"]) for g in games}
    if len(games)!=28 or len(actual)!=28 or actual!=expected:
        raise ValueError("Packed cases do not match manifest")
    groups={}
    for g in games:
        group=groups.setdefault(g["panel"],{}).setdefault(g["pair"],set())
        group.add(g["studyObserver"])
    if ({k:len(v) for k,v in groups.items()}!={"v10-rc19":8,"v9-rc3":6} or
        any(c!={"white","black"} for panel in groups.values() for c in panel.values())):
        raise ValueError("Incomplete registered color pairs")
    return games


def events_for(g,upto):
    side=g["studyObserver"]
    idx=int(side=="black")
    only_ours={i:m for i,m in enumerate(g["moves"]) if i%2==idx}
    private=[(f[side],f["clocks"][idx]) for f in g["frames"]]
    return private_events(private,only_ours,side,g["key"],upto)


def run(args):
    p=json.loads((EXPERIMENT/"protocol.json").read_text())
    if sha(HERE/"protocol.json")!=p["cohort_protocol_sha256"]:
        raise ValueError("Unexpected v2 registered protocol")
    self_check()
    games=inputs(args,p)
    out=args.out.resolve()
    out.mkdir(parents=True,exist_ok=False)
    (out/"predictions").mkdir()
    manifest={"sources":{str(f.relative_to(HERE)):sha(f) for folder in (HERE,EXPERIMENT) for f in folder.iterdir() if f.suffix in {".cpp",".py",".hpp",".json"}},
              "pack":sha(args.games),"pack_manifest":sha(args.manifest),"model":sha(args.model),"cpu_affinity":sorted(os.sched_getaffinity(0)),
              "workers":args.workers,"python":sys.version,"torch":torch.__version__,"seed_blocks":14}
    shutil.copyfile(EXPERIMENT/"protocol.json",out/"protocol.json")
    (out/"inputs.json").write_text(json.dumps(manifest,indent=2))
    subprocess.run([sys.executable,str(HERE/"build_native.py"),str(args.release.resolve()),str(out/"native")],check=True)
    exe=out/"native/replay"; release=args.release.resolve()
    (out/"binary_sha256.txt").write_text(sha(exe)+"\n")
    sys.path.insert(0,str(args.training_src.resolve()))
    from train import HistoryPolicy
    import corpus
    torch.set_num_threads(1);torch.set_num_interop_threads(1)
    torch.manual_seed(2026120301)
    identity_net=AnchoredNetwork(HistoryPolicy().eval())
    identity=Policy(identity_net,corpus,True)
    # Choose by locked order only; require an observable intervention before efficacy.
    checks=[]
    for game in games:
        check=private_replay(exe,release,game["studyObserver"],game["candidateSeed"],events_for(game,6),identity)
        seen=0
        for r in check["samples"]:
            if r["stats"]["identicalParents"]!=r["stats"]["rescored"] or r["stock"]!=r["learned"]:
                raise RuntimeError("End-to-end zero residual changed the stock root distribution")
            seen+=r["stats"]["identicalParents"]
        checks.append({"game":game["key"],"identical":seen,"updates":len(check["samples"])})
        if seen:break
    else:
        raise RuntimeError("No active model invocation in preflight")
    (out/"preflight.json").write_text(json.dumps({"zero_residual":checks,"adapter_metrics":identity_net.telemetry,"passed":True},indent=2))
    print("passed native/CPU zero-correction preflight",checks,flush=True)
    net=HistoryPolicy().eval()
    net.load_state_dict(torch.load(args.model,map_location="cpu",weights_only=True)["weights"])
    anchored=AnchoredNetwork(net)
    scorer=Policy(anchored,corpus,False)
    def replay(g):
        events=events_for(g,max(TURNS))
        pred=private_replay(exe,release,g["studyObserver"],g["candidateSeed"],events,scorer)
        # Freeze both complete root sets to disk BEFORE the independent truth join.
        dest=out/"predictions"/(g["panel"]+"-"+str(g["pair"])+"-"+g["studyObserver"]+".json.gz")
        pack={"key":g["key"],"source_replay":g["replaySHA256"],**pred}
        with dest.open("xb") as raw,gzip.GzipFile(fileobj=raw,mode="wb",mtime=0,filename="") as f:
            f.write(json.dumps(pack,separators=(",",":"),allow_nan=False).encode())
        return g,sha(dest),grade_game(exe,g,pred)
    rows=[];controls=[]
    # Thread execution overlaps only independent real-game workers; all inference is CPU.
    pool=concurrent.futures.ThreadPoolExecutor(max_workers=args.workers)
    waiting=[]
    try:
        # Bound admission to the leased workers so a failed integrity check
        # cannot silently consume the rest of the panel.
        pending=iter(games)
        for _ in range(args.workers):
            waiting.append(pool.submit(replay,next(pending)))
        while waiting:
            g,digest,graded=waiting.pop(0).result()
            rows.extend(graded)
            controls.append({k:g[k] for k in ("key","panel","pair","studyObserver")})
            with (out/"ledger.jsonl").open("a") as f:
                print(json.dumps({"game":g["key"],"panel":g["panel"],"pair":g["pair"],"color":g["studyObserver"],
                                  "prediction_sha256":digest,"reached":len(graded),"measurements":graded},allow_nan=False),file=f)
            print("games",len(controls),"/",len(games),"decisions",len(rows),"available",sum(r["available"] for r in rows),flush=True)
            nxt=next(pending,None)
            if nxt is not None: waiting.append(pool.submit(replay,nxt))
    finally:
        pool.shutdown(wait=True,cancel_futures=True)
    report=summarize(rows,controls)
    report.update(study=p["id"],model=p["model_weights"],adapter=anchored.telemetry,classification="paired one-update diagnostic")
    (out/"result.json").write_text(json.dumps(report,indent=2,allow_nan=False))
    print("posterior replay complete",report["counts"],"gate",report["qualify_for_recursive_replay"],flush=True)


if __name__=="__main__":
    ap=argparse.ArgumentParser(description=__doc__)
    for name in ("release","archive","model","model-result","training-src","games","manifest","out"):
        ap.add_argument("--"+name,type=Path,required=True)
    ap.add_argument("--workers",type=int,choices=(1,2),default=1)
    run(ap.parse_args())
