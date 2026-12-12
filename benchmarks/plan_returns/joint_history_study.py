"""Train and score four complete private-history move policies with shared spatial features."""
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import argparse
import json
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]
import chess
import numpy as np
import torch
from torch.nn import functional as F
from referee import FowBoard, fow_moves, observation
from benchmarks.branch_iteration.population_advantage_fit import DEFENDERS, examples
from benchmarks.compute_slot import compute_slot
from benchmarks.plan_returns.filter_fit import frames
from benchmarks.submission_composition.study import read, save, sha
from research.full_menu_player import private_view
from research.joint_history_player import JointPlayer, PrivateHistory

PLAN = ROOT / "benchmarks/plans/joint-history-advantage-2026-11-16-v1.json"


def public_rows(spec):
    index, row = spec
    white = index % 2 == 0
    side = "white" if white else "black"
    history = PrivateHistory(white)
    board = FowBoard()
    stream = frames(row)
    opening = tuple(f["move"] for f in stream[1:9])
    rows = []
    for ply, frame in enumerate(stream[:-1][:109]):
        text = frame[side]
        assert observation(board, white) == text
        history.observe(text)
        move = chess.Move.from_uci(stream[ply + 1]["move"])
        if board.turn == white:
            if ply >= 8 and (ply // 2 - index // 2) % 6 == 0:
                legal = sorted(history.tracker.legal_moves(), key=lambda m: m.uci())
                assert set(legal) == set(fow_moves(board)) and move in legal
                x = history.encode(legal)
                truth = private_view(frame["board"], white)
                hidden = np.where(truth >= 8, truth.astype(int) - 7, 0)
                hidden[x[0][0] != 0] = -100
                rows.append((x, legal.index(move), hidden, row["group"]))
            history.record_move(move)
        board.push(move)
    return opening, rows


def branch_input(plan, case):
    origin = ROOT / plan["discovery"] / case["id"]
    private = read(origin / (case["side"] + "-private.json"))
    prefix = read(origin / "prefix.json")
    white = case["side"] == "white"
    history = PrivateHistory(white)
    verifier = FowBoard()
    assert len(prefix) == case["ply"] == len(private["observations"]) - 1
    assert private["side"] == case["side"]
    expected = {str(i): action["move"] for i, action in enumerate(prefix) if (i % 2 == 0) == white}
    assert expected == private["ownMoves"]
    for i, text in enumerate(private["observations"]):
        assert text == observation(verifier, white)
        history.observe(text)
        if str(i) in private["ownMoves"]:
            history.record_move(chess.Move.from_uci(private["ownMoves"][str(i)]))
        if i < len(prefix):
            verifier.push_uci(prefix[i]["move"])
    assert verifier.turn == white and set(history.tracker.legal_moves()) == set(fow_moves(verifier))
    moves = [chess.Move.from_uci(a) for a in case["actions"]]
    assert set(moves) <= set(history.tracker.legal_moves())
    return dict(x=history.encode(moves), moves=case["actions"], side=case["side"], id=case["id"],
                opening=tuple(s["move"] for s in prefix[:8]),
                seed=case.get("originSeed", case.get("seed")))


def corpora(plan, out):
    target = read(ROOT / plan["branchValidation"])
    val = [dict(**branch_input(target, c), native=c["policy"]["native"], index=c["index"])
           for c in target["cases"].values()]
    held_openings = {x["opening"] for x in val}
    held_seeds = {x["seed"] for x in val}
    splits = read(ROOT / plan["expertFamilies"])
    public = {}
    for split in ("validation", "train"):
        with ProcessPoolExecutor(4) as pool:
            public[split] = list(pool.map(public_rows, enumerate(splits[split]), chunksize=8))
    excluded = Counter()
    val_public_keys = {key for key, rows in public["validation"]}
    train_rows = []
    for key, rows in public["train"]:
        if key in held_openings or key in val_public_keys:
            excluded["expertTrainOverlap"] += 1
        else:
            train_rows.extend(rows)
    old = read(ROOT / plan["branchTraining"])
    training = examples(old)
    protocols = {}
    train = []
    for row in training:
        name = row["study"]
        if name not in protocols:
            protocol = read(ROOT / "results" / name / "protocol.json")
            protocols[name] = protocol, {c["id"]: c for c in protocol["cases"].values()}
        protocol, cases = protocols[name]
        record = branch_input(protocol, cases[row["id"]])
        if record["opening"] in held_openings | val_public_keys or record["seed"] in held_seeds:
            excluded["nativeTrainOverlap"] += 1
            continue
        pay = [[np.mean(row["returns"][d][m]) for m in record["moves"]] for d in DEFENDERS]
        record.update(rewards=np.mean(pay, axis=0), study=name, branches=sum(
            len(v) for d in DEFENDERS for v in row["returns"][d].values()))
        train.append(record)
    assert len(train) >= 50 and len({r[3] for r in train_rows}) >= 400
    test_public = [r for _, rows in public["validation"] for r in rows]
    assert not {r[3] for r in test_public} & {r[3] for r in train_rows}
    save(out / "groups.json", dict(publicTrain=sorted({r[3] for r in train_rows}),
         publicValidation=sorted({r[3] for r in test_public}),
         nativeTrain=[{k: r[k] for k in ("study","id","opening","seed","branches")} for r in train],
         nativeValidation=[{k:r[k] for k in ("id","opening","seed")} for r in val], exclusions=dict(excluded)))
    return train_rows, test_public, train, val


def collate(observations):
    tokens, context, actions = zip(*observations)
    longest = max(map(len, actions))
    menu = np.zeros((len(tokens), longest, 4), dtype=np.int64)
    mask = np.zeros(menu.shape[:2], dtype=bool)
    for i, row in enumerate(actions):
        menu[i, :len(row)] = row
        mask[i, :len(row)] = True
    return tuple(torch.from_numpy(a) for a in (np.stack(tokens), np.stack(context), menu, mask))


def train_arm(plan, arm, expert, origins, path):
    torch.manual_seed(plan["seed"])
    rng = np.random.default_rng(plan["seed"])
    model = JointPlayer()
    opt = torch.optim.AdamW(model.parameters(), lr=plan["lr"])
    use_belief = arm in ("belief", "joint")
    use_returns = arm in ("return", "joint")
    losses = []
    for epoch in range(plan["epochs"]):
        perm = rng.permutation(len(expert))
        epoch_loss = []
        for start in range(0, len(perm), plan["batch"]):
            rows = [expert[k] for k in perm[start:start+plan["batch"]]]
            tok, ctx, moves, mask = collate([r[0] for r in rows])
            logits, occupancy = model(tok, ctx, moves)
            objective = F.cross_entropy(logits.masked_fill(~mask, -1e8), torch.tensor([r[1] for r in rows]))
            if use_belief:
                labels = torch.from_numpy(np.stack([r[2] for r in rows]))
                objective = objective + plan["beliefLossWeight"] * F.cross_entropy(occupancy, labels)
            # Generate identical random case choices even in the zero-weight controls.
            selected = [origins[i] for i in rng.integers(len(origins), size=len(rows))]
            pair_x, targets = [], []
            for rec in selected:
                a, b = rng.choice(len(rec["moves"]), size=2, replace=False)
                inputs = rec["x"]
                pair_x.append((*inputs[:2], inputs[2][[a,b]]))
                targets.append((1 + rec["rewards"][a] - rec["rewards"][b]) / 2)
            if use_returns:
                pt, pc, pm, _ = collate(pair_x)
                q, _ = model(pt, pc, pm)
                y = torch.tensor(targets, dtype=q.dtype)
                objective = objective + plan["returnLossWeight"] * F.binary_cross_entropy_with_logits(q[:,0] - q[:,1], y)
            opt.zero_grad()
            objective.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 3, error_if_nonfinite=True)
            opt.step()
            epoch_loss.append(float(objective.detach()))
        losses.append(float(np.mean(epoch_loss)))
    torch.save(model.state_dict(), path)
    before = model.eval()
    loaded = JointPlayer()
    loaded.load_state_dict(torch.load(path, weights_only=True))
    loaded.eval()
    with torch.no_grad():
        batch = collate([r[0] for r in expert[:16]])[:3]
        for a,b in zip(before(*batch), loaded(*batch), strict=True):
            assert torch.equal(a,b)
    return dict(sha256=sha(path), losses=losses)


@torch.no_grad()
def validate(out, plan, public, origins):
    preds, metrics = {}, {}
    for arm in plan["arms"]:
        model = JointPlayer()
        model.load_state_dict(torch.load(out/(arm+".pt"), weights_only=True))
        model.eval()
        groups = defaultdict(list)
        for offset in range(0, len(public), 64):
            rows = public[offset:offset+64]
            tok, ctx, mv, mask = collate([r[0] for r in rows])
            logit, board = model(tok, ctx, mv)
            # Calculate mean losses separately per seat/game to avoid overweighting long games.
            for i, (x, label, truth, group) in enumerate(rows):
                q = logit[i, mask[i]]
                nll = float(torch.logsumexp(q,0)-q[label])
                hidden = float(F.cross_entropy(board[i].T, torch.from_numpy(truth)))
                groups[group].append([nll, int(label in q.argsort(descending=True)[:3]), hidden])
        avg = np.mean([np.nanmean(rows, axis=0) for rows in groups.values()], axis=0)
        assert np.isfinite(avg).all()
        metrics[arm] = dict(expertNLL=avg[0], top3=avg[1], hiddenNLL=avg[2])
        preds[arm] = {}
        for rec in origins:
            t,c,m,_ = collate([rec["x"]])
            scores = model(t,c,m)[0][0]
            preds[arm][rec["id"]] = dict(choice=rec["moves"][int(scores.argmax())], scores=scores.tolist())
    save(out/"sealed-choices.json", preds)
    return metrics


def score(plan, origins, preds):
    target = read(ROOT / plan["branchValidation"])
    root = ROOT / target["output"]
    sums = defaultdict(dict)
    discovered = {}
    for job in target["jobs"]:
        case = target["cases"][str(job["parent"])]
        key = case["id"], job["opponent"], case["actions"][job["action"]]
        r = read(root/f"branch-{job['index']:04d}"/"result.json")
        assert r["job"] == job and r["status"] == "complete" and r["result"] in ("1-0","0-1","1/2-1/2")
        receipt_key = case["id"], job["opponent"], job["repeat"]
        assert discovered.setdefault(receipt_key, r["receipt"]) == r["receipt"]
        assert job["repeat"] not in sums[key]
        sums[key][job["repeat"]] = .5 if r["result"] == "1/2-1/2" else float((r["result"]=="1-0") == (case["side"]=="white"))
    results = {}
    for opp in DEFENDERS:
        results[opp] = {}
        controls = [[sums[c["id"],opp,c["native"]][i] for i in range(target["repeats"])] for c in origins]
        for arm in ["native", *plan["arms"]]:
            values = []
            by_group = defaultdict(list)
            changes = 0
            for c, base in zip(origins, controls, strict=True):
                choice = c["native"] if arm == "native" else preds[arm][c["id"]]["choice"]
                changes += choice != c["native"]
                actual = sums[c["id"],opp,choice]
                assert set(actual) == set(range(len(base)))
                values.append(sum(actual.values()))
                by_group[c["seed"]].append(np.mean([actual[i]-b for i,b in enumerate(base)]))
            x = np.array([np.mean(v) for v in by_group.values()])
            rng = np.random.default_rng(plan["seed"]+13)
            interval = np.quantile(x[rng.integers(len(x), size=(10000,len(x)))].mean(1), [.025,.975])
            results[opp][arm] = dict(points=sum(values), maxPoints=sum(map(len,controls)), changed=changes,
                                     groupWeightedGain=x.mean(), paired95=interval.tolist())
    return results


def study():
    plan = read(PLAN)
    out = ROOT / plan["output"]
    out.mkdir(exist_ok=False)
    save(out/"protocol.json", plan)
    torch.set_num_threads(4)
    expert, test, train, origins = corpora(plan, out)
    seal = {}
    for arm in plan["arms"]:
        seal[arm] = train_arm(plan, arm, expert, train, out/(arm+".pt"))
        print("Fitted", arm, seal[arm]["losses"][-1], flush=True)
    files = [PLAN, Path(__file__), ROOT/"research/joint_history_player.py", ROOT/plan["expertFamilies"],
             ROOT/plan["branchTraining"], ROOT/plan["branchValidation"]]
    save(out/"seal.json", dict(arms=seal, sources={str(f.relative_to(ROOT)):sha(f) for f in files}))
    metrics = validate(out, plan, test, origins)
    panel = score(plan, origins, read(out/"sealed-choices.json"))
    gains = [p["joint"]["points"] - p["native"]["points"] for p in panel.values()]
    passed = (metrics["joint"]["hiddenNLL"] < metrics["expert"]["hiddenNLL"] and
              min(gains) >= 0 and max(gains) > 0 and panel["release"]["joint"]["changed"] >= 4)
    report = dict(playsWholeMenu=True, expertTraining=len(expert), expertValidation=len(test),
                  nativeTrainingOrigins=len(train), nativeTrainingBranches=sum(r["branches"] for r in train),
                  nativeValidationBranches=len(read(ROOT/plan["branchValidation"])["jobs"]),
                  validation=metrics, terminal=panel, gate=bool(passed), privateChoicesSha256=sha(out/"sealed-choices.json"))
    save(out/"review.json", report)
    print(json.dumps(report), flush=True)


def wire(path):
    model = JointPlayer()
    model.load_state_dict(torch.load(path, weights_only=True))
    model.eval()
    torch.set_num_threads(1)
    assert sys.stdin.readline().strip() == "fow"
    side, bank, increment = sys.stdin.readline().split()
    assert side in ("w","b") and float(bank)>0 and float(increment)>=0
    history = PrivateHistory(side == "w")
    print("ready", flush=True)
    for line in sys.stdin:
        value = line.strip()
        if value in ("", "quit"):
            break
        if len(value) == 64 and set(value) <= set("?-PNBRQKpnbrqk"):
            history.observe(value)
        else:
            assert float(value) > 0
            moves = sorted(history.tracker.legal_moves(), key=lambda m:m.uci())
            move = moves[int(model.rank(history,moves).argmax())]
            history.record_move(move)
            print("move "+move.uci(),flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--actor",type=Path)
    args = parser.parse_args()
    if args.actor:
        wire(args.actor)
    else:
        with compute_slot("train joint private history policies on expert and terminal actions"):
            study()
