"""Qualify an isolated sighting-guided player, then play fresh games against three frozen bots."""
import argparse
from collections import Counter
from copy import copy
from datetime import datetime, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import random
import subprocess
import sys
from unittest.mock import patch
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/"vendor/mit-starter")]
import chess
from referee import FowBoard, position_key, observation, fow_moves, outcome
from benchmarks.compute_slot import compute_slot
from benchmarks.live_belief import matches
from benchmarks.live_belief.study import audited_result
from benchmarks.misty_goal_roster import match as roster
from benchmarks.misty_validation import audit as validation
from benchmarks.opponent_slip.native import replace
from benchmarks.persistent_opponent.package_repair import wire
from benchmarks.search_value_checkpoint import study as prior
from benchmarks.search_value_checkpoint.package import index
from benchmarks.submission_composition.study import read, save, sha, unpack

HERE = Path(__file__).resolve().parent
ID = "sketch5-sighting-recovery-player-2026-11-17-rc1"
ARCHIVE = "fogitos-sighting-recovery-rc1.zip"
NAME = "Fogitos Sighting Recovery RC1"
ADAPTER = "benchmarks/misty_deadline_contract/adapter.py"
POLICY = "benchmarks/misty_idle_budget/policy.py"
DESIGN = HERE/"live_sighting_recovery.json"
PROBE = HERE/"sighting_package_probe.py"
BINARY = "correctness/bin/history-recover"
native_idle = validation.audit_idle


def compose(plan, destination):
    base = ROOT/plan["archives"]["release"]
    with ZipFile(base) as old, ZipFile(destination, "x") as new:
        manifest = index(old)
        adapter = replace(old.read(ADAPTER).decode(), "            obs=self.history.accept(text)", """            obs=self.history.accept(text)
            if hasattr(self.enum, "record"):
                ours = self.history.ply > 0 and (self.history.ply % 2 == 1) == self.side
                self.enum.record(text, self.own.uci() if ours and self.own is not None else "-")""")
        policy = replace(old.read(POLICY).decode(), "        self.enum = IdleBudgetEnumerator(side, seed)", """        import os
        if os.environ.get("FOGITOS_DISABLE_SIGHTING_RECOVERY") == "1":
            self.enum = IdleBudgetEnumerator(side, seed)
        else:
            from sighting_player import SightingEnumerator
            self.enum = SightingEnumerator(side, seed)""")
        policy = replace(policy, "        self.enum.idle_report = None", """        self.enum.idle_report = None
        if hasattr(self.enum, "record"):
            self.enum.turn_start = start
            self.enum.game_clock = clock""")
        policy = replace(policy, "            return move, row", """            if hasattr(self.enum, "record") and not row.get("terminal"):
                row["mainCurrentWorlds"] = row["currentWorlds"]
                row["currentWorlds"] = self.enum.size
                row["fullHistoryRecovery"] = self.enum.recovery_report
            return move, row""")
        changes = {ADAPTER: adapter.encode(), POLICY: policy.encode(),
                   "launch.py": replace(old.read("launch.py").decode(), plan["labels"]["release"], NAME).encode(),
                   "sighting_player.py": (HERE/"sighting_player.py").read_bytes(),
                   BINARY: (ROOT/plan["kernel"]).read_bytes()}
        for name, data in changes.items():
            if name.endswith(".py"):
                compile(data, name, "exec")
            manifest["files"][name] = dict(sha256=sha256(data).hexdigest(), bytes=len(data))
        manifest.update(candidate=NAME, baseArchiveSha256=sha(base), experimental=True, arenaValidated=False)
        changes["package-manifest.json"] = (json.dumps(manifest, indent=2)+"\n").encode()
        for item in old.infolist():
            new.writestr(copy(item), changes.get(item.filename, old.read(item)))
        for name, template in ((BINARY, "runtime/stockfish"), ("sighting_player.py", "thp_policy.py")):
            item = copy(old.getinfo(template))
            item.filename = name
            new.writestr(item, changes[name])
    return sha(destination)


def starting_panel():
    board = FowBoard()
    return {chess.STARTING_FEN: (board, Counter({position_key(board): 1}))}


def verify_witnesses(report, parents, views, actions, white):
    result = {}
    for witness in report.get("witnesses", []):
        board, old_counts = parents[witness["root"]]
        board = board.copy(stack=False)
        counts = old_counts.copy()
        assert len(witness["moves"]) == len(actions)
        for ply, (uci, own) in enumerate(zip(witness["moves"], actions, strict=True)):
            assert outcome(board, counts) is None and observation(board, white) == views[ply]
            move = chess.Move.from_uci(uci)
            assert move in fow_moves(board) and (own == "-" or own == uci)
            board.push(move)
            counts[position_key(board)] += 1
        fen = board.fen(en_passant="fen", promoted=True)
        assert observation(board, white) == views[-1] and outcome(board, counts) is None
        assert witness["fen"] == fen and fen not in result
        result[fen] = board, counts
    return result


def build(plan, out):
    archive = out/ARCHIVE
    digest = compose(plan, archive)
    player = out/"sighting/package"
    unpack(archive, player, digest)
    assert sha(player/BINARY) == plan["remoteHashes"][plan["kernel"]]
    wires = {}
    for mode in ("release", "off", "on"):
        log = out/(mode+"-wire.jsonl")
        with patch.dict(os.environ, FOGITOS_DISABLE_SIGHTING_RECOVERY="1" if mode=="off" else "0"):
            wire(ROOT/plan["python"], out/"release/package" if mode=="release" else player, log, plan["wireSeed"])
        row, = map(json.loads, log.read_text().splitlines())
        assert ("fullHistoryRecovery" in row) == (mode=="on")
        wires[mode] = {k: row[k] for k in ("move","roots","source","digest")}
    assert wires["on"] == wires["off"] == wires["release"]
    summaries = []
    for i, source in enumerate(plan["caseFiles"]):
        cases = read(ROOT/source)
        private = [{k: c[k] for k in ("id","side","seed","clock","initial","future")} for c in cases]
        path = out/f"private-probes-{i}.json"
        save(path,private)
        run = subprocess.run([str(ROOT/plan["python"]),"-I","-S","-B",str(PROBE),str(player),str(path)],
                             check=True, capture_output=True, text=True, timeout=220)
        receipts = json.loads(run.stdout)
        save(out/f"probe-receipts-{i}.json", receipts)
        cold, follow = 0, 0
        for case, receipt in zip(cases, receipts, strict=True):
            assert case["id"] == receipt["id"]
            panel = starting_panel()
            for depth, (segment, report) in enumerate(zip([case["initial"], *case["future"]], receipt["steps"])):
                panel = verify_witnesses(report, panel, segment["views"], segment["own"], case["side"]=="white")
                if depth: follow += bool(panel)
                else: cold += bool(panel)
        assert cold and follow, (source,cold,follow)
        summaries.append(dict(cases=len(cases),cold=cold,follows=follow))
    receipt = dict(archive=digest, kernel=sha(player/BINARY), wires=wires, privateProbes=summaries)
    save(out/"qualification.json", receipt)
    return receipt


def audit_native_idle(row):
    recovery = row.get("fullHistoryRecovery")
    if recovery is None:
        return native_idle(row)
    assert row["mainCurrentWorlds"] == recovery["mainWorlds"]
    return native_idle(dict(row,currentWorlds=row["mainCurrentWorlds"],beliefSeconds=recovery["ordinaryBeliefSeconds"]))


def audit_game(replay, groups, game, specs, clock):
    with patch.object(validation,"audit_idle",audit_native_idle):
        audit = audited_result(replay, groups, game, specs, clock)
    panel = {}
    endpoint = None
    cold_attempts = 0
    frames = replay["frames"]
    side = game["color"]
    white = side == "white"
    for row in groups[0]:
        r = row["fullHistoryRecovery"]
        stop = row["ply"]
        if r["mode"] is None:
            assert not r["witnesses"] and row["currentWorlds"] == row["mainCurrentWorlds"]
            panel = {}
            continue
        assert row["mainCurrentWorlds"] == 0
        begin = r["fromPly"]
        if r["mode"] == "cold":
            assert begin == 0 and not cold_attempts
            cold_attempts += 1
            panel = starting_panel()
            assert r["allowedSeconds"] <= min(4.,row["inputClockSeconds"]/3)+.0001
        else:
            assert r["mode"] == "follow" and begin == endpoint and stop == begin+2 and panel
            assert r["allowedSeconds"] <= .5001
        assert r["startWorlds"] == len(panel)
        actions = [frames[t+1]["move"] if (t%2==0)==white else "-" for t in range(begin,stop)]
        panel = verify_witnesses(r, panel, [f[side] for f in frames[begin:stop+1]], actions, white)
        endpoint = stop
        assert len(panel) == r["published"] == row["currentWorlds"]
        if panel:
            assert row["snapshot"]["coverage"] == "full-history"
            assert set(row["roots"]) <= panel.keys()
    return audit


def activation(rows, arm):
    counts = Counter(decisions=len(rows))
    for row in rows:
        r = row.get("fullHistoryRecovery")
        assert (r is not None) == (arm=="sighting")
        if r is None: continue
        counts["emptyMain"] += row["mainCurrentWorlds"] == 0
        counts["coldAttempts"] += r["mode"] == "cold"
        counts["published"] += bool(r["witnesses"])
        counts["searchFromRecovered"] += bool(r["witnesses"] and row["source"] in ("search","search_checkpoint") and row["roots"])
        counts["emergencies"] += row["source"] == "emergency"
    return dict(counts)


def summarize(plan, rows):
    points = Counter()
    played = Counter()
    active = Counter()
    for g in rows:
        if g["stage"] == "population":
            op = g["opponent"]
            played[op] += 1
            points[op] += g["score"]
            a = read(ROOT/plan["output"]/"sighting"/g["id"]/"game/activation.json")
            active[op] += a["searchFromRecovered"] > 0
    assert played == {"frozen":24,"auxiliary":12,"misty-resolve":12}
    eligible = points["frozen"]>=15 and min(points[o] for o in ("auxiliary","misty-resolve"))>=6 and sum(active.values())>=3
    return dict(eligibleForConfirmation=eligible,normalGames=played,points=points,recoveredSearchGames=active)


def register():
    parent = read(ROOT/"benchmarks/plans/sketch5-residual-clock-origins-2026-11-17-v1.json")
    design = read(DESIGN)
    proof = read(HERE/"sighting_replication.json")
    qualified = ROOT/design["replication"]
    assert read(qualified)["bySplit"]["holdout"]["passed"]
    plan = {k:parent[k] for k in ("python","archives","rosterPlan","clocks","resources","maxGameSeconds","wallSeconds")}
    casefiles = [str((ROOT/proof["binary"]).parent.relative_to(ROOT)/"cases.json"),str(qualified.parent.relative_to(ROOT)/"cases.json")]
    pin = dict(parent["hashes"])
    for path in (DESIGN, HERE/"sighting_player.py", Path(__file__).resolve(), PROBE):
        pin[str(path.relative_to(ROOT))] = sha(path)
    remote = dict(parent["remoteHashes"])
    remote.update({n:sha(ROOT/n) for n in [*casefiles,design["replication"]]})
    remote[proof["binary"]] = proof["binarySha256"]
    games = []
    for stage, op, pairs, offset in (("safety","frozen",2,0),("population","frozen",12,100),
                                     ("population","misty-resolve",6,200),("population","auxiliary",6,300)):
        for n in range(pairs):
            seed = design["firstSeed"]+offset+n
            for color in ("white","black"):
                games.append(dict(id=f"{stage}-{op}-{seed}-{color}",stage=stage,seed=seed,color=color,opponent=op,arm="sighting"))
    random.Random(design["firstSeed"]).shuffle(games)
    plan.update(id=ID,output="results/"+ID,runner=str(Path(__file__).resolve().relative_to(ROOT)),design=design,
                registeredAt=datetime.now(timezone.utc).isoformat(),wireSeed=design["firstSeed"]-1,kernel=proof["binary"],
                labels=dict(sighting=NAME,release=parent["labels"]["release"]),games=games,caseFiles=casefiles,hashes=pin,remoteHashes=remote)
    with (ROOT/"benchmarks/plans"/(ID+".json")).open("x") as stream:
        json.dump(plan,stream,indent=2)
        stream.write("\n")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--register",action="store_true")
    p.add_argument("--plan",type=Path)
    p.add_argument("--game",type=int)
    args = p.parse_args()
    os.environ.update(OMP_NUM_THREADS="1",OPENBLAS_NUM_THREADS="1",MKL_NUM_THREADS="1",CUDA_VISIBLE_DEVICES="")
    if args.register:
        with compute_slot("seal Fogitos sighting recovery player"):
            register()
    else:
        plan = read(args.plan)
        if args.game is None:
            matches.run(plan,args.plan.resolve(),"sighting",ARCHIVE,build,lambda rows:summarize(plan,rows))
        else:
            with patch.object(roster,"closed_audit",audit_game), patch.object(prior,"activation",activation):
                prior.game(plan,args.game)

