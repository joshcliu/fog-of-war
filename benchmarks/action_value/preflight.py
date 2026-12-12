"""CPU-only feature/model contracts under the corpus parent's compute ownership."""
import argparse
import json
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from benchmarks.action_value.storage import read,sha
from benchmarks.action_value.features import extract,privacy_contract
from benchmarks.action_value.model import contracts
from benchmarks.public_policy.learning_data import contracts as encoding_contracts

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--plan',type=Path,required=True);a=ap.parse_args();plan=read(a.plan)
    import torch
    teacher=ROOT/plan['learning']['teacher']['checkpoint'];assert sha(teacher)==plan['learning']['teacher']['sha256']
    state=torch.load(teacher,map_location='cpu',weights_only=True);assert state['arm']=='current'
    features=[];privacy=[]
    for path in plan['developmentParents']:
        parent=read(ROOT/path);privacy.append(privacy_contract(parent));features.append(extract(parent))
    result=contracts(features,state['state'],plan['learning']['contractSeed'])
    result['privacy']=privacy;result['teacherSha256']=sha(teacher);result['encoding']=encoding_contracts()
    import numpy
    result['environment']=dict(python=sys.version,torch=torch.__version__,numpy=numpy.__version__)
    print(json.dumps(result))

if __name__=='__main__':main()
