"""Separate uncertainties about the entire history from uncertainties about one opponent move."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path
from statistics import median
import json
import subprocess
import tempfile

from benchmarks.greek_gift_model.first_king_loss import grade_move
from benchmarks.greek_gift_model.hidden_reply_siblings import DATA, HERE, PANEL, ROOT, compute_slot, hash_file, read
from benchmarks.greek_gift_model.qualify_opening import save
from benchmarks.v7_compiled_view.study import release_belief
from referee import FowBoard, observation, position_key

DESIGN = HERE / "earlier_worlds_protocol.json"
DEST = PANEL / "earlier-worlds"


def prepare(panel, trace_dir, game, audit):
    gid, side = game["id"], game["side"]
    file = DATA / "replays" / (gid + ".json")
    log = ROOT / trace_dir / "histories" / gid / "native.jsonl"
    assert hash_file(file) == game["replay"] and hash_file(log) == game["source"]
    frames = read(file)["frames"]
    rows = [json.loads(line) for line in log.read_text().splitlines()]
    choices = {}
    for label in ("endpoint", "control"):
        if label in audit:
            choices[label] = audit[label]["ply"]
    eligible = []
    for index, row in enumerate(rows):
        ply = index*2 + int(side == "black")
        assert row["decision"] == index+1 and ply+1 < len(frames)
        if 7 <= index+1 <= 40 and row["decisionSource"] == "search" and row["move"] != frames[ply+1]["move"]:
            key = f"earlier-worlds-v1|{panel}|{gid}|{ply}".encode()
            eligible.append((sha256(key).digest(), ply))
    if eligible:
        choices["unselected"] = min(eligible)[1]
    selected, requests = {}, {}
    for role, ply in choices.items():
        i = ply//2
        historical, native = frames[ply+1]["move"], rows[i]["move"]
        if role != "unselected":
            assert (historical,native) == (audit[role]["historical"], audit[role]["v7"])
        prefix = rows[:i+1]
        item = dict(ply=ply, historical=historical, native=native, loggedBoards=rows[i]["positions"])
        if any(r.get("overflowUpdates",0) for r in prefix):
            item["excluded"] = "previous compression"
        elif max(max(r.get("positions",0),r.get("beliefPeak",0)) for r in prefix) > 250000:
            item["excluded"] = "logged peak above cap"
        else:
            requests[ply] = (historical,native)
        selected[role] = item
    packets = []
    if requests:
        last = max(requests)
        for ply, frame in enumerate(frames[:last+1]):
            packets.append("view " + frame[side])
            if ply in requests:
                packets.append("query " + str(ply) + " " + " ".join(requests[ply]))
            if ply < last and (ply % 2 == 0) == (side == "white"):
                packets.append("move " + frames[ply+1]["move"])
    return (dict(panel=panel, id=gid, side=side, replay=game["replay"], trace=game["source"],
                 difference=game["panel"]["search"]["difference"], cases=selected), packets)


def reconstruct(task, binary):
    game, packets = task
    if not packets:
        return game
    data = "\n".join(packets)+"\n"
    game["privateInputSha256"] = sha256(data.encode()).hexdigest()
    run = subprocess.run([binary, game["side"]], input=data, text=True, capture_output=True, check=False)
    cap_hit = run.returncode == 2 and run.stderr.strip() == "capacity"
    if run.returncode and not cap_hit:
        raise RuntimeError((game["id"],run.returncode,run.stderr))
    replies = {}
    for line in run.stdout.splitlines():
        ply, boards, neither, hist, native, both = map(int,line.split())
        assert boards > 0 and boards == neither+hist+native+both and ply not in replies
        replies[ply] = dict(boards=boards, neither=neither, historicalOnly=hist, v7Only=native, both=both)
    for case in game["cases"].values():
        if "excluded" in case:
            continue
        if case["ply"] not in replies:
            assert cap_hit
            case["excluded"] = "actual capacity exceeded"
        elif case["loggedBoards"] != replies[case["ply"]]["boards"]:
            case["excluded"] = "native count mismatch"
            case["reconstructedBoards"] = replies[case["ply"]]["boards"]
        else:
            case["private"] = replies[case["ply"]]
    return game


def label(game):
    raw = read(DATA / "replays" / (game["id"] + ".json"))
    side = game["side"]
    result = raw["result"]
    assert result in ("1-0","0-1","1/2-1/2")
    points = 0.5 if result == "1/2-1/2" else float((result=="1-0") == (side=="white"))
    game.update(historicalGamePoints=points, reason=raw["reason"])
    board = FowBoard()
    counts = Counter({position_key(board):1})
    frames = raw["frames"]
    for ply, frame in enumerate(frames[:-1]):
        for role, case in game["cases"].items():
            if case["ply"] != ply:
                continue
            view = frame[side]
            assert view == observation(board, side=="white") and frames[ply+1]["move"] == case["historical"]
            verdict = [grade_move(board, board.parse_uci(case[k]), view, counts)["end"] for k in ("historical","native")]
            realized = int(verdict[1]=="loss") - int(verdict[0]=="loss")
            if role == "endpoint":
                assert realized == game["difference"]
                if realized < 0:
                    assert points == 0
            case.update(outcomes=verdict, actualRiskDifference=realized)
        board.push(board.parse_uci(frames[ply+1]["move"]))
        counts[position_key(board)] += 1


def summarize(games, role, sign=None):
    group = [(g,g["cases"][role]) for g in games if role in g["cases"] and
             (sign is None or g["difference"] == sign)]
    available = [(g,c) for g,c in group if "private" in c]
    votes = [(c["private"]["v7Only"] - c["private"]["historicalOnly"])/c["private"]["boards"]
             for _,c in available]
    prefer_hist = [(g,c) for (g,c),v in zip(available,votes) if v>0]
    return dict(total=len(group), available=len(available),
                excluded=dict(Counter(c["excluded"] for _,c in group if "excluded" in c)),
                historicalLower=sum(v>0 for v in votes), tied=votes.count(0),
                v7Lower=sum(v<0 for v in votes), medianHistoricalRiskReduction=median(votes) if votes else None,
                savesIfLowerRisk=sum(c["actualRiskDifference"]==1 for _,c in prefer_hist),
                harmsIfLowerRisk=sum(c["actualRiskDifference"]==-1 for _,c in prefer_hist),
                actualHistoricalWinsWithLowerRisk=sum(g["historicalGamePoints"]==1 for g,_ in prefer_hist),
                historicalPointsInAllCases=sum(g["historicalGamePoints"] for g,_ in group))


def main():
    prior = read(PANEL / "hidden-reply-siblings.json")
    paths = read(HERE / "private_scouting_protocol.json")["panels"]
    tasks = []
    for panel, directory in paths.items():
        previous = {case["id"]:case for case in prior["panels"][panel]["cases"]}
        for g in read(PANEL / (panel.split()[0]+"-games.json"))["games"]:
            tasks.append(prepare(panel,directory,g,previous.get(g["id"],{})))
    DEST.mkdir(exist_ok=True)
    plan = read(ROOT / "benchmarks/v7_compiled_view/protocol.json")
    with tempfile.TemporaryDirectory() as folder:
        work = Path(folder)
        belief = release_belief(plan)
        assert sha256(belief).hexdigest() == plan["beliefSha256"]
        (work/"belief.cpp").write_bytes(belief)
        binary = work/"exact"
        source = HERE/"earlier_worlds.cpp"
        subprocess.run(["c++","-std=c++17","-O3","-I",work,source,"-o",binary],check=True)
        with ThreadPoolExecutor(max_workers=4) as pool:
            private = list(pool.map(lambda task: reconstruct(task, binary), tasks))
    save(DEST/"private.json",private)
    labeled = read(DEST/"private.json")
    for game in labeled:
        label(game)
    save(DEST/"labeled.json",labeled)
    summary = {}
    passed = []
    for i,panel in enumerate(paths):
        group = [g for g in labeled if g["panel"]==panel]
        endpoint = summarize(group,"endpoint",1)
        passed.append(endpoint["available"] >= (4,8)[i] and endpoint["historicalLower"]*2 > endpoint["available"]
                      and endpoint["actualHistoricalWinsWithLowerRisk"] > 0)
        summary[panel] = dict(expertAvoids=endpoint, v7Avoids=summarize(group,"endpoint",-1),
                              previousControls=summarize(group,"control"), unselected=summarize(group,"unselected"),
                              unselectedOverlap=sum(any(k in g["cases"] and g["cases"][k]["ply"]==g["cases"]["unselected"]["ply"]
                                                       for k in ("control","endpoint")) for g in group if "unselected" in g["cases"]))
    report = dict(panels=summary, qualifies=all(passed), protocol=hash_file(DESIGN),
                  python=hash_file(Path(__file__)), native=hash_file(source), release=plan["archiveSha256"],
                  belief=plan["beliefSha256"], private=hash_file(DEST/"private.json"), labeled=hash_file(DEST/"labeled.json"))
    save(DEST/"result.json",report)
    print(json.dumps(report))


if __name__ == "__main__":
    with compute_slot("Enumerate earlier privately compatible positions for the v30 two-seat comparison"):
        main()
