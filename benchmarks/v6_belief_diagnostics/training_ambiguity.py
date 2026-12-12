"""Count genuine ambiguities in simulated training histories, before inference."""
import argparse
from collections import Counter, defaultdict
import gzip
import hashlib
import json
from pathlib import Path
from benchmarks.v6_simulated_belief.data import ENEMY, canonical


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--plan",type=Path,required=True)
    parser.add_argument("--out",type=Path,required=True)
    args=parser.parse_args()
    plan=json.loads(args.plan.read_text())
    games=json.loads(Path(plan["manifest"]).read_text())["games"]
    histories=defaultdict(Counter)
    plies={}
    phase_counts=defaultdict(Counter)
    example_histories=defaultdict(Counter)
    example_moves={}
    for g in games:
        if g["split"]!="train":
            continue
        raw=Path(g["path"]).read_bytes()
        assert hashlib.sha256(raw).hexdigest()==g["sha256"]
        frames=json.loads(gzip.decompress(raw))["frames"]
        for seat in g["seats"]:
            white=seat=="white"
            offset=int(not white)
            prefix=hashlib.sha256(seat.encode())
            for ply,f in enumerate(frames[:-1]):
                if ply>plan["maxTrainPly"]+offset:
                    break
                prefix.update(f[seat].encode())
                if ply%2!=offset:
                    continue
                if ply>=8+offset and (ply-8-offset)%plan["trainEveryPlies"]==0:
                    key=prefix.digest()
                    histories[key][ENEMY[canonical(f["board"],white)].tobytes()]+=1
                    plies[key]=ply
                    stage="early" if ply<25 else "middle" if ply<65 else "late"
                    for tag in (stage,"all"):
                        phase_counts[tag]["positions"]+=1
                        phase_counts[tag]["unchangedView"]+=int(f[seat]==frames[ply-1][seat])
                    if seat=="black" and ply==9:
                        square=f["board"].index("K")
                        name=chr(97+square%8)+str(1+square//8)
                        example_histories[key][name]+=1
                        example_moves[key]=[frames[i]["move"] for i in range(2,ply+1,2)]
                prefix.update(frames[ply+1]["move"].encode())
    ambiguous=[key for key,boards in histories.items() if len(boards)>1]
    example=max((key for key,v in example_histories.items() if len(v)>1),
                key=lambda k:sum(example_histories[k].values()))
    review=dict(privateHistories=len(histories),ambiguous=len(ambiguous),
                decisionsAtAmbiguousHistories=sum(sum(histories[k].values()) for k in ambiguous),
                ambiguousAtOrAfterPly64=sum(plies[k]>=64 for k in ambiguous),
                phaseCounts=dict(phase_counts),
                largestPly9BlackExample=dict(ownMoves=example_moves[example],
                    historySha256=example.hex(),whiteKing=dict(example_histories[example])),
                note="Repeated trajectories and played policies affect frequencies. These counts describe the training archive.")
    args.out.write_text(json.dumps(review,indent=2)+"\n")


if __name__=="__main__":
    main()
