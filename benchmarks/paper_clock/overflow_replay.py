"""Replay only private inputs through the native belief update at the two historical exits."""
import gzip
import json
import subprocess


def check_capacity_replays(root, plan, binary, output, save):
    for case in plan["capacityReplays"]:
        with gzip.open(root / case["replay"], "rt") as handle:
            replay = json.load(handle)
        side = case["color"]
        assert replay["failedSide"] == side
        assert replay["privateDiagnostics"][side].strip() == "obscuro: Native belief: capacity"
        frames = replay["frames"]
        own_parity = 0 if side == "white" else 1
        assert frames[-1]["ply"] % 2 == own_parity
        transcript = [side]
        for ply, frame in enumerate(frames):
            transcript.append(frame[side])
            if ply % 2 == own_parity and ply + 1 < len(frames):
                transcript.append("move " + frames[ply + 1]["move"])
        inputs = "\n".join(transcript) + "\n"
        argv = [str(binary), "--mode", "reference", "--paper-v2", "--capacity", "4000000",
                "--seed", str(case["seed"]), "--probe", "overflow-replay"]
        before = subprocess.run(argv, input=inputs, capture_output=True, text=True, timeout=300)
        after = subprocess.run([*argv, "--overflow-sample", str(plan["overflowSample"])],
                               input=inputs, capture_output=True, text=True, timeout=300)
        strict = [json.loads(line) for line in before.stdout.splitlines()]
        sampled = [json.loads(line) for line in after.stdout.splitlines()]
        passed = (before.returncode == 1 and before.stderr.strip() == "obscuro: Native belief: capacity"
                  and after.returncode == 0 and len(strict) < len(frames) == len(sampled)
                  and sampled[:len(strict)] == strict and sampled[len(strict)]["overflowUpdates"] == 1
                  and sampled[len(strict)]["positions"] == plan["overflowSample"]
                  and all(0 < row["positions"] <= 4000000 for row in sampled))
        save(output / (replay["id"] + "-capacity-check.json"),
             dict(passed=passed, firstOverflowPly=len(strict), strict=strict, sampled=sampled,
                  strictStderr=before.stderr, sampledStderr=after.stderr))
        if not passed:
            raise RuntimeError("Private capacity replay failed: " + replay["id"])
