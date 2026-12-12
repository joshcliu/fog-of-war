"""Compare the learned short-horizon forecast with exact immediate danger in two audited endings."""
import gzip
import hashlib
import json
from pathlib import Path
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.v6_exchange_coverage.study import private_packet
from benchmarks.v6_king_horizon.fit import OUT,save


def run():
    old=ROOT/"results/local-v6-opportunity-spread-2026-11-21-v1/terminal-exposures-all.json"
    archive=ROOT/"results/sketch5-v6-opportunity-spread-2026-11-21-v1/match"
    binary=OUT/"replay-probe"
    subprocess.run(["c++","-O3","-std=c++17","-I",OUT/"sources",Path(__file__).with_suffix(".cpp"),"-o",binary],check=True)
    rows=[]
    for earlier in json.loads(old.read_bytes())["cases"]:
        if earlier["status"]!="exact":continue
        frames=json.loads(gzip.decompress((archive/earlier["id"]/"replay.json.gz").read_bytes()))["frames"]
        packet=private_packet(frames,earlier["side"]=="white",earlier["ply"]+1)
        assert hashlib.sha256(packet.encode()).hexdigest()==earlier["inputSHA256"]
        output=subprocess.check_output([binary,earlier["side"]],text=True,input=packet,timeout=180)
        options={}
        for line in output.splitlines():
            move,n,i,loss,win=line.split()
            assert int(n)==earlier["boards"] and int(i)==earlier["moveCounts"][move]
            options[move]=dict(immediateLoss=int(i)/int(n),sixPlyLoss=float(loss),sixPlyWin=float(win))
        assert options.keys()==earlier["moveCounts"].keys()
        rows.append(dict(id=earlier["id"],played=earlier["chosen"],boards=earlier["boards"],options=options))
    save("private-ending-forecasts.json",rows)
    for row in rows:
        print(row["id"],row["played"],row["options"][row["played"]],min(row["options"],key=lambda m:row["options"][m]["sixPlyLoss"]))


if __name__=="__main__":
    with compute_slot("Audit six-ply forecasts across both exact private endings"):run()

