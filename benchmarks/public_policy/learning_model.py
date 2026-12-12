"""Small legal-action proposals. The network has no access to metadata or truth."""
import torch
from torch import nn


class Policy(nn.Module):
    def __init__(self, arm):
        super().__init__();assert arm in ('linear','current','memory');self.arm=arm
        self.linear=nn.Linear(20,1,bias=False)
        if arm!='linear':
            channels=20 if arm=='current' else 34
            self.encoder=nn.Sequential(nn.Conv2d(channels,16,3,padding=1),nn.ReLU(),
                                       nn.Conv2d(16,16,3,padding=1),nn.ReLU())
            self.summary=nn.Sequential(nn.Flatten(),nn.Linear(16*64,32),nn.Tanh())
            self.promotion=nn.Embedding(5,4)
            self.actor=nn.Sequential(nn.Linear(32+32+4+20,32),nn.ReLU(),nn.Linear(32,1))

    def forward(self, features, actions, descriptors, mask):
        logits=self.linear(descriptors).squeeze(-1)
        if self.arm!='linear':
            spatial=self.encoder(features[:,:20] if self.arm=='current' else features)
            summary=self.summary(spatial);squares=spatial.flatten(2).transpose(1,2)
            a=squares.gather(1,actions[:,:,0,None].expand(-1,-1,16))
            b=squares.gather(1,actions[:,:,1,None].expand(-1,-1,16))
            joined=torch.cat((summary[:,None,:].expand(-1,actions.shape[1],-1),a,b,
                              self.promotion(actions[:,:,2]),descriptors),dim=-1)
            logits=logits+self.actor(joined).squeeze(-1)
        logits=logits.masked_fill(~mask,-torch.inf)
        return .9*torch.softmax(logits,dim=-1)+.1*mask/mask.sum(dim=-1,keepdim=True)


def contracts(seed, cuda):
    torch.manual_seed(seed);reports=[]
    x=torch.randn(4,34,8,8);actions=torch.randint(0,64,(4,11,3));actions[:,:,2]%=5
    hands=torch.randn(4,11,20);mask=torch.ones(4,11,dtype=torch.bool);mask[:,-2:]=False
    mask[0,1:]=False
    for arm in ('linear','current','memory'):
        model=Policy(arm);p=model(x,actions,hands,mask)
        assert torch.isfinite(p).all() and (p[~mask]==0).all()
        assert torch.allclose(p.sum(-1),torch.ones(4)) and (p[mask]>0).all()
        assert p[0,0]==1
        permutation=torch.arange(10,-1,-1)
        assert torch.allclose(model(x,actions[:,permutation],hands[:,permutation],mask[:,permutation]),p[:,permutation],atol=1e-6)
        if arm!='memory':
            changed=x.clone();changed[:,20:]+=100
            assert torch.equal(model(changed,actions,hands,mask),p)
        loss=-p[:,0].log().mean();loss.backward()
        assert all(t.grad is not None and torch.isfinite(t.grad).all() for t in model.parameters())
        discrepancy=0.
        if cuda:
            gpu=Policy(arm).cuda();gpu.load_state_dict(model.state_dict())
            gp=gpu(x.cuda(),actions.cuda(),hands.cuda(),mask.cuda())
            assert torch.allclose(gp.cpu(),p,atol=1e-5,rtol=1e-5)
            (-gp[:,0].log().mean()).backward()
            for a,b in zip(model.parameters(),gpu.parameters()):
                discrepancy=max(discrepancy,float((a.grad-b.grad.cpu()).abs().max()))
                assert torch.allclose(a.grad,b.grad.cpu(),atol=1e-5,rtol=1e-4)
        reports.append(dict(arm=arm,passed=True,cudaChecked=cuda,maximumGradientDiscrepancy=discrepancy))
    return dict(passed=True,arms=reports)
