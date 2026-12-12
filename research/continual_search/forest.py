"""Immutable search structure and blueprint, separated from new solve regrets.

This is an architecture primitive, not a playing policy. Information-set IDs
are supplied by a validated game model; position equality never merges them.
It cannot infer omitted opponent histories or certify a subgame gadget.
"""
from dataclasses import dataclass
import math
from types import MappingProxyType


@dataclass(frozen=True)
class Node:
    information: str
    owner: bool
    actions: tuple
    children: tuple
    probabilities: tuple
    white_value: float | None


@dataclass(frozen=True)
class Rebased:
    nodes: object
    roots: tuple
    current_roots: tuple
    distances: object
    blueprint: object
    regrets: object
    last_regrets: object
    strategy_sums: object


class Forest:
    def __init__(self, tree, namespace):
        if not namespace:
            raise ValueError('A frozen search identity is required')
        nodes = {}
        policies = {}
        for key, row in tree['nodes'].items():
            nid = int(key)
            info = f'{namespace}:{int(row["info"])}'
            actions = tuple(row['keys']); children = tuple(row['children'])
            probs = tuple(row['probabilities']); value = row['whiteValue']
            if len(set(actions)) != len(actions) or len(actions) != len(children) or len(probs) != len(actions):
                raise ValueError('Invalid actions/children')
            if children:
                if not all(math.isfinite(p) and p >= 0 for p in probs) or not math.isclose(sum(probs), 1., abs_tol=1e-10):
                    raise ValueError('Invalid blueprint probabilities')
                policy = (row['owner'], tuple(sorted(zip(actions, probs))))
                if info in policies and policies[info] != policy:
                    raise ValueError('Inconsistent information-set actions or blueprint')
                policies[info] = policy
            elif value is None or not math.isfinite(value):
                raise ValueError('Missing finite leaf evaluation')
            nodes[nid] = Node(info, row['owner'], actions, children, probs, value)
        if not nodes or not tree['roots'] or any(r not in nodes for r in tree['roots']):
            raise ValueError('Invalid roots')
        for node in nodes.values():
            if any(c not in nodes for c in node.children):
                raise ValueError('Missing child')
        self.nodes = MappingProxyType(nodes)
        self.roots = tuple(tree['roots'])
        self.blueprint = MappingProxyType({i: MappingProxyType(dict(p)) for i, (_, p) in policies.items()})
        # All input nodes must be reachable, and the representation must be a DAG.
        visited = set(); active = set()
        def visit(nid):
            if nid in active:
                raise ValueError('Cycle in history tree')
            if nid in visited:
                return
            active.add(nid)
            for child in nodes[nid].children:
                visit(child)
            active.remove(nid); visited.add(nid)
        for root in self.roots:
            visit(root)
        if len(visited) != len(nodes):
            raise ValueError('Unreachable input nodes')

    def descendants(self, root):
        todo = [root]; seen = set()
        while todo:
            nid = todo.pop()
            if nid in seen:
                continue
            seen.add(nid); todo.extend(self.nodes[nid].children)
        return frozenset(seen)

    def layer(self, depth):
        if depth < 0:
            raise ValueError('Negative depth')
        current = set(self.roots)
        for _ in range(depth):
            current = {c for nid in current for c in self.nodes[nid].children}
        return tuple(sorted(current))

    def rebase(self, frontier, current_roots, knowledge_order=3):
        """Keep distance < order through shared descendant information sets.

        current_roots must be chosen from actual private evidence by a separate
        caller. This primitive neither filters observations nor sees referee truth.
        Old policies remain a blueprint; no old regret or value-visit moment is
        reused as optimization state in the changed game.
        """
        frontier = tuple(frontier); seeds = tuple(sorted(set(current_roots)))
        if not frontier or len(set(frontier)) != len(frontier) or not seeds or not set(seeds) <= set(frontier):
            raise ValueError('Invalid current frontier')
        if not isinstance(knowledge_order, int) or knowledge_order < 1:
            raise ValueError('Invalid knowledge order')
        subtrees = {r: self.descendants(r) for r in frontier}
        if any((set(frontier)-{r}) & ns for r, ns in subtrees.items()):
            raise ValueError('Frontier must be an antichain')
        memberships = {}; by_root = {}
        for root, subtree in subtrees.items():
            infos = frozenset(self.nodes[n].information for n in subtree)
            by_root[root] = infos
            for info in infos:
                memberships.setdefault(info, set()).add(root)
        distances = dict.fromkeys(seeds, 0); wave = set(seeds)
        used_infos = set()
        for distance in range(1, knowledge_order):
            next_wave = set()
            for root in wave:
                for info in by_root[root]-used_infos:
                    next_wave.update(memberships[info])
                    used_infos.add(info)
            next_wave.difference_update(distances)
            distances.update(dict.fromkeys(next_wave, distance))
            wave = next_wave
            if not wave:
                break
        roots = tuple(sorted(distances))
        kept = frozenset(n for root in roots for n in subtrees[root])
        nodes = MappingProxyType({n: self.nodes[n] for n in sorted(kept)})
        infos = {node.information for node in nodes.values() if node.children}
        blueprint = MappingProxyType({i: self.blueprint[i] for i in sorted(infos)})
        def zeros():
            return {i: {a: 0. for a in blueprint[i]} for i in blueprint}
        return Rebased(nodes, roots, seeds, MappingProxyType(distances), blueprint,
                       zeros(), zeros(), zeros())

    def recall_collisions(self):
        """Necessary within-search perfect-recall check, not a privacy proof.

        Nodes in one information set must agree on the player's earlier
        information sets and own actions. Unknown pre-root histories are outside
        this check. Root identity is NOT added to what a player knows.
        """
        seen = {}; collisions = {}; occurrences = 0
        def visit(nid, white, black):
            nonlocal occurrences
            node = self.nodes[nid]
            if not node.children:
                return
            occurrences += 1
            prior = white if node.owner else black
            previous = seen.setdefault(node.information, prior)
            if previous != prior:
                collisions.setdefault(node.information, dict(first=previous, second=prior))
            for action, child in zip(node.actions, node.children):
                changed = prior+((node.information, action),)
                visit(child, changed if node.owner else white, black if node.owner else changed)
        for root in self.roots:
            visit(root, (), ())
        return dict(occurrences=occurrences, informationSets=len(seen),
                    collisions=collisions, preRootRecallNotVerified=True)
