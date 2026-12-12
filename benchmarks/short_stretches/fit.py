"""Fit and seal a hidden-action proposal on Sketch5; referee positions are supervised hypotheses, never live bot inputs."""
from pathlib import Path
import argparse,hashlib,json,os,sys
from concurrent.futures import ProcessPoolExecutor
from collections import defaultdict
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
from benchmarks.compute_slot import compute_slot
from benchmarks.short_stretches.proposal import Transcript, features

def read(p):return json.loads(Path(p).read_text())
def save(p,v):
    p=Path(p); t=p.with_suffix('.saving');t.write_text(json.dumps(v,allow_nan=False));t.replace(p)
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def initcpu(cpus):
    import multiprocessing
    os.sched_setaffinity(0,{cpus[(multiprocessing.current_process()._identity[-1]-1)%len(cpus)]})
def extract(arg):
    import numpy as np
    from referee import FowBoard,observation,fow_moves
    game,folder=arg
    ref=read(ROOT/game['path']); moves=ref['moves']; frames=ref['frames']; b=FowBoard()
    hs={side:Transcript() for side in ('white','black')}
    for f in frames:
        for side,h in hs.items():h.append(f[side])
    X=[]; n=[]; y=[]; hidden=[]; future=[]; mask=[]
    for s,u in enumerate(moves):
        side='black' if b.turn else 'white'; h=hs[side]
        assert observation(b,side=='white')==h.views[s] and b.fen(en_passant='fen').split()[:4]==frames[s]['fen'].split()[:4]
        # One fixed target horizon per historical move. Exclude the terminal observation.
        length=(5,3,1)[(s+game['index'])%3]
        q=s+length
        if q<len(frames)-1:
            candidates=sorted(fow_moves(b),key=lambda m:m.uci())
            j=[m.uci() for m in candidates].index(u)
            if len(candidates)>1:
                n.append(len(candidates)); y.append(j);future.append(length>1)
                for m in candidates:
                    X.append(features(b,m,h,s,q))
                    mask.append(features(b,m,h,s,s+1) if length>1 and game['split']!='train' else X[-1])
                    hidden.append(all(h.views[k][sq]=='?' for k in (s,s+1) for sq in (m.from_square,m.to_square)))
        b.push_uci(u)
    p=folder/('%04d.npz'%game['index'])
    np.savez(p,x=np.asarray(X,'f'),n=np.asarray(n,'i'),y=np.asarray(y,'i'),hidden=np.asarray(hidden,bool),
             future=np.asarray(future,bool),mask=np.asarray(mask if game['split']!='train' else [],'f'))
    return [game['index'],len(n)]
def train(plan,out):
    import numpy as np, torch
    from torch import nn
    from benchmarks.short_stretches.proposal import Net
    from tempfile import TemporaryDirectory
    from multiprocessing import get_context
    cpus=sorted(os.sched_getaffinity(0))[::2][:32]
    with TemporaryDirectory(prefix='features-',dir=out) as tmp:
        folder=Path(tmp)
        with ProcessPoolExecutor(len(cpus),mp_context=get_context('fork'),initializer=initcpu,initargs=(cpus,)) as pool:
            sizes=list(pool.map(extract,[(g,folder) for g in plan['games']]))
        save(out/'sample-counts.json',sizes)
        device='cpu'
        import subprocess
        try:
            lines=subprocess.check_output(['nvidia-smi','--query-gpu=index,memory.free,utilization.gpu','--format=csv,noheader,nounits'],text=True).splitlines()
            choices=[(int(m),int(i)) for i,m,u in (a.split(',') for a in lines) if int(m)>4096 and int(u)<25]
            if torch.cuda.is_available() and choices:
                device='cuda:'+str(max(choices)[1]);torch.cuda.set_per_process_memory_fraction(.15,device)
        except (ValueError,OSError,subprocess.SubprocessError):pass
        torch.manual_seed(plan['trainSeed']); torch.set_num_threads(3); rng=np.random.default_rng(plan['trainSeed'])
        def examples(split):
            rows=[]
            for g in plan['games']:
                if g['split']!=split:continue
                with np.load(folder/('%04d.npz'%g['index'])) as ar:
                    x,n,y,h,f,k=(ar[z] for z in ('x','n','y','hidden','future','mask'));o=0
                    for m,j,late in zip(n,y,f):
                        rows.append((x[o:o+m],int(j),h[o:o+m],late,k[o:o+m] if len(k) else None,g['index']));o+=m
            return rows
        tr=examples('train'); d=tr[0][0].shape[1]
        net=nn.Sequential(nn.Linear(d,48),nn.ReLU(),nn.Linear(48,1)).to(device)
        opt=torch.optim.AdamW(net.parameters(),lr=.002)
        loss=[]
        for ep in range(9):
            epoch=[]
            order=rng.permutation(len(tr))
            for j in range(0,len(order),160):
                batch=[tr[i] for i in order[j:j+160]]; m=max(len(r[0]) for r in batch)
                data=np.zeros((len(batch),m,d),'f'); legal=np.zeros((len(batch),m),bool)
                for i,(v,*_) in enumerate(batch):data[i,:len(v)]=v;legal[i,:len(v)]=True
                pred=net(torch.from_numpy(data).to(device)).squeeze(-1).masked_fill(~torch.from_numpy(legal).to(device),-1e8)
                l=nn.functional.cross_entropy(pred,torch.tensor([r[1] for r in batch],device=device))
                opt.zero_grad();l.backward();opt.step();epoch.append(l.item())
            loss.append(float(np.mean(epoch)))
        w=[net[0].weight.T,net[0].bias,net[2].weight.T,net[2].bias]
        model={'weights':[a.detach().cpu().tolist() for a in w],'input':d,'horizons':[1,3,5],'fitGames':sum(g['split']=='train' for g in plan['games'])}
        save(out/'model.json',model); native=Net(model)
        with torch.no_grad():
            assert np.allclose(native.scores(tr[0][0]),net(torch.tensor(tr[0][0],device=device)).cpu().numpy().ravel(),atol=2e-5)
        def score(split):
            groups=defaultdict(list)
            for x,j,h,late,k,g in examples(split):
                if not late or not h[j] or h.sum()<2:continue
                sel=np.flatnonzero(h); ix=int(np.where(sel==j)[0][0]); vals=[]
                for fs in (x,k):
                    z=native.scores(fs[sel]);vals.append(float(np.logaddexp.reduce(z-z[ix])))
                groups[g].append([np.log(len(sel)),*vals])
            means=[np.mean(t,axis=0) for t in groups.values()]
            u,full,masked=map(float,np.mean(means,axis=0))
            return dict(games=len(groups),hiddenDecisions=sum(map(len,groups.values())),uniformNLL=u,bridgeNLL=full,immediateOnlyNLL=masked)
        val=score('validation'); test=score('test')
        return dict(model=sha(out/'model.json'),device=device,cpus=cpus,epochs=loss,validation=val,test=test,
            passed=all(k['games']>=16 and k['hiddenDecisions']>=100 and k['bridgeNLL']+.02<k['uniformNLL'] and k['bridgeNLL']<k['immediateOnlyNLL'] for k in (val,test)))
def main(path):
    p=read(path)
    with compute_slot(p['id']):
        out=ROOT/p['output'];out.mkdir(exist_ok=False);save(out/'protocol.json',p)
        for n,h in {**p['hashes'],**p['remoteHashes']}.items():assert sha(ROOT/n)==h,n
        save(out/'progress.json',{'status':'extracting grouped private examples and fitting'})
        r=train(p,out); save(out/'gate.json',r); save(out/'progress.json',{'status':'qualified' if r['passed'] else 'failed offline gate'})
        print(json.dumps(r),flush=True)
if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--plan',required=True);main(parser.parse_args().plan)
