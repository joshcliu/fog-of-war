"""Benchmark-only entry point. Run the archived launcher, enabling forced opening moves on its supervisor."""
import os
from pathlib import Path
import runpy
import sys
from unittest.mock import patch


def main():
    package=Path(sys.argv[1]).resolve()
    mode=sys.argv[2]
    if mode not in ('v7','combined','filter','sight','prepare') or sys.argv[-1]!='--laboratory':
        raise ValueError('Unknown benchmark treatment')
    args=sys.argv[3:-1]
    real_exec=os.execv
    def start_player(path,command):
        if str(package/'player.py') not in command or str(package/'bin/brain') not in command:
            raise ValueError('Unexpected standalone launcher')
        # The combined candidate and v7 use their verbatim packaged environment.
        if mode in ('filter','prepare'):
            os.environ.pop('FOGITOS_PRICE_SIGHTING')
        if mode in ('filter','sight'):
            os.environ.pop('FOGITOS_NIGHT')
        real_exec(path,[*command,'--laboratory'])
    with patch.object(os,'execv',start_player),patch.object(sys,'argv',[str(package/'launch.py'),*args]):
        runpy.run_path(str(package/'launch.py'),run_name='__main__')


if __name__=='__main__':
    main()
