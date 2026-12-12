"""Freeze a post-training v11 spectator panel by seed pair before model inference."""
import argparse
import gzip
import hashlib
import json
import math
from pathlib import Path
import re

STUDY = "rc12c-overnight-belief-20261201-v1"
LEDGER = "fd437fc8692256f42328f1955bdb0f60a031001e7340c747e35a1b46b3642af2"
SPLIT = "438c269953a4004817e956b702ed91e7757be8802d7b5a383f91daaddc7cf48f"
PROTOCOL = "8600d296aafc855127b328bdba9460c2e9fda811dabc83057d14a8d5d7c2932a"
PANELS = {"v10-rc19": (128,3993000001,10), "v9-rc3": (64,3996000001,9)}
OBSERVER = "v11-rc12c"
COLORS = ("white", "black")
PAIRS = {"v10-rc19":8, "v9-rc3":6}
RULE = "v11-posterior-replay-20261203-v1"
BOARD = frozenset("-PNBRQKpnbrqk")
MOVE = re.compile(r"[a-h][1-8][a-h][1-8][nbrq]?")
START = "RNBQKBNRPPPPPPPP" + "-"*32 + "pppppppprnbqkbnr"


def sha(data):
    return hashlib.sha256(data).hexdigest()


def blob(path, expected):
    data = path.read_bytes()
    if sha(data) != expected:
        raise ValueError(("File digest mismatch", str(path)))
    return data


def read_game(study, row):
    panel, pair, color = row["panel"], row["pair"], row["color"]
    stem = f"stock-{pair:03}-{color}"
    rel = Path("field")/panel/"games"/(stem+".json.gz")
    g = json.loads(gzip.decompress(blob(study/rel,row["replaySHA256"])))
    other = "black" if color=="white" else "white"
    if (g[color],g[other],g["result"],g["reason"],g.get("failedSide"),g["timeControl"]) != (
            "stock",panel,row["result"],row["reason"],None,{"baseSeconds":180,"incrementSeconds":2}):
        raise ValueError(("Referee/ledger identity mismatch",rel))
    for seat, name, seed in ((color,OBSERVER,row["candidateSeed"]), (other,panel,row["opponentSeed"])):
        info = json.loads(g["privateDiagnostics"][seat].splitlines()[0])
        if (info["checkpoint"],info["seed"])!=("fogitos-"+name,seed):
            raise ValueError(("Seat startup provenance",rel,seat))
    # Whitelist frames; omit both agents' reasoning, settings and stderr from the corpus.
    frames = [{k:f[k] for k in ("ply","board","white","black","move","clocks")} for f in g["frames"]]
    if (len(frames),frames[0]["move"],frames[0]["board"],frames[0]["clocks"]) != (row["plies"]+1,None,START,[180.,180.]):
        raise ValueError(("Unexpected start or plies",rel))
    for i,f in enumerate(frames):
        board=f["board"]
        if f["ply"]!=i or len(board)!=64 or not set(board)<=BOARD or (i and not MOVE.fullmatch(f["move"])):
            raise ValueError(("Corrupt frame",rel,i))
        for seat in COLORS:
            pov=f[seat]
            if len(pov)!=64 or any(v!="?" and v!=p for v,p in zip(pov,board)):
                raise ValueError(("Invalid recorded private view",rel,i,seat))
        if len(f["clocks"])!=2 or not all(math.isfinite(x) and x>=0 for x in f["clocks"]):
            raise ValueError(("Invalid clock",rel,i))
    moves = [f["move"] for f in frames[1:]]
    game = dict(key=f"{STUDY}/{panel}/{stem}", studyObserver=color, panel=panel, pair=pair,
                candidateSeed=row["candidateSeed"], opponentSeed=row["opponentSeed"],
                replaySHA256=row["replaySHA256"], moves=moves, frames=frames, source="sketch5",
                players={color:{"name":"Fogitos","version":11}, other:{"name":"Fogitos","version":PANELS[panel][2]}},
                timeControl=g["timeControl"])
    meta = dict(key=game["key"], archivedId=g["id"], path=rel.as_posix(), panel=panel, pair=pair, observer=color,
                family=" ".join(moves[:8]), line=sha(" ".join(moves).encode()), replaySHA256=row["replaySHA256"])
    return game,meta


def pack(study, split_path, out):
    if study.name!=STUDY:
        raise ValueError("Unexpected source study")
    ledger = [json.loads(x) for x in blob(study/"field/verified.jsonl",LEDGER).splitlines()]
    prior = json.loads(blob(study/"protocol.json",PROTOCOL))
    if prior["id"]!=STUDY or prior["arms"]["stock"]!={} or prior["base"]!=OBSERVER:
        raise ValueError("Unexpected study protocol")
    frozen=json.loads(blob(split_path,SPLIT))["games"]
    prior_ids=set(frozen)
    prior_lines={r["line"] for r in frozen.values()}
    prior_families={r["family"] for r in frozen.values()}
    rows={}
    for r in ledger:
        if r["arm"]!="stock" or r["panel"] not in PANELS:
            continue
        panel,pair,color=r["panel"],r["pair"],r["color"]
        key=panel,pair,color
        _,first,_=PANELS[panel]
        if (key in rows or r["candidateSeed"]!=first+pair or r["opponentSeed"]!=first+pair+1000000
                or r["infra"] or r["failedSide"] is not None):
            raise ValueError(("Ambiguous or failed registered slot",key))
        rows[key]=r
    if set(rows)!={(p,i,c) for p,(count,_,_) in PANELS.items() for i in range(count) for c in COLORS}:
        raise ValueError("Source stock ledger incomplete")
    new_ids,new_lines,new_families=set(),set(),set()
    accepted, rejected, games=[],[],[]
    for panel,(count,_,_) in PANELS.items():
        ranking=sorted(range(count),key=lambda i:sha(f"{RULE}/{panel}/{i}".encode()))
        taken=0
        for pair in ranking:
            material=[read_game(study,rows[panel,pair,color]) for color in COLORS]
            meta=[m for _,m in material]
            ids={v for m in meta for v in (m["key"],m["archivedId"])}
            lines={m["line"] for m in meta}
            families={m["family"] for m in meta}
            reason=None
            if ids & prior_ids or lines & prior_lines:
                reason="frozen model split game ID or full move line"
            elif families & prior_families:
                reason="frozen model split eight-ply opening family"
            elif len(ids)!=4 or len(lines)!=2 or ids & new_ids or lines & new_lines:
                reason="repeat game ID or full move line in new panel"
            elif families & new_families:
                reason="repeat opening family across new seed pairs"
            if reason:
                rejected.append(dict(panel=panel,pair=pair,reason=reason))
                continue
            accepted.extend(meta)
            games.extend(g for g,_ in material)
            new_ids.update(ids)
            new_lines.update(lines)
            new_families.update(families)
            taken+=1
            if taken==PAIRS[panel]:
                break
        if taken!=PAIRS[panel]:
            raise ValueError(("Not enough unseen intact game pairs",panel,taken,rejected))
    out.mkdir(parents=True,exist_ok=False)
    archive=out/"games.jsonl.gz"
    with archive.open("xb") as dst, gzip.GzipFile(fileobj=dst,mode="wb",filename="",mtime=0) as compressed:
        for game in games:
            compressed.write((json.dumps(game,sort_keys=True,separators=(",",":"))+"\n").encode())
    manifest=dict(study="v11-posterior-replay-20261203-v2", selection=RULE, requiredPairs=PAIRS, selectionRule="Candidates ordered by sha256(study-rule/opponent/pair), separately by opponent; exact line and first eight UCI plies excluded across prior splits and across new pairs; retain both sibling seats together.",sourceStudy=STUDY, sourceLedgerSHA256=LEDGER,
                  sourceProtocolSHA256=PROTOCOL, sourceBaseSHA256=prior["candidateSHA256"],
                  sourceOpponentSHA256={k:prior["opponentHashes"][k] for k in PANELS},
                  modelSplitSHA256=SPLIT,sourceGames=len(rows),selectedGames=len(games),openingFamilies=len(new_families),
                  cluster="(panel,pair); eight matched role-swapped pairs versus v10, six versus v9",
                  archiveSHA256=sha(archive.read_bytes()), accepted=accepted,rejected=rejected)
    with (out/"manifest.json").open("x") as file:
        json.dump(manifest,file,indent=2)
        file.write("\n")
    print(json.dumps({k:manifest[k] for k in ("selectedGames","openingFamilies","sourceGames","archiveSHA256")}),flush=True)


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    for name in ("study","split","out"):
        cli.add_argument("--"+name,type=Path,required=True)
    args=cli.parse_args()
    pack(args.study,args.split,args.out)
