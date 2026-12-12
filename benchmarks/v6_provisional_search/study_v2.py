"""Restore the qualified engine startup environment for the private replay probe."""
from pathlib import Path
import shutil
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.misty_thp.launch import state
from benchmarks.v6_provisional_search import study


def main(path):
    if state() != 1:
        raise RuntimeError("Use the same process-local THP-off launcher as the matches")
    with tempfile.TemporaryDirectory() as directory:
        stage=Path(directory)
        shutil.copyfile(study.HERE/"preview.hpp",stage/"preview.hpp")
        source=(study.HERE/"replay.cpp").read_text()
        needle="        Shadow helper(side,seed,argv[3]);"
        if source.count(needle)!=1:
            raise RuntimeError("Unexpected replay source")
        admitted = """        std::string lock_path=std::string(argv[0])+".startup.lock";
        int lock=open(lock_path.c_str(),O_RDWR|O_CREAT|O_CLOEXEC,0600);
        if(lock<0 || flock(lock,LOCK_EX)) throw std::runtime_error("Startup lock failed");
        std::cerr<<"starting engine"<<std::endl;
        Shadow helper(side,seed,argv[3]);
        std::cerr<<"ready"<<std::endl;
        close(lock);"""
        (stage/"replay.cpp").write_text("#include <sys/file.h>\n" + source.replace(needle,admitted))
        study.HERE=stage
        study.run(path)


if __name__=="__main__":
    main(Path(sys.argv[1]))

