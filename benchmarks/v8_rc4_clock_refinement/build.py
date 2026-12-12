"""Build both instrumented seats on a private copy of the verified RC4 installation."""
from pathlib import Path
import shutil
import subprocess
from benchmarks.v7_belief_tail.engine_study import replace_once
from benchmarks.v8_wide_checkpoint import study as rc4

HERE=Path(__file__).resolve().parent
FLAG="FOGITOS_RC4_SOLVER_TOPUP"


def build(p,out):
    rc4.setup(p,out)
    scratch=rc4.base.paths(p)
    installed=scratch/"refined"
    shutil.copytree(scratch/"combined",installed)
    hashes={}
    for side in rc4.field.SIDES:
        source=installed/("native-"+side)
        header=source/"search.hpp"
        original=rc4.package.SOURCES[side]/"search.hpp"
        assert rc4.grid.engine.digest(header)==rc4.grid.engine.digest(original)
        body=replace_once(header.read_text(),'phase="settle";double settle_end','double lastOrdinaryPass=0.;\n        phase="settle";double settle_end')
        body=replace_once(body,'            record_support();if(!rounds&&now()>=settle_end)break;',
                          '            lastOrdinaryPass=now()-settlePassStart;\n            record_support();if(!rounds&&now()>=settle_end)break;')
        body=replace_once(body,'            if(now()>=deadline)break;\n            try{iteration();}',
                          '            if(now()>=deadline)break;\n            const double settlePassStart=now();\n            try{iteration();}')
        body=replace_once(body,'        size_t choice=pmax', '        std::optional<RNG> commitRng;\n'
                          '        if(std::getenv("FOGITOS_RC4_SOLVER_TOPUP"))commitRng.emplace(rng);\n        size_t choice=pmax')
        body=replace_once(body,'m.fields["strategy"]=strategy.json();return {actual->actions.at(choice),m};',
                          'm.fields["strategy"]=strategy.json();\n'+(HERE/"refinement.inc").read_text()
                          +'        return {actual->actions.at(choice),m};')
        header.write_text(body)
        binary=installed/"bin"/("brain-"+side)
        subprocess.run(["c++","-std=c++17","-O3","-pthread",source/"brain.cpp","-o",binary],check=True)
        hashes[side]=rc4.grid.engine.digest(binary)
        shutil.copy2(binary,out/("brain-refined-"+side))
    listing=installed/"SHA256SUMS"
    entries=[line.split("  ",1)[1] for line in listing.read_text().splitlines()]
    listing.write_text("".join(f"{rc4.grid.engine.digest(installed/name)}  {name}\n" for name in entries))
    subprocess.run(["bash",installed/"build.sh"],cwd=scratch,stdout=subprocess.DEVNULL,check=True)
    for color in rc4.field.SIDES:
        env=rc4.base.scorer_env(installed,rc4.ROOT/p["modelPython"])
        for enabled in ("0","1"):
            rc4.base.check_native(color,[(scratch/"combined/bin/brain",installed/"bin/stockfish14",env),
                                          (installed/"bin/brain",installed/"bin/stockfish14",dict(env,**{FLAG:enabled}))])
    rc4.field.save(out/"build.json",dict(workers=hashes,parent=p["candidateSha"],fixedWorkParity=True,
                                         manifest=rc4.grid.engine.digest(listing)))
