"""Add an optional private opening table to the original release supervisor."""
from pathlib import Path
import shutil

from benchmarks.v5_deadline_reserve import player
from benchmarks.v6_live_forks.controller import replace


def build(out, table):
    original = Path(player.__file__).read_text()
    setup = '''    repertoire = None
    if side == "b" and os.environ.get("FOGITOS_BLACK_REPERTOIRE") == "on":
        from black_repertoire import BlackRepertoire
        repertoire = BlackRepertoire(json.loads(Path(__file__).with_name("opening-table.json").read_bytes()))
'''
    decision = '''            if repertoire is not None and seq <= 6 and not prefix:
                choice, book_info = repertoire.propose(views, choice, source)
                repertoire.record(choice)
                info.update(book_info)
'''
    code = replace(original, "    queued=deque();", setup + "    queued=deque();")
    code = replace(code, "            actual='-' if prefix", decision + "            actual='-' if prefix")
    compile(code, "book-player.py", "exec")
    (out/"book-player.py").write_text(code)
    shutil.copyfile(Path(__file__).with_name("black_repertoire.py"), out/"black_repertoire.py")
    shutil.copyfile(table, out/"opening-table.json")
