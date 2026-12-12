"""Oracle and native isolation checks for multi-turn root entry metadata."""
import copy
import json
import math
from pathlib import Path
import random

from research.continual_search.forest import Forest
from research.continual_search.blueprint import Resolve
from research.continual_search import entry_model as model
from benchmarks.misty_counterfactual_repair.checks import close


def compare(forest,histories,roots,side,entries):
    actual=model.boundary(forest,histories,roots,side,entries)
    # Independent complete path enumeration: products are recomputed from each
    # terminal path, rather than propagated recursively as reach state.
    targets=set(roots);paths={};tails={}
    def walk(nid,source,path,target=None):
        n=forest.nodes[nid]
        if nid in targets:
            assert target is None
            target=nid;paths[nid]=(source,path);tails[nid]=[]
        if not n.children:
            if target is not None:
                prior=paths[target][1]
                tails[target].append(math.prod(p for _,_,_,p in path[len(prior):])*n.white_value)
        else:
            for a,c,p in zip(n.actions,n.children,n.probabilities):
                walk(c,source,path+[(n.information,n.owner,a,p)],target)
    for root in forest.roots:walk(root,root,[])
    for row in actual['groups']:
        masses=[];opponent=[];sequences=[]
        for r in row['roots']:
            source,path=paths[r];entry=entries[source]
            initial_own=entry.white if side else entry.black
            initial_opp=entry.black if side else entry.white
            masses.append(entry.chance*initial_own*math.prod(p for _,who,_,p in path if who==side))
            opponent.append(initial_opp*math.prod(p for _,who,_,p in path if who!=side))
            prefix=entry.black_sequence if side else entry.white_sequence
            sequences.append(prefix+tuple((i,a) for i,who,a,_ in path if who!=side))
        assert len(set(sequences))==1
        for y in opponent:close(row['opponentSequenceReach'],y)
        total=math.fsum(masses);close(row['counterfactualMass'],total)
        if total>0:
            expected=math.fsum(m/total*math.fsum(tails[r])*(-1 if side else 1) for m,r in zip(masses,row['roots']))
            close(row['opponentExitValue'],expected)
            for m,q in zip(masses,row['conditionalChance']):close(q,m/total)
        else:
            assert row['conditionalChance'] is None and row['opponentExitValue'] is None
    return actual


def fixture(side):
    nodes={};histories={};rootids=[];first=[];second=[];counter=0
    def make(world,depth,own_seq=(),opp_seq=()):
        nonlocal counter
        nid=counter;counter+=1
        owner=side if depth%2==0 else not side
        # Our view distinguishes source worlds; the opponent remembers its own
        # actions but not the hidden world or our actions in this toy game.
        oh=100+world*10000+sum((a+1)*10**j for j,a in enumerate(own_seq))
        bh=200000+sum((a+1)*10**j for j,a in enumerate(opp_seq))
        histories[nid]=(oh,bh) if side else (bh,oh)
        info=(oh if owner==side else bh)
        if depth==4:
            nodes[nid]=dict(info=info,owner=owner,keys=[],children=[],probabilities=[],whiteValue=(.2*world+.15*sum(own_seq)-.3*sum(opp_seq))*(1 if side else -1))
            second.append(nid);return nid
        if depth==2:first.append(nid)
        p=(.2+.5*world) if owner==side else .3
        keys=[0,1];children=[]
        for action in keys:
            children.append(make(world,depth+1,own_seq+(action,) if owner==side else own_seq,
                                 opp_seq if owner==side else opp_seq+(action,)))
        nodes[nid]=dict(info=info,owner=owner,keys=keys,children=children,probabilities=[p,1-p],whiteValue=None)
        return nid
    for world in range(2):rootids.append(make(world,0))
    return Forest(dict(roots=rootids,nodes=nodes),'repeated-game'),histories,first,second


def subtree(forest,roots):
    selected=set(n for r in roots for n in forest.descendants(r))
    # Preserve ORIGINAL information identities: the original prefix is part of
    # the recall sequence when cutting the same game without replacing a gadget.
    rows={n:dict(info=int(forest.nodes[n].information.rsplit(':',1)[1]),owner=forest.nodes[n].owner,
                keys=list(forest.nodes[n].actions),children=list(forest.nodes[n].children),
                probabilities=list(forest.nodes[n].probabilities),whiteValue=forest.nodes[n].white_value)
          for n in selected}
    return Forest(dict(roots=list(roots),nodes=rows),'repeated-game')


def entry_contracts():
    rows=[]
    for side in (True,False):
        for opp in (0.,.4,1.):
            forest,histories,first,second=fixture(side)
            entries={}
            for i,r in enumerate(forest.roots):
                own=(.4,.9)[i];seq=(('old-gadget:shared','follow'),)
                entries[r]=model.Entry((.2,.8)[i],own if side else opp,opp if side else own,
                    () if side else seq,seq if side else ())
            direct=compare(forest,histories,second,side,entries)
            reaches,_=model.profile(forest,entries)
            cut=subtree(forest,first);cut_entries={r:reaches[r] for r in first}
            through_cut=compare(cut,histories,second,side,cut_entries)
            assert direct==through_cut,'Cutting current game changed reach/value'
            first_record=compare(forest,histories,first,side,entries)
            model.resolve_prior(first_record)
            resolver=Resolve(first_record,{r:r for r in first})
            for j,key in enumerate(resolver.regrets):resolver.regrets[key]=[.2+.2*j,.8-.2*j]
            next_entries=model.resolve_entries(resolver,'new-gadget')
            assert all((e.white if side else e.black)==1 for e in next_entries.values())
            assert all(len(e.black_sequence if side else e.white_sequence)==1 for e in next_entries.values())
            # New gadget replaces old prefix. In particular, old zero entrance
            # must not force a newly constructed gadget to stay unreachable.
            assert all((e.black if side else e.white)>0 for e in next_entries.values())
            next_record=compare(cut,histories,second,side,next_entries)
            for row in first_record['groups']:
                assert row['groupChance']>=.5/len(first_record['groups'])
            rows.append(dict(side=side,oldOpponentEntrance=opp,cutInvariant=True,
                             gadgetReplacementNotMultiplication=True,nextGroups=len(next_record['groups'])))
    # C.1 signs and C.3 prior, including a new unknown opponent history.
    record=dict(side=True,groups=[dict(information='old',roots=[1],conditionalChance=[1.],
                supported=True,opponentSequenceReach=.8,opponentExitValue=.2)])
    model.add_new_group(record,2,999,.7,.4);model.resolve_prior(record)
    close(record['groups'][1]['opponentExitValue'],-.4)
    close(record['groups'][0]['groupChance'],.75);close(record['groups'][1]['groupChance'],.25)
    zero=copy.deepcopy(record)
    for row in zero['groups']:row['opponentSequenceReach']=0.
    model.resolve_prior(zero)
    assert all(r['groupChance']==.5 for r in zero['groups'])
    bad=copy.deepcopy(record);bad['groups'][1]['supported']=False
    try:model.resolve_prior(bad)
    except ValueError:pass
    else:raise AssertionError('Unsupported group accepted')
    # A forgotten synthetic entrance is a real recall violation even when the
    # chess suffix alone has identical action sequences.
    forest,h,first,_=fixture(True)
    invalid={r:model.Entry(.5,black_sequence=((f'entry-{i}','follow'),)) for i,r in enumerate(forest.roots)}
    try:model.boundary(forest,h,first,True,invalid)
    except ValueError:pass
    else:raise AssertionError('Forgotten entrance information accepted')
    return dict(passed=True,cases=rows,newAlternateSign=True,unknownPriorHasUniformFloor=True,
                allZeroReachUniform=True,unsupportedRefused=True,forgottenGadgetInformationRefused=True)


def native_contracts(seed):
    import chess
    import fow_rust
    from referee import FowBoard,observation,fow_moves
    def rng(s):
        state=random.Random(s).getstate()[1];return list(state[:624]),state[624]
    rows=[]
    for side in (True,False):
        eng=fow_rust.EqEngine(*rng(seed+int(side)));eng.set_private_castling(True);eng.set_seed_once(True)
        a=FowBoard();b=FowBoard();b.remove_piece_at(chess.B8);b.set_piece_at(chess.A6,chess.Piece(chess.KNIGHT,chess.BLACK))
        if not side:a=FowBoard(a.mirror().fen());b=FowBoard(b.mirror().fen())
        assert a.turn==b.turn==side and observation(a,side)==observation(b,side)
        assert {m.uci() for m in fow_moves(a)}=={m.uci() for m in fow_moves(b)}
        first=eng.add_informed_root(a.fen(),None,12345)
        second=eng.add_informed_root(b.fen(),first,12346)
        third=eng.add_informed_root(a.fen(),first,12347)
        ids=[first,second,third]
        assert len(set(ids))==3 and len({eng.node_infoset(r) for r in ids})==1
        assert len({eng.continual_history(r)[1 if side else 0] for r in ids})==3
        # Identical boards with distinct opponent knowledge remain distinct.
        assert eng.node_fen(first)==eng.node_fen(third)
        before=eng.memory_stats();rejected=0
        different=a.copy();different.remove_piece_at(chess.A2 if side else chess.A7)
        wrongturn=a.copy();wrongturn.turn=not side
        ownrights=a.copy();ownrights.castling_rights &= ~(chess.BB_RANK_1 if side else chess.BB_RANK_8)
        for fen,ref,identity in [(a.fen(),first,12345),(a.fen(),None,888),
                                 (a.fen(),999999,888),(different.fen(),first,888),
                                 (wrongturn.fen(),first,888),(ownrights.fen(),first,888)]:
            try:eng.add_informed_root(fen,ref,identity)
            except ValueError:rejected+=1
            else:raise AssertionError('Invalid informed root accepted')
            assert eng.memory_stats()==before
        # Expand all roots and compare exact legal sets; keep opponent memories
        # distinct after the same move even for the identical-board pair.
        for r in ids:
            expanded=eng.expand_node(r,side)
            eng.seed_expansion(r,[0.]*len(expanded),side)
            native={(f,t,p) for f,t,p,*_ in expanded}
            expected={(m.from_square,m.to_square,m.promotion or 0) for m in fow_moves(FowBoard(eng.node_fen(r)))}
            assert native==expected
        keys,children=eng.node_children(first);tk,tc=eng.node_children(third)
        assert keys==tk and all(eng.node_infoset(l)!=eng.node_infoset(r) for l,r in zip(children,tc))
        frozen=[(eng.node_fen(r),eng.continual_history(r)) for r in ids]
        fork,mapping,_=eng.fork_continual(ids,*rng(seed+3+int(side)));mapping=dict(mapping)
        assert frozen==[(fork.node_fen(mapping[r]),fork.continual_history(mapping[r])) for r in ids]
        rows.append(dict(side=side,roots=3,transactionalRejections=rejected,identicalBoardsNotMerged=True,
                         ownInformationShared=True,opponentInformationSeparated=True,expansionAndForkPreserved=True))
    return dict(passed=True,cases=rows)


def recorded(plan,index,out):
    case=plan['cases'][index];tree=json.loads(Path(case['tree']).read_text());graph=json.loads(Path(case['knowledge']).read_text())
    forest=Forest(tree,f'entry-case-{index}');side=tree['perspective']
    histories={int(k):v for k,v in graph['histories'].items()};entries={}
    mass=sum(range(1,len(forest.roots)+1))
    for j,r in enumerate(forest.roots):
        h=histories[r][1 if side else 0];prob=.1+.8*(h%997)/997
        seq=((f'explicit-source-entry:{h}','follow'),)
        entries[r]=model.Entry((j+1)/mass,1. if side else prob,prob if side else 1.,
                               () if side else seq,seq if side else ())
    result=compare(forest,histories,graph['retained'],side,entries)
    supported=[row for row in result['groups'] if row['supported']]
    supported_set={r for row in supported for r in row['roots']}
    # The arithmetic can be audited on supported rows, but no playing route is
    # licensed by removing unsupported ones. Preserve every row in the artifact.
    out.mkdir(parents=True,exist_ok=True)
    with (out/'boundary.json').open('x') as f:json.dump(result,f,indent=2)
    with (out/'entries.json').open('x') as f:json.dump({r:e.__dict__ for r,e in entries.items()},f,indent=2)
    return dict(passed=True,index=index,groups=len(result['groups']),supportedGroups=len(supported),
                unsupportedRoots=len(result['unsupportedRoots']),currentRoots=len(graph['current']),
                supportedCurrentRoots=len(set(graph['current'])&supported_set),
                declaredSyntheticEntryProbabilities=True,usedRefereeTruth=False,playingPolicy=False)
