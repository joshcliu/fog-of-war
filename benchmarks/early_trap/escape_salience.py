"""Describe what an opponent actually sees and does when a sampled tactical attack is escapable."""
from collections import Counter, defaultdict
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/"vendor/mit-starter")]
from referee import fow_moves, outcome, position_key
from benchmarks.correction_returns.branch import position
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read, save
import json

def audit(p):
    dest = ROOT/p["output"]
    rows = read(dest/"rows.json")
    cases = []
    for c in p["cases"].values():
        b, reps, _, _ = position(p, c)
        attacker = b.turn
        action = next(m for m in fow_moves(b) if m.uci() == c["actions"][1])
        b.push(action)
        reps[position_key(b)] += 1
        if outcome(b, reps):
            continue
        replies = fow_moves(b)
        escapes, captures = set(), set()
        for reply in replies:
            takes_attacker = b.is_capture(reply) and reply.to_square == action.to_square
            b.push(reply)
            k = position_key(b)
            reps[k] += 1
            end = outcome(b, reps)
            reps[k] -= 1
            b.pop()
            if end is None or end[0] != ("1-0" if attacker else "0-1"):
                escapes.add(reply.uci())
                if takes_attacker:
                    captures.add(reply.uci())
        observed = []
        for r in rows:
            j = r["job"]
            if j["parent"] != c["index"] or j["action"] != 1:
                continue
            records = (dest/f"branch-{j['index']:04d}"/"moves.jsonl").read_text().splitlines()
            assert json.loads(records[0])["move"] == action.uci() and len(records)>=2
            played = json.loads(records[1])["move"]
            observed.append(dict(opponent=j["opponent"], repeat=j["repeat"], move=played,
                                 escaped=played in escapes, capturedAttacker=played in captures))
        assert len(observed) == 4
        cases.append(dict(parent=c["index"], attackingMove=action.uci(), legal=len(replies),
                          escapes=sorted(escapes), safeCaptures=sorted(captures), observed=observed))
    counts = defaultdict(Counter)
    for c in cases:
        if 0<len(c["escapes"])<c["legal"]:
            group = counts["safe_recapture_available" if c["safeCaptures"] else "no_safe_recapture"]
            group["positions"]+=1
            group["decisions"]+=len(c["observed"])
            group["safeRepliesChosen"]+=sum(r["escaped"] for r in c["observed"])
            group["attackerCaptured"]+=sum(r["capturedAttacker"] for r in c["observed"])
    save(dest/"escape-salience.json",dict(exploratory=True, counts=counts, positions=cases))
    print(dict(counts))

if __name__=="__main__":
    with compute_slot("inspect immediate replies to every branch attack"):
        audit(read(Path(sys.argv[1])))
