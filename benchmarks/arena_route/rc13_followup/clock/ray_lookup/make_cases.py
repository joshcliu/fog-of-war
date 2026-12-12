"""Export each preset player's own transcript. Referee boards never enter the timing harness."""
import gzip
import json
from pathlib import Path
import sys
import tarfile


def main(archive, dest):
    dest.mkdir()
    with tarfile.open(archive) as tar:
        for pair in range(24, 30):
            for color in ('white', 'black'):
                name = f'A3-{pair:03d}-{color}'
                game = json.loads(gzip.decompress(tar.extractfile(name + '.json.gz').read()))
                frames = game['frames']
                events = ['O ' + frames[0][color]]
                own = 0
                for ply, frame in enumerate(frames[1:]):
                    if (ply % 2 == 0) == (color == 'white'):
                        if own == 30:
                            break
                        own += 1
                        events.append('A ' + frame['move'])
                    events.append('O ' + frame[color])
                # A terminal reply can capture the king. The arena sends no further
                # observation when a game ends, so remove the terminal observation.
                if len(frames) > 1 and len([e for e in events if e.startswith('O ')]) == len(frames):
                    events.pop()
                if own < 1:
                    raise ValueError(name)
                (dest / (name + '.txt')).write_text('\n'.join(events) + '\n')


if __name__ == '__main__':
    main(Path(sys.argv[1]), Path(sys.argv[2]))
