"""Frozen predictor, shared private support, paired sampling audit on Sketch5."""
from datetime import datetime,timezone
import gzip
import json
import math
from pathlib import Path
import shutil
import struct
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'benchmarks'),str(ROOT/'vendor/mit-starter')]
from compute_slot import compute_slot
from sketch5_parallel import LINUX,hardware_gate,run_logged,save,sha
from run_depth_eval import verify_files
from opponent_model.audit import fingerprint,summarize
from referee import FowBoard,observation

PLAN=ROOT/'benchmarks/plans/sketch5-opponent-proposals-2026-10-26.json'
OUT=ROOT/'results/sketch5-opponent-proposals-2026-10-26'
SUPPORT=ROOT/'benchmarks/opponent_model'


def prepare(case,plan):
    path=ROOT/case['source']
    if sha(path)!=case['sourceSha256']:raise ValueError('Source replay changed')
    replay=json.loads(path.read_text()); side=case['color']=='white'
    board=FowBoard(); lines=[f"{int(side)} {case['diagnosticSeed']} 1000000 4096 256 {plan['trialsPerQuery']}"]
    labels=[]; policy=[]; targets=iter(plan['queryPlies']); target=next(targets,None)
    for index,frame in enumerate(replay['frames'][:-1]):
        if frame['ply']>plan['maxPly']:break
        if observation(board,side)!=frame[case['color']]:raise ValueError('Referee/private observation mismatch')
        lines.append('observe '+frame[case['color']])
        if board.turn==side:
            if target is not None and frame['ply']>=target:
                lines.append('query '+str(frame['ply']))
                fen=board.fen(en_passant='fen',promoted=True)
                labels.append({'ply':frame['ply'],'fingerprint':fingerprint(fen),'fen':fen})
                target=next(targets,None)
            lines.append('move '+replay['frames'][index+1]['move'])
        else:
            # Label-only prediction invocation is separate from private inference.
            policy.append(replay['frames'][index+1]['move']+' '+board.fen(en_passant='fen',promoted=True))
        board.push_uci(replay['frames'][index+1]['move'])
    return '\n'.join(lines)+'\n',labels,'\n'.join(policy)+'\n'


def main():
    OUT.mkdir(exist_ok=False); plan=json.loads(PLAN.read_text()); cases=[]
    progress={'startedAt':datetime.now(timezone.utc).isoformat(),'planSha256':sha(PLAN),
              'status':'waiting for remote compute slot','completedCases':0,'strengthGames':0,'defaultChanged':False}
    def checkpoint(**values):
        progress.update(values,checkedAt=datetime.now(timezone.utc).isoformat());save(OUT/'progress.json',progress)
    checkpoint()
    try:
        with compute_slot('Opponent-model posterior and distinct-root diagnostic') as fd:
            hardware_gate();frozen=json.loads((LINUX/'locked-plan.json').read_text());verify_files(frozen)
            for name,digest in plan['frozenInputsSha256'].items():
                if sha(ROOT/name)!=digest:raise ValueError('Preregistered frozen input changed: '+name)
            checkpoint(status='building isolated diagnostic and regression checks')
            snapshot=OUT/'source';shutil.copytree(LINUX/'incumbent/native',snapshot/'native')
            shutil.copytree(SUPPORT,snapshot/'opponent_model',ignore=shutil.ignore_patterns('__pycache__'))
            files=[PLAN,Path(__file__),ROOT/'tests/test_opponent_proposals.py',ROOT/'vendor/mit-starter/referee.py',
                ROOT/'benchmarks/compute_slot.py',ROOT/'benchmarks/sketch5_parallel.py',ROOT/'benchmarks/run_depth_eval.py']
            files.extend(p for p in SUPPORT.glob('*') if p.is_file())
            files.extend(p for p in snapshot.rglob('*') if p.is_file())
            files.extend(ROOT/c['source'] for c in plan['cases'])
            locked={'expectedFilesSha256':{str(p.relative_to(ROOT)):sha(p) for p in files}}
            save(OUT/'locked-artifacts.json',locked)
            def run(command,folder,timeout=180,input_text=None):
                result=run_logged(command,OUT/folder,0,slot_fd=fd,timeout=timeout,input_text=input_text)
                if result['returncode']:raise ValueError(f'{folder} failed; artifacts preserved')
                return result
            run([sys.executable,'-m','unittest','discover','-s','tests','-p','test_opponent_proposals.py','-v'],'gate-tests')
            includes=['-I',snapshot/'native','-I',snapshot/'opponent_model']
            for name,source in [('native-tests',snapshot/'native/tests.cpp'),
                                ('proposal-tests',snapshot/'opponent_model/sampler_tests.cpp'),
                                ('proposal-probe',snapshot/'opponent_model/probe.cpp')]:
                run(['g++','-std=c++17','-O2','-pthread',*includes,source,'-o',OUT/name],'build-'+name)
                if name.endswith('tests'):run([OUT/name],name+'-run')
            run([OUT/'proposal-probe','fingerprint'],'fingerprint-check')
            if (OUT/'fingerprint-check/stdout.txt').read_text().strip()!=fingerprint(FowBoard().fen(en_passant='fen',promoted=True)):
                raise ValueError('Native/referee state fingerprint mismatch')
            save(OUT/'preflight-summary.json',{'passed':True,'probeSha256':sha(OUT/'proposal-probe'),
                'sourceUnchanged':True,'experimentalSamplerOnly':True,'botIntegrated':False})
            locked['expectedFilesSha256'][str((OUT/'proposal-probe').relative_to(ROOT))]=sha(OUT/'proposal-probe')
            save(OUT/'locked-artifacts.json',locked)
            for index,case in enumerate(plan['cases']):
                verify_files(frozen);verify_files(locked);hardware_gate()
                checkpoint(status='private-history diagnostic',activeCase=index,completedCases=len(cases))
                private,labels,policy=prepare(case,plan)
                folder=f'cases/{index:02d}';save(OUT/folder/'audit-labels.json',labels)
                execution=run([OUT/'proposal-probe','--support-dir',OUT/folder/'inference'],folder+'/inference',timeout=plan['maxCaseSeconds'],input_text=private)
                # Only now, after all inference for the stream, join truth labels.
                source=OUT/folder/'inference/stdout.txt'
                outputs=[json.loads(line) for line in source.read_text().splitlines()]
                if len(outputs)!=len(labels):raise ValueError('Missing private diagnostic rows')
                rows=[]
                for row,label in zip(outputs,labels):
                    if row['ply']!=label['ply']:raise ValueError('Wrong observation/label alignment')
                    key=label['fingerprint'];item={k:v for k,v in row.items() if not isinstance(v,dict)}
                    item.update(family=case['family'],weightedTrueMass=row['weightedPosterior'].get(key,0),
                        uniformTrueMass=row['uniformPosterior'].get(key,0))
                    if row['valid']:
                        support=OUT/folder/'inference'/f"support-{row['ply']}.bin"
                        raw=support.read_bytes()
                        if len(raw)!=8*row['states']:raise ValueError('Incomplete support audit')
                        item['trueInSharedSupport']=any(value==int(key,16) for value, in struct.iter_unpack('<Q',raw))
                        with gzip.open(support.with_suffix('.bin.gz'),'wb') as dest:dest.write(raw)
                        support.unlink() # Complete membership evidence is retained compressed.
                        for mode in ('baseline','legacy','uniqueWeighted','uniqueUniform'):
                            item[mode+'Hit']=row[mode]['hits'].get(key,0)/plan['trialsPerQuery']
                            item[mode+'Distinct']=row[mode]['meanDistinct']
                            item[mode+'Seconds']=row[mode]['meanSeconds']
                            if mode!='legacy' and item[mode+'Distinct']!=row['requested']:
                                raise ValueError('Root breadth mismatch')
                            if item[mode+'Hit'] and not item['trueInSharedSupport']:
                                raise ValueError('Sample includes state absent from shared support')
                    rows.append(item)
                with source.open('rb') as inp,gzip.open(source.with_suffix('.txt.gz'),'wb') as dest:
                    shutil.copyfileobj(inp,dest)
                source.unlink() # Raw evidence preserved losslessly in gzip.
                run([OUT/'proposal-probe','policy'],folder+'/prediction',input_text=policy)
                predictions=[]
                for line in (OUT/folder/'prediction/stdout.txt').read_text().splitlines():
                    r=json.loads(line);r.update(family=case['family'],modeledNll=-math.log(r['probability']),uniformNll=-math.log(r['uniform']))
                    predictions.append(r)
                evidence={**case,'rows':rows,'predictions':predictions,'execution':execution}
                save(OUT/folder/'audit.json',evidence);cases.append(evidence)
                report=summarize(cases);save(OUT/'diagnostic-summary.json',report)
                checkpoint(completedCases=len(cases),summary=report,activeCase=None)
                print('Completed',len(cases),'of24 private streams; informative queries',report['informativeQueries'],flush=True)
            report=summarize(cases,complete=True);save(OUT/'diagnostic-summary.json',report)
            verify_files(frozen);verify_files(locked)
            evidence=[p for p in OUT.rglob('*') if p.is_file() and p.name not in ('progress.json','evidence-manifest.json')]
            save(OUT/'evidence-manifest.json',{'expectedFilesSha256':{str(p.relative_to(ROOT)):sha(p) for p in evidence}})
            checkpoint(status='complete; mechanism gate passed; separate integration study required' if report['mechanismGatePassed']
                else 'complete; mechanism gate failed or inconclusive; no strength games',summary=report)
            print(json.dumps(report,indent=2),flush=True)
    except BaseException as error:
        checkpoint(status='stopped; review required',error=repr(error));raise

if __name__=='__main__':main()
