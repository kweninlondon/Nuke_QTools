"""Clean native connector labels and convert Stamps to native nodes."""

import os
import re
import textwrap

import nuke

from qtools import connector_rules, read_cleanup, read_cleanup_ui

try:
    from PySide6 import QtCore, QtGui, QtWidgets
except ImportError:
    from PySide2 import QtCore, QtGui, QtWidgets


CONNECTOR_LABEL_WRAP_LENGTH = 15
_ACTIVE_DIALOG = None


def _clean_text(value):
    """Return trimmed, single-line text."""
    if value is None:
        return ""

    return " ".join(str(value).split())


def _connector_name(label):
    """Return a connector label without a leading To or From."""
    label = _clean_text(label)
    lower_label = label.lower()

    if lower_label.startswith("to "):
        return label[3:].strip()

    if lower_label.startswith("from "):
        return label[5:].strip()

    return label


def _from_label(name):
    """Format a source label, wrapping long names below a standalone From."""
    name = _clean_text(name)

    if len(name) <= CONNECTOR_LABEL_WRAP_LENGTH:
        return "From {}".format(name)

    lines = textwrap.wrap(
        name,
        width=CONNECTOR_LABEL_WRAP_LENGTH,
        break_long_words=True,
        break_on_hyphens=False
    )
    return "From\n{}".format("\n".join(lines))


def _to_label(name):
    """Format a target label using the same wrapping rule as From labels."""
    name = _clean_text(name)

    if len(name) <= CONNECTOR_LABEL_WRAP_LENGTH:
        return "To {}".format(name)

    lines = textwrap.wrap(
        name,
        width=CONNECTOR_LABEL_WRAP_LENGTH,
        break_long_words=True,
        break_on_hyphens=False
    )
    return "To\n{}".format("\n".join(lines))


def _matching_to_label(source_label):
    """Mirror a user's From/To line layout, changing only the prefix."""
    source_label = str(source_label or "")
    prefix = re.match(r"^(?:from|to)(?=\s|$)", source_label, re.I)

    if prefix is None:
        return ""

    return "To{}".format(source_label[prefix.end():])


def _resolved_source_label(dot, canonical_name):
    """Keep an existing From label verbatim when its name is unchanged."""
    current_label = str(dot["label"].value() or "")
    comparable_label = current_label.strip()

    if (
        re.match(r"^from(?=\s|$)", comparable_label, re.I)
        and _connector_name(comparable_label).lower()
        == canonical_name.lower()
    ):
        return current_label

    return _from_label(canonical_name)


def _has_hidden_input(node):
    """Return True only when the node's input pipe is hidden."""
    try:
        return bool(node["hide_input"].value())
    except Exception:
        return False


def _native_output_connectors():
    """Return PostageStamps and hidden-input output Dots.

    Hidden Dots are included even when unlabeled or mistakenly labelled From,
    allowing cleanup to derive the correct To label from their source Dot.
    """
    connectors = list(nuke.allNodes("PostageStamp"))

    for dot in nuke.allNodes("Dot"):
        if "label" not in dot.knobs() or not _has_hidden_input(dot):
            continue

        connectors.append(dot)

    return connectors


def _update_connector_colours_from_rules():
    """Apply rule colours, falling back to the connected From Dot colour."""
    changed_nodes = set()
    matched_nodes = set()

    # Source Dots must be handled independently: a valid From Dot may not have
    # any PostageStamp or hidden To Dot connected to it yet.
    for dot in nuke.allNodes("Dot"):
        if "label" not in dot.knobs():
            continue

        label = _clean_text(dot["label"].value())

        if not label.lower().startswith("from "):
            continue

        rule = connector_rules.rule_for_name(_connector_name(label))

        if rule is None:
            continue

        colour = int(rule["colour"])
        matched_nodes.add(dot)

        if connector_rules.node_colour(dot) != colour:
            connector_rules.set_node_colour(dot, colour)
            changed_nodes.add(dot)

    for connector in _native_output_connectors():
        try:
            source = connector.input(0)
        except Exception:
            source = None

        source_name = (
            _connector_name(source["label"].value())
            if (
                source is not None
                and source.Class() == "Dot"
                and "label" in source.knobs()
            )
            else ""
        )
        connector_name = (
            _connector_name(connector["label"].value())
            if "label" in connector.knobs()
            else ""
        )
        rule = connector_rules.rule_for_name(
            source_name or connector_name
        )

        source_is_dot = source is not None and source.Class() == "Dot"

        if rule is not None:
            colour = int(rule["colour"])
            targets = [connector]

            if source_is_dot:
                targets.append(source)
        elif source_is_dot:
            colour = connector_rules.node_colour(source)
            targets = [connector]
        else:
            continue

        if source_is_dot:
            matched_nodes.add(source)

        for node in targets:
            matched_nodes.add(node)

            if connector_rules.node_colour(node) != colour:
                connector_rules.set_node_colour(node, colour)
                changed_nodes.add(node)

    return len(changed_nodes), len(matched_nodes)


def _nuke_main_window():
    """Return Nuke's main window when available."""
    application = QtWidgets.QApplication.instance()

    if application is None:
        return None

    for widget in application.topLevelWidgets():
        try:
            if (
                widget.inherits("QMainWindow")
                and widget.metaObject().className()
                == "Foundry::UI::DockMainWindow"
            ):
                return widget
        except Exception:
            continue

    return None


def _unique_names(names):
    """Return non-empty names without case-insensitive duplicates."""
    unique = []
    seen = set()

    for name in names:
        name = _connector_name(name)
        key = name.lower()

        if not name or key in seen:
            continue

        seen.add(key)
        unique.append(name)

    return unique


def _unique_texts(values):
    """Return clean text values without case-insensitive duplicates."""
    unique = []
    seen = set()

    for value in values:
        value = _clean_text(value)
        key = value.lower()

        if not value or key in seen:
            continue

        seen.add(key)
        unique.append(value)

    return unique


def _read_frame_name(node):
    """Return a Read filename stem without its frame-number token."""
    if node is None or node.Class() != "Read" or "file" not in node.knobs():
        return ""

    file_path = str(node["file"].value() or "")
    filename = os.path.basename(file_path.replace("\\", "/"))
    stem, _extension = os.path.splitext(filename)

    return re.sub(
        r"[\W_]*(?:#+|%0?\d*d|\$F\d*)$",
        "",
        stem
    )


def _duplicate_preferred_name(candidate):
    """Prefer a distinct PostageStamp name over its duplicated Dot name."""
    dot_name = _connector_name(candidate["dot"]["label"].value())
    alternatives = [
        (name, count)
        for name, count in candidate["stamp_name_counts"]
        if name.lower() != dot_name.lower()
    ]

    if not alternatives:
        return ""

    alternatives.sort(key=lambda item: -item[1])
    return alternatives[0][0]


def _upstream_read(node):
    """Return a Read reached through an input chain of Dots."""
    visited = set()
    current = node

    while current is not None and current not in visited:
        visited.add(current)

        if current.Class() == "Read":
            return current

        if current.Class() != "Dot":
            return None

        try:
            current = current.input(0)
        except Exception:
            return None

    return None


def _numbered_duplicate_name(base_name, candidate, index, used_names):
    """Return a stable unique name for a duplicated connector Dot."""
    frame_name = _read_frame_name(
        _upstream_read(candidate["dot"])
    )
    suffix = frame_name or str(index)
    proposed = "{} ({})".format(base_name, suffix)
    attempt = 2

    while proposed.lower() in used_names:
        proposed = "{} ({}) ({})".format(
            base_name,
            suffix,
            attempt
        )
        attempt += 1

    return proposed


def _collect_candidates():
    """Collect eligible connections, grouped by their source Dot."""
    connections_by_dot = {}

    for stamp in _native_output_connectors():
        if "label" not in stamp.knobs():
            continue

        stamp_name = _connector_name(stamp["label"].value())

        try:
            dot = stamp.input(0)
        except Exception:
            continue

        if dot is None or dot.Class() != "Dot":
            continue

        if "label" not in dot.knobs():
            continue

        connections_by_dot.setdefault(dot, []).append(
            (stamp, stamp_name)
        )

    candidates = []
    unnamed = []

    for dot, connections in connections_by_dot.items():
        stamp_names = _unique_names(
            name
            for _stamp, name in connections
        )
        stamp_name_counts = []

        for stamp_name in stamp_names:
            count = sum(
                1
                for _stamp, name in connections
                if name.lower() == stamp_name.lower()
            )
            stamp_name_counts.append((stamp_name, count))

        raw_stamp_labels = _unique_texts(
            _clean_text(stamp["label"].value())
            for stamp, _name in connections
        )
        raw_stamp_label_counts = []

        for raw_label in raw_stamp_labels:
            count = sum(
                1
                for stamp, _name in connections
                if _clean_text(stamp["label"].value()).lower()
                == raw_label.lower()
            )
            raw_stamp_label_counts.append((raw_label, count))

        dot_name = _connector_name(dot["label"].value())
        choices = _unique_names(stamp_names + [dot_name])
        visible_input_count = sum(
            1
            for stamp, _name in connections
            if not _has_hidden_input(stamp)
        )

        if not choices:
            unnamed_candidate = {
                "dot": dot,
                "connections": connections,
                "choices": [],
                "stamp_name_counts": [],
                "raw_stamp_label_counts": raw_stamp_label_counts,
                "visible_input_count": visible_input_count,
                "preferred_name": "",
            }
            unnamed.append(unnamed_candidate)
            continue

        count_by_name = {
            name.lower(): count
            for name, count in stamp_name_counts
        }
        choices.sort(
            key=lambda name: (
                -(
                    count_by_name.get(name.lower(), 0)
                    + (1 if name.lower() == dot_name.lower() else 0)
                ),
                0 if name.lower() == dot_name.lower() else 1,
            )
        )
        candidate = {
            "dot": dot,
            "connections": connections,
            "choices": choices,
            "stamp_name_counts": stamp_name_counts,
            "raw_stamp_label_counts": raw_stamp_label_counts,
            "visible_input_count": visible_input_count,
            "preferred_name": choices[0],
            "dot_name": dot_name,
            "healthy": False,
        }

        if len(choices) == 1:
            expected_dot_label = _clean_text(
                _from_label(candidate["preferred_name"])
            ).lower()
            expected_stamp_label = "to {}".format(
                candidate["preferred_name"]
            ).lower()
            dot_is_healthy = (
                _clean_text(dot["label"].value()).lower()
                == expected_dot_label
            )
            stamps_are_healthy = all(
                _clean_text(stamp["label"].value()).lower()
                == expected_stamp_label
                for stamp, _name in connections
            )
            inputs_are_healthy = all(
                _has_hidden_input(stamp)
                for stamp, _name in connections
            )
            colour_rule = connector_rules.rule_for_name(
                candidate["preferred_name"]
            )
            expected_colour = (
                int(colour_rule["colour"])
                if colour_rule is not None
                else connector_rules.node_colour(dot)
            )
            colours_are_healthy = (
                connector_rules.node_colour(dot) == expected_colour
                and all(
                    connector_rules.node_colour(stamp) == expected_colour
                    for stamp, _name in connections
                )
            )

            candidate["healthy"] = (
                dot_is_healthy
                and stamps_are_healthy
                and inputs_are_healthy
                and colours_are_healthy
            )

        candidates.append(candidate)

    candidates_by_name = {}

    for candidate in candidates:
        candidates_by_name.setdefault(
            candidate["dot_name"].lower(),
            []
        ).append(candidate)

    duplicate_keys = {
        key
        for key, grouped_candidates in candidates_by_name.items()
        if len(grouped_candidates) > 1
    }
    used_names = {
        candidate["dot_name"].lower()
        for candidate in candidates
        if candidate["dot_name"].lower() not in duplicate_keys
    }
    duplicates = []

    for key in sorted(duplicate_keys):
        grouped_candidates = sorted(
            candidates_by_name[key],
            key=lambda candidate: candidate["dot"].name().lower()
        )
        base_name = grouped_candidates[0]["dot_name"]

        for index, candidate in enumerate(grouped_candidates):
            preferred_name = _duplicate_preferred_name(candidate)
            frame_name = _read_frame_name(
                _upstream_read(candidate["dot"])
            )
            frame_based_name = (
                "{} ({})".format(base_name, frame_name)
                if frame_name
                else ""
            )

            if preferred_name and preferred_name.lower() not in used_names:
                suggested_name = preferred_name
            elif (
                frame_based_name
                and frame_based_name.lower() not in used_names
            ):
                suggested_name = frame_based_name
            elif base_name.lower() not in used_names:
                suggested_name = base_name
            else:
                suggested_name = _numbered_duplicate_name(
                    base_name,
                    candidate,
                    index,
                    used_names
                )

            candidate["duplicate_name"] = suggested_name
            used_names.add(suggested_name.lower())
            duplicates.append(candidate)

    remaining = [
        candidate
        for candidate in candidates
        if candidate["dot_name"].lower() not in duplicate_keys
    ]
    safe = [
        candidate
        for candidate in remaining
        if len(candidate["choices"]) == 1 and not candidate["healthy"]
    ]
    conflicts = [
        candidate
        for candidate in remaining
        if len(candidate["choices"]) > 1
    ]

    sort_key = lambda candidate: candidate["dot"].name().lower()
    return (
        sorted(safe, key=sort_key),
        sorted(conflicts, key=sort_key),
        sorted(duplicates, key=sort_key),
        sorted(unnamed, key=sort_key),
    )


def _choice_count(candidate, option_name):
    """Return the PostageStamp count for one resolution choice."""
    return next(
        (
            count
            for name, count in candidate["stamp_name_counts"]
            if name.lower() == option_name.lower()
        ),
        0
    )


def _choice_text(candidate, option_name):
    """Return compact dropdown text for one resolution choice."""
    count = _choice_count(candidate, option_name)

    if count:
        return "{} ({})".format(option_name, count)

    return "{} (Dot)".format(option_name)


def _knob_text(node, knob_name):
    """Return cleaned text from a node knob when it exists."""
    if node is None or knob_name not in node.knobs():
        return ""

    try:
        return _clean_text(node[knob_name].value())
    except Exception:
        return ""


def _is_stamp_node(node, identifier):
    """Return True for a Stamps node with the requested identifier."""
    return (
        node is not None
        and _knob_text(node, "identifier").lower() == identifier
        and "title" in node.knobs()
    )


def _native_connector_dots():
    """Return Dots that currently feed native output connectors."""
    dots = set()

    for stamp in _native_output_connectors():
        try:
            dot = stamp.input(0)
        except Exception:
            continue

        if (
            dot is not None
            and dot.Class() == "Dot"
            and "label" in dot.knobs()
        ):
            dots.add(dot)

    return dots


def _collect_stamp_candidates():
    """Collect Stamps Anchors and their Wired Stamps for conversion."""
    all_nodes = list(nuke.allNodes())
    anchors = [
        node
        for node in all_nodes
        if _is_stamp_node(node, "anchor")
    ]
    wireds = [
        node
        for node in all_nodes
        if _is_stamp_node(node, "wired")
    ]
    wireds_by_anchor = {anchor: [] for anchor in anchors}
    unresolved = []

    for wired in wireds:
        try:
            physical_anchor = wired.input(0)
        except Exception:
            physical_anchor = None

        stored_anchor = None
        stored_name = _knob_text(wired, "anchor")

        if stored_name:
            try:
                stored_anchor = nuke.toNode(stored_name)
            except Exception:
                stored_anchor = None

        anchor = (
            physical_anchor
            if _is_stamp_node(physical_anchor, "anchor")
            else stored_anchor
            if _is_stamp_node(stored_anchor, "anchor")
            else None
        )

        if anchor in wireds_by_anchor:
            wireds_by_anchor[anchor].append(wired)
        else:
            unresolved.append(wired)

    used_names = {
        _connector_name(dot["label"].value()).lower()
        for dot in _native_connector_dots()
        if (
            "label" in dot.knobs()
            and _connector_name(dot["label"].value())
        )
    }
    candidates = []

    for anchor in sorted(anchors, key=lambda node: node.name().lower()):
        title = _knob_text(anchor, "title") or anchor.name()
        native_name = title

        if native_name.lower() in used_names:
            try:
                source = anchor.input(0)
            except Exception:
                source = None

            frame_name = _read_frame_name(_upstream_read(source))
            suffix = frame_name or "1"
            native_name = "{} ({})".format(title, suffix)
            index = 2

            while native_name.lower() in used_names:
                native_name = "{} ({})".format(title, index)
                index += 1

        used_names.add(native_name.lower())
        candidates.append({
            "anchor": anchor,
            "wireds": sorted(
                wireds_by_anchor[anchor],
                key=lambda node: node.name().lower()
            ),
            "title": title,
            "native_name": native_name,
        })

    return candidates, unresolved


def _replace_node_inputs(old_node, new_node, excluded_nodes=None):
    """Reconnect every input using old_node to new_node."""
    excluded_nodes = set(excluded_nodes or [])

    for node in nuke.allNodes():
        if node in excluded_nodes or node is new_node:
            continue

        try:
            input_count = max(node.inputs(), node.maxInputs())
        except Exception:
            try:
                input_count = node.inputs()
            except Exception:
                continue

        for input_index in range(input_count):
            try:
                if node.input(input_index) is old_node:
                    node.setInput(input_index, new_node)
            except Exception:
                continue


def _center_node_on(replacement, original):
    """Place replacement at the original node's visual center."""
    replacement.setXYpos(
        int(
            original.xpos()
            + (original.screenWidth() - replacement.screenWidth()) / 2
        ),
        int(
            original.ypos()
            + (original.screenHeight() - replacement.screenHeight()) / 2
        )
    )


def _convert_stamp_candidate(candidate, native_name, use_colour=True):
    """Replace one Stamps Anchor group with native connector nodes."""
    anchor = candidate["anchor"]
    wireds = candidate["wireds"]

    try:
        source = anchor.input(0)
    except Exception:
        source = None

    source_dot = nuke.nodes.Dot()
    source_dot["label"].setValue(_from_label(native_name))
    colour_rule = (
        connector_rules.rule_for_name(native_name)
        if use_colour
        else None
    )
    colour = int(colour_rule["colour"]) if colour_rule is not None else 0
    connector_rules.set_node_colour(source_dot, colour)

    if "hide_input" in source_dot.knobs():
        source_dot["hide_input"].setValue(False)

    if source is not None:
        source_dot.setInput(0, source)

    _center_node_on(source_dot, anchor)
    replacements = []

    for wired in wireds:
        replacement = nuke.nodes.PostageStamp()

        if not replacement.canSetInput(0, source_dot):
            nuke.delete(replacement)
            replacement = nuke.nodes.Dot()

        replacement.setInput(0, source_dot)
        replacement["label"].setValue(_to_label(native_name))
        connector_rules.set_node_colour(replacement, colour)

        if "postage_stamp" in replacement.knobs():
            replacement["postage_stamp"].setValue(True)

        if "hide_input" in replacement.knobs():
            replacement["hide_input"].setValue(True)

        _center_node_on(replacement, wired)
        replacements.append((wired, replacement))

    original_nodes = set([anchor] + wireds)

    for wired, replacement in replacements:
        _replace_node_inputs(
            wired,
            replacement,
            excluded_nodes=original_nodes
        )

    _replace_node_inputs(
        anchor,
        source_dot,
        excluded_nodes=original_nodes
    )

    for wired in wireds:
        nuke.delete(wired)

    nuke.delete(anchor)

    return [source_dot] + [
        replacement
        for _wired, replacement in replacements
    ]


class ConnectorCleanupDialog(QtWidgets.QDialog):
    """Preview and choose connector-label cleanup operations."""

    HEADERS = ["Update", "Change", "Conflict resolution"]

    def __init__(
        self,
        safe,
        conflicts,
        duplicates,
        unnamed,
        stamp_candidates,
        unresolved_stamps,
        on_close=None,
        parent=None
    ):
        super(ConnectorCleanupDialog, self).__init__(parent)

        self._rows = []
        self._stamp_rows = []
        self._on_close = on_close
        self._skip_on_close = False
        self.setWindowTitle("Connector Label clean up")
        self.setWindowModality(QtCore.Qt.NonModal)

        screen = (
            parent.screen()
            if parent is not None and hasattr(parent, "screen")
            else QtWidgets.QApplication.primaryScreen()
        )
        maximum_height = int(
            screen.availableGeometry().height() * 0.8
        ) if screen is not None else 800
        row_count = (
            len(safe) + len(conflicts) + len(duplicates) + len(unnamed)
            + len(stamp_candidates) + 5
        )
        desired_height = 240 + row_count * 34
        window_height = min(
            maximum_height,
            max(650, desired_height)
        )
        self.resize(1100, window_height)

        conflict_texts = [
            _choice_text(candidate, option_name)
            for candidate in conflicts
            for option_name in candidate["choices"]
        ] + [
            candidate["duplicate_name"]
            for candidate in duplicates
        ] + ["Enter connector name..."]
        conflict_text_width = max(
            self.fontMetrics().horizontalAdvance(text)
            for text in conflict_texts or ["Conflict resolution"]
        )
        self._combo_width = max(
            160,
            conflict_text_width + 45
        )

        layout = QtWidgets.QVBoxLayout(self)
        header_layout = QtWidgets.QHBoxLayout()
        header_layout.addWidget(QtWidgets.QLabel(
            "Choose the connector groups to normalize. Expand a row only "
            "when you need to inspect its current labels."
        ))
        header_layout.addStretch()
        self.reload_button = QtWidgets.QPushButton("Reload")
        self.reload_button.setMinimumWidth(90)
        self.reload_button.setSizePolicy(
            QtWidgets.QSizePolicy.Fixed,
            QtWidgets.QSizePolicy.Fixed
        )
        self.reload_button.setIcon(
            self.style().standardIcon(QtWidgets.QStyle.SP_BrowserReload)
        )
        self.reload_button.setToolTip(
            "Rescan the current comp and rebuild this cleanup review."
        )
        header_layout.addWidget(self.reload_button)
        layout.addLayout(header_layout)
        self.summary_label = QtWidgets.QLabel()
        layout.addWidget(self.summary_label)

        colour_layout = QtWidgets.QHBoxLayout()
        self.recolour_checkbox = QtWidgets.QCheckBox(
            "Recolour selected connectors using rules"
        )
        self.recolour_checkbox.setChecked(True)
        self.recolour_checkbox.setToolTip(
            "Use the first name word as the colour code when applying cleanup."
        )
        edit_rules_button = QtWidgets.QPushButton("Edit naming & colour rules...")
        edit_rules_button.setToolTip(
            "Edit filename searches, generated prefixes and Nuke tile colours."
        )
        colour_layout.addWidget(self.recolour_checkbox)
        colour_layout.addWidget(edit_rules_button)
        update_colours_button = QtWidgets.QPushButton("Update colours")
        update_colours_button.setToolTip(
            "Apply saved rules, or inherit the From Dot colour when no rule "
            "matches."
        )
        colour_layout.addWidget(update_colours_button)
        colour_layout.addStretch()
        layout.addLayout(colour_layout)

        self.tree = QtWidgets.QTreeWidget()
        self.tree.setColumnCount(len(self.HEADERS))
        self.tree.setHeaderLabels(self.HEADERS)
        self.tree.setRootIsDecorated(True)
        self.tree.setAlternatingRowColors(True)
        self.tree.setSelectionMode(
            QtWidgets.QAbstractItemView.NoSelection
        )
        self.tree.setUniformRowHeights(False)
        self.tree.setStyleSheet(
            "QTreeWidget::item { padding-top: 3px; padding-bottom: 3px; }"
        )
        layout.addWidget(self.tree)

        safe_group = QtWidgets.QTreeWidgetItem(
            self.tree,
            ["Safe ({})".format(len(safe))]
        )
        safe_group.setFirstColumnSpanned(True)
        safe_group.setExpanded(True)
        self._add_rows(safe_group, safe, safe=True)

        conflict_group = QtWidgets.QTreeWidgetItem(
            self.tree,
            ["Conflicts ({}) — choose a name".format(len(conflicts))]
        )
        conflict_group.setFirstColumnSpanned(True)
        conflict_group.setExpanded(True)
        self._add_rows(conflict_group, conflicts, safe=False)

        duplicate_group = QtWidgets.QTreeWidgetItem(
            self.tree,
            ["Duplicates ({}) — same connector name; confirm unique results".format(
                len(duplicates)
            )]
        )
        duplicate_group.setFirstColumnSpanned(True)
        duplicate_group.setExpanded(True)
        duplicates_by_name = {}

        for candidate in duplicates:
            duplicates_by_name.setdefault(
                candidate["dot_name"].lower(),
                []
            ).append(candidate)

        for duplicate_key in sorted(duplicates_by_name):
            grouped_duplicates = duplicates_by_name[duplicate_key]
            duplicate_name = grouped_duplicates[0]["dot_name"]
            name_group = QtWidgets.QTreeWidgetItem(
                duplicate_group,
                ["{} ({})".format(
                    duplicate_name,
                    len(grouped_duplicates)
                )]
            )
            name_group.setFirstColumnSpanned(True)
            name_group.setExpanded(True)
            self._add_rows(
                name_group,
                grouped_duplicates,
                safe=False,
                duplicate=True
            )

        unnamed_group = QtWidgets.QTreeWidgetItem(
            self.tree,
            ["Unnamed ({}) — enter a name".format(len(unnamed))]
        )
        unnamed_group.setFirstColumnSpanned(True)
        unnamed_group.setExpanded(True)
        self._add_rows(
            unnamed_group,
            unnamed,
            safe=False,
            unnamed=True
        )

        stamps_group = QtWidgets.QTreeWidgetItem(
            self.tree,
            ["Stamps ({}) — convert to native connectors".format(
                len(stamp_candidates)
            )]
        )
        stamps_group.setFirstColumnSpanned(True)
        stamps_group.setExpanded(True)
        self._add_stamp_rows(stamps_group, stamp_candidates)

        if unresolved_stamps:
            unresolved_item = QtWidgets.QTreeWidgetItem(
                stamps_group,
                ["Unresolved Wired Stamps ({}) — not converted".format(
                    len(unresolved_stamps)
                )]
            )
            unresolved_item.setFirstColumnSpanned(True)
            unresolved_item.setToolTip(
                0,
                "These Wired Stamps have no resolvable Anchor and are left unchanged."
            )

        self.read_review = read_cleanup_ui.ReadReview(self)
        layout.addWidget(self.read_review)
        self.tree.itemChanged.connect(self._item_changed)

        for row_data in self._rows:
            self._update_row_style(row_data)

        for row_data in self._stamp_rows:
            self._update_stamp_row_style(row_data)

        self._update_summary()

        header = self.tree.header()
        header.setSectionResizeMode(0, QtWidgets.QHeaderView.ResizeToContents)
        header.setSectionResizeMode(1, QtWidgets.QHeaderView.Interactive)
        header.setSectionResizeMode(2, QtWidgets.QHeaderView.Stretch)
        self.tree.setColumnWidth(1, 430)

        button_layout = QtWidgets.QHBoxLayout()
        select_all_button = QtWidgets.QPushButton("Select All")
        select_all_button.setToolTip(
            "Select all label fixes, resolved Stamps conversions and eligible Reads."
        )
        select_safe_button = QtWidgets.QPushButton("Select Safe")
        select_safe_button.setToolTip(
            "Select only groups with one unambiguous connector name."
        )
        select_conflicts_button = QtWidgets.QPushButton(
            "Select Conflicts"
        )
        select_conflicts_button.setToolTip(
            "Select only groups containing competing PostageStamp names."
        )
        select_duplicates_button = QtWidgets.QPushButton(
            "Select Duplicates"
        )
        select_duplicates_button.setToolTip(
            "Select duplicated connector names using their proposed unique names."
        )
        select_unnamed_button = QtWidgets.QPushButton("Select Unnamed")
        select_unnamed_button.setToolTip(
            "Select Unnamed groups that have a connector name entered."
        )
        select_stamps_button = QtWidgets.QPushButton("Select Stamps")
        select_stamps_button.setToolTip(
            "Select all resolved Stamps Anchor groups for native conversion."
        )
        clear_button = QtWidgets.QPushButton("Clear Selection")
        clear_button.setToolTip("Uncheck every proposed cleanup operation.")
        button_layout.addWidget(select_all_button)
        button_layout.addWidget(select_safe_button)
        button_layout.addWidget(select_conflicts_button)
        button_layout.addWidget(select_duplicates_button)
        button_layout.addWidget(select_unnamed_button)
        button_layout.addWidget(select_stamps_button)
        button_layout.addWidget(clear_button)
        button_layout.addStretch()

        cancel_button = QtWidgets.QPushButton("Cancel")
        cancel_button.setToolTip(
            "Close without changing any connector labels or input visibility."
        )
        apply_button = QtWidgets.QPushButton("Apply Selected")
        apply_button.setToolTip(
            "Apply all selected connector and Read changes in one Undo."
        )
        apply_button.setDefault(True)
        button_layout.addWidget(cancel_button)
        button_layout.addWidget(apply_button)
        layout.addLayout(button_layout)

        select_all_button.clicked.connect(self._select_all)
        select_safe_button.clicked.connect(self._select_safe)
        select_conflicts_button.clicked.connect(self._select_conflicts)
        select_duplicates_button.clicked.connect(self._select_duplicates)
        select_unnamed_button.clicked.connect(self._select_unnamed)
        select_stamps_button.clicked.connect(self._select_stamps)
        clear_button.clicked.connect(self._clear_selection)
        cancel_button.clicked.connect(self.reject)
        apply_button.clicked.connect(self._apply_selected)
        self.reload_button.clicked.connect(self._reload)
        edit_rules_button.clicked.connect(self._edit_colour_rules)
        update_colours_button.clicked.connect(self._update_all_colours)
        self.recolour_checkbox.toggled.connect(self._refresh_previews)

    def _refresh_previews(self, _checked=None):
        for row_data in self._rows:
            self._update_preview(row_data)

    def _edit_colour_rules(self):
        """Edit shared rules, then rescan so colour-only fixes are current."""
        if connector_rules.edit_rules(self) == QtWidgets.QDialog.Accepted:
            self._reload()

    def _update_all_colours(self):
        """Reapply colour rules independently of label cleanup selection."""
        undo = nuke.Undo()
        undo.begin("Update Connector Colours")

        try:
            changed_count, matched_count = _update_connector_colours_from_rules()
        finally:
            undo.end()

        if not matched_count:
            nuke.message(
                "No eligible From/To connector nodes were found."
            )
            return

        if not changed_count:
            nuke.message(
                "All {} matching connector nodes already have the correct "
                "colour.".format(matched_count)
            )
            return

        self._reload()

    def _reload(self):
        """Close this snapshot and rebuild it from the current comp."""
        self._skip_on_close = True
        on_close = self._on_close
        self.close()
        QtCore.QTimer.singleShot(
            0,
            lambda: clean_up_connector_labels(on_close=on_close)
        )

    def _add_rows(
        self,
        parent,
        candidates,
        safe,
        unnamed=False,
        duplicate=False
    ):
        """Add compact candidate rows beneath a status group."""
        for candidate in candidates:
            preferred_name = candidate["preferred_name"]
            dot_name = _connector_name(
                candidate["dot"]["label"].value()
            )
            current_names = _unique_names([dot_name, preferred_name])
            current_text = (
                " / ".join(current_names)
                if safe
                else (
                    "Unnamed"
                    if unnamed
                    else (
                        "Duplicate: {}".format(dot_name)
                        if duplicate
                        else "Multiple ({})".format(
                            len(candidate["choices"])
                        )
                    )
                )
            )
            affected_count = 1 + len(candidate["connections"])
            item = QtWidgets.QTreeWidgetItem(
                parent,
                ["", current_text, ""]
            )
            item.setFlags(
                item.flags()
                | QtCore.Qt.ItemIsUserCheckable
            )
            item.setCheckState(
                0,
                QtCore.Qt.Checked
                if safe or duplicate
                else QtCore.Qt.Unchecked
            )
            item.setToolTip(
                0,
                "Check this connector group to include it when applying fixes."
            )

            name_combo = None
            name_field = None
            change_label = None

            if not safe:
                if unnamed or duplicate:
                    name_field = QtWidgets.QLineEdit()
                    if duplicate:
                        name_field.setText(candidate["duplicate_name"])
                    else:
                        name_field.setPlaceholderText(
                            "Enter connector name..."
                        )
                    name_field.setToolTip(
                        "Edit the unique shared name to use after From and To."
                        if duplicate
                        else "Enter the shared name to use after From and To."
                    )
                    name_field.setFixedWidth(self._combo_width)
                else:
                    name_combo = QtWidgets.QComboBox()
                    name_combo.setToolTip(
                        "Choose the canonical name for this conflicting group."
                    )

                    for option_name in candidate["choices"]:
                        name_combo.addItem(
                            _choice_text(candidate, option_name),
                            option_name
                        )

                    preferred_index = name_combo.findData(preferred_name)
                    name_combo.setCurrentIndex(
                        preferred_index if preferred_index >= 0 else 0
                    )
                    name_combo.setFixedWidth(self._combo_width)

                resolution_widget = QtWidgets.QWidget()
                resolution_layout = QtWidgets.QHBoxLayout(
                    resolution_widget
                )
                resolution_layout.setContentsMargins(0, 0, 0, 0)
                resolution_layout.setSpacing(4)
                previous_button = QtWidgets.QToolButton()
                previous_button.setText("‹")
                previous_button.setToolTip("Show previous connected node")
                arrow_font = previous_button.font()
                arrow_font.setPointSizeF(
                    arrow_font.pointSizeF() * 1.25
                )
                previous_button.setFont(arrow_font)
                change_widget = QtWidgets.QWidget()
                change_layout = QtWidgets.QHBoxLayout(change_widget)
                change_layout.setContentsMargins(0, 0, 0, 0)
                change_layout.setSpacing(4)
                change_layout.addWidget(QtWidgets.QLabel("Show:"))
                change_layout.addWidget(previous_button)

                next_button = QtWidgets.QToolButton()
                next_button.setText("›")
                next_button.setToolTip("Show next connected node")
                next_button.setFont(arrow_font)
                change_layout.addWidget(next_button)
                change_label = QtWidgets.QLabel()
                change_layout.addWidget(change_label)
                change_layout.addStretch()

                item.setText(1, "")
                item.setSizeHint(1, QtCore.QSize(0, 30))
                self.tree.setItemWidget(item, 1, change_widget)
                resolution_layout.addWidget(
                    name_field if name_field is not None else name_combo
                )
                resolution_layout.addStretch()

                self.tree.setItemWidget(item, 2, resolution_widget)

            detail_item = QtWidgets.QTreeWidgetItem(item)
            detail_item.setFirstColumnSpanned(True)
            dot_label = (
                _clean_text(candidate["dot"]["label"].value())
                or "(empty)"
            )
            stamp_summary = ", ".join(
                "{} ({})".format(name, count)
                for name, count in candidate["raw_stamp_label_counts"]
            ) or "(empty)"
            visible_input_count = candidate["visible_input_count"]
            input_summary = (
                "{} visible input(s)".format(visible_input_count)
                if visible_input_count
                else "inputs hidden"
            )
            detail_item.setText(
                0,
                "Current — Dot: {}  |  PostageStamps: {}  |  {}".format(
                    dot_label,
                    stamp_summary,
                    input_summary
                )
            )
            detail_item.setFlags(QtCore.Qt.ItemIsEnabled)

            result_detail_item = QtWidgets.QTreeWidgetItem(item)
            result_detail_item.setFirstColumnSpanned(True)
            result_detail_item.setFlags(QtCore.Qt.ItemIsEnabled)

            row_data = {
                "candidate": candidate,
                "item": item,
                "name_combo": name_combo,
                "name_field": name_field,
                "change_label": change_label,
                "current_text": current_text,
                "affected_count": affected_count,
                "result_detail_item": result_detail_item,
                "view_index": -1,
                "safe": safe,
                "unnamed": unnamed,
                "duplicate": duplicate,
            }
            self._rows.append(row_data)

            if name_combo is not None:
                name_combo.currentIndexChanged.connect(
                    lambda _index, data=row_data: self._update_preview(data)
                )
                previous_button.clicked.connect(
                    lambda _checked=False, data=row_data: (
                        self._show_connected_node(data, -1)
                    )
                )
                next_button.clicked.connect(
                    lambda _checked=False, data=row_data: (
                        self._show_connected_node(data, 1)
                    )
                )

            if name_field is not None:
                name_field.textChanged.connect(
                    lambda _text, data=row_data: (
                        self._editable_name_changed(data)
                    )
                )
                previous_button.clicked.connect(
                    lambda _checked=False, data=row_data: (
                        self._show_connected_node(data, -1)
                    )
                )
                next_button.clicked.connect(
                    lambda _checked=False, data=row_data: (
                        self._show_connected_node(data, 1)
                    )
                )

            self._update_preview(row_data)

    def _add_stamp_rows(self, parent, candidates):
        """Add editable Stamps-to-native conversion rows."""
        for candidate in candidates:
            item = QtWidgets.QTreeWidgetItem(parent, ["", "", ""])
            item.setFlags(item.flags() | QtCore.Qt.ItemIsUserCheckable)
            item.setCheckState(0, QtCore.Qt.Unchecked)
            item.setToolTip(
                0,
                "Check this Anchor group to replace it with native connectors."
            )

            previous_button = QtWidgets.QToolButton()
            previous_button.setText("‹")
            previous_button.setToolTip("Show previous Stamps node")
            arrow_font = previous_button.font()
            arrow_font.setPointSizeF(arrow_font.pointSizeF() * 1.25)
            previous_button.setFont(arrow_font)

            next_button = QtWidgets.QToolButton()
            next_button.setText("›")
            next_button.setToolTip("Show next Stamps node")
            next_button.setFont(arrow_font)

            change_widget = QtWidgets.QWidget()
            change_layout = QtWidgets.QHBoxLayout(change_widget)
            change_layout.setContentsMargins(0, 0, 0, 0)
            change_layout.setSpacing(4)
            change_layout.addWidget(QtWidgets.QLabel("Show:"))
            change_layout.addWidget(previous_button)
            change_layout.addWidget(next_button)
            change_label = QtWidgets.QLabel(
                "{} → Native (1 source + {} output{})".format(
                    candidate["title"],
                    len(candidate["wireds"]),
                    "s" if len(candidate["wireds"]) != 1 else ""
                )
            )
            change_layout.addWidget(change_label)
            change_layout.addStretch()
            self.tree.setItemWidget(item, 1, change_widget)

            name_field = QtWidgets.QLineEdit(candidate["native_name"])
            name_field.setFixedWidth(self._combo_width)
            name_field.setToolTip(
                "Edit the native From/To connector name used after conversion."
            )
            resolution_widget = QtWidgets.QWidget()
            resolution_layout = QtWidgets.QHBoxLayout(resolution_widget)
            resolution_layout.setContentsMargins(0, 0, 0, 0)
            resolution_layout.addWidget(name_field)
            resolution_layout.addStretch()
            self.tree.setItemWidget(item, 2, resolution_widget)

            detail_item = QtWidgets.QTreeWidgetItem(item)
            detail_item.setFirstColumnSpanned(True)
            detail_item.setFlags(QtCore.Qt.ItemIsEnabled)
            detail_item.setText(
                0,
                "Result — Dot: {}  |  {} native output connector(s)".format(
                    _clean_text(_from_label(candidate["native_name"])),
                    len(candidate["wireds"])
                )
            )

            row_data = {
                "candidate": candidate,
                "item": item,
                "name_field": name_field,
                "change_label": change_label,
                "detail_item": detail_item,
                "view_index": -1,
            }
            self._stamp_rows.append(row_data)

            previous_button.clicked.connect(
                lambda _checked=False, data=row_data: (
                    self._show_stamp_node(data, -1)
                )
            )
            next_button.clicked.connect(
                lambda _checked=False, data=row_data: (
                    self._show_stamp_node(data, 1)
                )
            )
            name_field.textChanged.connect(
                lambda _text, data=row_data: self._stamp_name_changed(data)
            )

    def _stamp_name_changed(self, row_data):
        """Refresh a Stamps conversion preview after editing its name."""
        name = _clean_text(row_data["name_field"].text())
        row_data["item"].setCheckState(
            0,
            QtCore.Qt.Checked if name else QtCore.Qt.Unchecked
        )
        row_data["detail_item"].setText(
            0,
            (
                "Result — Dot: {}  |  {} native output connector(s)".format(
                    _clean_text(_from_label(name)),
                    len(row_data["candidate"]["wireds"])
                )
                if name
                else "Result — enter a connector name to convert"
            )
        )

    def _show_stamp_node(self, row_data, direction):
        """Cycle through one Anchor and its Wired Stamps."""
        candidate = row_data["candidate"]
        nodes = [candidate["anchor"]] + candidate["wireds"]

        if not nodes:
            return

        if row_data["view_index"] < 0:
            row_data["view_index"] = 0 if direction > 0 else len(nodes) - 1
        else:
            row_data["view_index"] = (
                row_data["view_index"] + direction
            ) % len(nodes)

        for selected_node in nuke.selectedNodes():
            selected_node.setSelected(False)

        nodes[row_data["view_index"]].setSelected(True)
        nuke.zoomToFitSelected()

    def _editable_name_changed(self, row_data):
        """Select an editable row when it contains a usable name."""
        has_name = bool(
            _clean_text(row_data["name_field"].text())
        )
        row_data["item"].setCheckState(
            0,
            QtCore.Qt.Checked if has_name else QtCore.Qt.Unchecked
        )
        self._update_preview(row_data)

    def _update_preview(self, row_data):
        """Update one row's proposed From/To labels."""
        if row_data["name_field"] is not None:
            name = _clean_text(row_data["name_field"].text())
        elif row_data["name_combo"] is None:
            name = row_data["candidate"]["preferred_name"]
        else:
            name = _clean_text(row_data["name_combo"].currentData())

        if row_data["safe"]:
            change_text = "{} → To {} ({})".format(
                row_data["current_text"],
                name,
                row_data["affected_count"]
            )
        elif row_data["duplicate"]:
            change_text = "{} → To {} ({})".format(
                row_data["current_text"],
                name,
                row_data["affected_count"]
            )
        else:
            change_text = (
                "{} → To {}".format(row_data["current_text"], name)
                if name
                else "Unnamed → enter a name"
            )

        if row_data["change_label"] is None:
            row_data["item"].setText(1, change_text)
        else:
            row_data["change_label"].setText(change_text)
        row_data["result_detail_item"].setText(
            0,
            (
                "Result — Dot: {}  |  PostageStamps: To {}  |  "
                "inputs hidden{}".format(
                    _clean_text(_from_label(name)),
                    name,
                    "  |  recolour by {}".format(name.split()[0])
                    if name and self.recolour_checkbox.isChecked()
                    else ""
                )
                if name
                else "Result — enter a name to preview this fix"
            )
        )

    def _show_connected_node(self, row_data, direction):
        """Cycle through and frame nodes in one conflicting group."""
        candidate = row_data["candidate"]
        nodes = [candidate["dot"]] + [
            stamp
            for stamp, _name in candidate["connections"]
        ]

        if not nodes:
            return

        if row_data["view_index"] < 0:
            row_data["view_index"] = 0 if direction > 0 else len(nodes) - 1
        else:
            row_data["view_index"] = (
                row_data["view_index"] + direction
            ) % len(nodes)
        node = nodes[row_data["view_index"]]

        for selected_node in nuke.selectedNodes():
            selected_node.setSelected(False)

        node.setSelected(True)
        nuke.zoomToFitSelected()

    def _item_changed(self, item, column):
        """Refresh highlighting and totals after a checkbox changes."""
        if column != 0:
            return

        for row_data in self._rows:
            if row_data["item"] is item:
                self._update_row_style(row_data)
                self._update_summary()
                return

        for row_data in self._stamp_rows:
            if row_data["item"] is item:
                self._update_stamp_row_style(row_data)
                self._update_summary()
                return

    def _update_row_style(self, row_data):
        """Highlight checked connector rows in Nuke-style orange."""
        checked = (
            row_data["item"].checkState(0) == QtCore.Qt.Checked
        )
        brush = (
            QtGui.QBrush(QtGui.QColor("#d9822b"))
            if checked
            else QtGui.QBrush()
        )

        for column in range(1, self.tree.columnCount()):
            row_data["item"].setForeground(column, brush)

        if row_data["change_label"] is not None:
            row_data["change_label"].setStyleSheet(
                "color: #d9822b;" if checked else ""
            )

    def _update_stamp_row_style(self, row_data):
        """Highlight checked Stamps conversion rows."""
        checked = row_data["item"].checkState(0) == QtCore.Qt.Checked
        row_data["change_label"].setStyleSheet(
            "color: #d9822b;" if checked else ""
        )

    def _update_summary(self):
        """Show a live total of all currently checked updates."""
        selected_rows = [
            row_data
            for row_data in self._rows
            if row_data["item"].checkState(0) == QtCore.Qt.Checked
        ]
        dot_count = len(selected_rows)
        stamp_count = sum(
            len(row_data["candidate"]["connections"])
            for row_data in selected_rows
        )
        selected_stamp_rows = [
            row_data
            for row_data in self._stamp_rows
            if row_data["item"].checkState(0) == QtCore.Qt.Checked
        ]
        stamp_source_count = len(selected_stamp_rows)
        wired_count = sum(
            len(row_data["candidate"]["wireds"])
            for row_data in selected_stamp_rows
        )
        read_count = sum(len(s.reads) for s in self.read_review.selected())
        self.summary_label.setText(
            "Selected: Groups ({groups})  •  Dots ({dots})  •  "
            "PostageStamps ({stamps})  •  Stamps conversions ({conversions})  "
            "•  Reads ({reads})  •  Total nodes ({total})".format(
                reads=read_count,
                groups=len(selected_rows) + stamp_source_count,
                dots=dot_count,
                stamps=stamp_count,
                conversions=stamp_source_count,
                total=(
                    dot_count + stamp_count + stamp_source_count + wired_count + read_count
                )
            )
        )

    def _set_checked(self, predicate):
        """Set row checkboxes according to predicate."""
        self.read_review.check_all(False)
        for row_data in self._rows:
            row_data["item"].setCheckState(
                0,
                QtCore.Qt.Checked
                if predicate(row_data)
                else QtCore.Qt.Unchecked
            )

    def _set_stamps_checked(self, checked):
        """Set every Stamps conversion checkbox."""
        for row_data in self._stamp_rows:
            has_name = bool(_clean_text(row_data["name_field"].text()))
            row_data["item"].setCheckState(
                0,
                QtCore.Qt.Checked
                if checked and has_name
                else QtCore.Qt.Unchecked
            )

    def _select_all(self):
        self._set_checked(
            lambda row: (
                not row["unnamed"]
                or bool(_clean_text(row["name_field"].text()))
            )
        )
        self._set_stamps_checked(True)
        self.read_review.check_all(True)

    def _select_safe(self):
        self._set_checked(lambda row: row["safe"])
        self._set_stamps_checked(False)

    def _select_conflicts(self):
        self._set_checked(
            lambda row: (
                not row["safe"]
                and not row["unnamed"]
                and not row["duplicate"]
            )
        )
        self._set_stamps_checked(False)

    def _select_duplicates(self):
        self._set_checked(lambda row: row["duplicate"])
        self._set_stamps_checked(False)

    def _select_unnamed(self):
        self._set_checked(
            lambda row: (
                row["unnamed"]
                and bool(_clean_text(row["name_field"].text()))
            )
        )
        self._set_stamps_checked(False)

    def _select_stamps(self):
        self._set_checked(lambda _row: False)
        self._set_stamps_checked(True)

    def _clear_selection(self):
        self._set_checked(lambda _row: False)
        self._set_stamps_checked(False)

    def selected_resolutions(self):
        """Return checked candidates with their selected canonical names."""
        resolutions = []

        for row_data in self._rows:
            if row_data["item"].checkState(0) != QtCore.Qt.Checked:
                continue

            if row_data["name_field"] is not None:
                name = _clean_text(row_data["name_field"].text())
            elif row_data["name_combo"] is None:
                name = row_data["candidate"]["preferred_name"]
            else:
                name = _clean_text(row_data["name_combo"].currentData())

            if name:
                resolutions.append((row_data["candidate"], name))

        return resolutions

    def selected_stamp_conversions(self):
        """Return checked Stamps groups with their native names."""
        conversions = []

        for row_data in self._stamp_rows:
            if row_data["item"].checkState(0) != QtCore.Qt.Checked:
                continue

            name = _clean_text(row_data["name_field"].text())

            if name:
                conversions.append((row_data["candidate"], name))

        return conversions

    def _duplicate_resolution_errors(self, resolutions):
        """Return names that would remain duplicated after selected fixes."""
        selected_names = {
            candidate["dot"]: name
            for candidate, name in resolutions
        }
        selected_duplicate_dots = {
            row_data["candidate"]["dot"]
            for row_data in self._rows
            if (
                row_data["duplicate"]
                and row_data["candidate"]["dot"] in selected_names
            )
        }
        connected_dots = set()

        for stamp in _native_output_connectors():
            try:
                dot = stamp.input(0)
            except Exception:
                continue

            if (
                dot is not None
                and dot.Class() == "Dot"
                and "label" in dot.knobs()
            ):
                connected_dots.add(dot)

        final_names = {}

        for dot in connected_dots:
            name = selected_names.get(
                dot,
                _connector_name(dot["label"].value())
            )

            if not name:
                continue

            final_names.setdefault(name.lower(), []).append(
                (name, dot)
            )

        errors = []

        for grouped_names in final_names.values():
            if len(grouped_names) < 2:
                continue

            if not any(
                dot in selected_duplicate_dots
                for _name, dot in grouped_names
            ):
                continue

            errors.append(grouped_names[0][0])

        return errors

    def _stamp_resolution_errors(self, resolutions, conversions):
        """Return Stamps conversion names that collide with native Dots."""
        selected_names = {
            candidate["dot"]: name
            for candidate, name in resolutions
        }
        used_names = set()

        for dot in _native_connector_dots():
            if "label" not in dot.knobs():
                continue

            name = selected_names.get(
                dot,
                _connector_name(dot["label"].value())
            )

            if name:
                used_names.add(name.lower())

        errors = []

        for _candidate, name in conversions:
            if name.lower() in used_names:
                errors.append(name)
            else:
                used_names.add(name.lower())

        return errors

    def _apply_selected(self):
        """Apply checked resolutions, then close the review window."""
        resolutions = self.selected_resolutions()
        conversions = self.selected_stamp_conversions()
        duplicate_errors = self._duplicate_resolution_errors(resolutions)

        if duplicate_errors:
            nuke.message(
                "These connector names would still be duplicated:\n\n{}\n\n"
                "Please give each Duplicate row a unique name.".format(
                    "\n".join(sorted(duplicate_errors, key=str.lower))
                )
            )
            return

        stamp_errors = self._stamp_resolution_errors(
            resolutions,
            conversions
        )

        if stamp_errors:
            nuke.message(
                "These Stamps conversions would duplicate native connector "
                "names:\n\n{}\n\nPlease enter unique native names.".format(
                    "\n".join(sorted(set(stamp_errors), key=str.lower))
                )
            )
            return

        try:
            proposals, links = self.read_review.prepare()
        except Exception as error:
            nuke.message(str(error))
            return

        undo = nuke.Undo()
        undo.begin("Connector Label clean up")

        try:
            for candidate, canonical_name in resolutions:
                source_label = _resolved_source_label(
                    candidate["dot"],
                    canonical_name
                )
                candidate["dot"]["label"].setValue(source_label)
                colour_rule = connector_rules.rule_for_name(canonical_name)
                if self.recolour_checkbox.isChecked():
                    colour = (
                        int(colour_rule["colour"])
                        if colour_rule is not None
                        else connector_rules.node_colour(candidate["dot"])
                    )
                else:
                    colour = None
                connector_rules.set_node_colour(candidate["dot"], colour)

                for stamp, _stamp_name in candidate["connections"]:
                    stamp["label"].setValue(
                        _matching_to_label(source_label)
                        or _to_label(canonical_name)
                    )

                    if "hide_input" in stamp.knobs():
                        stamp["hide_input"].setValue(True)

                    connector_rules.set_node_colour(stamp, colour)

            read_cleanup.apply(proposals, links)
            for candidate, native_name in conversions:
                _convert_stamp_candidate(
                    candidate,
                    native_name,
                    use_colour=self.recolour_checkbox.isChecked()
                )
        except Exception as error:
            undo.end()

            try:
                nuke.undo()
            except Exception:
                pass

            nuke.message(
                "Connector cleanup was not completed and was rolled back."
                "\n\n{}".format(error)
            )
            return

        undo.end()

        self.accept()


def clean_up_connector_labels(on_close=None):
    """Review native label fixes and optional Stamps conversions."""
    global _ACTIVE_DIALOG

    if _ACTIVE_DIALOG is not None and _ACTIVE_DIALOG.isVisible():
        existing_on_close = _ACTIVE_DIALOG._on_close
        _ACTIVE_DIALOG._skip_on_close = True
        _ACTIVE_DIALOG.close()
        _ACTIVE_DIALOG = None

        if on_close is None:
            on_close = existing_on_close

    safe, conflicts, duplicates, unnamed = _collect_candidates()
    stamp_candidates, unresolved_stamps = _collect_stamp_candidates()

    _ACTIVE_DIALOG = ConnectorCleanupDialog(
        safe,
        conflicts,
        duplicates,
        unnamed,
        stamp_candidates,
        unresolved_stamps,
        on_close=on_close,
        parent=_nuke_main_window()
    )
    dialog = _ACTIVE_DIALOG
    dialog.finished.connect(
        lambda result, closed_dialog=dialog: _cleanup_dialog_finished(
            closed_dialog,
            result
        )
    )
    _ACTIVE_DIALOG.show()
    return _ACTIVE_DIALOG


def _cleanup_dialog_finished(dialog, _result):
    """Release the cleanup window and run its optional return action."""
    global _ACTIVE_DIALOG

    if _ACTIVE_DIALOG is dialog:
        _ACTIVE_DIALOG = None

    if not dialog._skip_on_close and dialog._on_close is not None:
        QtCore.QTimer.singleShot(0, dialog._on_close)
