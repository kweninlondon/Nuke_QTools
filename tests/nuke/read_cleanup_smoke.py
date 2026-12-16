"""Run in a fresh licensed Nuke terminal with -t tests/nuke/read_cleanup_smoke.py."""
from pathlib import Path
import sys

import nuke

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "python"))
from qtools import read_cleanup as cleanup


def make_read():
    read = nuke.nodes.Read(file="/tmp/qtools_cleanup.####.exr", first=1001, last=1020)
    nuke.nodes.Grade(inputs=[read])
    return read


main = make_read()
duplicate = make_read()
raw = make_read()
raw["raw"].setValue(True)
protected = make_read()
nuke.nodes.Blur()["size"].setExpression(protected.name() + ".first")
group = nuke.nodes.Group()
with group:
    inner = make_read()

rows, links, skipped = cleanup.scan()
assert len(rows) == 2, (rows, skipped)
assert set(rows[0].reads) == {main, duplicate}
assert rows[1].suffix == " (Raw)"
assert any(protected.name() in reason for reason in skipped)
plans = [cleanup.Proposal(s, "ELEMENT", "ELEMENT Blood Burst", 123) for s in rows]
cleanup.unique_names(plans, set())
cleanup.apply(plans, links)
assert len(nuke.allNodes("PostageStamp")) == 3
assert all(s["postage_stamp"].value() for s in nuke.allNodes("PostageStamp"))
assert len(nuke.allNodes("BackdropNode")) == 1
assert len(nuke.allNodes("StickyNote")) == 1
assert inner in group.nodes()
assert not cleanup.scan()[0]
extra = make_read()
rows, links, _ = cleanup.scan()
assert len(rows) == 1 and rows[0].dot == plans[0].new_dot
cleanup.apply([cleanup.Proposal(rows[0], "", "", 0)], links)
assert len(nuke.allNodes("Dot")) == 2
assert not cleanup.scan()[0]
print("Read cleanup passed")
