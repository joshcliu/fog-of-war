"""Use the locked carry-replay runner and its chosen cases byte for byte."""
import hashlib
from pathlib import Path
import shutil

HERE=Path(__file__).resolve().parent
OLD=HERE.parent/'rc18_carry_audit'
def prepare():
    base=(OLD/'run.py').read_bytes()
    if hashlib.sha256(base).hexdigest()!='d14159130615ad265f02be1a3f4c4636f0cc5e737bdba73352ef9415a10e4138':
        raise ValueError('parent runner changed')
    src=base.decode()
    def replace(old,new):
        nonlocal src
        if src.count(old)!=1:raise ValueError(old)
        src=src.replace(old,new)
    replace('enrollment=enroll(ARCHIVE)',"""enrollment=json.loads((RUNS/'rc18-carry-selection-audit-20261201-v1/enrollment.json').read_text())
    digest=hashlib.sha256(json.dumps(enrollment,sort_keys=True,separators=(',',':')).encode()).hexdigest()
    if digest!='448f6a2fac91bd61cf8f0178813668e0ecb23c6441a9be121a7c9c18fb9f2ed6':raise ValueError('enrollment changed')""")
    replace("    run('c++','-std=c++17','-pthread',", """    run('c++','-O2','-std=c++17',HERE/'fixture.cpp','-o',HERE/'fixture')
    save(HERE/'fixture.json',dict(output=run(HERE/'fixture').strip()))
    run('c++','-std=c++17','-pthread',""")
    (HERE/'run.py').write_text(src)
    shutil.copy2(OLD/'enroll.py',HERE/'enroll.py')
if __name__=='__main__':prepare()
