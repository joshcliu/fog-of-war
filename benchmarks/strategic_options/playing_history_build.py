"""Compose a checkpoint with the identical v5 solver, history weights and post-defense leaf."""
import ast
from copy import copy
from hashlib import sha256
import json
from pathlib import Path
from zipfile import ZipFile

from benchmarks.opponent_slip.native import replace
from benchmarks.search_value_checkpoint.package import index
from benchmarks.strategic_options.build import ADAPTER,NAME as PARENT
from benchmarks.strategic_options.history_plans import HERE,MODEL,RATES
from benchmarks.submission_composition.study import ROOT,sha

NAME='Fogitos History Plans RC1'
ARCHIVE='fogitos-history-plans-rc1.zip'
RUNTIME=('benchmarks/conditional_king/policy.py','benchmarks/private_danger/king_filter.py',
         'benchmarks/private_danger/predict.py','benchmarks/private_danger/histogram.py','benchmarks/king_posterior/runtime.py')


def helpers():
    # Bundle the exact two functions used to seal the four-arm transfer panel.
    source=(HERE/'history_plans.py').read_text()
    functions=[ast.get_source_segment(source,n) for n in ast.parse(source).body
               if isinstance(n,ast.FunctionDef) and n.name in ('root_weights','weighted_solver')]
    assert len(functions)==2
    imports=('from copy import copy\nfrom ctypes import POINTER,c_double\nfrom types import SimpleNamespace\n'
             'from benchmarks.private_danger.histogram import king_square\n')
    return (imports+'\n\n'+'\n\n'.join(functions)+'\n').encode()


def compose(reference,destination,library):
    with ZipFile(reference) as parent,ZipFile(destination,'x') as archive:
        manifest=index(parent)
        assert manifest['candidate']==PARENT
        launch=replace(parent.read('launch.py').decode(),PARENT,NAME)
        src=parent.read(ADAPTER).decode()
        src=replace(src,"            from option_policy import Options, Player\n            self.option_player = Player(Options(ROOT/'options.so', ROOT/'options-odds.json', ROOT/'options-head.json'))",
                       "            from playing_history import HistoryPlayer\n            self.option_player = HistoryPlayer(ROOT,side)")
        changes={'launch.py':launch.encode(),ADAPTER:src.encode(),'options.so':library.read_bytes(),
                 'playing_history.py':(HERE/'playing_history.py').read_bytes(),'weighted_options.py':helpers(),
                 'options-king-model.json':MODEL.read_bytes(),'options-king-rates.json':RATES.read_bytes()}
        changes.update({name:(ROOT/name).read_bytes() for name in RUNTIME})
        for name,data in changes.items():
            if name.endswith('.py'):compile(data,name,'exec')
            manifest['files'][name]=dict(bytes=len(data),sha256=sha256(data).hexdigest())
        manifest.update(candidate=NAME,strategicOptionsParent=sha(reference),historyModel=sha(MODEL),experimental=True,
                        arenaValidated=False,strengthScreenComplete=False,
                        privatePlanInputs={n:sha(HERE/n) for n in ('history_plans.py','reply_material.hpp','options.cpp','playing_history.py')})
        changes['package-manifest.json']=(json.dumps(manifest,indent=2)+'\n').encode()
        for entry in parent.infolist():
            archive.writestr(copy(entry),changes[entry.filename] if entry.filename in changes else parent.read(entry))
        for name in sorted(changes.keys()-set(parent.namelist())):
            entry=copy(parent.getinfo('thp_policy.py'));entry.filename=name;archive.writestr(entry,changes[name])
    with ZipFile(destination) as archive:
        assert archive.testzip() is None and index(archive)==manifest and destination.stat().st_size<128*1024**2
    return sha(destination)
