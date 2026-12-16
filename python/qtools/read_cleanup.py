"""Plan Read consolidation without modifying the graph, then apply in one Undo."""
from collections import defaultdict
from dataclasses import dataclass
import html
import re
import textwrap

import nuke

from qtools import connector_rules
from qtools import postage_stamp_creator as stamps


try:
    from qtools import create_backdrop
except ImportError:
    create_backdrop = None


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
    # Nuke 17 exposes the same input transform through two knobs. Preserve
    # both in the signature and collapse only an identical pair of changes.
    if ("in_colorspace" in changed and "colorspace" in changed and
            all("colorspace" in s.settings and
                s.settings["colorspace"] == s.settings.get("in_colorspace")
                for s in (source, main))):
        changed.remove("in_colorspace")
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
        if key in ("colorspace", "in_colorspace") and simple:
            parts.append(value)
        else:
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
    has_outputs = set()
    for node in nodes:
        for i in range(node.inputs()):
            upstream = node.input(i)
            if upstream is None:
                continue
            has_outputs.add(upstream)
            if upstream.Class() == "Read":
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
        if not dots and all(n.Class() == "Dot" and n not in has_outputs for n in children):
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
        if not anchors[filename] and len(family) == len(main.reads) == 1:
            # Only a terminal child is single-use. A second hop proves that
            # the downstream tree has at least two nodes, however deep it runs.
            children = {n for n, _ in links[main.reads[0]]}
            if len(children) == 1 and children.isdisjoint(has_outputs):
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


def _backdrop_colour(prefix, options):
    if options.get("manual_rgb") and create_backdrop:
        return create_backdrop._packed_colour(options["manual_rgb"])
    rule = connector_rules.prefix_rule(prefix) if prefix else None
    colour = int(rule["colour"]) if rule else 0
    if colour or not create_backdrop:
        return colour
    rgb = create_backdrop.backdrop_rgb(
        prefix or "No prefix", palette=options.get("palette"),
        method=options.get("colour_method")
    )
    return create_backdrop._packed_colour(rgb)


def _place_backdrop(title, bounds, colour, options):
    appearance = options.get("appearance", "Border")
    size = options.get("font_size", 44)
    bold = options.get("bold", False)
    if create_backdrop and "title_layout" in options:
        title, _, size = create_backdrop._fit_title(
            title, bounds, size, bold, "", options["title_layout"],
            alignment_priority=True, allow_resize=False
        )
    backdrop = nuke.nodes.BackdropNode(
        label=title, note_font_size=size,
        z_order=create_backdrop._next_backdrop_z_order() if create_backdrop else -1
    )
    connector_rules.set_node_colour(backdrop, colour)
    if create_backdrop:
        if "note_font" in backdrop.knobs():
            font = create_backdrop._base_font_name(backdrop["note_font"].value())
            backdrop["note_font"].setValue(font + (" Bold" if bold else ""))
        create_backdrop._set_geometry(backdrop, appearance, *bounds)
    else:
        if "appearance" in backdrop.knobs():
            backdrop["appearance"].setValue(appearance)
        backdrop.setXYpos(*bounds[:2])
        backdrop["bdwidth"].setValue(bounds[2])
        backdrop["bdheight"].setValue(bounds[3])


def _layout(proposals, nodes, options):
    """Compact row of Reads and aligned From dots inside bordered prefix blocks."""
    blocks = defaultdict(list)
    for item in proposals:
        if item.source.dot is None:
            blocks[item.prefix].append(item)
    if not blocks:
        return

    # Measure the actual Read thumbnails and wrapped connector labels. Keep
    # the note centred above its variant, clear of the backdrop title.
    sources = [item.source.reads[0] for items in blocks.values() for item in items]
    unit = create_backdrop._average_node_size(sources) if create_backdrop else 80
    enabled = options.get("enabled", True)
    margin = int(unit * options.get("margin_factor", 0.75)) if enabled else 0
    font = options.get("font_size", 44) if enabled else 0
    columns = {}
    label_half_height = 0
    for items in blocks.values():
        for item in items:
            read = item.source.reads[0]
            dot = stamps._create_read_dot(read, item.name, item.prefix, item.colour)
            dot.setInput(0, read)
            if dot.input(0) != read:
                raise RuntimeError("Could not connect " + dot.name())
            dot["hide_input"].setValue(False)
            item.new_dot = dot
            lines = dot["label"].value().splitlines()
            size = int(dot["note_font_size"].value()) or 11
            label_half_height = max(label_half_height, len(lines) * (size + 4) // 2)
            label_width = max(len(line) for line in lines) * size * 0.65
            width = max(read.screenWidth() + 30, int(label_width) + 25)
            note = None
            if item.source.differences:
                text = "\n".join(
                    wrapped for line in item.source.differences.splitlines()
                    for wrapped in textwrap.wrap(line, 24)
                )
                note = nuke.nodes.StickyNote(
                    label=html.escape(text).replace("[", "&#91;"), note_font_size=12
                )
                width = max(width, note.screenWidth() + 16, 195)
            columns[read] = (width, note)

    note_height = max((note.screenHeight() for _, note in columns.values()
                       if note is not None), default=0)
    note_gap = 20
    read_y = font + 18 + max(margin, note_height + note_gap)
    dot_y = read_y + max(read.screenHeight() for read in sources) + unit
    height = dot_y + label_half_height + margin
    # Resolve before creating any blocks so similarity matching only sees
    # the existing comp, independent of the order of prefixes.
    colours = {p: _backdrop_colour(p, options) for p in blocks} if enabled else {}

    top = min(n.ypos() for n in nodes) - 3 * height
    x = min(n.xpos() for n in nodes)
    for prefix in sorted(blocks, key=lambda p: (not p, p)):
        start = x
        x += margin
        for item in blocks[prefix]:
            read = item.source.reads[0]
            width, note = columns[read]
            centre = x + width // 2
            read.setXYpos(centre - read.screenWidth() // 2, top + read_y)
            dot = item.new_dot
            dot.setXYpos(centre - dot.screenWidth() // 2, top + dot_y)
            if note is not None:
                note.setXYpos(centre - note.screenWidth() // 2,
                              top + read_y - note_gap - note.screenHeight())
            x += width
        if enabled:
            title = prefix or "No prefix"
            title_width = len(title) * font * 2 // 3
            if create_backdrop and "title_layout" in options:
                title_width = int(create_backdrop._text_width(title, font, options["bold"]))
            x = max(x + margin, start + title_width + 32)
            _place_backdrop(title, (start, top, x - start, height), colours[prefix], options)
        x += max(margin, unit // 2)


def apply(proposals, links, backdrop_options=None):
    """Snapshot positions before moving keepers. Delete only after rewiring."""
    if not proposals:
        return
    positions = {r: (r.xpos() + r.screenWidth() / 2,
                     r.ypos() + r.screenHeight() / 2)
                 for item in proposals for r in item.source.reads}
    selected = nuke.selectedNodes()
    _layout(proposals, nuke.allNodes(), backdrop_options or {})
    remove = []
    for item in proposals:
        source = item.source
        dot = source.dot if source.dot is not None else item.new_dot
        for read in source.reads:
            stamp = stamps._create_postage_stamp(
                dot, target_position=positions[read], frame_new=False, preview=True
            )
            if stamp is None or stamp.Class() != "PostageStamp" or stamp.input(0) != dot:
                raise RuntimeError("Could not create a PostageStamp for " + read.name())
            if not stamp["postage_stamp"].value():
                raise RuntimeError("Could not enable preview on " + stamp.name())
            for node, index in links[read]:
                if node.input(index) != read:
                    raise RuntimeError("Input changed on " + node.name())
                node.setInput(index, stamp)
                if node.input(index) != stamp:
                    raise RuntimeError("Could not rewire " + node.name())
            if dot.input(0) != read:
                remove.append(read)
    stamps._deselect_all()
    for node in selected:
        if node not in remove:
            node.setSelected(True)
    for read in remove:
        nuke.delete(read)
