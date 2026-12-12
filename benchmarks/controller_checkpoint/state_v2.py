"""Explicit between-decision state plus completed private UCI query replay.

Only the frozen fresh-tree controller is supported. No arbitrary pickle, process
fork, replay of referee history, or claim of a byte-identical Stockfish process.
"""
from collections import OrderedDict
from dataclasses import asdict
import hashlib
import json
import math
from pathlib import Path
import time

def encode(x):
    import chess
    from fow_chess.opening_book import BookAction
    if type(x) is BookAction:
        return {'type':'book-action','kind':x.kind,'move':encode(x.move),'note':x.note,'history':x.history_fingerprint}
    if x is None or type(x) in (str,int,bool):return x
    if type(x) is float:assert math.isfinite(x);return x
    if isinstance(x,chess.Move):return {'type':'move','uci':x.uci()}
    if type(x) in (tuple,list):return {'type':'tuple' if type(x) is tuple else 'list','items':[encode(v) for v in x]}
    if type(x) in (dict,OrderedDict):return {'type':'ordered' if type(x) is OrderedDict else 'dict','items':[[encode(k),encode(v)] for k,v in x.items()]}
    raise TypeError('Unclassified state type: '+str(type(x)))

def decode(x):
    import chess
    if not isinstance(x,dict):return x
    kind=x['type']
    if kind=='book-action':
        from fow_chess.opening_book import BookAction
        assert set(x)=={'type','kind','move','note','history'} and x['kind'] in ('force','block')
        return BookAction(x['kind'],decode(x['move']),x['note'],x['history'])
    if kind=='move':assert set(x)=={'type','uci'};return chess.Move.from_uci(x['uci'])
    assert set(x)=={'type','items'}
    if kind in ('list','tuple'):
        values=[decode(v) for v in x['items']];return tuple(values) if kind=='tuple' else values
    assert kind in ('dict','ordered');ctor=OrderedDict if kind=='ordered' else dict
    return ctor((decode(k),decode(v)) for k,v in x['items'])

def attrs(obj,exclude):return {k:encode(v) for k,v in vars(obj).items() if k not in exclude}
def restore_attrs(obj,values):
    for k,v in values.items():setattr(obj,k,decode(v))
def digest(x):return hashlib.sha256(json.dumps(x,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()

class Queries:
    def __init__(self,sf):
        assert sf.use_lean and sf.threads==1 and sf.restart_count==0
        self.sf=sf;self.client=sf._engine;self.rows=[];self.pending=[];self.failed=False
        send=self.client._send;go=self.client._go_read
        self.original_send=send;self.original_go=go
        def record_send(command):
            assert command.startswith(('position ','setoption name MultiPV value ','go depth ')),command
            self.pending.append(command);return send(command)
        def record_go():
            try:
                result=go();self.rows.append(dict(commands=list(self.pending),result=encode(result)))
                self.pending.clear();return result
            except BaseException:
                self.failed=True;raise
        self.client._send=record_send;self.client._go_read=record_go

    def detach(self):
        self.client._send=self.original_send;self.client._go_read=self.original_go

    def validate(self):
        reader=self.client.p.stdout
        assert self.sf._engine is self.client and self.sf.restart_count==0
        assert not self.failed and not self.pending and not reader.pending and not reader.search_active
        assert reader.stops==reader.hard_kills==reader.drains==0
        assert self.client.p.poll() is None
        return dict(queries=len(self.rows),sha256=digest(self.rows),leafDepth=self.client._leaf_depth,multipv=self.client._multipv)

    def replay(self,rows,seconds):
        assert not self.rows;start=time.monotonic()
        for i,row in enumerate(rows):
            assert time.monotonic()-start<seconds,'UCI reconstruction exceeded allowance'
            commands=row['commands'];assert commands and commands[-1].startswith('go depth ')
            assert commands[-1]==f'go depth {self.client._leaf_depth} movetime 500'
            for command in commands[:-1]:
                assert command.startswith(('position ','setoption name MultiPV value '))
                self.client._send(command)
                if command.startswith('setoption name MultiPV value '):self.client._multipv=int(command.rsplit(' ',1)[1])
            result=self.client._go_read()
            assert encode(result)==row['result'],f'UCI replay mismatch at query {i}'
        assert self.rows==rows;self.validate()
        return dict(queries=len(rows),seconds=time.monotonic()-start,matched=True)

ENGINE_EXCLUDE={'rules','_variant_hooks','enumerator','_stockfish','_eq_engine','rng','gadget_blueprint',
    'last_solution','last_purified','_catastrophe_prune','_commit_material_check'}
STRATEGY_EXCLUDE={'_engine','_time_manager','_policies','_telemetry_fh'}
BLUEPRINT_EXCLUDE={'_rules','_sf'}

def invariant(c):
    import fow_bounded
    e=c.strategy._engine
    assert fow_bounded.CURRENT is None and not e.carryover_infosets and not e.carryover_subtree and not e.structural_carry
    assert not c.strategy._clock_time_enabled and not c.strategy._capture_telemetry
    assert c.strategy._telemetry_fh is None
    from fow_chess.opening_book import OpeningBook
    assert all(type(p) is OpeningBook and set(vars(p))=={'_entries'} for p in c.strategy._policies)
    assert c.enum.rescue_end is None and e.rules.name=='chess'
    assert type(e.gadget_blueprint).__name__=='CarryoverBlueprint'
    assert set(vars(c))=={'catastrophe_shortcircuit','strategy','enum','history','side','own','decision'}

def capture(c,queries,folder):
    invariant(c);info=queries.validate();e=c.strategy._engine
    blob=bytes(c.enum.native.private_checkpoint())
    state=dict(schema='fogitos-controller-replay-v2',side=c.side,own=encode(c.own),
        engine=attrs(e,ENGINE_EXCLUDE),rng=encode(e.rng.getstate()),strategy=attrs(c.strategy,STRATEGY_EXCLUDE),
        policies=[attrs(p,set()) for p in c.strategy._policies],
        blueprint=attrs(e.gadget_blueprint,BLUEPRINT_EXCLUDE),history=attrs(c.history,set()),
        ledger=attrs(c.enum,{'native','snapshot'}),snapshot=asdict(c.enum.snapshot) if c.enum.snapshot else None,
        stockfish=attrs(e._stockfish,{'_engine'}),uci=info,queries=queries.rows,
        beliefSha256=hashlib.sha256(blob).hexdigest(),diagnosticRawGuards=True,
        droppedDiagnostics=['last_solution','last_purified','decision'],
        discardedNextSolveResetTree=True,stockfishReconstructedByCommands=True)
    with (folder/'belief.bin').open('xb') as f:f.write(blob)
    with (folder/'state.json').open('x') as f:json.dump(state,f,allow_nan=False);f.write('\n')
    return dict(path=str(folder/'state.json'),sha256=digest(state),beliefSha256=state['beliefSha256'],uci=info,
                bytes=(folder/'state.json').stat().st_size+len(blob))

def restore(c,queries,path,mode,seconds):
    import fow_rust
    from benchmarks.misty_deadline_contract.adapter import Snapshot
    invariant(c);e=c.strategy._engine;state=json.loads(Path(path).read_text())
    assert state['schema']=='fogitos-controller-replay-v2' and state['side']==c.side and state['diagnosticRawGuards']
    assert [attrs(p,set()) for p in c.strategy._policies]==state['policies'],'Opening book differs from pinned constructor'
    blob=Path(path).with_name('belief.bin').read_bytes();assert hashlib.sha256(blob).hexdigest()==state['beliefSha256']
    assert mode in ('replay','cold')
    replay=queries.replay(state['queries'],seconds) if mode=='replay' else dict(queries=0,matched=False,intentionalColdAblation=True)
    if mode=='replay':assert queries.validate()==state['uci']
    e.enumerator=c.enum;e.rng.setstate(decode(state['rng']))
    restore_attrs(e,state['engine']);restore_attrs(c.strategy,state['strategy']);restore_attrs(e.gadget_blueprint,state['blueprint'])
    restore_attrs(c.history,state['history']);restore_attrs(c.enum,state['ledger'])
    c.enum.native=fow_rust.BoundedBelief.from_private_checkpoint(blob)
    c.enum.snapshot=Snapshot(**state['snapshot']) if state['snapshot'] else None
    restore_attrs(e._stockfish,state['stockfish']);c.own=decode(state['own']);c.decision=None
    # Frozen engine resets and reseeds this tree before using it next turn.
    e._eq_engine=None;e.last_solution=None;e.last_purified=None
    assert e._stockfish._engine is queries.client and bytes(c.enum.native.private_checkpoint())==blob
    assert attrs(e,ENGINE_EXCLUDE)==state['engine'] and attrs(c.strategy,STRATEGY_EXCLUDE)==state['strategy']
    assert attrs(e.gadget_blueprint,BLUEPRINT_EXCLUDE)==state['blueprint']
    assert attrs(c.history,set())==state['history'] and attrs(c.enum,{'native','snapshot'})==state['ledger']
    assert attrs(e._stockfish,{'_engine'})==state['stockfish'] and encode(e.rng.getstate())==state['rng']
    invariant(c)
    return dict(passed=True,mode=mode,replay=replay,stateSha256=digest(state),beliefSha256=state['beliefSha256'])
