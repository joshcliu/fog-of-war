"""Package the unchanged frozen v5 solver with a private, two-turn option policy."""
from copy import copy
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
from time import monotonic
from unittest.mock import patch
from zipfile import ZipFile

from benchmarks.opponent_slip.native import replace
from benchmarks.persistent_opponent.package_repair import wire
from benchmarks.search_value_checkpoint.package import index
from benchmarks.submission_composition.study import ROOT, read, save, sha, unpack

HERE = Path(__file__).resolve().parent
ARCHIVE = 'fogitos-strategic-options-rc1.zip'
NAME = 'Fogitos Strategic Options RC1'
ADAPTER = 'benchmarks/misty_deadline_contract/adapter.py'


def compose(plan, dest, library):
    parent = ROOT / plan['archives']['release']
    with ZipFile(parent) as old, ZipFile(dest, 'x') as archive:
        manifest = index(old)
        launch = replace(old.read('launch.py').decode(), plan['labels']['release'], NAME)
        adapter = old.read(ADAPTER).decode()
        adapter = replace(adapter, '        self.enum=LedgerEnumerator(side,seed)', '''        self.option_player = None
        if os.environ.get('FOGITOS_OPTIONS_OFF') != '1':
            from option_policy import Options, Player
            self.option_player = Player(Options(ROOT/'options.so', ROOT/'options-odds.json', ROOT/'options-head.json'))
        self.enum=LedgerEnumerator(side,seed)''')
        adapter = replace(adapter, '        self.accept(observations)', '''        prior_move = self.own.uci() if self.own is not None else None
        self.accept(observations)''')
        adapter = replace(adapter, '        self.own=chosen', '''        if self.option_player is not None:
            began = time.monotonic()
            end = min(final, began + .25)
            try:
                report = self.option_player.choose(row, prior_move, observations, end)
                move = chess.Move.from_uci(report['move'])
                if move != chosen and (move not in legal or time.monotonic() >= end):
                    report.update(reason='late or illegal option', move=chosen.uci())
                    self.option_player.pending = None
                else:
                    chosen = move
            except (ValueError, ArithmeticError) as exc:
                self.option_player.pending = None
                report = dict(native=chosen.uci(), move=chosen.uci(), reason='option integrity error', detail=str(exc))
            report.update(seconds=time.monotonic()-began, slackAtStart=final-began)
            row.update(strategicOption=report, move=chosen.uci(), decisionSeconds=time.monotonic()-start)
            if self.decision is not None:
                self.decision = (self.enum.snapshot, chosen.uci())
        self.own=chosen''')
        changes = {'launch.py':launch.encode(), ADAPTER:adapter.encode(), 'option_policy.py':(HERE/'policy.py').read_bytes(),
                   'options.so':library.read_bytes(), 'options-odds.json':(ROOT/plan['odds']).read_bytes(),
                   'options-head.json':(ROOT/plan['head']).read_bytes()}
        for name,data in changes.items():
            if name.endswith('.py'):
                compile(data,name,'exec')
            manifest['files'][name] = dict(sha256=sha256(data).hexdigest(), bytes=len(data))
        manifest.update(candidate=NAME, baseArchiveSha256=sha(parent), experimental=True, strengthScreenComplete=False,
                        arenaValidated=False, optionSources={k:v for k,v in plan['hashes'].items()
                          if k.endswith(('/options.cpp','/history.cpp','/belief.cpp','/strategic_options/policy.py'))})
        changes['package-manifest.json']=(json.dumps(manifest,indent=2)+'\n').encode()
        for entry in old.infolist():
            archive.writestr(copy(entry), changes[entry.filename] if entry.filename in changes else old.read(entry))
        for name in sorted(changes.keys()-set(old.namelist())):
            entry=copy(old.getinfo('thp_policy.py'))
            entry.filename=name
            archive.writestr(entry, changes[name])
    with ZipFile(dest) as archive:
        assert archive.testzip() is None and index(archive)==manifest
    assert dest.stat().st_size <= 128*1024**2
    return sha(dest)


def build(plan,out):
    compiler = ['c++','-O3','-std=c++17','-shared','-fPIC']
    library = out/'options.so'
    def compile_to(path):
        subprocess.run([*compiler, HERE/'options.cpp','-o',path],check=True)
    compile_to(library)
    compile_to(out/'reproduction.so')
    assert sha(library)==sha(out/'reproduction.so')
    archive=out/ARCHIVE
    digest=compose(plan,archive,library)
    with ZipFile(archive) as zipfile:
        assert sha256(zipfile.read('package-manifest.json')).hexdigest()==plan['expectedPackageManifest']
    assert sha(library)==plan['expectedLibrary']
    pkg=out/'option/package'
    unpack(archive,pkg,digest)
    records={}
    for mode,folder in [('frozen',out/'release/package'),('off',pkg),('enabled',pkg)]:
        trace=out/(mode+'-wire.jsonl')
        with patch.dict(os.environ,{'FOGITOS_OPTIONS_OFF':'1' if mode=='off' else '0'}):
            wire(ROOT/plan['python'],folder,trace,plan['wireSeed'])
        row,=map(json.loads,trace.read_text().splitlines())
        assert ('strategicOption' in row)==(mode=='enabled')
        records[mode]={k:row[k] for k in ('move','source','roots','digest')}
    assert records['frozen']==records['off']==records['enabled']
    # Run the very module from the frozen archive against a previously sealed Linux transfer input.
    import importlib.util
    spec=importlib.util.spec_from_file_location('packaged_options',pkg/'option_policy.py')
    module=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    player=module.Player(module.Options(pkg/'options.so',pkg/'options-odds.json',pkg/'options-head.json'))
    fixture=read(ROOT/plan['fixture'])
    start=monotonic()
    first=player.choose(fixture['row'],None,[fixture['view']],start+.25)
    assert first['reason']=='changed' and first['move']==fixture['chosen'] and player.pending
    assert all(abs(v-fixture['values'][m]) < 1e-8 for m,v in first['values'].items())
    pending=player.pending
    for prior,observations,expected in [(None,fixture['nextViews'],'expired'),(first['move'],['?'*64]*2,'unseen observation'),
                                        (first['move'],fixture['nextViews'],'used followup')]:
        player.pending=pending
        got=player.choose(fixture['nextGuard'],prior,observations,monotonic()+.25)
        assert got['reason']==expected and player.pending is None
        if expected=='used followup': assert got['move']==fixture['nextMove']
    receipt=dict(archive=digest, native=sha(library), compiler=subprocess.check_output(['c++','--version'],text=True).splitlines()[0],
                 flags=compiler[1:], frozenControl=records, privatePlan=first, secondMove=fixture['nextMove'])
    save(out/'qualification.json',receipt)
    return receipt
