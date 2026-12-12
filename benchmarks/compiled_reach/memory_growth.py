"""Measured process-memory admission for the frozen Growth RC3 experiment.

This patches disposable packages only. RSS admission is a soft safeguard, not
an allocator guarantee; the experiment retains its OS address-space backstop.
"""
from copy import copy
import hashlib
import json
from zipfile import ZipFile

from benchmarks.opponent_slip.native import replace
from benchmarks.search_value_checkpoint.package import index
from benchmarks.submission_composition.study import ROOT, sha, unpack

LABEL = 'Fogitos Memory Growth 128 RC1'
ARCHIVE = 'fogitos-memory-growth-128-rc1.zip'
RUNTIME = '''

# Experimental Linux candidate; the release and all default settings stay intact.
ENABLE_MEMORY_GROWTH = False
MEMORY_RSS_LIMIT = 2 * 1024**3
MEMORY_RSS_RESERVE = 256 * 1024**2
MEMORY_VIRTUAL_LIMIT = 6 * 1024**3
MEMORY_VIRTUAL_RESERVE = 512 * 1024**2

def memory_growth_active():
    return ENABLE_MEMORY_GROWTH and anytime_growth_active()

def _memory_snapshot():
    import os
    # Current process residency, not the lifetime high-water mark. Count the
    # belief, native solver workspace and Python objects together with the tree.
    with open('/proc/self/statm') as handle:
        virtual, resident = map(int, handle.read().split()[:2])
    page = os.sysconf('SC_PAGE_SIZE')
    if min(virtual, resident, page) <= 0:
        raise ValueError('invalid process memory reading')
    return resident * page, virtual * page

def sample_search_memory(turn):
    start = time.monotonic()
    turn.memory_samples = getattr(turn, 'memory_samples', 0) + 1
    try:
        rss, virtual = _memory_snapshot()
    except (OSError, ValueError):
        turn.memory_read_failed = True
        return None
    finally:
        turn.memory_sample_seconds = getattr(turn, 'memory_sample_seconds', 0.) + time.monotonic()-start
    if not hasattr(turn, 'memory_start_rss'):
        turn.memory_start_rss = rss
    turn.memory_rss, turn.memory_virtual = rss, virtual
    turn.memory_peak_rss = max(getattr(turn, 'memory_peak_rss', 0), rss)
    turn.memory_peak_virtual = max(getattr(turn, 'memory_peak_virtual', 0), virtual)
    return rss, virtual

def memory_expansion_allowed(eng):
    if not memory_growth_active():
        return True
    turn = CURRENT
    if getattr(turn, 'growth_frozen', False):
        return False
    value = sample_search_memory(turn)
    reason = ('measurement_unavailable' if value is None else
              'rss_headroom' if value[0] >= MEMORY_RSS_LIMIT - MEMORY_RSS_RESERVE else
              'virtual_headroom' if value[1] >= MEMORY_VIRTUAL_LIMIT - MEMORY_VIRTUAL_RESERVE else None)
    if reason is not None:
        raw = eng.engine if isinstance(eng, EqProxy) else eng
        turn.growth_frozen = True
        turn.growth_frozen_nodes = int(raw.tree_kluss_sizes()[0])
        turn.growth_frozen_after_checkpoint = turn.solution.iterations if turn.solution else 0
        turn.memory_freeze_reason = reason
        return False
    return True

_node_ceiling_before_memory = search_node_ceiling
def search_node_ceiling():
    # Native node indices remain finite. This representational bound is never
    # the playing resource budget; admission below is in measured bytes.
    return (2**63 - 1) if memory_growth_active() else _node_ceiling_before_memory()

_expansion_before_memory = expansion_allowed
def expansion_allowed(eng):
    return memory_expansion_allowed(eng) and _expansion_before_memory(eng)

_refinement_before_memory = refinement_stop
def refinement_stop():
    if _refinement_before_memory():
        return True
    if memory_growth_active():
        turn = CURRENT
        turn.memory_refinement_checks = getattr(turn, 'memory_refinement_checks', 0) + 1
        if turn.memory_refinement_checks % 32 == 1:
            value = sample_search_memory(turn)
            if value is None or value[0] >= MEMORY_RSS_LIMIT or value[1] >= MEMORY_VIRTUAL_LIMIT:
                turn.refinement_stop_reason = 'memory_publication'
                return True
    return False

def memory_growth_report(turn):
    if ENABLE_MEMORY_GROWTH:
        sample_search_memory(turn)
    return dict(enabled=ENABLE_MEMORY_GROWTH,
        nodeCeiling=None if ENABLE_MEMORY_GROWTH else GROWTH_NODE_CEILING,
        rssLimitBytes=MEMORY_RSS_LIMIT, rssReserveBytes=MEMORY_RSS_RESERVE,
        virtualLimitBytes=MEMORY_VIRTUAL_LIMIT, virtualReserveBytes=MEMORY_VIRTUAL_RESERVE,
        samples=getattr(turn, 'memory_samples', 0),
        sampleSeconds=getattr(turn, 'memory_sample_seconds', 0.),
        startRssBytes=getattr(turn, 'memory_start_rss', None),
        sampledPeakRssBytes=getattr(turn, 'memory_peak_rss', None),
        sampledPeakVirtualBytes=getattr(turn, 'memory_peak_virtual', None),
        growthFrozen=bool(getattr(turn, 'growth_frozen', False)),
        freezeReason=getattr(turn, 'memory_freeze_reason', None),
        measurementFailed=bool(getattr(turn, 'memory_read_failed', False)),
        stopReason=getattr(turn, 'refinement_stop_reason', None))
'''


def patch_source(source):
    path = source/'src/fow_bounded.py'
    code = path.read_text()
    assert 'ENABLE_MEMORY_GROWTH' not in code
    code = replace(code, '    start = time.monotonic()\n    children = raw.expand_node(node_id, persp_white)',
        '''    # The evaluator may have allocated memory since leaf admission.
    # Refuse before mutating; the existing seeded leaf remains valid.
    if not memory_expansion_allowed(raw):
        return 0
    start = time.monotonic()
    children = raw.expand_node(node_id, persp_white)''')
    code = replace(code, '    # A deadline that arrived during this small transaction',
        '''    if memory_growth_active():
        sample_search_memory(CURRENT)
    # A deadline that arrived during this small transaction''')
    code += RUNTIME
    compile(code, str(path), 'exec')
    path.write_text(code)


def build(parent, source, out):
    archive = out/ARCHIVE
    with ZipFile(parent) as src, ZipFile(archive, 'x') as dst:
        manifest = index(src)
        changes = {'correctness/source/src/fow_bounded.py': (source/'src/fow_bounded.py').read_bytes()}
        name = 'benchmarks/misty_catastrophe_shortcircuit/policy.py'
        changes[name] = replace(src.read(name).decode(),
            '        fow_bounded.ENABLE_ANYTIME_GROWTH = True',
            '        fow_bounded.ENABLE_ANYTIME_GROWTH = True\n        fow_bounded.ENABLE_MEMORY_GROWTH = True').encode()
        name = 'benchmarks/misty_deadline_contract/adapter.py'
        code = replace(src.read(name).decode(),
            'nodeCeiling=(runtime.GROWTH_NODE_CEILING if runtime.ENABLE_ANYTIME_GROWTH else runtime.MAX_TREE_NODES),',
            'nodeCeiling=(None if runtime.ENABLE_MEMORY_GROWTH else (runtime.GROWTH_NODE_CEILING if runtime.ENABLE_ANYTIME_GROWTH else runtime.MAX_TREE_NODES)),')
        code = replace(code, "        row['preExpansionCheckpoint']", "        row['memoryGrowth'] = runtime.memory_growth_report(turn)\n        row['preExpansionCheckpoint']")
        changes[name] = code.encode()
        changes['launch.py'] = replace(src.read('launch.py').decode(), manifest['candidate'], LABEL).encode()
        for name, blob in changes.items():
            compile(blob, name, 'exec')
            manifest['files'][name] = dict(bytes=len(blob), sha256=hashlib.sha256(blob).hexdigest())
        manifest.update(candidate=LABEL, baseArchiveSha256=sha(parent), memoryGrowth=True,
                        experimental=True, arenaValidated=False)
        changes['package-manifest.json'] = (json.dumps(manifest, indent=2)+'\n').encode()
        for entry in src.infolist():
            dst.writestr(copy(entry), changes.get(entry.filename, src.read(entry)))
    with ZipFile(parent) as old, ZipFile(archive) as new:
        assert old.namelist() == new.namelist()
        assert {n for n in old.namelist() if old.read(n) != new.read(n)} == set(changes)
        assert all(old.read(n) == new.read(n) for n in old.namelist()
                   if n.endswith('.so') or n.endswith('/stockfish'))
    unpack(archive, out/'package', sha(archive))
    return dict(archive=str(archive.relative_to(ROOT)), sha256=sha(archive), label=LABEL,
                nativeAndEvaluatorUnchanged=True, changedFiles=sorted(changes))
