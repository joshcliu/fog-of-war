"""Show scores for the November 23 v7 experiments, including queued grids."""
import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "results"
STUDIES = {
    "sketch5-v7-earned-search-400-2026-11-23-v1": ("Spending belief-update savings", 400),
    "sketch5-v7-origin-search-300-2026-11-23-v1": ("Fresh versus carried move values", 300),
    "sketch5-v7-geometry-preview-200-2026-11-23-v1": ("Geometry preview", 200),
    "sketch5-v7-fresh-root-grid-2026-11-23-v1": ("Fresh-board grid", 144),
    "sketch5-v7-refine-reply-grid-2026-11-23-v1": ("Refinement vs. deeper replies", 400),
    "sketch5-v7-fresh128-confirm-400-2026-11-23-v1": ("128 fresh boards confirmation", 400),
    "sketch5-v7-search-combo-500-2026-11-23-v1": ("Refinement and reply combinations", 500),
    "sketch5-v7-fresh128-growth-150-2026-11-23-v1": ("128 fresh boards with continued expansion", 150),
    "sketch5-v7-reply-allocation-300-2026-11-23-v1": ("Reply disagreement at equal time", 300),
}


def read(path):
    return json.loads(path.read_bytes()) if path.exists() else {}


def read_ledger(study):
    path = RESULTS / study / "match-closed.jsonl"
    rows, errors, ids = [], 0, set()
    if path.exists():
        for entry in path.read_bytes().splitlines(keepends=True):
            if not entry.endswith(b"\n"):  # Writer may still be appending the last line.
                break
            item = json.loads(entry)
            if not item["ok"]:
                errors += 1
                continue
            row = item["row"]
            if row["id"] in ids:
                raise ValueError(f"Duplicate game in {study}: {row['id']}")
            ids.add(row["id"])
            rows.append(row)
    return rows, errors


def setting(row):
    if "earnedMethod" in row:
        return row["earnedMethod"]
    if "originMethod" in row:
        return row["originMethod"]
    if "allocation" in row:
        return row["allocation"]
    if "growth" in row:
        return "fresh 128 / " + row["growth"]
    if "freshFloor" in row:
        return f"fresh {row['freshFloor']}"
    if row.get("method") == "combo":
        return f"reply 2s + refine {(row['extraMs']-2000)/1000:g}s"
    if "method" in row:
        return f"{row['method']} +{row['extraMs']/1000:g}s"
    return row["arm"]


def score(rows):
    outcomes = Counter(r["points"] for r in rows)
    points = sum(r["points"] for r in rows)
    blocks = defaultdict(dict)
    for r in rows:
        seats = blocks[setting(r), r["opponent"], r["seed"]]
        if r["color"] in seats:
            raise ValueError(f"Repeated color in opening pair: {r['id']}")
        seats[r["color"]] = r["points"]
    pairs = [v for v in blocks.values() if set(v) == {"black","white"}]
    pair_pts = sum(sum(v.values()) for v in pairs)
    return (f"{points:g} pts | {outcomes[1]}W {outcomes[.5]}D {outcomes[0]}L | "
            f"{sum(bool(r['forfeit']) for r in rows)} forfeits | "
            f"both colors finished: {pair_pts:g}/{2*len(pairs)} pts ({len(pairs)} pairs)")


def remote(*args):
    # Use the repo's existing authenticated connection and incremental result fetch.
    result = subprocess.run([sys.executable, str(ROOT/"scripts/remote_compute.py"), *args],
                            cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
    if result.returncode:
        print(result.stderr.rstrip(), file=sys.stderr)
        result.check_returncode()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cached", action="store_true", help="Read the last local copy without connecting.")
    args = parser.parse_args()
    online = not args.cached
    failed = False
    if online:
        try:
            remote("status")
        except subprocess.CalledProcessError:
            print("Sketch5 status unavailable. Showing cached results.", file=sys.stderr)
            online = False
            failed = True
    status = read(RESULTS/"remote-status.json")
    jobs = {r["id"]:r for r in status.get("jobs",[])}
    print(f"{'Live' if online else 'Cached'} Sketch5 status as of {status.get('checkedAt','unknown')}")
    for study, (name, total) in STUDIES.items():
        job = jobs.get(study, {})
        queue = read(RESULTS/"local-dispatch"/study/"state.json")
        state = job.get("status") or queue.get("status") or "unverified"
        rows, errors = read_ledger(study)
        if online and job and (len(rows) < total or not (RESULTS/study/"result.json").exists()):
            try:
                remote("fetch","--fetch-study",study)
                rows, errors = read_ledger(study)
            except subprocess.CalledProcessError:
                state += " (scores cached; fetch unavailable)"
                failed = True
        print(f"{name}: {state} | {len(rows)}/{total} games")
        if rows:
            print("  "+score(rows))
            groups = defaultdict(list)
            for row in rows:
                groups[setting(row)].append(row)
            if "freshFloor" in rows[0] or "method" in rows[0]:
                for arm, games in sorted(groups.items()):
                    print(f"  {arm}: {len(games)} games | {score(games)}")
        if errors:
            print(f"  {errors} worker errors recorded separately from scored games")
    forks = "sketch5-v7-origin-forks-96-2026-11-23-v3"
    out = RESULTS / forks
    queue = read(RESULTS/"local-dispatch"/forks/"state.json")
    job = jobs.get(forks, {})
    state = job.get("status") or queue.get("status") or "unverified"
    if online and job and not (out/"result.json").exists():
        try:
            remote("fetch","--fetch-study",forks)
        except subprocess.CalledProcessError:
            failed = True
            state += " (cached)"
    result = read(out/"result.json")
    if result.get("points"):
        points = result["points"]
        print(f"Changed-move forks: {state} | matched continuations, cutoff leader {points['native']:g}/48, final move {points['expert']:g}/48")
    else:
        ledger = out/"forks-closed.jsonl"
        closed = sum(1 for line in ledger.read_bytes().splitlines(keepends=True)
                     if line.endswith(b"\n") and json.loads(line).get("ok")) if ledger.exists() else 0
        print(f"Changed-move forks: {result.get('status') or state} | {closed}/24 starting positions audited")
    earned_forks = "sketch5-v7-earned-forks-208-2026-11-23-v1"
    out = RESULTS / earned_forks
    job = jobs.get(earned_forks, {})
    queue = read(RESULTS/"local-dispatch"/earned_forks/"state.json")
    state = job.get("status") or queue.get("status") or "unverified"
    if online and job and not (out/"result.json").exists():
        try:
            remote("fetch", "--fetch-study", earned_forks)
        except subprocess.CalledProcessError:
            failed = True
            state += " (cached)"
    result = read(out/"result.json")
    if result.get("status") == "complete":
        totals = result["allStreams"]
        print(f"Directed-search decision forks: {state} | {result['games']} games | "
              f"original {totals['original']:g}/{totals['pairs']}, changed {totals['changed']:g}/{totals['pairs']}")
    else:
        pairs = sum(1 for p in (out/"forks").glob("*/pair-*.json") if p.stat().st_size)
        print(f"Directed-search decision forks: {result.get('status') or state} | {pairs}/104 terminal pairs")
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
