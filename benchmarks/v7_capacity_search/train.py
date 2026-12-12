"""Train one registered proposal and compare it with the frozen predecessor on unseen games."""

from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from hashlib import sha256
import gzip, json, os, sys
from pathlib import Path
from statistics import mean
import random

from history import ROOT, OLD, number, encode_game, Net, network, np


def load(path):
    return json.loads(Path(path).read_bytes())


def save(path, x):
    path.write_text(json.dumps(x, indent=2, allow_nan=False) + "\n")


def rows(p):
    with gzip.open(p, "rt") as f:
        yield from map(json.loads, f)


def summarize(examples, metrics):
    groups = defaultdict(lambda: defaultdict(list))
    for (_, family, key, _, _), v in zip(examples, metrics, strict=True):
        groups[family][key].append(v)
    values = np.asarray(
        [
            np.mean([np.mean(x, axis=0) for x in games.values()], axis=0)
            for games in groups.values()
        ]
    )
    rng = np.random.default_rng(4321)
    delta = values[:, 1] - values[:, 2]
    ci = np.percentile(
        [rng.choice(delta, len(delta)).mean() for _ in range(5000)], (2.5, 97.5)
    )
    names = ("uniformNLL", "oldNLL", "newNLL", "oldTop1", "newTop1")
    return dict(
        games=len({x[2] for x in examples}),
        families=len(values),
        examples=len(examples),
        **dict(zip(names, map(float, values.mean(0)))),
        oldMinusNew95=ci.tolist(),
    )


def fit(plan):
    out = ROOT / plan["output"]
    out.mkdir(exist_ok=False)
    for name, h in (plan["hashes"] | plan["remoteHashes"]).items():
        assert sha256((ROOT / name).read_bytes()).hexdigest() == h, name
    save(out / "protocol.json", plan)
    roster = load(ROOT / plan["roster"])
    sets = defaultdict(list)

    def arguments():
        for part in plan["datasets"]:
            for g in rows(ROOT / part):
                if g["key"] in roster:
                    yield g, *roster[g["key"]]

    # Bounded batches keep raw referee games off the process queue.
    from itertools import islice

    it = arguments()
    with ProcessPoolExecutor(max_workers=12) as pool:
        while batch := list(islice(it, 120)):
            for split, family, key, ex in pool.map(encode_game, batch, chunksize=5):
                sets[split].extend((x, family, key, y, s) for x, y, s in ex)
    print("prepared", {k: len(v) for k, v in sets.items()}, flush=True)
    import torch
    from torch.nn.functional import cross_entropy

    torch.set_num_threads(2)
    assert torch.cuda.is_available()
    torch.manual_seed(plan["seed"])
    torch.set_float32_matmul_precision("highest")
    torch.cuda.set_per_process_memory_fraction(0.18)
    old = Net(load(OLD))
    width = sets["train"][0][0].shape[1]
    net = network(width, old).cuda()

    def pack(batch):
        m = max(len(x[0]) for x in batch)
        buf = np.zeros((len(batch), m, width), "f")
        mask = np.zeros((len(batch), m), bool)
        for i, (x, *_) in enumerate(batch):
            buf[i, : len(x)] = x
            mask[i, : len(x)] = True
        return (
            torch.from_numpy(buf).cuda(),
            torch.from_numpy(mask).cuda(),
            torch.tensor([r[3] for r in batch], device="cuda"),
        )

    @torch.no_grad()
    def evaluate(subset):
        net.eval()
        met = []
        for start in range(0, len(subset), 256):
            batch = subset[start : start + 256]
            x, mask, y = pack(batch)
            new = net(x, mask).cpu().numpy()
            for i, (xx, _, _, j, _) in enumerate(batch):
                z = old.scores(xx[:, : old.w.shape[0]])
                zz = new[i, : len(xx)]
                met.append(
                    [
                        np.log(len(xx)),
                        np.logaddexp.reduce(z - z[j]),
                        np.logaddexp.reduce(zz - zz[j]),
                        z.argmax() == j,
                        zz.argmax() == j,
                    ]
                )
        return summarize(subset, met)

    opt = torch.optim.AdamW(net.parameters(), lr=0.001)
    best = float("inf")
    epochs = []
    order = list(range(len(sets["train"])))
    rng = random.Random(plan["seed"])
    for epoch in range(8):
        net.train()
        rng.shuffle(order)
        for start in range(0, len(order), 192):
            batch = [sets["train"][i] for i in order[start : start + 192]]
            x, mask, y = pack(batch)
            loss = cross_entropy(net(x, mask), y)
            opt.zero_grad()
            loss.backward()
            opt.step()
        val = evaluate(sets["validation"])
        epochs.append(val["newNLL"])
        if val["newNLL"] < best:
            best = val["newNLL"]
            torch.save(
                dict(width=width, state=net.state_dict(), epoch=epoch + 1),
                out / "proposal.pt",
            )
    checkpoint = torch.load(out / "proposal.pt", map_location="cuda", weights_only=True)
    net.load_state_dict(checkpoint["state"])
    digest = sha256((out / "proposal.pt").read_bytes()).hexdigest()
    save(
        out / "locked.json",
        dict(sha256=digest, epoch=checkpoint["epoch"], validationNLL=epochs),
    )
    panels = {k: evaluate(sets[k]) for k in ("validation", "openings", "teams")}
    passed = all(
        v["games"] >= 30 and v["oldMinusNew95"][0] > 0 and v["newTop1"] >= v["oldTop1"]
        for k, v in panels.items()
        if k != "validation"
    )
    save(
        out / "result.json",
        dict(
            panels=panels,
            passed=passed,
            scope="conditional on a compatible predecessor board",
            device=torch.cuda.get_device_name(),
            trainExamples=len(sets["train"]),
            trainGames=len({v[2] for v in sets["train"]}),
            checkpoint=digest,
        ),
    )
    print(panels, flush=True)


if __name__ == "__main__":
    fit(load(sys.argv[1]))
