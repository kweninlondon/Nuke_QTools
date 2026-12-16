"""Modeless Postage Stamp Setup. Reads are the first supported source type."""
from dataclasses import dataclass
import os

import nuke

from qtools import connector_rules as rules
from qtools import postage_stamp_creator as stamps
from qtools import read_cleanup as reads

QtCore, QtGui, QtWidgets = stamps.QtCore, stamps.QtGui, stamps.QtWidgets
Qt = QtCore.Qt
_ACTIVE = None
_BACKDROPS = "setup_create_backdrops"


@dataclass
class Row:
    source: reads.Source
    frame: bool
    spaces: bool
    colour: bool
    prefix: str = ""
    manual_prefix: bool = False
    override: str = None
    checked: bool = True
    item: object = None

    def update_rule(self):
        if self.source.dot is not None:
            label = stamps._clean_text(self.source.dot["label"].value())[5:]
            rule = rules.prefix_rule(label.split()[0]) if label else None
        elif not self.manual_prefix:
            rule = rules.matching_rule(stamps._read_frame_name(self.source.reads[0]))
        else:
            return
        self.prefix = rule["prefix"].upper() if rule else ""

    def name(self):
        if self.override is not None:
            return self.override
        node = self.source.reads[0]
        text = (stamps._read_frame_name(node) if self.frame else "") or node.name()
        rule = rules.prefix_rule(self.prefix) or {}
        text = rules.apply_name_removals(text, rule.get("remove", ""))
        return (text.replace("_", " ") if self.spaces else text).lstrip()

    def proposal(self):
        if self.source.dot is not None:
            return reads.Proposal(self.source, self.prefix, "", 0)
        rule = rules.prefix_rule(self.prefix) or {}
        name = rules.compose_name(self.prefix, self.name(), False,
                                  rule.get("remove", ""), self.spaces)
        colour = int(rule.get("colour", 0)) if self.colour else 0
        return reads.Proposal(self.source, self.prefix, name, colour)


def _button(title, slot):
    button = QtWidgets.QPushButton(title)
    button.setAutoDefault(False)
    button.clicked.connect(slot)
    return button


def _label():
    label = QtWidgets.QLabel()
    label.setWordWrap(True)
    label.setTextFormat(Qt.PlainText)
    label.setTextInteractionFlags(Qt.TextSelectableByMouse)
    label.setMinimumWidth(1)
    return label


class Editor(stamps.DotNameControls, QtWidgets.QWidget):
    """One shared set of Alt+Y controls for a source or a selection."""
    def __init__(self, owner):
        super().__init__(owner)
        self.owner = owner
        self.rows = []
        self._build_fields()
        form = QtWidgets.QFormLayout(self)
        form.setContentsMargins(0, 0, 0, 0)
        form.addRow("Prefix", self.prefix_field)
        form.addRow("Name", self.name_field)
        form.addRow("", self.frame_name_button)
        form.addRow("", self.replace_underscores_checkbox)
        form.addRow("", self.use_colour_checkbox)
        self.prefix_field.activated.connect(self._prefix)
        self.prefix_field.lineEdit().editingFinished.connect(self._prefix)
        self.name_field.textEdited.connect(self._rename)
        self.use_colour_checkbox.toggled.connect(self._colour)

    def display(self, rows):
        self.rows = []
        self.setVisible(bool(rows))
        if not rows:
            return
        first = rows[0]
        single = len(rows) == 1
        self.name_field.setEnabled(single)
        self.name_field.setPlaceholderText("Multiple sources" if not single else "")
        self.name_field.setText(first.name() if single else "")
        prefixes = {r.prefix for r in rows}
        self.prefix_field.setCurrentText((first.prefix or "None") if len(prefixes) == 1 else "")
        self.prefix_field.lineEdit().setPlaceholderText("Mixed prefixes")
        self.prefix_field.lineEdit().setModified(False)
        self.frame_name_button.setText(
            "Use node name" if all(r.frame for r in rows) else "Use frame name"
        )
        for box, key in ((self.replace_underscores_checkbox, "spaces"),
                         (self.use_colour_checkbox, "colour")):
            values = {getattr(r, key) for r in rows}
            box.setTristate(len(values) > 1)
            box.setCheckState(Qt.PartiallyChecked if len(values) > 1 else
                              Qt.Checked if getattr(first, key) else Qt.Unchecked)
        self.rows = rows

    def _prefix(self, index=None):
        if not self.rows or (index is None and not self.prefix_field.lineEdit().isModified()):
            return
        prefix = self._selected_prefix().upper()
        for row in self.rows:
            row.prefix = prefix
            row.manual_prefix = True
        self.owner.rebuild(self.rows)

    def _rename(self, text):
        if len(self.rows) == 1:
            self.rows[0].override = text
            self.owner.refresh()

    def _toggle_name_source(self):
        frame = not all(row.frame for row in self.rows)
        for row in self.rows:
            row.frame, row.override = frame, None
        self.display(self.rows)
        self.owner.refresh()

    def _apply_rule_removals(self, checked):
        if self.rows:
            for row in self.rows:
                row.spaces = checked
            self.display(self.rows)
            self.owner.refresh()

    def _colour(self, checked):
        if self.rows:
            for row in self.rows:
                row.colour = checked
            self.owner.refresh()


class SetupDialog(QtWidgets.QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Postage Stamp Setup")
        self.resize(850, 535)
        layout = QtWidgets.QVBoxLayout(self)
        bar = QtWidgets.QHBoxLayout()
        layout.addLayout(bar)
        self.tree = QtWidgets.QTreeWidget()
        self.tree.setHeaderHidden(True)
        self.tree.setSelectionMode(QtWidgets.QAbstractItemView.ExtendedSelection)
        self.tree.setIndentation(16)
        self.tree.setTextElideMode(Qt.ElideMiddle)
        self.tree.setStyleSheet("QTreeWidget::item {padding: 3px 0;}")
        self.tree.setAlternatingRowColors(True)
        self.tree.setToolTip("Check sources to include them. Select rows or groups to edit.")
        bar.addWidget(_button("Expand All", self.tree.expandAll))
        bar.addWidget(_button("Collapse All", self.tree.collapseAll))
        bar.addStretch()
        bar.addWidget(_button("Edit naming && colour rules…", self.edit_rules))
        bar.addWidget(_button("Reload", self.reload))
        split = QtWidgets.QSplitter(Qt.Horizontal)
        layout.addWidget(split, 1)
        split.addWidget(self.tree)
        panel = QtWidgets.QWidget()
        split.addWidget(panel)
        split.setSizes([360, 460])
        right = QtWidgets.QVBoxLayout(panel)
        controls = QtWidgets.QHBoxLayout()
        right.addLayout(controls)
        self.nodes = QtWidgets.QComboBox()
        self.nodes.setSizeAdjustPolicy(QtWidgets.QComboBox.AdjustToMinimumContentsLengthWithIcon)
        controls.addWidget(self.nodes, 1)
        self.frame = _button("Frame Node", self.frame_node)
        self.frame.setToolTip("Select and frame the chosen node in the Node Graph.")
        controls.addWidget(self.frame)
        self.file = _label()
        self.file.setStyleSheet("font-size: 11px;")
        self.file.setSizePolicy(QtWidgets.QSizePolicy.Ignored, QtWidgets.QSizePolicy.Preferred)
        right.addWidget(self.file)
        self.editor = Editor(self)
        right.addWidget(self.editor)
        self.difference = _label()
        right.addWidget(self.difference)
        self.preview = _label()
        self.preview.setStyleSheet("font-weight: bold; padding: 6px;")
        right.addWidget(self.preview)
        right.addStretch()

        options = QtWidgets.QHBoxLayout()
        layout.addLayout(options)
        self.back = QtWidgets.QCheckBox("Create backdrops by prefix")
        self.back.setChecked(stamps._setting_bool(_BACKDROPS, True))
        options.addWidget(self.back)
        self.settings = QtWidgets.QPushButton("Backdrop settings…")
        self.settings.setCheckable(True)
        self.settings.setAutoDefault(False)
        options.addWidget(self.settings)
        options.addStretch()
        self.skipped = QtWidgets.QLabel()
        options.addWidget(self.skipped)
        self.style_panel = self._backdrop_panel()
        self.style_opened = False
        self.style_panel.hide()
        layout.addWidget(self.style_panel)
        self.settings.toggled.connect(self._toggle_style)
        self.back.toggled.connect(self._back_changed)
        self._back_changed(self.back.isChecked())

        footer = QtWidgets.QHBoxLayout()
        layout.addLayout(footer)
        self.summary = _label()
        footer.addWidget(self.summary, 1)
        footer.addWidget(_button("Cancel", self.reject))
        self.apply_button = _button("Apply Setup", self.apply_setup)
        footer.addWidget(self.apply_button)

        self.rows = []
        self.selected = []
        self.targets = []
        self.tree.itemSelectionChanged.connect(self.selection_changed)
        self.tree.itemChanged.connect(self.checked_changed)
        self.nodes.currentIndexChanged.connect(self.node_changed)
        self.reload()

    def _toggle_style(self, visible):
        self.style_opened |= visible
        self.style_panel.setVisible(visible)

    def _back_changed(self, enabled):
        self.settings.setEnabled(enabled)
        if not enabled:
            self.settings.setChecked(False)

    def _backdrop_panel(self):
        if reads.create_backdrop:
            panel = reads.create_backdrop.CreateBackdropDialog([], self, embedded=True)
            rgb = stamps._settings().value("setup_rgb")
            if rgb and len(rgb) == 3:
                panel._manual_rgb = tuple(map(int, rgb))
            return panel
        panel = QtWidgets.QWidget()
        form = QtWidgets.QFormLayout(panel)
        self.appearance = QtWidgets.QComboBox()
        self.appearance.addItems(["Border", "Fill"])
        self.appearance.setCurrentText(stamps._settings().value("setup_appearance", "Border"))
        self.margin = QtWidgets.QDoubleSpinBox()
        self.margin.setRange(0, 5)
        self.margin.setSingleStep(0.25)
        self.margin.setValue(float(stamps._settings().value("setup_margin", 0.75)))
        form.addRow("Appearance", self.appearance)
        form.addRow("Margin × node", self.margin)
        return panel

    def backdrop_options(self):
        if not self.back.isChecked():
            return {"enabled": False}
        panel = self.style_panel
        if not reads.create_backdrop:
            return dict(appearance=self.appearance.currentText(), margin_factor=self.margin.value())
        options = panel.values()
        options["palette"] = panel.palette_combo.currentText()
        options["colour_method"] = panel.colour_method_combo.currentData()
        if not panel.auto_colour_checkbox.isChecked():
            options["manual_rgb"] = options["rgb"]
        return options

    def reload(self):
        sources, _, skipped = reads.scan()
        self.reserved = self._reserved()
        old = {r.source.reads[0]: r for r in self.rows}
        self.rows = []
        for source in sources:
            row = old.get(source.reads[0])
            if row is None or row.source.dot != source.dot:
                row = Row(source, stamps._setting_bool(stamps.SETTING_USE_FRAME_NAME, True),
                          stamps._setting_bool(stamps.SETTING_REPLACE_UNDERSCORES, True),
                          stamps._setting_bool(stamps.SETTING_USE_COLOUR, True))
            row.source = source
            row.update_rule()
            self.rows.append(row)
        self.skipped.setText("{} skipped".format(len(skipped)) if skipped else "")
        self.skipped.setToolTip("\n".join(skipped))
        self.rebuild([])

    @staticmethod
    def _reserved():
        return {reads.from_key(n["label"].value()) for n in
                nuke.allNodes("Dot", group=nuke.root(), recurseGroups=True)}

    def edit_rules(self):
        if rules.edit_rules(self) != QtWidgets.QDialog.Accepted:
            return
        self.editor._populate_prefixes()
        for row in self.rows:
            row.update_rule()
        self.rebuild(self.selected)

    def rebuild(self, selection):
        self.tree.blockSignals(True)
        self.tree.clear()
        for reuse, title in ((False, "New sources"), (True, "Reuse existing sources")):
            rows = [r for r in self.rows if (r.source.dot is not None) == reuse]
            if not rows:
                continue
            root = self._group(self.tree, title, rows)
            for prefix in sorted({r.prefix for r in rows}, key=lambda p: (not p, p)):
                members = [r for r in rows if r.prefix == prefix]
                group = self._group(root, prefix or "No prefix", members)
                rule = rules.prefix_rule(prefix) if prefix else None
                if rule and rule["colour"]:
                    colour = int(rule["colour"]) >> 8
                    pixmap = QtGui.QPixmap(10, 10)
                    pixmap.fill(QtGui.QColor.fromRgb(colour))
                    group.setIcon(0, QtGui.QIcon(pixmap))
                for row in members:
                    row.item = QtWidgets.QTreeWidgetItem(group)
                    row.item.setCheckState(0, Qt.Checked if row.checked else Qt.Unchecked)
                    if any(r is row for r in selection):
                        row.item.setSelected(True)
        self.tree.expandAll()
        if not selection and self.rows:
            self.tree.setCurrentItem(self.tree.topLevelItem(0).child(0).child(0))
        self.tree.blockSignals(False)
        self.selection_changed()

    @staticmethod
    def _group(parent, title, rows):
        item = QtWidgets.QTreeWidgetItem(parent, ["{} ({})".format(title, len(rows))])
        item.setFlags(item.flags() | Qt.ItemIsAutoTristate | Qt.ItemIsUserCheckable)
        item.setCheckState(0, Qt.Checked)
        font = item.font(0)
        font.setBold(True)
        item.setFont(0, font)
        return item

    def checked_changed(self, *_):
        for row in self.rows:
            row.checked = row.item.checkState(0) == Qt.Checked
        self.refresh()

    def selection_changed(self):
        self.selected = [r for r in self.rows if r.item.isSelected() or
                         r.item.parent().isSelected() or r.item.parent().parent().isSelected()]
        self.targets = []
        for row in self.selected:
            self.targets.extend(row.source.reads)
            if row.source.dot is not None:
                self.targets.append(row.source.dot)
        self.nodes.blockSignals(True)
        self.nodes.clear()
        self.nodes.addItems([n.name() for n in self.targets])
        self.nodes.blockSignals(False)
        self.frame.setEnabled(bool(self.targets))
        self.node_changed(self.nodes.currentIndex())
        editable = [r for r in self.selected if r.source.dot is None]
        self.editor.display(editable)
        if reads.create_backdrop:
            prefix = editable[0].prefix if editable else ""
            self.style_panel.title_field.setText(prefix or "No prefix")
            self.style_panel._update_colour_preview()
        self.difference.setText(self.selected[0].source.differences
                                if len(self.selected) == 1 else "")
        self.refresh()

    def node_changed(self, index):
        if index < 0:
            self.file.clear()
            return
        node = self.targets[index]
        self.nodes.setToolTip(node.name())
        path = str(node["file"].value()) if "file" in node.knobs() else ""
        self.file.setText(os.path.basename(path.replace("\\", "/")))
        self.file.setToolTip(path)

    def frame_node(self):
        index = self.nodes.currentIndex()
        if index >= 0:
            try:
                stamps.frame_node(self.targets[index])
            except Exception as error:
                nuke.message("Cannot frame this node. Reload Setup.\n" + str(error))

    def refresh(self):
        plans = [r.proposal() for r in self.rows]
        new = [p for r, p in zip(self.rows, plans) if r.checked and p.source.dot is None]
        valid = all(p.name for p in new)
        reads.unique_names(new, self.reserved)
        self.tree.blockSignals(True)
        for row, plan in zip(self.rows, plans):
            source = row.source
            if source.dot is not None:
                name = stamps._clean_text(source.dot["label"].value())[5:]
            else:
                name = plan.name if row.checked else plan.name + source.suffix
            display = name
            if row.prefix and name.lower().startswith(row.prefix.lower() + " "):
                display = name[len(row.prefix) + 1:]
            if len(source.reads) > 1:
                display += "  ×{}".format(len(source.reads))
            row.item.setText(0, display)
            row.item.setToolTip(0, "From " + name + "\n" +
                                ", ".join(n.name() for n in source.reads))
            if len(self.selected) == 1 and row is self.selected[0]:
                self.preview.setText(("Reuse  ·  " if source.dot is not None else "") + "From " + name)
        self.tree.blockSignals(False)
        if len(self.selected) != 1:
            self.preview.setText("{} sources selected for editing".format(len(self.selected))
                                 if self.selected else "Select a source or prefix to review.")
        self.plans = [p for r, p in zip(self.rows, plans) if r.checked]
        count = sum(len(p.source.reads) for p in self.plans)
        self.summary.setText("{} Reads  ·  {} new sources  ·  {} reused".format(
            count, len(new), len(self.plans) - len(new)) if self.rows else "No eligible Reads in this graph.")
        if not valid:
            self.summary.setText("Enter a name for each checked source.")
        self.apply_button.setEnabled(bool(count) and valid)

    def apply_setup(self):
        try:
            current, links, _ = reads.scan()
            if ([s.key() for s in current] != [r.source.key() for r in self.rows]
                    or self.reserved != self._reserved()):
                raise ValueError("Sources changed. Reload Setup before applying.")
            self.refresh()
            if not self.apply_button.isEnabled():
                return
            options = self.backdrop_options()
        except Exception as error:
            nuke.message(str(error))
            return
        undo = nuke.Undo()
        undo.begin("Postage Stamp Setup")
        try:
            reads.apply(self.plans, links, options)
        except Exception as error:
            undo.end()
            nuke.undo()
            nuke.message("Setup rolled back.\n" + str(error))
            return
        undo.end()
        settings = stamps._settings()
        settings.setValue(_BACKDROPS, self.back.isChecked())
        if self.back.isChecked() and any(p.source.dot is None for p in self.plans):
            if reads.create_backdrop:
                if self.style_opened:
                    self.style_panel.save_defaults()
                settings.setValue("setup_rgb", list(self.style_panel._manual_rgb))
            else:
                settings.setValue("setup_appearance", options["appearance"])
                settings.setValue("setup_margin", options["margin_factor"])
        settings.sync()
        self.accept()


def show_setup(on_close=None):
    global _ACTIVE
    if _ACTIVE is None:
        dialog = SetupDialog(stamps._nuke_main_window())
        _ACTIVE = dialog

        def release(_result):
            global _ACTIVE
            _ACTIVE = None
            dialog.deleteLater()

        dialog.finished.connect(release)
        dialog.show()
    if on_close:
        _ACTIVE.finished.connect(lambda _result: on_close())
    _ACTIVE.raise_()
    _ACTIVE.activateWindow()
    return _ACTIVE
