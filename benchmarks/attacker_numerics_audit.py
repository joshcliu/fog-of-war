"""Read-only probability audit of the preserved first batch; no games or updates."""
import json
import os
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/'benchmarks')]
from run_depth_eval import verify_files
from sketch5_parallel import save,sha
import torch
from research.attacker.policy import load_model,batch
from research.attacker.data import replay_rows

def main():
    if os.uname().nodename!='sketch5.csail.mit.edu' or os.environ.get('FOW_GPU_PILOT')!='1':
        raise RuntimeError('Sketch5 GPU worker required')
    out=ROOT/'results/sketch5-attacker-parity-audit-2026-10-26';out.mkdir(exist_ok=False)
    source=ROOT/'results/sketch5-attacker-2026-10-26'
    verify_files(json.loads((source/'source-manifest.json').read_text()))
    torch.set_num_threads(1)
    torch.cuda.set_per_process_memory_fraction(8*1024**3/torch.cuda.get_device_properties(0).total_memory,0)
    rows=[];metadata=[]
    for game in sorted((source/'rollouts').glob('*/game')):
        replay=json.loads((game/'replay.json').read_text())
        record=json.loads((game/'decisions.json').read_text())
        extracted=replay_rows(replay,record['color']=='white')
        for number,(row,old) in enumerate(zip(extracted,record['decisions'])):
            row.update(old);rows.append(row);metadata.append({'game':game.parent.name,'decision':number,'old':old['logprob']})
    cpu=load_model(source/'warmstart.pt'); gpu=load_model(source/'warmstart.pt').cuda()
    results={'modelSha256':sha(source/'warmstart.pt'),'rows':len(rows),
        'initialSettings':{'matmulTf32':torch.backends.cuda.matmul.allow_tf32,'cudnnTf32':torch.backends.cudnn.allow_tf32}}
    with torch.no_grad():
        for name,device,model,size in [('cpu-single','cpu',cpu,1),('cuda-single','cuda',gpu,1),
                                      ('cuda-batch','cuda',gpu,32),('cuda-strict','cuda',gpu,32)]:
            if name=='cuda-strict':
                torch.backends.cuda.matmul.allow_tf32=False
                torch.backends.cudnn.allow_tf32=False
                torch.set_float32_matmul_precision('highest')
            errors=[];worst=[]
            for start in range(0,len(rows),size):
                part=rows[start:start+size];logits,_=model(*batch(part,device));lp=logits.log_softmax(-1)
                for i,row in enumerate(part):
                    error=abs(float(lp[i,row['selected']])-row['logprob']);errors.append(error)
                    if error>3e-4:worst.append(dict(metadata[start+i],error=error,recomputed=float(lp[i,row['selected']])))
            results[name]={'maxError':max(errors),'meanError':sum(errors)/len(errors),
                'aboveThreshold':len(worst),'worst':sorted(worst,key=lambda r:r['error'],reverse=True)[:8]}
    save(out/'summary.json',results);print(json.dumps(results,indent=2),flush=True)

if __name__=='__main__':main()
