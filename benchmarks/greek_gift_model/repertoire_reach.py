"""Recover the legal paths into every portable table key before inspecting game outcomes."""
from collections import Counter, defaultdict
import gzip
import json

from benchmarks.greek_gift_model.collect_month import OUT as MONTH
from benchmarks.greek_gift_model.opening_book import OpeningBook
from benchmarks.greek_gift_model.qualify_black_repertoire import DEST
from benchmarks.greek_gift_model.prepare_defense import ROOT, OUT, compute_slot, hash_file, read, save
from benchmarks.v7_opening_clocks.field_profiles import ARCHIVE as FIELD
from benchmarks.v7_opening_clocks.phase_profile import MATCH
from referee import FowBoard, fow_moves, observation


def private_keys(game):
    frames = game["frames"]
    book = OpeningBook({}, "black", 0)
    for ply in range(1, min(12,len(frames)-1),2):
        key = book.observe([f["black"] for f in frames[ply-1:ply+1]])
        move = frames[ply+1]["move"]
        yield key, move
        book.commit(move)


def observed_file(row):
    path=ROOT/row["path"]
    assert hash_file(path)==row["sha256"]
    game=read(path)
    assert game["id"]==row["id"]
    return game


def main():
    board=FowBoard()
    first_views={}
    visible=observation(board,False)
    for m in fow_moves(board):
        child=board.copy(stack=False)
        child.push(m)
        key=OpeningBook({},"black",0).observe([visible,observation(child,False)])
        first_views[m.uci()]=key
    table=read(DEST/"table.json")
    assert len(set(first_views.values()))==1 and len(first_views)==20
    universal=next(iter(first_views.values()))
    parent=read(OUT/"month/book.json")[universal]
    paths={}
    field=defaultdict(Counter)
    greek=defaultdict(Counter)
    training={25,27,28,29}
    metadata = {r["id"]:r for r in read(MONTH/"selection.json")}
    for ref in read(MONTH/"manifest.json")["games"]:
        seat = metadata[ref["id"]]
        if seat["black"] != "Greek Gift" or seat["blackVersion"] not in training|{30}:
            continue
        game=observed_file(ref)
        assert game["black"] == seat["black"] and game["blackVersion"] == seat["blackVersion"]
        series = []
        for key,move in private_keys(game):
            if not series:
                assert key==universal
                greek[game["blackVersion"]][move]+=1
            if key in table and game["blackVersion"] in training:
                chain=tuple(series)
                assert chain==paths.setdefault(key,chain)
            series.append(move)
    assert set(paths)==set(table)
    reachable=Counter(line[0] if line else "turn-one" for line in paths.values())
    versions={t["name"]:t["activeVersion"] for t in read(FIELD/"plan.json")["teams"]}
    for ref in read(FIELD/"manifest.json")["games"]:
        game=observed_file(ref)
        if game["timeControl"]!={"baseSeconds":180,"incrementSeconds":2} or len(game["frames"])<3:
            continue
        assert game["blackVersion"]==versions[game["black"]]
        field[game["black"]][game["frames"][2]["move"]]+=1
    native=Counter()
    for spec in read(MATCH/"match-roster.json"):
        if spec["color"]=="black":
            with gzip.open(MATCH/"match"/spec["id"]/"replay.json.gz","rt") as f:
                game=json.load(f)
            native[game["frames"][2]["move"]]+=1
    save(DEST/"reach.json",dict(universalKey=universal, legalFirstWhiteMoves=sorted(first_views),
        portableRoot=table.get(universal),trainingRoot=parent, eligibleKeysByFirstAction=reachable,
        fieldOpeners=field, greekOpeners=greek, nativeVsV6Openers=native))
    print("Root",parent,"Eligible after",dict(reachable),"v7",dict(native),"v30",dict(greek[30]))
    print("Most common first move by team:",dict(Counter(counts.most_common(1)[0][0] for counts in field.values())))


if __name__=="__main__":
    with compute_slot("Locate every expert opening decision in the actual Black private tree"):
        main()
