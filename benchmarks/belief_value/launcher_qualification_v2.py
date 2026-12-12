"""Linux qualification of exact-file imports before any model is fitted."""
import argparse
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.belief_value.data import read, save, sha


PROBE = r'''
import importlib.util,json,pathlib,sys,types
root=pathlib.Path(sys.argv[1]);sys.path.insert(0,str(root))
spec=importlib.util.find_spec('scripts')
ordinary=dict(origin=spec.origin,locations=list(spec.submodule_search_locations or [])) if spec else None
def load(name,path):
    spec=importlib.util.spec_from_file_location(name,path)
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    assert module.ROOT==root
    return module
worker=load('_worker_qualification',root/'scripts/learning/remote_worker_v2.py')
model=load('_model_qualification',root/'benchmarks/belief_value/model_study_v2.py')
client=load('_client_qualification',root/'scripts/remote_learning_v3.py')
assert all(callable(m.main)for m in (worker,model,client))
import subprocess
help_result=subprocess.run([sys.executable,'-B',str(root/'scripts/learning/remote_worker_v2.py'),'--help'],
    cwd='/tmp',capture_output=True,text=True,timeout=15)
assert help_result.returncode==0,help_result.stderr
assert 'launch' in help_result.stdout and 'worker' in help_result.stdout

shadow=types.ModuleType('scripts');shadow.__path__=[];sys.modules['scripts']=shadow
worker2=load('_worker_shadow_qualification',root/'scripts/learning/remote_worker_v2.py')
model2=load('_model_shadow_qualification',root/'benchmarks/belief_value/model_study_v2.py')
assert sys.modules['scripts'] is shadow and callable(worker2.process_tree)
process_spec=importlib.util.spec_from_file_location('_process_contract_qualification',root/'scripts/learning/process_tree.py')
process=importlib.util.module_from_spec(process_spec);process_spec.loader.exec_module(process)
contract=process.contracts();assert contract['passed']
print(json.dumps(dict(passed=True,python=sys.version,executable=sys.executable,
    ordinaryScriptsResolution=ordinary,exactFileImports=True,forcedNamespaceCollision=True,
    processTree=contract,actualWorkerCliPassed=True,modelsFitted=0)))
'''


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--plan', type=Path, required=True)
    args = parser.parse_args()
    plan = read(args.plan)
    with compute_slot(plan['id']):
        output = ROOT / plan['output']; output.mkdir(exist_ok=False)
        save(output / 'protocol.json', plan)
        pins = dict(plan['hashes'])
        before = {name: sha(ROOT / name) for name in pins}
        save(output / 'inputs-before.json', before)
        assert before == pins
        failed = True
        try:
            reports = []
            for index, python in enumerate(plan['interpreters']):
                command = [python if python.startswith('/') or python == 'python3' else str(ROOT / python),
                           '-B', '-c', PROBE, str(ROOT)]
                result = subprocess.run(command, cwd='/tmp', capture_output=True, text=True, timeout=60)
                save(output / f'probe-{index}.json', dict(command=command, returncode=result.returncode,
                     stdout=result.stdout, stderr=result.stderr))
                assert result.returncode == 0, result.stderr
                report = json.loads(result.stdout); assert report['passed']; reports.append(report)
            save(output / 'result.json', dict(passed=True, interpreters=reports, fitsStarted=0,
                                             predictionsMade=0, strengthEvidence=False))
            failed = False
        except BaseException as error:
            save(output / 'failure.json', dict(error=repr(error))); raise
        finally:
            after = {name: sha(ROOT / name) for name in pins}
            save(output / 'inputs-after.json', after)
            save(output / 'terminal.json', dict(failed=failed or after != pins,
                                               provenancePassed=after == pins))
            assert after == pins


if __name__ == '__main__':
    main()
