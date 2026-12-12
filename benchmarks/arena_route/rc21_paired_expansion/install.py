"""Add an opt-in, read-only final-decision audit to the stock RC12c worker."""
from pathlib import Path
import shutil
import sys


def replace_once(src, old, new):
    if src.count(old) != 1:
        raise ValueError(f"Unexpected RC12c source at {old!r}")
    return src.replace(old, new)


def install(package):
    native = Path(package) / "native"
    shutil.copyfile(Path(__file__).with_name("paired_audit.inc"), native / "paired_audit.inc")
    path = native / "search.hpp"
    s = path.read_text()
    anchor = "inline double value_visit("
    path.write_text(replace_once(s, anchor, '#include "paired_audit.inc"\n' + anchor))
    path = native / "brain.cpp"
    s = path.read_text()
    anchor = "        LayerOptions layer;"
    s = replace_once(s, anchor, '        const bool paired_audit = setting("FOW_RC21_AUDIT", 0.) > 0.;\n' + anchor)
    anchor = '            m.set("seq",seq);'
    s = replace_once(s, anchor, '''            if (paired_audit && role == "candidate") {
                const double began = now();
                rc21::Audit audit;
                if (!prefix && choice != "-" && bot && !empty && m.fields.count("iterations")) {
                    const auto& search = *bot->search;
                    audit.inspect(search.groups, search.actual, search.me, choice);
                }
                audit.write(m);
                std::string transcript;
                for (const auto& event : event_log) { transcript += event; transcript += '\\n'; }
                m.text("pairedOwnHistory", std::to_string(Recall::digest(transcript)));
                m.set("pairedAuditMicros", (now() - began) * 1.e6);
            }
''' + anchor)
    path.write_text(s)


if __name__ == "__main__":
    install(sys.argv[1])
