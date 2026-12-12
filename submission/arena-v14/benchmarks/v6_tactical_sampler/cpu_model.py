"""Single-position CPU inference for the frozen sim-belief network."""
import numpy as np
from math import erf


def norm(x,weight,bias,axes):
    center=x-x.mean(axis=axes,keepdims=True)
    return center/np.sqrt((center*center).mean(axis=axes,keepdims=True)+1e-5)*weight+bias


def softmax(x,axis):
    ex=np.exp(x-x.max(axis=axis,keepdims=True))
    return ex/ex.sum(axis=axis,keepdims=True)


class Forecast:
    def __init__(self,weights):
        with np.load(weights) as w:self.w={k:w[k] for k in w}

    def cnn(self,x,key,d=1):
        w=self.w[key+'.weight'];b=self.w[key+'.bias'][:,None,None]
        if w.shape[-1]==1:return (w[:,:,0,0]@x.reshape(x.shape[0],64)).reshape(-1,8,8)+b
        p=np.pad(x,((0,0),(d,d),(d,d)))
        patches=np.stack([p[:,i*d:i*d+8,j*d:j*d+8] for i in range(3) for j in range(3)],axis=1)
        return (w.reshape(w.shape[0],-1)@patches.reshape(-1,64)).reshape(-1,8,8)+b

    def act(self,x,key):
        y=x.reshape(8,-1);z=norm(y,1.,0.,1).reshape(x.shape)*self.w[key+'.weight'][:,None,None]+self.w[key+'.bias'][:,None,None]
        return z/(1+np.exp(-z))

    def block(self,x,key,d):
        h=self.cnn(self.act(x,key+'.0'),key+'.2',d)
        return x+self.cnn(self.act(h,key+'.3'),key+'.5')

    def __call__(self,x):
        current=x[0];w=self.w
        inp=np.concatenate((np.eye(14,dtype='f')[current].T,np.eye(7,dtype='f')[x[1]].T,
              np.log1p(x[2:9].astype('f'))/5.27,x[9:11],x[11:17].astype('f')/8,x[17:18].astype('f')/160))
        h=self.cnn(inp.reshape(-1,8,8),'project')+w['position'][0]
        h=self.block(h,'local.0.block',1);h=self.block(h,'local.1.block',2)
        h=h.reshape(-1,64).T
        def ln(x,key):return norm(x,w['global_mix.'+key+'.weight'],w['global_mix.'+key+'.bias'],-1)
        def linear(x,key):return x@w['global_mix.'+key+'.weight'].T+w['global_mix.'+key+'.bias']
        sa='global_mix.self_attn.'
        qkv=ln(h,'norm1')@w[sa+'in_proj_weight'].T+w[sa+'in_proj_bias']
        q,k,v=[a.reshape(64,4,16).transpose(1,0,2) for a in np.split(qkv,3,axis=1)]
        attention=softmax((q@k.transpose(0,2,1))*.25,-1)@v
        h=h+linear(attention.transpose(1,0,2).reshape(64,64),'self_attn.out_proj')
        feed=linear(ln(h,'norm2'),'linear1')
        gelu=.5*feed*(1+np.fromiter((erf(float(i)*.7071067811865476) for i in feed.ravel()),
                                      dtype='f',count=feed.size).reshape(feed.shape))
        h=h+linear(gelu,'linear2')
        h=self.block(h.T.reshape(-1,8,8),'out.0.block',1)
        logits=self.cnn(self.act(h,'out.1'),'out.3').reshape(7,64).T
        king=softmax(np.where(current==13,logits[:,6],-1e4),0)*float(not (current==12).any())
        return np.column_stack((softmax(logits[:,:6],1)*(1-king[:,None]),king))
