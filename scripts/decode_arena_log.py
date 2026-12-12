"""Decode FOWTRACE records from a downloaded private arena stderr log."""
import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'submission/fogitos_v5'))
from arena_logging import decode_line


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('log', type=Path)
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    records, malformed = [], []
    for number, text in enumerate(args.log.read_text(errors='replace').splitlines(), 1):
        start = text.find('FOWTRACE ')
        if start < 0:
            continue
        try:
            record = decode_line(text[start:])
            records.append(record)
        except Exception as error:
            malformed.append(dict(line=number, error=type(error).__name__))
    result = dict(records=records, malformed=malformed,
        note='Arena keeps a rolling tail. Missing early turns and partial first lines are expected; omitted fields are explicit.')
    if args.output:
        with args.output.open('x') as handle:
            json.dump(result, handle, indent=2)
            handle.write('\n')
    else:
        print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
