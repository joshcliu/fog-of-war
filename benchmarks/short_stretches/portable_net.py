class Portable:
    # The upstream engine venv need not have a numerical training stack installed.
    def __init__(self,d):
        w,self.b,v,c=d['weights'];self.cols=list(zip(*w));self.v=[r[0] for r in v];self.c=c[0]
    def scores(self,x):
        return [self.c+sum(v*max(0,b+sum(a*z for a,z in zip(row,col))) for b,col,v in zip(self.b,self.cols,self.v)) for row in x]

