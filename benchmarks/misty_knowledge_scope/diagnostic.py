"""Inspect knowledge-set semantics on tiny graphs and the frozen native tree.

Run only through the registered Sketch5 worker/compute lock. No Stockfish,
game, belief replay, native rebuild or candidate policy modification is involved.
"""
import argparse
from collections import deque
from dataclasses import dataclass, field
from datetime import datetime, timezone
import json
from pathlib import Path
import random
import signal
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'benchmarks')]
from compute_slot import compute_slot
from run_depth_eval import verify_files
from sketch5_parallel import hardware_gate, save, sha


@dataclass(eq=False)
class Node:
    name: str
    obs_history_white: tuple
    obs_history_black: tuple
    to_move: bool = True
    children: dict = field(default_factory=dict)

    def info_set_id(self):
        return (self.to_move, self.obs_history_white if self.to_move else self.obs_history_black)


def chain(label, size=7):
    nodes = [Node(f'{label}{i}', (label, *range(i)), (label, *range(i)), i % 2 == 0)
             for i in range(size)]
    for a, b in zip(nodes, nodes[1:]):
        a.children[b.name] = b
    return nodes


def reference(nodes, sources, order):
    """B.2: infoset edges only, distance < order; C.6: forward closure.

    This computes set membership, not a subgame gadget, safe strategy, or solver.
    White/black history partitions are explicit inputs in these synthetic graphs.
    """
    distance = {n: 0 for n in nodes if n.info_set_id() in sources}
    queue = deque(distance)
    while queue:
        n = queue.popleft()
        for other in nodes:
            same = (other.obs_history_white == n.obs_history_white or
                    other.obs_history_black == n.obs_history_black)
            if same and other not in distance:
                distance[other] = distance[n] + 1
                queue.append(other)
    knowledge = {n for n, d in distance.items() if d < order}
    closure = set(knowledge)
    queue = deque(knowledge)
    while queue:
        for child in queue.popleft().children.values():
            if child not in closure:
                closure.add(child)
                queue.append(child)
    return dict(distances={n.name: distance.get(n) for n in nodes},
                knowledge=sorted(n.name for n in knowledge),
                closure=sorted(n.name for n in closure))


def graph_fixtures(out):
    from fow_chess.cfr.kluss import enumerate_tree_nodes, kluss_keep_mask

    a = chain('a')
    x, y = chain('x', 5), chain('y', 5)
    ancestor = Node('ancestor', ('ancestor-w',), ('ancestor-b',))
    left, right = chain('left', 3), chain('right', 3)
    ancestor.children = {'left': left[0], 'right': right[0]}
    p = Node('p', ('w0',), ('b0',))
    q = Node('q', ('w1',), ('b0',))
    r = Node('r', ('w1',), ('b1',))
    s = Node('s', ('w2',), ('b1',))
    z = Node('isolated', ('wz',), ('bz',))
    pd, qd = chain('pd', 4), chain('qd', 4)
    p.children = {'descendant': pd[0]}
    q.children = {'descendant': qd[0]}
    cases = [
        ('long-chain', [a[0]], a[0], [n.name for n in a], ['a0', 'a1', 'a2', 'a3']),
        ('disconnected-roots', [x[0], y[0]], x[0], [n.name for n in x], ['x0', 'x1', 'x2', 'x3']),
        ('internal-source', [ancestor], left[0], [n.name for n in left], None),
        ('infoset-bridge', [p, q, r, s, z], p,
         ['p', 'q', *[n.name for n in pd], *[n.name for n in qd]], None),
    ]
    rows = []
    for name, roots, source, expected_closure, expected_native_style in cases:
        nodes = enumerate_tree_nodes(roots)
        sources = {source.info_set_id()}
        paper = reference(nodes, sources, 2)
        ordered, keep = kluss_keep_mask(roots, sources, k=2)
        actual = sorted(ordered[i].name for i in keep)
        row = dict(case=name, paperOrder2=paper, upstreamK2Keep=actual,
                   expectedOrder2Closure=sorted(expected_closure))
        rows.append(row)
        save(out / 'graphs.json', rows)
        assert paper['closure'] == sorted(expected_closure), name + ': reference closure'
        if expected_native_style is not None:
            assert actual == sorted(expected_native_style), name + ': upstream mask changed'
        if name == 'internal-source':
            assert 'ancestor' in actual and 'right0' in actual
            assert 'ancestor' not in paper['closure'] and 'right0' not in paper['closure']
        if name == 'infoset-bridge':
            assert paper['distances']['r'] == 2 and paper['distances']['s'] == 3
            assert 'r' not in paper['knowledge'] and 's' in actual
            assert reference(nodes, sources, 3)['knowledge'] == ['p', 'q', 'r']
            assert 'isolated' not in actual and 'isolated' not in paper['closure']
    return rows


def native_fixture(seed, out):
    import chess
    import fow_rust

    state = random.Random(seed).getstate()[1]
    eng = fow_rust.EqEngine(list(state[:624]), state[624])
    root = eng.add_root_from_fen(chess.STARTING_FEN)
    current = root
    path = [dict(depth=0, node=root)]
    moves = ['e2e4', 'e7e5', 'g1f3', 'b8c6', 'f1c4', 'g8f6']
    for depth, uci in enumerate(moves, 1):
        children = eng.expand_node(current, True)
        move = chess.Move.from_uci(uci)
        matching = [c for c in children if tuple(c[:3]) ==
                    (move.from_square, move.to_square, move.promotion or 0)]
        assert len(matching) == 1
        current = matching[0][3]
        eng.set_kluss_keep_from([root], 2)
        incremental = eng.kluss_keep_snapshot()
        eng.clear_kluss_keep()
        eng.set_kluss_keep_from([root], 2)
        rebuilt = eng.kluss_keep_snapshot()
        assert set(incremental) == set(rebuilt), 'Incremental/full distance mismatch'
        path.append(dict(depth=depth, node=current, inKeep=current in rebuilt))
    kept = set(eng.kluss_keep_snapshot())
    restricted = eng.select_leaf(current, True)
    eng.clear_kluss_keep()
    unrestricted = eng.select_leaf(current, True)
    row = dict(seed=seed, path=path, treeNodes=eng.tree_kluss_sizes()[0],
               restrictedDeepLeaf=restricted, unrestrictedDeepLeaf=unrestricted,
               noStockfish=True, syntheticTree=True, strengthEvidence=False)
    save(out / 'native.json', row)
    assert all((r['node'] in kept) == (r['depth'] <= 3) for r in path)
    assert restricted is None and unrestricted == current
    assert row['treeNodes'] < 256
    # This API gives every root of the same mover an empty-history infoset.
    second = chess.Board()
    second.push_uci('d2d4')
    second.push_uci('d7d5')
    other = eng.add_root_from_fen(second.fen())
    assert eng.node_infoset(root) == eng.node_infoset(other)
    eng.set_kluss_keep_from([root, other], 2)
    assert root in eng.kluss_keep_snapshot() and other in eng.kluss_keep_snapshot()
    row['sameMoverRootsShareInfoset'] = True
    save(out / 'native.json', row)
    return row


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--plan', type=Path, required=True)
    args = p.parse_args()
    plan = json.loads(args.plan.read_text())
    assert plan['status'] == 'registered' and plan['gamesAuthorized'] is False
    out = ROOT / plan['output']
    out.mkdir(parents=True, exist_ok=False)
    try:
        with compute_slot(plan['id']):
            def timeout(signum, frame):
                raise TimeoutError('Registered knowledge-scope diagnostic time limit')
            signal.signal(signal.SIGALRM, timeout)
            signal.alarm(plan['wallSeconds'])
            verify_files(plan)
            manifest_path = ROOT / plan['parentManifest']
            assert sha(manifest_path) == plan['parentManifestSha256']
            manifest = json.loads(manifest_path.read_text())
            verify_files(manifest)
            assert Path(sys.executable).resolve() == Path(manifest['python']).resolve()
            save(out / 'protocol.json', plan)
            save(out / 'hardware.json', hardware_gate())
            sys.path.insert(0, str(Path(manifest['source']) / 'src'))
            graphs = graph_fixtures(out)
            native = native_fixture(plan['seed'], out)
            verify_files(plan)
            verify_files(manifest)
            save(out / 'gate.json', dict(passed=True, graphCases=len(graphs),
                nativeTreeNodes=native['treeNodes'], conclusion='Knowledge-mask/depth mismatch reproduced',
                candidateChanged=False, gamesAuthorized=False, strengthEvidence=False,
                at=datetime.now(timezone.utc).isoformat()))
            signal.alarm(0)
    except BaseException as exc:
        save(out / 'error.json', dict(error=repr(exc), passed=False, gamesAuthorized=False))
        raise


if __name__ == '__main__':
    main()
