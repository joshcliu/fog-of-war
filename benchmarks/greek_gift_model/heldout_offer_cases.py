"""Enroll private histories for the opening capture forecast, without reading game outcomes."""
from collections import Counter, defaultdict
from hashlib import sha256
from pathlib import Path
import subprocess

import chess
from benchmarks.greek_gift_model.hidden_reply_siblings import DATA, HERE, PANEL, ROOT, compute_slot, hash_file, read
from benchmarks.greek_gift_model.qualify_opening import save
from benchmarks.public_policy.private_stream import Stream
from benchmarks.v7_compiled_view.study import release_belief
from referee import FowBoard, fow_moves, observation, outcome, position_key

DESIGN = HERE/"heldout_offer_protocol.json"
OUT = ROOT/"results"/read(DESIGN)["id"]


def rank(key):
    return sha256(("heldout-offer-v1|"+key).encode()).hexdigest()


def observer_packet(frames, side):
    actor = int(side=="black")
    stream = Stream(side)
    views, moves, eligible = [], {}, {}
    for i, f in enumerate(frames):
        view = f[side]
        views.append(view)
        own = stream.observe(view, f["clocks"][actor])
        if own is None:
            continue
        if i >= 8:
            offered = []
            for uci in own["legal"]:
                square = chess.parse_square(uci[2:4])
                piece = view[square]
                if piece in ("nbrq" if actor==0 else "NBRQ") and frames[i-1][side][square] != piece:
                    offered.append(uci)
            if offered:
                eligible[i] = offered
        if i+1 < len(frames):
            moves[i] = frames[i+1]["move"]
            stream.record(moves[i])
    return views, moves, eligible


def hypothetical(path, side, views, clocks):
    board = FowBoard()
    counts = Counter({position_key(board):1})
    other = side=="black"
    name = "white" if other else "black"
    stream = Stream(name)
    pending, turns = [], []
    for i, action in enumerate(path):
        assert views[i] == observation(board, not other)
        opp_view = observation(board, other)
        pending.append(opp_view)
        bank = clocks[i][int(not other)]
        feature = stream.observe(opp_view,bank)
        legal = {m.uci():m for m in fow_moves(board)}
        if board.turn == other:
            assert set(feature["legal"]) == set(legal)
            turns.append(dict(views=pending, action=action, legal=sorted(legal), clock=bank))
            pending = []
            stream.record(action)
        board.push(legal[action])
        counts[position_key(board)] += 1
        if outcome(board,counts) is not None:
            return None
    assert observation(board, not other)==views[len(path)] and board.turn!=other and not pending
    return dict(fen=board.fen(en_passant="fen",promoted=True), placement=board.board_fen(), turns=turns)


def choose_position(binary, gid, side, frames, stats):
    views, moves, eligible = observer_packet(frames,side)
    if not eligible:
        stats["noNewCapture"] += 1
        return
    queries = [f"{moves.get(i-1, '-')} {views[i]} {int(i in eligible)}" for i in range(1,max(eligible)+1)]
    result = subprocess.run([binary,side],input="\n".join(queries)+"\n",text=True,capture_output=True,check=True)
    paths, sizes = defaultdict(list), {}
    for line in result.stdout.splitlines():
        tag, idx, *data = line.split()
        i = int(idx)
        if tag == "size":
            sizes[i] = int(data[0])
        else:
            assert tag=="path" and i in eligible and len(data)==i
            paths[i].append(data)
    assert all(len(rows)==sizes[i] for i,rows in paths.items())
    stats["overflowGames"] += int(4097 in sizes.values())
    clocks=[f["clocks"] for f in frames]
    for i in sorted(paths,key=lambda k:rank(f"{gid}|{k}")):
        hs = [r for path in paths[i] if (r:=hypothetical(path,side,views,clocks)) is not None]
        if 2 <= len({r["placement"] for r in hs}) <= 12:
            return dict(ply=i, side=side, offered=eligible[i], histories=hs, sizes=sizes)
    stats["noBoundedAmbiguity"] += 1


def main():
    OUT.mkdir(exist_ok=False)
    prior = read(PANEL/"Greek-games.json")["games"]
    exclude = {g["id"] for g in prior}
    manifest = {r["id"]:r for r in read(DATA/"manifest.json")["games"]}
    def opening(frames):
        return " ".join(f["move"] for f in frames[1:9])
    blocked = {opening(read(ROOT/manifest[g]["path"])["frames"]) for g in exclude}
    build = OUT/"build"
    build.mkdir()
    release = read(ROOT/"benchmarks/v7_compiled_view/protocol.json")
    belief = release_belief(release)
    assert sha256(belief).hexdigest()==release["beliefSha256"]
    (build/"belief.cpp").write_bytes(belief)
    binary=build/"enumerate"
    subprocess.run(["c++","-std=c++17","-O3","-I",build,HERE/"offer_paths.cpp","-o",binary],check=True)
    candidates = defaultdict(list)
    for s in read(DATA/"selection.json"):
        greek = "white" if s["white"]=="Greek Gift" else "black"
        other = "black" if greek=="white" else "white"
        if s[greek+"Version"]==30 and s[other]!="Farsight" and s["id"] not in exclude:
            for panel,side in (("Greek Gift",other),("Other teams",greek)):
                candidates[panel,side].append((s["id"],s[other]))
    orders = {k:iter(sorted(v,key=lambda item:rank(item[0]))) for k,v in candidates.items()}
    enrolled, used, counts, teams, stats = [], set(), Counter(), Counter(), Counter()
    for _ in range(8):
        for (panel, side), options in sorted(orders.items()):
            for gid, team in options:
                if gid in used or teams[panel,side,team]>=2:
                    continue
                source = ROOT/manifest[gid]["path"]
                assert hash_file(source)==manifest[gid]["sha256"]
                data = read(source)
                frames = data["frames"][:21]
                line = opening(frames)
                if len(frames)<9 or line in blocked or data["timeControl"]!={"baseSeconds":180,"incrementSeconds":2}:
                    continue
                case = choose_position(binary,gid,side,frames,stats)
                if case:
                    enrolled.append(dict(**case, id=gid, panel=panel, team=team, opening=line,
                                         file=manifest[gid]["path"], sha=manifest[gid]["sha256"]))
                    used.add(gid)
                    blocked.add(line)
                    teams[panel,side,team]+=1
                    counts[panel+"/"+side]+=1
                    break
    save(OUT/"cases.json",dict(cases=enrolled,counts=dict(counts), exclusions=dict(stats), protocol=hash_file(DESIGN),
                              source=hash_file(Path(__file__)),kernel=hash_file(HERE/"offer_paths.cpp"),
                              binary=hash_file(binary),frozenBelief=release["beliefSha256"]))
    print(dict(counts),dict(stats),flush=True)


if __name__=="__main__":
    with compute_slot("Enroll independent opening capture offers from defender histories"):
        main()
