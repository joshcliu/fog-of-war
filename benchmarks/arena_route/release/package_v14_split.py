"""Build the color split from two verified Linux release archives."""
import hashlib
import sys
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo


HERE = Path(__file__).resolve().parent
WHITE = "1bfadd4bdb41667af97b0bdc15928732860bf4d92abd544222b2f27325ebc00a"
BLACK = "47627580b2f5a486540bc4fe3a41daa87e7fb98103eec486f74fdb1783fb291f"


def digest(data):
    return hashlib.sha256(data).hexdigest()


def unpack(path, expected):
    if digest(path.read_bytes()) != expected:
        raise ValueError(f"Wrong parent archive: {path}")
    with ZipFile(path) as archive:
        return {name: archive.read(name) for name in archive.namelist()}


def replace_once(data, old, new):
    if data.count(old) != 1:
        raise ValueError(f"Expected one occurrence of {old!r}")
    return data.replace(old, new)


def build(white_path, black_path, output):
    white = unpack(white_path, WHITE)
    files = unpack(black_path, BLACK)
    for name, data in white.items():
        if files.get(name) == data:
            continue
        if name.startswith("native/"):
            files["sources/white/" + name] = data
        elif name not in {"launch.py", "README.md", "SHA256SUMS", "bin/brain"}:
            raise ValueError(f"Unexpected parent difference: {name}")
    files["release_notes/black.md"] = files["README.md"]
    files["release_notes/white.md"] = white["README.md"]
    files["bin/brain_white"] = white["bin/brain"]
    files["launch_black.py"] = files["launch.py"]
    files["launch_white.py"] = replace_once(white["launch.py"], b'"bin/brain"', b'"bin/brain_white"')
    files["launch.py"] = (HERE / "color_launcher.py").read_bytes()
    files["player.py"] = replace_once(
        files["player.py"],
        b"    if input()!='fow':raise ValueError('missing header')\n    side,_,_=input().split()",
        b'    start = os.environ.pop("FOGITOS_PROTOCOL_START", None)\n'
        b'    if start is None:\n'
        b"        if input() != 'fow': raise ValueError('missing header')\n"
        b'        start = input()\n'
        b'    side, _, _ = start.split()',
    )
    files["build.sh"] = replace_once(files["build.sh"], b"chmod +x bin/brain ", b"chmod +x bin/brain bin/brain_white ")
    notes = (
        "# Fogitos color split\n\n"
        "White runs v12-rc17, the combined fresh-root, KL and learned-value build. "
        "Black runs submitted arena v13 (v12-rc10). The arena assigns the color once at startup. "
        "Both compiled workers are byte-identical to their respective parents. "
        "The weights and Stockfish executable are shared. Each parent's settings are in its launcher.\n\n"
        f"White parent SHA-256: `{WHITE}`\n\nBlack parent SHA-256: `{BLACK}`\n\n"
        "The common native source is in `native/`. Overlay `sources/white/native/` to reconstruct "
        "the White source tree. Parent notes are in `release_notes/`.\n\n"
    )
    files["README.md"] = notes.encode() + (HERE / "SUBMISSION.md").read_bytes()
    files.pop("SHA256SUMS")
    files["SHA256SUMS"] = "".join(f"{digest(files[n])}  {n}\n" for n in sorted(files)).encode()
    with ZipFile(output, "x") as archive:
        for name, data in sorted(files.items()):
            entry = ZipInfo(name)
            executable = name.startswith("bin/") or name in {"run.sh", "build.sh"}
            entry.create_system = 3
            entry.external_attr = (0o100755 if executable else 0o100644) << 16
            archive.writestr(entry, data, compress_type=ZIP_DEFLATED, compresslevel=6)
    print(digest(output.read_bytes()), output)


if __name__ == "__main__":
    build(*map(Path, sys.argv[1:]))
