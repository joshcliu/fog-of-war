"""Opt-in stateful Resolve/Maxmargin search; no changes to shipped Misty.

Retained native structure is analysis, not optimizer state. A new search forks
with zero regrets, then installs a new grouped gadget. This first controller
does not implement reach gifts or a full-game safety guarantee.
"""
from dataclasses import dataclass
import math
import random
import time

from research.continual_search import entry_model, native_transfer
from research.continual_search.mixed_resolve import MixedResolve
from research.continual_search.native_conditioning import condition
from research.continual_search.exploration_schedule import choose_root_role
from benchmarks.misty_blueprint_summary.summary import canonical_move


@dataclass
class State:
    engine: object
    roots: list
    current: list
    entries: dict
    view: str
    epoch: str
    value: float


class Session:
    def __init__(self, side, seed, *, continual=True, roots=32, nodes=32768, native_boundary=True, balanced_exploration=False):
        self.side=side;self.rng=random.Random(seed);self.continual=continual
        self.target_roots=roots;self.node_limit=nodes;self.state=None;self.epoch=0
        self.balanced_exploration=balanced_exploration
        self.report={};self.native_boundary=native_boundary;self.transfer_audit=None;self.condition_audit=None

    def random_state(self):
        # Consume a seed per fresh optimizer, never reseed on every pass.
        state=random.Random(self.rng.getrandbits(64)).getstate()[1]
        return list(state[:624]),state[624]

    @staticmethod
    def check():
        import fow_bounded
        fow_bounded.check()

    def _new_engine(self):
        import fow_rust
        engine=fow_rust.EqEngine(*self.random_state())
        engine.set_private_castling(True);engine.set_seed_once(True)
        return engine

    def _expand(self, engine, nid, evaluator, rules):
        """Evaluate before native mutation; commit a fully scored expansion.

        An evaluator deadline leaves the old leaf intact. After mutation starts
        there is no deadline poll until every new leaf has a defined score.
        An integrity exception invalidates the working search in the caller.
        """
        import chess
        from referee import FowBoard, fow_moves
        self.check()
        if engine.node_children(nid)[0] or engine.node_is_terminal(nid):return False
        board=FowBoard(engine.node_fen(nid))
        moves=list(fow_moves(board))
        if engine.memory_stats()['n_nodes']+len(moves)>self.node_limit:return False
        scores=evaluator.evaluate_children(board,self.side) if rules.is_search_valid(board) else {}
        scores={canonical_move(move,board):value for move,value in scores.items()}
        prepared={}
        for move in moves:
            self.check()
            after=board.copy();after.push(move)
            if after.king(not self.side) is None:value=1.
            elif after.king(self.side) is None:value=-1.
            else:value=scores.get(move)
            if value is None:value=rules.material_leaf_eval(after,self.side)
            if not math.isfinite(value) or not -1<=value<=1:raise ValueError('Invalid leaf score')
            prepared[move]=value
        self.check()
        children=engine.expand_node(nid,self.side)
        values=[];seen=set()
        for frm,to,promo,cid,terminal,terminal_value,*_ in children:
            move=canonical_move(chess.Move(frm,to,promotion=promo or None),board)
            if move not in prepared or move in seen:raise ValueError('Native expansion action mismatch')
            seen.add(move);values.append(terminal_value if terminal else prepared[move])
        if seen!=set(prepared):raise ValueError('Native expansion omitted private action')
        engine.seed_expansion(nid,values,self.side)
        self.report['expansions']+=bool(children)
        return bool(children)

    def _prepare(self, fens, view, transition, evaluator, rules):
        old=self.state;self.transfer_audit=None;self.condition_audit=None;self.epoch+=1;epoch=f'continual-{self.epoch}'
        engine=None;roots=[];current=[];record=None
        reason='disabled' if not self.continual else 'no-previous-search'
        start=time.monotonic()
        if self.continual and old is not None and transition is not None:
            own_move,after_own,after_opponent=transition
            if after_opponent!=view:raise ValueError('Transition endpoint mismatch')
            t=time.monotonic()
            self.condition_audit=(old,own_move,after_own,view)
            selected=condition(old.engine,old.current,self.side,own_move,old.view,after_own,view)
            self.report['conditionSeconds']=time.monotonic()-t
            self.check()
            reason='no-compatible-expanded-history'
            if selected['current']:
                t=time.monotonic()
                transfer=native_transfer.native if self.native_boundary else native_transfer.reference
                kept_roots,kept_nodes,kept_expanded,record=transfer(old,selected['current'],self.side)
                self.report['boundarySeconds']=time.monotonic()-t
                # Diagnostic access only; decision code never reads referee data.
                self.transfer_audit=(old,tuple(selected['current']))
                self.report['unsupportedRoots']=len(record['unsupportedRoots'])
                self.check()
                from referee import FowBoard, fow_moves
                required=sum(len(list(fow_moves(FowBoard(old.engine.node_fen(r)))))
                    for r in selected['current'] if not old.engine.node_children(r)[0])
                self.report['initialPolicyNodesNeeded']=kept_nodes+required
                if kept_nodes+required>self.node_limit:
                    record=None;reason='retained-current-policy-exceeds-capacity'
                elif record['unsupportedRoots']:
                    # This is a whole cold restart, not removal of inconvenient
                    # zero-mass histories from an allegedly supported gadget.
                    record=None;reason='unsupported-blueprint-boundary'
                else:
                    t=time.monotonic()
                    engine,pairs,_=old.engine.fork_continual(kept_roots,*self.random_state())
                    self.report['forkSeconds']=time.monotonic()-t
                    mapping=dict(pairs)
                    for row in record['groups']:row['roots']=[mapping[r] for r in row['roots']]
                    roots=[mapping[r] for r in kept_roots]
                    current=[mapping[r] for r in selected['current']]
                    self.report.update(carriedNodes=len(mapping),carriedExpanded=kept_expanded,
                        carriedCurrent=len(current),counterfactualRoots=len(roots)-len(current))
                    reason=None
        if engine is None:
            engine=self._new_engine();record=dict(side=self.side,groups=[])
        self.report['coldReason']=reason
        self.report['transferSeconds']=time.monotonic()-start
        self.check()
        # Existing history occurrences are never merged. Avoid adding another
        # informed approximation of a position already represented currently.
        from referee import FowBoard, position_key, observation, fow_moves
        def key(board):return (position_key(board),board.halfmove_clock,board.fullmove_number)
        represented={key(FowBoard(engine.node_fen(r))) for r in current}
        opponent_ids={engine.continual_history(n)[1 if self.side else 0]
                      for n in range(engine.memory_stats()['n_nodes'])}
        reserved=sum(len(list(fow_moves(FowBoard(engine.node_fen(r))))) for r in current
                     if not engine.node_children(r)[0])
        for fen in fens:
            if len(current)>=self.target_roots:break
            self.check();board=FowBoard(fen)
            if board.turn!=self.side or observation(board,self.side)!=view:
                raise ValueError('Sample contradicts current private observation')
            if key(board) in represented:continue
            required=len(list(fow_moves(board)))
            if engine.memory_stats()['n_nodes']+reserved+1+required>self.node_limit:break
            value=evaluator.evaluate(board,self.side)
            self.check()
            identity=self.rng.getrandbits(64)
            while identity in opponent_ids:identity=self.rng.getrandbits(64)
            rid=engine.add_informed_root(fen,current[0] if current else None,identity)
            opponent_ids.add(identity);represented.add(key(board));roots.append(rid);current.append(rid)
            # An unsupported/cold restart has no previous subgame blueprint.
            previous=old.value if reason is None else 1.
            entry_model.add_new_group(record,rid,identity,value,previous)
            self.report['newRoots']+=1;reserved+=required
        if not current:raise ValueError('No current search histories')
        for root in current:
            self._expand(engine,root,evaluator,rules)
        self.check()
        # Every current root must expose the exact same private action set.
        sets=[set(engine.node_children(r)[0]) for r in current]
        if not sets[0] or any(s!=sets[0] for s in sets):raise ValueError('Incomplete current root initialization: '+repr(dict(nodes=engine.memory_stats()['n_nodes'], sizes=[len(s) for s in sets], report=self.report)))
        infos={engine.node_infoset(r) for r in current}
        if len(infos)!=1:raise ValueError('Current histories have different own information')
        entry_model.resolve_prior(record)
        resolver=MixedResolve(record,{r:r for r in roots})
        return engine,roots,current,resolver,epoch

    def _readout(self,engine,current,resolver,legal,rules):
        keys=engine.node_children(current[0])[0]
        probabilities=engine.current_strategy(engine.node_infoset(current[0]),keys)
        values=engine.root_child_values(current,self.side)
        entries=resolver.entries(f'continual-{self.epoch}')
        weights=[entries[r].chance*(entries[r].black if self.side else entries[r].white) for r in current]
        mass=math.fsum(weights)
        if mass==0:
            # The mixture has positive GLOBAL entry, but may place it outside
            # our current information set. Report that case explicitly; the
            # chance-only reference is not a conditional safety guarantee.
            weights=[entries[r].chance for r in current];mass=math.fsum(weights)
            self.report['zeroEntranceReadouts']+=1
        if mass<=0:raise ValueError('No readout reference mass')
        action_values={k:0. for k in keys}
        for row,w in zip(values,weights):
            if {k for k,v in row}!=set(keys):raise ValueError('Readout actions disagree')
            for k,v in row:action_values[k]+=w/mass*v
        from referee import FowBoard
        board=FowBoard(engine.node_fen(current[0]));policy={}
        for k,p in zip(keys,probabilities):
            move=canonical_move(rules.decode_action_key(k),board)
            if move in policy:raise ValueError('Duplicate canonical action')
            policy[move]=p
        if set(policy)!=set(legal):raise ValueError('Search actions differ from private legal set')
        if any(not math.isfinite(p) or p<0 for p in policy.values()) or not math.isclose(sum(policy.values()),1.,abs_tol=1e-10):
            raise ValueError('Invalid current policy')
        move=min(policy,key=lambda m:(-policy[m],m.uci()))
        value=math.fsum(p*action_values[k] for k,p in zip(keys,probabilities))
        return move,value,entries,{m.uci():p for m,p in policy.items()}

    def solve(self,fens,view,transition,legal,evaluator,rules,*,iterations=100000):
        import fow_bounded as runtime
        start=time.monotonic();self.report=dict(conditionSeconds=0.,boundarySeconds=0.,forkSeconds=0.,carriedNodes=0,carriedExpanded=0,carriedCurrent=0,counterfactualRoots=0,
            unsupportedRoots=0,newRoots=0,expansions=0,iterations=0,zeroEntranceReadouts=0,minGlobalEntryMass=1.,maxmarginActivePasses=0,pureMaxmarginPasses=0,deadline=False)
        completed=None
        services={}
        try:
            engine,roots,current,resolver,epoch=self._prepare(fens,view,transition,evaluator,rules)
            completed=self._readout(engine,current,resolver,legal,rules)
            for i in range(iterations):
                self.check();update=resolver.step(engine);self.report['iterations']+=1
                profile=update['profile']
                self.report['minGlobalEntryMass']=min(self.report['minGlobalEntryMass'],profile['mass'])
                self.report['maxmarginActivePasses']+=profile['pMax']<1.
                self.report['pureMaxmarginPasses']+=profile['pMax']==0.
                if i%8==0:
                    completed=self._readout(engine,current,resolver,legal,rules)
                self.check()
                # Existing native PUCT selects within one root. No old KLUSS
                # scope is imposed on the new counterfactual-root game.
                root,role=choose_root_role(roots,i,self.balanced_exploration)
                counts=services.setdefault(root,[0,0]);counts[int(role)]+=1
                leaf=engine.select_leaf(root,role)
                if leaf is not None:self._expand(engine,leaf,evaluator,rules)
            completed=self._readout(engine,current,resolver,legal,rules)
        except runtime.BudgetExpired:
            self.report['deadline']=True
        except BaseException:
            self.state=None
            raise
        if completed is None:
            self.state=None
            raise runtime.BudgetExpired('No complete current search policy')
        move,value,_,policy=completed
        # All mutations were completed native passes or fully evaluated
        # expansions. Preserve the latest profile, even if the published move
        # came from an earlier complete readout. The next transition uses the
        # actual committed move and reports unsupported mass explicitly.
        entries=resolver.entries(epoch)
        self.state=State(engine,roots,current,entries,view,epoch,value)
        self.report.update(seconds=time.monotonic()-start,nodes=engine.memory_stats()['n_nodes'],roots=len(roots),
            currentRoots=len(current),policy=policy,value=value,basicResolveOnly=False,mixedResolveMaxmargin=True,nativeBoundary=self.native_boundary,nodeLimit=self.node_limit)
        self.report.update(balancedExploration=self.balanced_exploration,rootRoleServices=services)
        return move,self.report
