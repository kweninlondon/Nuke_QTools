"""Exercise actual Alt+Y naming and graph rewiring with lightweight Nuke doubles."""
import importlib
from pathlib import Path
import sys
import types
import unittest
from unittest.mock import patch


class Knob:
    def __init__(self, value):
        self.data = value

    def value(self):
        return self.data

    def setValue(self, value):
        self.data = value

    def toScript(self):
        return str(self.data)

    def Class(self):
        return "Knob"


class Node:
    def __init__(self, kind, name, inputs=(), **values):
        self.kind, self.title = kind, name
        self.links = list(inputs)
        self.x, self.y = 50, 100
        self.references = []
        self.selected = False
        self.fields = {k: Knob(v) for k, v in dict(
            dict(label="", tile_color=0, hide_input=False, postage_stamp=False,
                 note_font_size=11, appearance="Fill", bdwidth=0, bdheight=0), **values).items()}

    def name(self): return self.title
    def Class(self): return self.kind
    def __getitem__(self, key): return self.fields[key]
    def knobs(self): return self.fields
    def inputs(self): return len(self.links)
    def input(self, i): return self.links[i]
    def setInput(self, i, node):
        while len(self.links) <= i:
            self.links.append(None)
        self.links[i] = node

    def setSelected(self, value): self.selected = value
    def canSetInput(self, i, node): return True
    def screenHeight(self):
        if self.kind == "PostageStamp":
            return 90 if self["postage_stamp"].value() else 20
        return 96
    def dependent(self, flags, force): return self.references
    def clones(self): return 0
    def xpos(self): return self.x
    def ypos(self): return self.y
    def setXYpos(self, x, y): self.x, self.y = x, y
    def screenWidth(self): return 12 if self.kind == "Dot" else 80


class Graph:
    EXPRESSIONS = 1

    def __init__(self):
        self.graph = []
        self.nodes = types.SimpleNamespace(**{
            kind: (lambda kind=kind, **kw: self.add(kind, **kw))
            for kind in ("StickyNote", "BackdropNode")
        })

    def createNode(self, kind, inpanel):
        assert not inpanel and not self.selectedNodes()
        node = self.add(kind)
        node.setSelected(True)
        return node

    def selectedNodes(self):
        return [n for n in self.graph if n.selected]

    def add(self, kind, **kw):
        node = Node(kind, kind + str(len(self.graph)), **kw)
        self.graph.append(node)
        return node

    def read(self, **kw):
        defaults = dict(file="/footage/Blood_Burst.####.exr", first=1001,
                        colorspace="ACEScg", raw=False, frame_mode="expression", frame="")
        return self.add("Read", **dict(defaults, **kw))

    def root(self): return self
    def knobs(self): return {}

    def allNodes(self, kind=None, **kwargs):
        return [n for n in self.graph if not kind or n.kind == kind]

    def delete(self, node):
        assert not any(node in n.links for n in self.graph)
        self.graph.remove(node)


class ReadTests(unittest.TestCase):
    def setUp(self):
        self.g = Graph()
        qt = types.SimpleNamespace(QtCore=None, QtGui=None,
                                   QtWidgets=types.SimpleNamespace(QDialog=object))
        package = types.ModuleType("qtools")
        package.__path__ = [str(Path(__file__).resolve().parents[1] / "python/qtools")]
        with patch.dict(sys.modules, {"nuke": self.g, "PySide6": qt, "qtools": package}):
            for name in ("create_backdrop", "connector_rules", "postage_stamp_creator", "read_cleanup"):
                sys.modules.pop("qtools." + name, None)
            self.m = importlib.import_module("qtools.read_cleanup")
        self.m.stamps._setting_bool = lambda key, default: default
        self.m.create_backdrop._settings = lambda: types.SimpleNamespace(
            value=lambda key, default: default)
        self.m.connector_rules.rules = lambda: [
            dict(search="Blood", prefix="ELEMENT", colour=123)
        ]

    def test_single_direct_connection_into_merge_tree(self):
        g = self.g
        reads = [g.read(file="clip%d.exr" % i) for i in range(5)]
        grade = g.add("Grade", inputs=[reads[1]])
        merge = g.add("Merge2", inputs=[reads[0], grade])
        for read in reads[2:]:
            merge = g.add("Merge2", inputs=[merge, read])
        viewer = g.add("Viewer", inputs=[merge])
        rows, links, skipped = self.m.scan()
        self.assertEqual([s.reads[0] for s in rows], reads)
        self.assertFalse(skipped)
        self.m.apply([self.m.Proposal(s, "CG", s.reads[0].name(), 0)
                      for s in rows], links)
        self.assertIs(viewer.input(0), merge)
        self.assertEqual(grade.input(0).Class(), "PostageStamp")
        for read in reads:
            for target, index in links[read]:
                stamp = target.input(index)
                self.assertTrue(stamp["postage_stamp"].value())
                self.assertEqual(stamp.y + stamp.screenHeight() / 2, 148)
                self.assertIs(stamp.input(0).input(0), read)
        self.assertFalse(self.m.scan()[0])
        backdrop, = g.allNodes("BackdropNode")
        self.assertEqual(backdrop["appearance"].value(), "Border")
        self.assertEqual(reads[1].x - reads[0].x, 110)

    def test_mirrored_colour_knobs_have_one_description(self):
        g = self.g
        for cs in ("ACEScg", "color_picking"):
            g.add("Grade", inputs=[g.read(colorspace=cs, in_colorspace=cs)])
        rows, _, _ = self.m.scan()
        self.assertEqual(rows[1].differences, "colorspace: ACEScg → color_picking")
        self.assertEqual(rows[1].suffix, " (color_picking)")
        rows[1].reads[0]["in_colorspace"].setValue("different")
        self.assertIn("in_colorspace", self.m.scan()[0][1].differences)

    def test_ignore_unconnected_dot_only_single_and_referenced(self):
        g = self.g
        g.read()
        g.add("Dot", inputs=[g.read()])
        g.add("Grade", inputs=[g.read()])
        protected = g.read()
        protected.references.append(g.add("Blur"))
        g.add("Grade", inputs=[protected])
        g.add("Grade", inputs=[protected])
        rows, _, skipped = self.m.scan()
        self.assertFalse(rows)
        self.assertIn(protected.name(), skipped[0])

    def test_reuse_keeps_source_and_rewires_all_sockets(self):
        g = self.g
        original = g.read()
        dot = g.add("Dot", inputs=[original], label="From\nELEMENT Blood", tile_color=987)
        duplicate = g.read(label="custom", xpos=1, tile_color=44)
        merge = g.add("Merge", inputs=[duplicate, duplicate])
        rows, links, _ = self.m.scan()
        self.assertEqual(len(rows), 1)
        self.assertIs(rows[0].dot, dot)
        self.m.apply([self.m.Proposal(rows[0], "", "", 0)], links)
        stamp = merge.input(0)
        self.assertIs(stamp, merge.input(1))
        self.assertIs(stamp.input(0), dot)
        self.assertTrue(stamp["hide_input"].value())
        self.assertEqual(stamp["label"].value(), "To\nELEMENT Blood")
        self.assertEqual(stamp["tile_color"].value(), 987)
        self.assertEqual(g.allNodes("Read"), [original])
        self.assertFalse(g.allNodes("BackdropNode"))
        self.assertFalse(self.m.scan()[0])

    def test_fallback_uses_backdrop_palette_and_families_without_colouring_dots(self):
        g = self.g
        bd = self.m.create_backdrop
        bd._settings = lambda: types.SimpleNamespace(
            value=lambda key, default: "Vivid" if key == "palette" else default)
        bd._family_registry = lambda: {"dmp": 0x8844AAFF}
        self.m.connector_rules.rules = lambda: [dict(search="cg", prefix="CG", colour=0)]
        for i in range(3):
            read = g.read(file=str(i))
            g.add("Merge", inputs=[g.add("Grade", inputs=[read])])
        rows, links, _ = self.m.scan()
        plans = [self.m.Proposal(row, prefix, "Test", 0)
                 for row, prefix in zip(rows, ("CG", "DMP", ""))]
        self.m.apply(plans, links)
        colours = {n["label"].value(): n["tile_color"].value()
                   for n in g.allNodes("BackdropNode")}
        self.assertEqual(colours["DMP"], 0x8844AAFF)
        for title in ("CG", "No prefix"):
            self.assertEqual(colours[title], bd._packed_colour(bd.automatic_rgb(title, "Vivid")))
        self.assertTrue(all(d["tile_color"].value() == 0 for d in g.allNodes("Dot")))

    def test_variants_and_duplicate_layout(self):
        g = self.g
        variants = [g.read(raw=True), g.read(first=1), g.read(colorspace="sRGB"),
                    g.read(frame_mode="offset", frame="10"), g.read(), g.read()]
        for i, read in enumerate(variants):
            read.x = i * 100
            g.add("Grade", inputs=[read])
        rows, links, _ = self.m.scan()
        self.assertEqual(len(rows), 5)
        self.assertEqual(rows[0].reads, variants[-2:])
        self.assertIn(" (Raw)", [s.suffix for s in rows])
        self.assertIn(" (Offset +10)", [s.suffix for s in rows])
        plans = [self.m.Proposal(s, "ELEMENT", "ELEMENT Blood Burst", 123) for s in rows]
        self.m.unique_names(plans, {"from element blood burst"})
        self.assertEqual(plans[0].name, "ELEMENT Blood Burst 2")
        self.m.apply(plans, links)
        self.assertEqual(len(g.allNodes("Read")), 5)
        self.assertEqual(len(g.allNodes("StickyNote")), 4)
        self.assertEqual(len({d.y for d in g.allNodes("Dot")}), 1)
        self.assertEqual(len({d["label"].value() for d in g.allNodes("Dot")}), 5)
        self.assertEqual([n.input(0).x for n in g.allNodes("Grade")], list(range(0, 600, 100)))
        bd, = g.allNodes("BackdropNode")
        self.assertEqual(bd["tile_color"].value(), 123)
        for note, row in zip(g.allNodes("StickyNote"), rows[1:]):
            read = row.reads[0]
            self.assertEqual(note.x + note.screenWidth() // 2, read.x + read.screenWidth() // 2)
            self.assertEqual(note.y + note.screenHeight() + 20, read.y)
            self.assertGreaterEqual(note.y, bd.y + 62)
        bottom = bd.y + bd["bdheight"].value()
        self.assertLess(bottom - g.allNodes("Dot")[0].y, 120)
        self.assertLessEqual(bd.y + 3 * bd["bdheight"].value(), 100)
        self.assertFalse(self.m.scan()[0])

    def test_no_backdrops_still_places_notes_and_connectors(self):
        g = self.g
        for raw in (False, True):
            g.add("Grade", inputs=[g.read(raw=raw)])
        rows, links, _ = self.m.scan()
        plans = [self.m.Proposal(r, "CG", "Test", 0) for r in rows]
        self.m.unique_names(plans, set())
        self.m.apply(plans, links, {"enabled": False})
        self.assertFalse(g.allNodes("BackdropNode"))
        self.assertEqual(len(g.allNodes("StickyNote")), 1)
        self.assertEqual(len(g.allNodes("PostageStamp")), 2)
        self.assertEqual(len({d.y for d in g.allNodes("Dot")}), 1)

    def test_basic_backdrops_without_optional_tool(self):
        g = self.g
        g.add("Blur", inputs=[g.add("Grade", inputs=[g.read()])])
        rows, links, _ = self.m.scan()
        self.m.create_backdrop = None
        self.m.apply([self.m.Proposal(rows[0], "ELEMENT", "Test", 123)], links,
                     {"appearance": "Fill", "margin_factor": 1.5})
        bd, = g.allNodes("BackdropNode")
        self.assertEqual(bd["appearance"].value(), "Fill")
        self.assertEqual(bd["tile_color"].value(), 123)
        self.assertGreater(bd["bdwidth"].value(), 240)

    def test_existing_main_supplies_variant_comparison(self):
        g = self.g
        main = g.read()
        dot = g.add("Dot", inputs=[main], label="From ELEMENT Blood Burst")
        raw = g.read(raw=True)
        g.add("Grade", inputs=[raw])
        rows, links, _ = self.m.scan()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0].suffix, " (Raw)")
        self.assertIn("raw", rows[0].differences)
        plans = [self.m.Proposal(rows[0], "ELEMENT", "ELEMENT Blood Burst", 123)]
        self.m.unique_names(plans, {self.m.from_key(dot["label"].value())})
        self.m.apply(plans, links)
        self.assertEqual(main.y, 100)
        self.assertIs(dot.input(0), main)
        self.assertIs(plans[0].new_dot.input(0), raw)
        self.assertFalse(self.m.scan()[0])

    def test_distinct_curves_and_multiple_children(self):
        g = self.g
        for curve in ("{curve x1 0 x2 1}", "{curve x1 0 x3 1}"):
            g.add("Grade", inputs=[g.read(custom=curve)])
        read = g.read(file="other.exr")
        g.add("Grade", inputs=[read])
        g.add("Blur", inputs=[read])
        rows, _, _ = self.m.scan()
        self.assertEqual(len(rows), 3)
        self.assertIn("custom", rows[1].differences)
