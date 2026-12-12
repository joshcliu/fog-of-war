"""Create the post-decision observer in a disposable copy of submitted RC18."""
import sys
from pathlib import Path

brain = Path(sys.argv[1]) / "native/brain.cpp"
source = brain.read_text()
edits = {
    "int main(int argc,char** argv) {": '#include "observer.hpp"\nint main(int argc,char** argv) {',
    "        while(std::getline(std::cin,line)){": """        std::string audit_view;
        bool audit_searched = false;
        while(std::getline(std::cin,line)){
            if (line.rfind("AUDIT ",0)==0) {
                if (!move_table.ready() || !move_book.ready() || !bot || !bot->belief.table || !bot->belief.book)
                    throw std::runtime_error("post-decision audit requires packaged move policy and book");
                audit_capture(bot->belief,*bot->search,bot->history,audit_searched,audit_view,line.substr(6));
                continue;
            }""",
    '            m.set("seq",seq);': '''            audit_view = views.back();
            audit_searched = !empty && choice != "-" && !prefix;
            m.set("seq",seq);''',
}
for before, after in edits.items():
    if source.count(before) != 1:
        raise ValueError(f"unexpected release source at {before!r}")
    source = source.replace(before, after)
brain.write_text(source)
