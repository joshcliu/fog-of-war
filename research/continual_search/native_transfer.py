"""Native boundary adapter; the Python reference remains a separate oracle."""
from research.continual_search import entry_model, knowledge
from research.continual_search.forest import Forest
from benchmarks.misty_partial_refinement.analysis import snapshot


def reference(old, current, side):
    tree = snapshot(old.engine, old.roots, [1.] * len(old.roots), side)
    forest = Forest(tree, old.epoch)
    histories = {n: old.engine.continual_history(n) for n in forest.nodes}
    kept = knowledge.rebase(forest, histories, forest.layer(2), current, 2)
    record = entry_model.boundary(forest, histories, kept.roots, side, old.entries)
    return list(kept.roots), len(kept.nodes), sum(bool(n.children) for n in kept.nodes.values()), record


def native(old, current, side):
    if set(old.entries) != set(old.roots):
        raise ValueError('Exactly one explicit entry per source history required')
    sequences = {}; prefixes = []; chance = []; white = []; black = []
    for r in old.roots:
        e = old.entries[r]
        seq = e.black_sequence if side else e.white_sequence
        # Intern exact tuples, not a collision-prone fingerprint. Only equality
        # matters inside one immutable source game.
        prefixes.append(sequences.setdefault(seq, len(sequences)))
        chance.append(e.chance); white.append(e.white); black.append(e.black)
    roots, nodes, expanded, groups = old.engine.continual_boundary(
        old.roots, current, side, chance, white, black, prefixes)
    rows = [dict(information=str(h), roots=members, counterfactualMass=mass,
                 opponentSequenceReach=op, conditionalChance=q if mass > 0 else None,
                 opponentExitValue=exit_value, supported=mass > 0, origin='carried-profile')
            for h, members, mass, op, q, exit_value in groups]
    record = dict(side=side, groups=rows,
                  unsupportedRoots=[r for row in rows if not row['supported'] for r in row['roots']],
                  usesExplicitCurrentGameEntries=True, preRootPhysicalHistoryReconstructed=False)
    return roots, nodes, expanded, record
