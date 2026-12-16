"""Read review embedded in Connector Label clean up."""
import nuke

from qtools import postage_stamp_creator as stamps
from qtools import read_cleanup as reads

QtWidgets = stamps.QtWidgets


class ReadReview(QtWidgets.QGroupBox):
    def __init__(self, parent):
        super().__init__("Consolidate Reads", parent)
        self.owner = parent
        self.sources, _, skipped = reads.scan()
        self.options = {}
        layout = QtWidgets.QHBoxLayout(self)
        self.boxes = []
        for reuse, title in enumerate(("New sources", "Reuse existing sources")):
            rows = [s for s in self.sources if (s.dot is not None) == reuse]
            box = QtWidgets.QCheckBox("{} ({} Reads → {} sources)".format(
                title, sum(len(s.reads) for s in rows), len(rows)))
            box.setEnabled(bool(rows))
            box.toggled.connect(parent._update_summary)
            self.boxes.append(box)
            layout.addWidget(box)
        if skipped:
            warning = QtWidgets.QLabel("{} skipped • hover for details".format(len(skipped)))
            warning.setToolTip("\n".join(skipped))
            layout.addWidget(warning)
        layout.addStretch()
        button = QtWidgets.QPushButton("Configure Reads…")
        button.setEnabled(bool(self.sources))
        button.clicked.connect(self.configure)
        layout.addWidget(button)

    def check_all(self, checked):
        for box in self.boxes:
            box.setChecked(checked and box.isEnabled())

    def selected(self):
        return [s for s in self.sources if self.boxes[int(s.dot is not None)].isChecked()]

    def reserved(self):
        labels = [dot["label"].value() for dot in nuke.allNodes(
            "Dot", group=nuke.root(), recurseGroups=True
        )]
        labels.extend(stamps._from_label(name) for _, name in
                      self.owner.selected_resolutions() + self.owner.selected_stamp_conversions())
        return {reads.from_key(label) for label in labels}

    def validate(self):
        current, links, _ = reads.scan()
        if [s.key() for s in current] != [s.key() for s in self.sources]:
            raise ValueError("Reads or connections changed. Reload the cleanup review.")
        return links

    def configure(self):
        try:
            self.validate()
        except Exception as error:
            nuke.message(str(error))
            return
        dialog = ReadDialog(self)
        if dialog.exec() == QtWidgets.QDialog.Accepted:
            self.options = dialog.options()
        dialog.deleteLater()

    def prepare(self):
        if not self.selected():
            return [], {}
        links = self.validate()
        plans = []
        for source in self.selected():
            if source.dot is not None:
                plans.append(reads.Proposal(source, "", "", 0))
                continue
            fields = stamps.DotNameControls()
            fields._build_fields(source.reads[0])
            _restore(fields, self.options.get(source.reads[0]))
            plans.append(_proposal(source, fields))
        reads.unique_names([p for p in plans if p.source.dot is None], self.reserved())
        return plans, links


def _restore(fields, values):
    if values:
        prefix, frame, name, replace, colour = values
        fields.prefix_field.setCurrentText(prefix)
        fields._use_frame_name_selected = frame
        fields.replace_underscores_checkbox.setChecked(replace)
        fields.use_colour_checkbox.setChecked(colour)
        fields._load_name_source()
        fields.name_field.setText(name)


def _proposal(source, fields):
    name = fields.dot_name()
    if not name:
        raise ValueError("Enter a connector name for " + source.reads[0].name())
    return reads.Proposal(source, fields._selected_prefix().upper(),
                          name, fields.dot_colour())


class ReadDialog(QtWidgets.QDialog):
    def __init__(self, review):
        super().__init__(review)
        self.setWindowTitle("Configure Reads")
        self.resize(1300, 520)
        layout = QtWidgets.QVBoxLayout(self)
        layout.addWidget(QtWidgets.QLabel(
            "Review all sources here. Choose which categories to apply in Connector Label clean up."
        ))
        headers = ["Reads", "Prefix", "Name source", "Name", "Replace _",
                   "Colour", "From label", "Changes from main"]
        table = QtWidgets.QTableWidget(len(review.sources), len(headers))
        table.setHorizontalHeaderLabels(headers)
        table.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
        layout.addWidget(table)
        self.rows = []
        self.reserved = review.reserved()
        for row, source in enumerate(review.sources):
            names = ", ".join(n.name() for n in source.reads)
            item = QtWidgets.QTableWidgetItem(names)
            item.setToolTip(names)
            table.setItem(row, 0, item)
            preview = QtWidgets.QTableWidgetItem()
            table.setItem(row, 6, preview)
            if source.dot is not None:
                table.setSpan(row, 1, 1, 5)
                table.setItem(row, 1, QtWidgets.QTableWidgetItem(
                    "Reuse " + source.dot.name()))
                preview.setText(stamps._clean_text(source.dot["label"].value()))
                continue
            fields = stamps.DotNameControls()
            fields._build_fields(source.reads[0])
            _restore(fields, review.options.get(source.reads[0]))
            self.rows.append((source, fields, preview))
            for col, widget in enumerate((
                fields.prefix_field, fields.frame_name_button, fields.name_field,
                fields.replace_underscores_checkbox, fields.use_colour_checkbox
            ), 1):
                table.setCellWidget(row, col, widget)
            info = QtWidgets.QTableWidgetItem(source.differences)
            info.setToolTip(source.differences)
            table.setItem(row, 7, info)
            fields.prefix_field.currentTextChanged.connect(self.refresh)
            fields.name_field.textChanged.connect(self.refresh)
            fields.replace_underscores_checkbox.toggled.connect(self.refresh)
        for col, width in enumerate((140, 155, 145, 210, 155, 100, 220, 240)):
            table.setColumnWidth(col, width)
        self.error = QtWidgets.QLabel()
        layout.addWidget(self.error)
        self.buttons = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel)
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)
        layout.addWidget(self.buttons)
        self.refresh()
        table.resizeRowsToContents()

    def refresh(self, *_):
        try:
            plans = [_proposal(s, fields) for s, fields, _ in self.rows]
            reads.unique_names(plans, self.reserved)
        except ValueError as error:
            self.error.setText(str(error))
        else:
            self.error.clear()
            for plan, (_, _, preview) in zip(plans, self.rows):
                preview.setText("From " + plan.name)
                preview.setToolTip(stamps._from_label(plan.name))
        self.buttons.button(QtWidgets.QDialogButtonBox.Ok).setEnabled(
            not self.error.text())

    def options(self):
        return {s.reads[0]: (f.prefix_field.currentText(), f._use_frame_name_selected,
                        f.name_field.text(), f.replace_underscores_checkbox.isChecked(),
                        f.use_colour_checkbox.isChecked()) for s, f, _ in self.rows}
