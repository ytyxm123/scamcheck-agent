import argparse
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
sys.path.insert(0,str(ROOT/'.run/phish360/packages'))
from benchmarks.phish360_v1.data import prepare

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--raw',default=str(ROOT/'.run/phish360/raw'))
    parser.add_argument('--output',default=str(ROOT/'.run/phish360/prepared-v1'))
    args=parser.parse_args();prepare(args.raw,args.output)
