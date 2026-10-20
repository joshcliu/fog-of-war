"""Build an allowlisted submission ZIP without credentials or dev artifacts."""
from pathlib import Path
import hashlib
import zipfile

ROOT = Path(__file__).resolve().parents[1]
FILES = ["run.sh", "agent/bot.py", "agent/belief.py", "agent/policy.py",
         "vendor/mit-starter/uniform_random.py",
         "vendor/mit-starter/referee.py", "vendor/mit-starter/credits.txt",
         "vendor/mit-starter/GPL-2.0.txt"]


def main():
    output = ROOT / "dist" / "fogitos.zip"
    output.parent.mkdir(exist_ok=True)
    with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as archive:
        for name in FILES:
            source = ROOT / name
            if source.is_symlink():
                raise ValueError(f"Symlinks cannot be submitted: {name}")
            info = zipfile.ZipInfo(name, date_time=(2026, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = (0o100755 if name.endswith(".sh") else 0o100644) << 16
            archive.writestr(info, source.read_bytes())
    print(f"{output} ({output.stat().st_size} bytes)")
    print(f"SHA256 {hashlib.sha256(output.read_bytes()).hexdigest()}")


if __name__ == "__main__":
    main()
