"""Compose the two independently played Linux packages from their common v5 parent."""
import hashlib
import json
from pathlib import Path
from zipfile import ZipFile

from benchmarks.submission_composition.study import sha

NAME = "Fogitos Search and Value RC1"
ARCHIVE = "fogitos-search-and-value-rc1.zip"
MANIFEST = "package-manifest.json"
LAUNCH = "launch.py"


def index(archive):
    manifest = json.loads(archive.read(MANIFEST))
    names = archive.namelist()
    assert len(names) == len(set(names))
    assert set(names) == set(manifest["files"]) | {MANIFEST}
    return manifest


def compose(paths, output):
    with ZipFile(paths["release"]) as base, ZipFile(paths["slip"]) as slip, ZipFile(paths["value"]) as value:
        original, strategic, learned = [index(z) for z in (base, slip, value)]
        parent = original["files"]
        strategic_changes = {k for k, v in strategic["files"].items() if parent.get(k) != v}
        learned_changes = {k for k, v in learned["files"].items() if parent.get(k) != v}
        assert set(parent) <= set(strategic["files"]) and set(parent) <= set(learned["files"])
        assert strategic_changes & learned_changes == {LAUNCH}
        base_label = "Fogitos v5 — combined correctness repair".encode()
        renamed = base.read(LAUNCH).replace(base_label, learned["candidate"].encode())
        assert renamed == value.read(LAUNCH)
        old_label = strategic["candidate"].encode()
        source = slip.read(LAUNCH)
        assert source.count(old_label) == 1
        launch = source.replace(old_label, NAME.encode())
        parents = {key: sha(path) for key, path in paths.items()}
        assert learned["learnedLeafParent"] == strategic["baseArchiveSha256"] == parents["release"]
        # Verify shared ancestry on the release files as well as the two modified areas.
        expected = {**strategic["files"], **{k: learned["files"][k] for k in sorted(learned_changes - {LAUNCH})}}
        expected[LAUNCH] = dict(bytes=len(launch), sha256=hashlib.sha256(launch).hexdigest())
        manifest = dict(strategic, candidate=NAME, files=expected, componentArchives=parents,
                        learnedLeafWeights=learned["learnedLeafWeights"], strengthScreenComplete=False,
                        arenaValidated=False, runtimeValidated=False)
        guide = Path(__file__).with_name("README-package.md").read_bytes()
        expected["README.md"] = dict(bytes=len(guide), sha256=hashlib.sha256(guide).hexdigest())
        presentation = {LAUNCH:launch, "README.md":guide}
        with ZipFile(output, "x") as dest:
            for name, entry in expected.items():
                archive = value if name in learned_changes - {LAUNCH} else slip
                data = presentation[name] if name in presentation else archive.read(name)
                assert len(data) == entry["bytes"] and hashlib.sha256(data).hexdigest() == entry["sha256"], name
                dest.writestr(archive.getinfo(name), data)
            dest.writestr(slip.getinfo(MANIFEST), (json.dumps(manifest, indent=2) + "\n").encode())
    with ZipFile(output) as built:
        assert built.testzip() is None and index(built) == manifest
        assert Path(output).stat().st_size <= 128 * 1024**2
        return dict(name=NAME, sha256=sha(output), manifest=hashlib.sha256(built.read(MANIFEST)).hexdigest(),
                    entries=len(expected), parents=parents,
                    strategicChanged=sorted(strategic_changes), learnedChanged=sorted(learned_changes))
