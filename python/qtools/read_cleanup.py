"""Plan Read consolidation without modifying the graph, then apply in one Undo."""
from collections import defaultdict
from dataclasses import dataclass
import html
import re
import textwrap

import nuke

from qtools import connector_rules
from qtools import postage_stamp_creator as stamps


_PRESENTATION = set("""
    name xpos ypos selected label tile_color gl_color note_font note_font_size
    note_font_color note_font_bold note_font_italic note_font_shadow
    postage_stamp hide_input bookmark dope_sheet icon
""".split())


@dataclass
class Source:
    reads: list
    settings: dict
    dot: object = None
    suffix: str = ""
    differences: str = ""

    def key(self):
        return (tuple(self.reads), self.settings, self.dot, self.differences)


def _settings(read):
    # toScript preserves animation, expressions and unevaluated file paths.
    return {key: knob.toScript() for key, knob in read.knobs().items()
            if key not in _PRESENTATION and knob.Class() != "Tab_Knob"}


def _priority(source):
    node = source.reads[0]
    space = re.sub("[^a-z]", "", str(node["colorspace"].value()).lower())
    mode = node["frame_mode"].value()
    frame = str(node["frame"].value()).strip()
    start = node["first"].value()
    if mode == "start at" and re.fullmatch(r"-?\d+", frame):
        start = int(frame)
    elif mode == "offset" and re.fullmatch(r"-?\d+", frame):
        start += int(frame)
    return (start != 1001,
            bool(node["raw"].value()) or "acescg" not in space,
            mode != "expression" or frame not in ("", "frame"),
            -len(source.reads), node.name().lower())


def _describe(source, main):
    changed = sorted(k for k in source.settings.keys() | main.settings.keys()
                     if source.settings.get(k) != main.settings.get(k))
    source.differences = "\n".join(
        "{}: {} → {}".format(k, main.settings.get(k, "<absent>"),
                             source.settings.get(k, "<absent>")) for k in changed
    )
    parts = []
    if "raw" in changed:
        parts.append("Raw" if source.reads[0]["raw"].value() else "Managed")
    if source.settings.get("frame_mode") == "offset" and (
            "frame_mode" in changed or "frame" in changed):
        offset = source.settings.get("frame", "0")
        if re.fullmatch(r"-?\d+", offset):
            parts.append("Offset {:+d}".format(int(offset)))
            changed = [k for k in changed if k not in ("frame_mode", "frame")]
    for key in changed:
        if key == "raw":
            continue
        value = stamps._clean_text(source.settings.get(key, "absent"))
        simple = len(value) <= 20 and re.fullmatch(r"[\w +./-]+", value)
        parts.append((key + " " + value if simple else key).strip())
    source.suffix = " ({})".format(", ".join(parts[:3]))


def from_key(label):
    label = stamps._normalised_label(label)
    return label if label.startswith("from ") else ""


def scan():
    """Only direct Read → From connections can supply an identical image."""
    nodes = nuke.allNodes()
    links = defaultdict(list)
    labels = {}
    for node in nodes:
        for i in range(node.inputs()):
            upstream = node.input(i)
            if upstream is not None and upstream.Class() == "Read":
                links[upstream].append((node, i))
        if node.Class() == "Dot":
            labels[node] = from_key(node["label"].value())

    existing = {}
    groups = defaultdict(list)
    skipped = []
    # One forced evaluation refreshes expression dependencies for the whole graph.
    force_evaluation = True
    references = (nuke.EXPRESSIONS | getattr(nuke, "LINKINPUTS", 0)
                  | getattr(nuke, "LINKNODE_INPUTS", 0))
    for read in sorted(links, key=lambda n: n.name().lower()):
        children = {node for node, _ in links[read]}
        dots = sorted((n for n in children if labels.get(n)), key=lambda n: n.name())
        if not dots and all(n.Class() == "Dot" for n in children):
            continue
        try:
            if read.inputs() or read.clones():
                skipped.append(read.name() + " (connected input or clone)")
                continue
            settings = _settings(read)
            if not settings.get("file"):
                continue
            signature = tuple(sorted(settings.items()))
            if dots:
                existing.setdefault(signature, dots[0])
                continue
            dependents = read.dependent(references, force_evaluation)
            force_evaluation = False
            if dependents:
                skipped.append(read.name() + " (expression reference)")
                continue
        except Exception as exc:
            skipped.append("{} ({})".format(read.name(), exc))
            continue
        groups[signature].append(read)

    families = defaultdict(list)
    reuse = []
    for signature, reads in groups.items():
        source = Source(reads, dict(signature), existing.get(signature))
        if source.dot is not None:
            reuse.append(source)
        else:
            families[source.settings["file"]].append(source)

    anchors = defaultdict(list)
    for signature, dot in existing.items():
        settings = dict(signature)
        anchors[settings["file"]].append(Source([dot.input(0)], settings, dot))

    new = []
    for filename in sorted(families):
        family = sorted(families[filename], key=_priority)
        main = min(family + anchors[filename], key=_priority)
        if (not anchors[filename] and len(family) == len(main.reads) == 1 and
                len({n for n, _ in links[main.reads[0]]}) == 1):
            continue
        for variant in family:
            if variant is not main:
                _describe(variant, main)
        new.extend(family)
    return new + reuse, links, skipped


@dataclass
class Proposal:
    source: Source
    prefix: str
    name: str
    colour: int
    new_dot: object = None


def unique_names(proposals, reserved):
    """Check the final wrapped labels, including collisions across prefixes."""
    used = set(reserved)
    for item in proposals:
        base = item.name + item.source.suffix
        item.name = base
        number = 2
        while from_key(stamps._from_label(item.name)) in used:
            item.name = "{} {}".format(base, number)
            number += 1
        used.add(from_key(stamps._from_label(item.name)))


def _layout(proposals, nodes):
    """Keep prefix blocks on one baseline with room for labels and notes."""
    blocks = defaultdict(list)
    lines = 1
    for item in proposals:
        if item.source.dot is None:
            blocks[item.prefix].append(item)
            lines = max(lines, len(stamps._from_label(item.name).splitlines()))
    if not blocks:
        return
    dot_y = 320
    note_y = dot_y + lines * 26 + 50
    notes = {}
    for item in proposals:
        if item.source.dot is None and item.source.differences:
            notes[item.source.reads[0]] = "\n".join(
                wrapped for line in item.source.differences.splitlines()
                for wrapped in textwrap.wrap(line, 36)
            )
    rows = max((len(note.splitlines()) for note in notes.values()), default=0)
    height = (note_y + 50 + rows * 22) if rows else note_y
    top = min(n.ypos() for n in nodes) - 3 * height
    x = min(n.xpos() for n in nodes)
    for prefix in sorted(blocks, key=lambda p: (not p, p)):
        start = x
        x += 60
        for item in blocks[prefix]:
            read = item.source.reads[0]
            note = notes.get(read)
            label_width = max((len(line) for line in
                               read["label"].value().splitlines()), default=0) * 9
            width = max(440 if note else 320, read.screenWidth() + 100,
                        label_width + 60)
            centre = x + width // 2
            read.setXYpos(centre - read.screenWidth() // 2, top + 100)
            dot = nuke.nodes.Dot(inputs=[read])
            stamps._configure_read_dot(dot, read, item.name, prefix, item.colour)
            dot.setXYpos(centre - dot.screenWidth() // 2, top + dot_y)
            if dot.input(0) != read:
                raise RuntimeError("Could not connect " + dot.name())
            item.new_dot = dot
            if note:
                sticky = nuke.nodes.StickyNote(
                    label=html.escape(note).replace("[", "&#91;"), note_font_size=14
                )
                sticky.setXYpos(x + 10, top + note_y)
            x += width
        rule = connector_rules.prefix_rule(prefix) if prefix else None
        backdrop = nuke.nodes.BackdropNode(
            label=prefix or "No prefix", note_font_size=44,
            bdwidth=x - start + 60, bdheight=height
        )
        connector_rules.set_node_colour(backdrop, int(rule["colour"]) if rule else 0)
        backdrop.setXYpos(start, top)
        x += 160


def apply(proposals, links):
    """Snapshot positions before moving keepers. Delete only after rewiring."""
    if not proposals:
        return
    positions = {r: (r.xpos(), r.ypos()) for item in proposals
                 for r in item.source.reads}
    _layout(proposals, nuke.allNodes())
    remove = []
    for item in proposals:
        source = item.source
        dot = source.dot if source.dot is not None else item.new_dot
        for read in source.reads:
            stamp = nuke.nodes.PostageStamp(inputs=[dot])
            if stamp.input(0) != dot:
                raise RuntimeError("Could not connect " + stamp.name())
            stamps._configure_postage_stamp(stamp, dot)
            stamp.setXYpos(*positions[read])
            for node, index in links[read]:
                if node.input(index) != read:
                    raise RuntimeError("Input changed on " + node.name())
                node.setInput(index, stamp)
                if node.input(index) != stamp:
                    raise RuntimeError("Could not rewire " + node.name())
            if dot.input(0) != read:
                remove.append(read)
    for read in remove:
        nuke.delete(read)
