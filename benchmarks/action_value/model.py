"""Action-conditioned continuation scores with a frozen public-policy encoder."""
import numpy as np
import torch
from torch import nn
from benchmarks.action_value.features import ALLOWED
from benchmarks.public_policy.learning_data import encode
from benchmarks.public_policy.learning_model import Policy

def arrays(rows):
    features=[];actions=[];numeric=[]
    for row in rows:
        assert set(row)==ALLOWED and len(row['actions'])==len(row['search'])==2
        x,a,d=encode(row['private']);ix=[row['private']['legal'].index(m) for m in row['actions']]
        s=np.asarray(row['search'],dtype=np.float32);assert s.shape==(2,12)
        features.append(x);actions.append(a[ix]);numeric.append(np.concatenate((d[ix],s),axis=1))
    values=[np.stack(x) for x in (features,actions,numeric)]
    assert all(np.isfinite(v).all() for v in values)
    return [torch.from_numpy(v) for v in values]

class ActionValue(nn.Module):
    def __init__(self,arm,teacher_state):
        super().__init__();assert arm in ('calibration','representation');self.arm=arm
        self.linear=nn.Linear(32,1)
        if arm=='representation':
            self.teacher=Policy('current');self.teacher.load_state_dict(teacher_state)
            self.teacher.requires_grad_(False)
            self.residual=nn.Sequential(nn.Linear(100,32),nn.ReLU(),nn.Linear(32,1))

    def forward(self,features,actions,numeric):
        logits=self.linear(numeric).squeeze(-1)
        if self.arm=='representation':
            with torch.no_grad():
                spatial=self.teacher.encoder(features[:,:20]);summary=self.teacher.summary(spatial)
                squares=spatial.flatten(2).transpose(1,2)
                origin=squares.gather(1,actions[:,:,0,None].expand(-1,-1,16))
                target=squares.gather(1,actions[:,:,1,None].expand(-1,-1,16))
                representation=torch.cat((summary[:,None].expand(-1,2,-1),origin,target,
                    self.teacher.promotion(actions[:,:,2])),dim=-1)
            logits=logits+self.residual(torch.cat((representation,numeric),dim=-1)).squeeze(-1)
        return logits

def contracts(features,teacher_state,seed):
    torch.set_num_threads(1);torch.manual_seed(seed);values=arrays(features);reports=[]
    for arm in ('calibration','representation'):
        model=ActionValue(arm,teacher_state);before={k:v.clone() for k,v in model.state_dict().items()}
        prediction=model(*values);assert prediction.shape==(len(features),2) and torch.isfinite(prediction).all()
        perm=model(values[0],values[1][:,[1,0]],values[2][:,[1,0]])
        assert torch.allclose(prediction[:,[1,0]],perm,atol=1e-6,rtol=1e-6)
        target=torch.linspace(0,1,len(features)*2).reshape(len(features),2)
        optimizer=torch.optim.AdamW([p for p in model.parameters() if p.requires_grad],lr=.001)
        loss=nn.functional.binary_cross_entropy_with_logits(prediction,target);loss.backward()
        assert all(p.grad is not None and torch.isfinite(p.grad).all() for p in model.parameters() if p.requires_grad)
        optimizer.step()
        assert any(not torch.equal(v,before[k]) for k,v in model.state_dict().items() if not k.startswith('teacher.'))
        assert all(torch.equal(v,before[k]) for k,v in model.state_dict().items() if k.startswith('teacher.'))
        bad=dict(features[0],outcome='1-0')
        try:arrays([bad])
        except AssertionError:pass
        else:raise AssertionError('Outcome accepted as feature')
        reports.append(dict(arm=arm,passed=True,permutationEquivariant=True,frozenEncoder=True,
            trainableParameters=sum(p.numel() for p in model.parameters() if p.requires_grad)))
    return dict(passed=True,arms=reports,rows=len(features),seed=seed)
