"""Native commit-history integration and CPU/GPU numerical identity gates."""
import json
import subprocess
import numpy as np
import torch
from sketch5_parallel import ROOT,LINUX,save,sha
import run_clock_smoke as checks
from research.residual_attacker.policy import Memory,Policy,batch,candidate_rows


def run(out,snapshot):
    preflight=out/'preflight'
    source=(ROOT/'benchmarks/time_management/replay_probe.cpp').read_text()
    source=checks.replace_once(source,'std::string line; std::getline(std::cin,line);',
        'std::string line,last; std::getline(std::cin,line);')
    source=checks.replace_once(source,'else if (line.rfind("move ",0)==0) agent.record_move(parse_move(line.substr(5)));',
        'else if (line.rfind("move ",0)==0) {if(line.substr(5)!=last)agent.reset_search();agent.record_move(parse_move(line.substr(5)));}')
    source=checks.replace_once(source,'auto move=agent.choose(180.0);','auto move=agent.choose(180.0);last=uci(move);')
    probe_source=preflight/'commit_probe.cpp';probe_source.write_text(source)
    probe=preflight/'commit-probe'
    checks.run_checked(['g++','-std=c++17','-O2','-pthread','-I',str(LINUX/'incumbent/native'),
        str(probe_source),'-o',str(probe)],'build-commit-probe')
    replay_path=ROOT/'results/research-round-2026-10-20/root-budget-128-41001/41001-white.json'
    frames=json.loads(replay_path.read_text())['frames'];report={'colors':{},'replaySha256':sha(replay_path)}
    examples=[];overrides=0
    for color in ('white','black'):
        side=color=='white';lines=[f'{int(side)} 32 16 798001']
        adapter=['fow',f'{"w" if side else "b"} 180 2'];count=0;selected_frames=[]
        for i,frame in enumerate(frames[:-1]):
            lines.append('observe '+frame[color]);adapter.append(frame[color])
            selected_frames.append(frame)
            if (frame['ply']%2==0)==side:
                actual=frames[i+1]['move']
                lines.extend(['solve','move '+actual]);adapter.extend(['180','commit '+actual]);count+=1
                if count==4:break
        frozen=checks.run_checked([str(probe),str(LINUX/'incumbent/reference/assets/stockfish14')],
            'commit-frozen-'+color,input_text='\n'.join(lines)+'\n')
        native=checks.run_checked([str(snapshot/'reference/assets/obscuro'),'--engine',str(snapshot/'reference/assets/stockfish14'),
            '--mode','research','--rounds','32','--serial','--worlds','16','--seed','798001','--residual-offer'],
            'commit-adapter-'+color,input_text='\n'.join(adapter)+'\n')
        expected=[json.loads(l) for l in frozen.splitlines()]
        offers=[json.loads(l[6:]) for l in native.splitlines() if l.startswith('offer ')]
        acks=[l[5:] for l in native.splitlines() if l.startswith('move ')]
        if len(expected)!=4 or len(offers)!=4 or len(acks)!=4:raise ValueError('Commit trace incomplete')
        for old,new in zip(expected,offers):
            for key,value in old.items():
                if 'Seconds' in key:continue
                actual=new['baseline'] if key=='move' else new.get(key)
                if actual!=value:raise ValueError(f'Actual-move history mismatch {color} {key}: {actual} != {value}')
        memory=Memory(side);cursor=0
        for frame in selected_frames:
            memory.observe(frame[color])
            if (frame['ply']%2==0)==side:
                examples.append(candidate_rows(offers[cursor],memory))
                overrides+=acks[cursor]!=offers[cursor]['baseline']
                import chess
                memory.record(chess.Move.from_uci(acks[cursor]));cursor+=1
        report['colors'][color]={'decisions':4,'mismatches':[],'committedMoves':acks}
    if overrides<1:raise ValueError('Integration fixture exercised no alternate move')
    torch.manual_seed(798027);model=Policy().eval()
    # Exercise nonzero corrections, including masked single-action positions.
    with torch.no_grad():model.actor.weight.normal_(0,.03)
    with torch.no_grad():cpu=model(*batch(examples,'cpu'))[0].log_softmax(-1)
    with torch.no_grad():gpu=model.cuda()(*batch(examples,'cuda'))[0].log_softmax(-1).cpu()
    error=float((cpu-gpu).abs().max())
    if error>3e-4:raise ValueError('Strict CPU/GPU residual probability audit failed')
    report.update(passed=True,overriddenCommits=overrides,cpuGpuMaxLogprobError=error,
        featureSources='Private observations, own actions, and incumbent search output only')
    save(preflight/'integration-summary.json',report)
    return report
