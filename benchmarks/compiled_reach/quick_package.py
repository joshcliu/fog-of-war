"""Freeze the quick-standby anytime source into two independent Linux packages."""
from copy import copy
import hashlib
import json
from pathlib import Path
from zipfile import ZipFile

from benchmarks.opponent_slip.native import replace
from benchmarks.search_value_checkpoint.package import index
from benchmarks.submission_composition.study import ROOT,sha,save,unpack

NAMES={'fixed':'Fogitos Anytime Fixed 128 RC2','growth':'Fogitos Anytime Growth 128 RC2'}


def build(parent,source,out,arm):
    assert arm in NAMES
    archive=out/f'fogitos-anytime-{arm}-128-rc2.zip'
    with ZipFile(parent) as src,ZipFile(archive,'x') as dst:
        manifest=index(src)
        changes={f'correctness/source/{n}':(source/n).read_bytes()
                 for n in ('src/fow_bounded.py','src/fow_chess/cfr/gt_cfr.py','src/fow_chess/engine_v2.py')}
        policy='benchmarks/misty_catastrophe_shortcircuit/policy.py'
        code=src.read(policy).decode()
        anchor='        fow_bounded.ENABLE_TREE_REFINEMENT = True'
        code=replace(code,anchor,anchor+f'''
        fow_bounded.ENABLE_DEADLINE_REFINEMENT = True
        fow_bounded.ENABLE_QUICK_STANDBY = True
        fow_bounded.ENABLE_STAGED_EXPANSION = {arm=='growth'}
        fow_bounded.ENABLE_ANYTIME_GROWTH = {arm=='growth'}
''')
        changes[policy]=code.encode()
        shortcut='benchmarks/misty_catastrophe_shortcircuit/patch.py'
        engine='correctness/source/src/fow_chess/engine_v2.py'
        changes[shortcut]=replace(src.read(shortcut).decode(),
            hashlib.sha256(src.read(engine)).hexdigest(),hashlib.sha256(changes[engine]).hexdigest()).encode()
        adapter='benchmarks/misty_deadline_contract/adapter.py'
        anchor="        row['wideRefinement']"
        changes[adapter]=replace(src.read(adapter).decode(),anchor,'''        kept=getattr(turn,'fully_checked_decision',None)
        row['anytimeSearch']=dict(
            growth=fow_bounded.ENABLE_ANYTIME_GROWTH,
            staged=fow_bounded.ENABLE_STAGED_EXPANSION,
            nodeCeiling=(fow_bounded.GROWTH_NODE_CEILING if fow_bounded.ENABLE_ANYTIME_GROWTH else fow_bounded.MAX_TREE_NODES),
            atomicExpansions=getattr(turn,'atomic_expansions',0),
            maxAtomicSeconds=getattr(turn,'atomic_expansion_max_seconds',0.),
            decisionRefreshes=getattr(turn,'decision_refreshes',0),
            checkedKind=kept.get('kind') if kept else None,
            quickStandby=runtime.ENABLE_QUICK_STANDBY,
            checkedMove=kept['move'].uci() if kept else None,
            checkedIterations=kept['iterations'] if kept else 0,
            checkedEndpoint=kept['endpoint'] if kept else None,
            checkedDigest=kept['digest'] if kept else None,
            usedCheckedCheckpoint=getattr(turn,'used_checked_checkpoint',False))
'''+anchor).replace('fow_bounded.ENABLE_ANYTIME_GROWTH','runtime.ENABLE_ANYTIME_GROWTH').replace('fow_bounded.ENABLE_STAGED_EXPANSION','runtime.ENABLE_STAGED_EXPANSION').replace('fow_bounded.GROWTH_NODE_CEILING','runtime.GROWTH_NODE_CEILING').replace('fow_bounded.MAX_TREE_NODES','runtime.MAX_TREE_NODES').encode()
        # The adapter's runtime import is named runtime; its source is pinned.
        assert 'import fow_bounded as runtime' in src.read(adapter).decode()
        changes['launch.py']=replace(src.read('launch.py').decode(),manifest['candidate'],NAMES[arm]).encode()
        for name,data in changes.items():
            compile(data,name,'exec')
            manifest['files'][name]=dict(bytes=len(data),sha256=hashlib.sha256(data).hexdigest())
        manifest.update(candidate=NAMES[arm],baseArchiveSha256=sha(parent),experimental=True,
                        arenaValidated=False,anytimeGrowth=arm=='growth')
        changes['package-manifest.json']=(json.dumps(manifest,indent=2)+'\n').encode()
        for entry in src.infolist():
            dst.writestr(copy(entry),changes[entry.filename] if entry.filename in changes else src.read(entry))
    folder=out/arm/'package'
    folder.parent.mkdir(exist_ok=False)
    unpack(archive,folder,sha(archive))
    return dict(archive=str(archive.relative_to(ROOT)),sha256=sha(archive),label=NAMES[arm],
                sourceSha256=sha(source/'src/fow_bounded.py'),nativeUnchanged=True)
