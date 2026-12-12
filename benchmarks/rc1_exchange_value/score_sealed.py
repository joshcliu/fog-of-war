"""Finish the post-forecast report from preserved probabilities after serialization failed."""
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from benchmarks.rc1_exchange_value.destinations import OUT,read,save,score,sha
def main():
    source=read(OUT/"serialization-failure.json")
    assert sha(OUT/"seal.json")==source["seal"] and sha(OUT/"labels.json")==source["partialLabels"]
    assert all(sha(OUT/(name+".json"))==digest for name,digest in source["inputs"].items())
    dest=OUT.with_name(OUT.name+"-score-v3");dest.mkdir(exist_ok=False)
    save(dest/"provenance.json",dict(repair=source,scorer=sha(Path(__file__).with_name("destinations.py"))))
    score(dest,read(OUT/"forecasts.json"))

if __name__=="__main__":main()
