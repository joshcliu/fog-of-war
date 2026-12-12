"""Independent closed-package hash audit and frozen-source decision parity."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'benchmarks')]
from benchmarks.compute_slot import compute_slot
from benchmarks.run_depth_eval import verify_files
from benchmarks.sketch5_parallel import hardware_gate, run_logged, save
from benchmarks.host_admission import HostAdmission


def read(path):
    return json.loads(Path(path).read_text())


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--plan', type=Path, required=True)
    a = p.parse_args(); plan = read(a.plan)
    assert read(ROOT/plan['preflightGate'])['passed']
    state = read(ROOT/'results/remote-jobs'/plan['afterJob']/'state.json')
    assert state['status'] == 'completed' and state['exitCode'] == 0
    proc = Path('/proc')/str(state['pid'])/'cmdline'
    assert not proc.exists() or plan['afterJob'].encode() not in proc.read_bytes()
    out = ROOT/plan['output']; out.mkdir(exist_ok=False, parents=True)
    progress = dict(status='waiting for compute', attempts=[], pairs=[], strengthEvidence=False)
    def record(**kw):
        progress.update(kw, checkedAt=datetime.now(timezone.utc).isoformat());save(out/'progress.json',progress)
    record()
    try:
        with compute_slot(plan['id']) as slot:
            verify_files(plan); save(out/'protocol.json',plan); save(out/'hardware.json',hardware_gate())
            base = ROOT/plan['exportOutput']; payload = base/'payload'
            package = read(payload/'package-manifest.json'); summary = read(base/'summary.json')
            archive_path = base/'misty-v2-rc1-unvalidated.zip'
            assert summary['exportPassed'] and sha(archive_path) == summary['zipSha256']
            expected = set(package['files']) | {'package-manifest.json'}
            with zipfile.ZipFile(archive_path) as archive:
                assert len(archive.namelist()) == len(expected) and set(archive.namelist()) == expected
                for name in expected:
                    digest = sha(payload/name)
                    assert hashlib.sha256(archive.read(name)).hexdigest() == digest
                    if name != 'package-manifest.json':
                        assert digest == package['files'][name]['sha256']
            save(out/'archive-audit.json',dict(passed=True, files=len(expected), zipSha256=sha(archive_path)))
            manifest = read(ROOT/plan['manifest'])
            admission = HostAdmission(plan['hostAdmission'],plan['resources']['cpuAffinity'],out/'host-admission')
            for index,seed in enumerate(plan['seeds']):
                record(status='waiting for host readiness',active=None)
                admission.wait(str(seed)); results = {}
                for arm in (('source','package') if index%2 == 0 else ('package','source')):
                    verify_files(plan); label=f'{seed}-{arm}'; folder=out/label
                    prefix=payload if arm=='package' else ROOT
                    source=payload/'src' if arm=='package' else ROOT/plan['source']/'src'
                    site=payload/'runtime/site-packages' if arm=='package' else ROOT/plan['site']
                    sf=payload/'runtime/stockfish' if arm=='package' else ROOT/manifest['stockfish']
                    command=[manifest['python'],ROOT/'benchmarks/misty_thp/launch.py','--mode','off','--',
                        manifest['python'],'-I','-S','-B',ROOT/'benchmarks/misty_v2_parity/probe.py',
                        '--root',prefix,'--source',source,'--site',site,'--stockfish',sf,
                        '--case',ROOT/plan['case'],'--seed',seed,'--output',folder/'result.json']
                    attempt=dict(seed=seed,arm=arm,status='running');progress['attempts'].append(attempt)
                    record(status='fixed-work parity',active=label)
                    execution=run_logged(command,folder,0,timeout=120,slot_fd=slot)
                    attempt.update(execution,status='completed' if execution['returncode']==0 else 'failed');record()
                    assert execution['returncode']==0 and execution['peakProcessTreeRssBytes']<3*1024**3
                    results[arm]=read(folder/'result.json');assert results[arm]['passed']
                assert results['source']['fingerprint']==results['package']['fingerprint'],'Relocation changed decision'
                progress['pairs'].append(dict(seed=seed,matched=True));record(active=None)
            verify_files(plan)
            save(out/'gate.json',dict(passed=True,pairs=progress['pairs'],processes=4,
                zipSha256=sha(archive_path),defaultChanged=False,uploaded=False,strengthEvidence=False,
                arenaValidated=False,next='Fresh strong-opponent evaluation; actual course sandbox not tested.'))
            record(status='completed; archive and fixed-work parity passed')
    except BaseException as error:
        record(status='failed; preserve evidence',error=repr(error),active=None);raise


if __name__=='__main__':main()
