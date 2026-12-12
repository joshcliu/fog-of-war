"""Typed interface for discovering checking plans and evaluating private defenses."""
import ctypes as C
from pathlib import Path
import subprocess

HERE=Path(__file__).resolve().parent
TEXT=C.c_char_p
INTEGER=C.c_int
P_TEXT=C.POINTER(TEXT)
P_INT=C.POINTER(INTEGER)


def build(target):
    subprocess.run(['c++','-std=c++17','-O3','-fPIC','-shared',str(HERE/'search.cpp'),'-o',str(target)],check=True)


def strings(sequence):
    return (TEXT*len(sequence))(*(s.encode() for s in sequence))


class Finder:
    def __init__(self,target):
        self.lib=C.CDLL(str(target))
        self.lib.attack_support.argtypes=[P_TEXT,INTEGER,TEXT,TEXT,TEXT,P_INT]
        self.lib.attack_search.argtypes=[P_TEXT,INTEGER,TEXT,TEXT,C.POINTER(C.c_char),C.POINTER(C.c_char),P_INT]
        self.lib.attack_audit.argtypes=[P_TEXT,INTEGER,TEXT,TEXT,TEXT,TEXT,P_INT]

    def live(self,fens,view,actions):
        oks=(INTEGER*len(fens))()
        status=self.lib.attack_support(strings(fens),len(fens),view.encode(),*(a.encode() for a in actions),oks)
        if status!=1:
            raise ValueError('inconsistent root view or offered move')
        return [fen for fen,ok in zip(fens,oks,strict=True) if ok]

    def search(self,fens,view,action):
        first=C.create_string_buffer(6)
        second=C.create_string_buffer(6)
        stats=(INTEGER*3)()
        status=self.lib.attack_search(strings(fens),len(fens),view.encode(),action.encode(),first,second,stats)
        if status!=1:
            raise ValueError('inconsistent discovery roots')
        return dict(script=[first.value.decode(),second.value.decode()],witnesses=stats[0],
                    distinctScripts=stats[1],firstChecksExamined=stats[2])

    def assess(self,fens,view,action,script):
        stats=(INTEGER*6)()
        status=self.lib.attack_audit(strings(fens),len(fens),view.encode(),action.encode(),*(s.encode() for s in script),stats)
        if status!=1:
            raise ValueError('inconsistent tactical assessment')
        return dict(zip(('smallImmediate','immediate','fullInformation','shared','checked','classes'),stats,strict=True))
