"""Compile qualified two-observation forecasts for the native player."""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

from benchmarks.v7_opening_clocks import branch_forecast as learned


def histories(frames, side):
    stream = side
    for ply, frame in enumerate(frames[:16]):
        stream += frame[side]
        if ply%2 != int(side=="black") or ply+1 >= len(frames):
            continue
        move = frames[ply+1]["move"]
        stream += "/" + move + "/"
        turn = ply//2+1
        if turn in (2,4,6,8):
            yield (side,turn,move), frame[side], stream


def view_key(action, view):
    return "V|" + "|".join(map(str,(*action,view)))


def proposal(model, keys):
    _, selected, _, enabled = model.predict(keys)
    return selected[0] if enabled else "!"


def compile_table(dest):
    public = learned.DATA
    design = learned.read(learned.OUTPUT/"result.json")
    assert design["advance"] and design["code"]==sha256(Path(learned.__file__).read_bytes()).hexdigest()
    model=learned.Forecast()
    inputs={}

    def add(game,side,failed):
        for (keys,label),(action,view,raw) in zip(learned.examples(game["frames"],side,failed),histories(game["frames"],side),strict=True):
            if label is None:
                continue
            assert keys[2]==(*action,sha256(raw.encode()).hexdigest())
            record=(view,raw)
            assert inputs.setdefault(keys[2],record)==record
            for table,key in zip(model.rows,keys):
                table[key][label]+=1

    roster={r["id"]:r for r in learned.read(public/"selection.json")}
    for ref in learned.read(public/"manifest.json")["games"]:
        m=roster[ref["id"]]
        side="white" if m["white"]=="Greek Gift" else "black"
        if m[side+"Version"] not in (25,27,28,29):
            continue
        data=(learned.ROOT/ref["path"]).read_bytes()
        assert sha256(data).hexdigest()==ref["sha256"]
        g=json.loads(data)
        for color in ("white","black"):
            add(g,color,bool(g.get("failedSide") or g["reason"] in ("Time forfeit","Bot stopped responding")))
    source=dict(design["training"]["native"])
    for s,g,digest in learned.linux_games(learned.TRAIN,"tactical"):
        assert source.pop(g["id"])==digest
        add(g,s["color"],g.get("failedSide"))
    assert not source
    output={}
    for key in model.rows[1]:
        action=key[:3]
        forecast=proposal(model,[action,key,()])
        if forecast!="!":
            output[view_key(action,key[-1])]=forecast
    for key,(view,raw) in inputs.items():
        action=key[:3]
        forecast=proposal(model,[action,(*action,view),key])
        if forecast!=output.get(view_key(action,view),"!"):
            output["H|"+raw]=forecast
    file=dest/"branches.tsv"
    with file.open("x") as f:
        for k,v in sorted(output.items()):
            print(k,v,sep="\t",file=f)
    with file.open() as f:
        loaded=dict(line.rstrip("\n").split("\t") for line in f)
    assert loaded==output
    frozen={g["id"]:g for g in learned.read(learned.OUTPUT/"games.json")}
    verified=0
    for s,g,digest in learned.linux_games(learned.TEST,"off"):
        record=frozen.pop(g["id"])
        assert record["digest"]==digest
        rows={r["turn"]:r for r in record["rows"]}
        for action,view,raw in histories(g["frames"],s["color"]):
            if action[1] not in rows:
                continue
            r=rows.pop(action[1])
            value=loaded.get("H|"+raw,loaded.get(view_key(action,view),"!"))
            assert value==(r["combinedTop"][0] if r["enabled"] else "!") and r["action"]==action[2]
            verified+=1
        assert not rows
    assert not frozen and verified==573
    learned.save(dest/"table-audit.json",dict(entries=len(loaded),byType=Counter(k[:1] for k in loaded),
                 validationDecisions=verified,sha256=sha256(file.read_bytes()).hexdigest(),
                 qualifyingForecast=sha256((learned.OUTPUT/"result.json").read_bytes()).hexdigest()))
    return loaded


EXPORT = learned.ROOT / "results/local-v7-native-forecast-table-2026-11-22-v1"

if __name__ == "__main__":
    with learned.compute_slot(EXPORT.name):
        EXPORT.mkdir(exist_ok=False)
        compile_table(EXPORT)
