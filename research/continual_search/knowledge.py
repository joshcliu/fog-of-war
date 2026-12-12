"""Boundary connectivity from both players' private histories.

The nonacting player's information matters too (Obscuro B.1). A history hash is
only an identity supplied by the game model, not a reconstruction of missing
pre-root history. Same numeric hashes belonging to different players never join.
"""
from dataclasses import replace
from types import MappingProxyType


def rebase(forest, histories, frontier, current_roots, knowledge_order=2):
    frontier=tuple(frontier);seeds=tuple(sorted(set(current_roots)))
    # Reuse the qualified shape/antichain checks, with no graph expansion.
    forest.rebase(frontier,seeds,1)
    if not isinstance(knowledge_order,int) or knowledge_order<1:
        raise ValueError('Invalid knowledge order')
    if set(histories)!=set(forest.nodes) or any(len(h)!=2 for h in histories.values()):
        raise ValueError('Both private identities required for every node')
    identity_to_info={};info_to_identity={}
    for nid,node in forest.nodes.items():
        pair=histories[nid]
        if any(not isinstance(h,int) or h<0 or h>=2**64 for h in pair):
            raise ValueError('Invalid native history identity')
        identity=(node.owner,pair[0 if node.owner else 1])
        if identity_to_info.setdefault(identity,node.information)!=node.information or info_to_identity.setdefault(node.information,identity)!=identity:
            raise ValueError('Native history and solver information identity disagree')
    subtrees={r:forest.descendants(r) for r in frontier}
    memberships={};by_root={}
    for root,subtree in subtrees.items():
        keys={(player,histories[nid][0 if player else 1]) for nid in subtree for player in (True,False)}
        by_root[root]=keys
        for key in keys:memberships.setdefault(key,set()).add(root)
    distances=dict.fromkeys(seeds,0);wave=set(seeds);used=set()
    for distance in range(1,knowledge_order):
        added=set()
        for root in wave:
            for key in by_root[root]-used:
                added.update(memberships[key]);used.add(key)
        added.difference_update(distances);distances.update(dict.fromkeys(added,distance));wave=added
        if not wave:break
    retained=tuple(sorted(distances))
    result=forest.rebase(retained,retained,1)
    return replace(result,current_roots=seeds,distances=MappingProxyType(distances))


def reference(forest,histories,frontier,seeds,order):
    """Deliberately simple independent pairwise closure for small diagnostics."""
    def collect(nid):
        keys={(True,histories[nid][0]),(False,histories[nid][1])}
        for child in forest.nodes[nid].children:keys.update(collect(child))
        return keys
    labels={root:collect(root) for root in frontier};distances=dict.fromkeys(seeds,0)
    for distance in range(1,order):
        previous=[r for r,d in distances.items() if d==distance-1]
        added=[r for r in frontier if r not in distances and any(labels[r]&labels[s] for s in previous)]
        distances.update(dict.fromkeys(added,distance))
    return distances


def contracts():
    from research.continual_search.forest import Forest
    # All leaves have different acting-player identities. Only the nonacting
    # black player links roots 0 and 1. Root 2 has the same NUMBER on white's
    # side, so must remain disconnected. No fake cross-player information.
    nodes={i:dict(info=i,owner=True,keys=[],children=[],probabilities=[],whiteValue=0.) for i in range(3)}
    forest=Forest(dict(roots=[0,1,2],nodes=nodes),'two-player-fixture')
    histories={0:(10,100),1:(11,100),2:(100,300)}
    assert forest.rebase([0,1,2],[0],2).roots==(0,)
    actual=rebase(forest,histories,[0,1,2],[0],2)
    assert actual.roots==(0,1) and actual.current_roots==(0,)
    assert dict(actual.distances)==reference(forest,histories,[0,1,2],[0],2)
    assert rebase(forest,histories,[0,1,2],[0],1).roots==(0,)
    bad=dict(histories);bad[1]=(10,100)
    try:rebase(forest,bad,[0,1,2],[0])
    except ValueError:pass
    else:raise AssertionError('Inconsistent identity accepted')
    return dict(passed=True,nonactingInformationIncluded=True,playersNeverConflated=True,
                currentAndCounterfactualRootsSeparate=True,identityMismatchRefused=True)
