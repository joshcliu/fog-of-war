"""Synthetic CPU/CUDA qualification before any public labels are read."""
import argparse
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
import torch
from benchmarks.public_policy.learning_fit import setup
from benchmarks.public_policy.learning_model import contracts
from benchmarks.public_policy.learning_data import save


def main():
    p=argparse.ArgumentParser();p.add_argument('--seed',type=int,required=True);p.add_argument('--output',type=Path,required=True)
    a=p.parse_args();setup();assert torch.cuda.is_available() and torch.cuda.device_count()==1
    total=torch.cuda.get_device_properties(0).total_memory;torch.cuda.set_per_process_memory_fraction(min(.9,16*1024**3/total),0)
    save(a.output,dict(**contracts(a.seed,True),labelsRead=False,fitsStarted=0,torch=torch.__version__,
                       gpu=torch.cuda.get_device_name()))


if __name__=='__main__':main()
