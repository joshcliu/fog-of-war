"""Private opponent move probabilities using only NumPy, already bundled with frozen v5."""
import numpy as np


def softmax(x):
    values=np.exp(x-x.max(axis=-1,keepdims=True))
    return values/values.sum(axis=-1,keepdims=True)


def gelu(x):
    # Abramowitz and Stegun 7.1.26, maximum absolute erf error about 1.5e-7.
    z=x*np.float32(1/np.sqrt(2.))
    t=1/(1+np.float32(.3275911)*np.abs(z))
    poly=(((((1.061405429*t-1.453152027)*t)+1.421413741)*t-.284496736)*t+.254829592)*t
    erf=np.sign(z)*(1-poly*np.exp(-(z*z)))
    return x*(1+erf)*.5


class ReplyNet:
    def __init__(self,weights):
        with np.load(weights,allow_pickle=False) as arrays:
            self.w={name:arrays[name] for name in arrays.files}
        squares=np.arange(64)
        self.square_embedding=self.w["rank.weight"][squares//8]+self.w["file.weight"][squares%8]

    def linear(self,x,name):
        return x@self.w[name+".weight"].T+self.w[name+".bias"]

    def norm(self,x,name):
        centered=x-x.mean(axis=-1,keepdims=True)
        unit=centered/np.sqrt((centered*centered).mean(axis=-1,keepdims=True)+np.float32(1e-5))
        return unit*self.w[name+".weight"]+self.w[name+".bias"]

    def probabilities(self,tokens,context,actions):
        # tokens: seven observed 64-square boards. All moves refer to this same private history.
        features=self.w["symbol.weight"][tokens].transpose(1,0,2).reshape(64,-1)
        board=self.linear(np.concatenate((features,context.T),axis=1),"input")+self.square_embedding
        for i in range(3):
            layer=f"blocks.{i}."
            qkv=self.linear(self.norm(board,layer+"pre"),layer+"qkv")
            q,k,v=qkv.reshape(64,3,4,24).transpose(1,2,0,3)
            attention=softmax((q@k.transpose(0,2,1))*np.float32(1/np.sqrt(24.)))
            attended=(attention@v).transpose(1,0,2).reshape(64,96)
            board=board+self.linear(attended,layer+"merge")
            inner=self.linear(self.norm(board,layer+"ff.0"),layer+"ff.1")
            board=board+self.linear(gelu(inner),layer+"ff.3")
        board=self.norm(board,"blocks.3")
        n=len(actions)
        src,dst,role,prom=actions.T
        delta=(dst//8-src//8+7)*15+dst%8-src%8+7
        king=board[(tokens[0]==7).argmax()]
        pooled=board.mean(axis=0)
        mixed=np.concatenate((board[src],board[dst],np.broadcast_to(king,(n,96)),np.broadcast_to(pooled,(n,96)),
                              self.w["role.weight"][role],self.w["promotion.weight"][prom],self.w["displacement.weight"][delta]),axis=-1)
        logits,risk=self.linear(gelu(self.linear(mixed,"score.0")),"score.2").T
        return softmax(logits-np.logaddexp(0,risk))
