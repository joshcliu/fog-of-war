"""Discovery with published-policy value/entry telemetry; no move override."""
import math

from research.continual_search.discovery import Session as Parent
from benchmarks.misty_blueprint_summary.summary import canonical_move


class Session(Parent):
    def _readout(self,engine,current,resolver,legal,rules):
        # Same arithmetic/order as the qualified readout. Preserve the values
        # at publication: a later partial pass must not be labelled as the
        # explanation of an older completed policy.
        keys=engine.node_children(current[0])[0]
        probabilities=engine.current_strategy(engine.node_infoset(current[0]),keys)
        values=engine.root_child_values(current,self.side)
        entries=resolver.entries(f'continual-{self.epoch}')
        weights=[entries[r].chance*(entries[r].black if self.side else entries[r].white) for r in current]
        mass=math.fsum(weights);zero=mass==0
        if zero:
            weights=[entries[r].chance for r in current];mass=math.fsum(weights)
            self.report['zeroEntranceReadouts']+=1
        if mass<=0: raise ValueError('No readout reference mass')
        action_values={k:0. for k in keys}
        for row,w in zip(values,weights):
            if {k for k,v in row}!=set(keys): raise ValueError('Readout actions disagree')
            for k,v in row: action_values[k]+=w/mass*v
        from referee import FowBoard
        board=FowBoard(engine.node_fen(current[0]));policy={};names={}
        for k,p in zip(keys,probabilities):
            move=canonical_move(rules.decode_action_key(k),board)
            if move in policy: raise ValueError('Duplicate canonical action')
            policy[move]=p;names[k]=move.uci()
        if set(policy)!=set(legal): raise ValueError('Search actions differ from private legal set')
        if any(not math.isfinite(p) or p<0 for p in policy.values()) or not math.isclose(sum(policy.values()),1.,abs_tol=1e-10):
            raise ValueError('Invalid current policy')
        move=min(policy,key=lambda m:(-policy[m],m.uci()))
        value=math.fsum(p*action_values[k] for k,p in zip(keys,probabilities))
        profile=resolver.profile()
        self.published=dict(roots=list(current),rootValues=values,rootWeights=weights,
            rootMass=mass,zeroEntrance=zero,actionNames=names,
            actionValues=action_values,policy={m.uci():p for m,p in policy.items()},
            groupProfiles=[dict(information=g['information'],roots=list(g['roots']),
                chance=list(g['conditionalChance']),alternateOpponent=g['opponentExitValue'],
                alpha=resolver.alpha[i],follow=profile['resolve'][i][0],
                maxmargin=profile['maxmargin'][i],entry=profile['weights'][i])
                for i,g in enumerate(resolver.groups)],pMax=profile['pMax'],
            iteration=self.report['iterations'],selected=move.uci(),value=value)
        return move,value,entries,{m.uci():p for m,p in policy.items()}

    def solve(self,*args,**kwargs):
        self.published=None
        move,row=super().solve(*args,**kwargs)
        p=self.published;names=p['actionNames'];engine=self.state.engine
        row['publishedAnalysis']=dict(iteration=p['iteration'],policy=p['policy'],selected=p['selected'],
            value=p['value'],pMax=p['pMax'],rootMass=p['rootMass'],zeroEntrance=p['zeroEntrance'],
            actionValues={names[k]:v for k,v in p['actionValues'].items()},
            groups=p['groupProfiles'],roots=[dict(root=r,fen=engine.node_fen(r),weight=w,
                actionValues={names[k]:v for k,v in vals})
                for r,w,vals in zip(p['roots'],p['rootWeights'],p['rootValues'])])
        return move,row
