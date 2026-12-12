"""Explicit root layers of the CURRENT search game, used for the next rebase.

An entry records separate chance and player sequence products, including the
current resolving gadget. It is not a posterior over the full physical game.
Replacing a gadget replaces these entries; it must not multiply old and new
gadget entrances together. Native private-history identities are still retained.
"""
from dataclasses import dataclass
import math


@dataclass(frozen=True)
class Entry:
    chance: float
    white: float = 1.
    black: float = 1.
    white_sequence: tuple = ()
    black_sequence: tuple = ()


def profile(forest, entries):
    if set(entries) != set(forest.roots) or len(set(forest.roots)) != len(forest.roots):
        raise ValueError('Exactly one entry per source history required')
    reaches = {}; values = {}
    def walk(nid, entry):
        if nid in reaches:
            raise ValueError('History occurrences cannot share nodes')
        reaches[nid] = entry
        n = forest.nodes[nid]
        if not n.children:
            values[nid] = n.white_value
            return
        for a, p, child in zip(n.actions, n.probabilities, n.children):
            wr, br = entry.white, entry.black
            ws, bs = entry.white_sequence, entry.black_sequence
            if n.owner:
                wr *= p; ws += ((n.information, a),)
            else:
                br *= p; bs += ((n.information, a),)
            walk(child, Entry(entry.chance, wr, br, ws, bs))
        values[nid] = math.fsum(p * values[c] for p, c in zip(n.probabilities, n.children))
    for root in forest.roots:
        e = entries[root]
        if any(not math.isfinite(v) or not 0 <= v <= 1 for v in (e.chance,e.white,e.black)):
            raise ValueError('Entry products must be finite in [0,1]')
        # Chance products need not sum to one: an opponent may choose a group
        # before a within-group chance event. The player products stay separate.
        walk(root,e)
    return reaches, values


def boundary(forest, histories, roots, side, entries):
    roots=tuple(roots)
    if not roots or len(set(roots))!=len(roots):
        raise ValueError('Nonempty distinct boundary required')
    forest.rebase(roots,roots,1)
    reaches,values=profile(forest,entries)
    groups={}
    for root in roots:
        pair=histories[root]
        if len(pair)!=2 or any(not isinstance(h,int) or h<0 or h>=2**64 for h in pair):
            raise ValueError('Invalid private history pair')
        groups.setdefault(str(pair[1 if side else 0]),[]).append(root)
    rows=[]
    for key,members in groups.items():
        seqs={reaches[r].black_sequence if side else reaches[r].white_sequence for r in members}
        if len(seqs)!=1:
            raise ValueError('Opponent private history forgets an entry/action sequence')
        opp=[reaches[r].black if side else reaches[r].white for r in members]
        if any(not math.isclose(v,opp[0],rel_tol=1e-12,abs_tol=0.) for v in opp):
            raise ValueError('Opponent sequence probability differs within its information set')
        mass=[reaches[r].chance*(reaches[r].white if side else reaches[r].black) for r in members]
        total=math.fsum(mass);q=[m/total for m in mass] if total>0 else None
        val=math.fsum(p*values[r]*(-1 if side else 1) for r,p in zip(members,q)) if q is not None else None
        rows.append(dict(information=key,roots=members,conditionalChance=q,
                         counterfactualMass=total,opponentSequenceReach=opp[0],
                         opponentExitValue=val,supported=total>0,origin='carried-profile'))
    return dict(side=side,groups=rows,whiteValues={r:values[r] for r in roots},
                unsupportedRoots=[r for row in rows if not row['supported'] for r in row['roots']],
                usesExplicitCurrentGameEntries=True,preRootPhysicalHistoryReconstructed=False)


def add_new_group(record, root, opponent_history, leaf_ours, previous_value):
    """Paper C.1 informed-opponent approximation, explicitly tagged as new."""
    if not all(math.isfinite(v) and -1<=v<=1 for v in (leaf_ours,previous_value)):
        raise ValueError('Finite bounded leaf/previous utility required')
    if any(root in row['roots'] or str(opponent_history)==row['information'] for row in record['groups']):
        raise ValueError('New root/history must be distinct')
    # Unknown old opponent reach is assigned zero; C.3's uniform half gives
    # every new group positive prior. This convention is explicit, not observed.
    alt=min(leaf_ours,previous_value)
    record['groups'].append(dict(information=str(opponent_history),roots=[root],
        conditionalChance=[1.],counterfactualMass=None,opponentSequenceReach=0.,
        opponentExitValue=-alt,supported=True,origin='new-informed-opponent',
        unknownPriorReachConvention='zero-with-uniform-floor'))


def resolve_prior(record):
    rows=record['groups']
    if not rows or any(not r['supported'] for r in rows):
        raise ValueError('Unsupported boundary requires declared cold-search route')
    m=len(rows);total=math.fsum(r['opponentSequenceReach'] for r in rows)
    for r in rows:
        # If every y(J) is zero, use uniform rather than normalize zero.
        weighted=r['opponentSequenceReach']/total if total>0 else 1/m
        r['groupChance']=.5*(weighted+1/m)
    return record


def resolve_entries(resolver, epoch):
    """Entries for a basic Resolve game after its final strategy update."""
    if not epoch:raise ValueError('Search identity required')
    entries={};i=0;prob=resolver.probabilities()
    for row in resolver.groups:
        seq=((f'{epoch}:entrance:{row["information"]}','follow'),)
        entrance=prob[row['information']][0]
        for _ in row['roots']:
            q=resolver.chance[i];nid=resolver.roots[i];i+=1
            entries[nid]=Entry(q,1. if resolver.side else entrance,
                              entrance if resolver.side else 1.,
                              () if resolver.side else seq,seq if resolver.side else ())
    return entries


def rekey_entries(entries,mapping):
    if len(set(mapping.values()))!=len(mapping):raise ValueError('Noninjective node mapping')
    return {mapping[r]:entry for r,entry in entries.items()}
