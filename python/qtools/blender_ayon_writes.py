"""Prepare Blender multilayer renders as per-view-layer AYON products."""
import json
import re

import nuke
from qtools import ayon_write_creator as ayon
from qtools import blender_passes, multi_layer_remove, channel_rules_runtime

QtCore, QtWidgets = ayon.QtCore, ayon.QtWidgets


class VariantEdit(QtWidgets.QLineEdit):
    """Keep text editing shortcuts inside the dialog rather than Nuke."""
    def event(self, event):
        if event.type() == QtCore.QEvent.ShortcutOverride:
            event.accept()
            return True
        return super(VariantEdit, self).event(event)


class AovPicker(QtWidgets.QToolButton):
    """Single-line summary with a persistent popup checklist."""
    def __init__(self, passes, selected, parent=None):
        super(AovPicker, self).__init__(parent)
        self.setPopupMode(QtWidgets.QToolButton.InstantPopup)
        self.setSizePolicy(QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Preferred)
        menu = QtWidgets.QMenu(self)
        self.list = QtWidgets.QListWidget(menu)
        self.list.setMinimumWidth(260)
        self.list.setFixedHeight(min(300, 28 * len(passes) + 8))
        for aov in passes:
            item = QtWidgets.QListWidgetItem(aov)
            item.setFlags(item.flags() | QtCore.Qt.ItemIsUserCheckable)
            item.setCheckState(QtCore.Qt.Checked if aov in selected else QtCore.Qt.Unchecked)
            self.list.addItem(item)
        action = QtWidgets.QWidgetAction(menu)
        action.setDefaultWidget(self.list)
        menu.addAction(action)
        self.setMenu(menu)
        self.list.itemChanged.connect(self.update_summary)
        self.update_summary()

    def selected(self):
        return [self.list.item(i).text() for i in range(self.list.count())
                if self.list.item(i).checkState() == QtCore.Qt.Checked]

    def update_summary(self, *_args):
        summary = ', '.join(self.selected()) or 'None'
        self.setText(summary)
        self.setToolTip(summary)

    def change_rgba(self, passes, layer):
        previous = getattr(self, '_rgba_layer', None)
        for i in range(self.list.count()):
            item = self.list.item(i)
            if previous in passes[item.text()]:
                item.setCheckState(QtCore.Qt.Checked)
        self.uncheck_layer(passes, layer)

    def uncheck_layer(self, passes, layer):
        self._rgba_layer = layer
        for i in range(self.list.count()):
            item = self.list.item(i)
            if layer in passes[item.text()]:
                item.setCheckState(QtCore.Qt.Unchecked)


class BlenderDialog(QtWidgets.QDialog):
    def __init__(self, views):
        super(BlenderDialog, self).__init__(QtWidgets.QApplication.activeWindow())
        self.setWindowModality(QtCore.Qt.ApplicationModal)
        self.setWindowTitle('Create Blender AYON Writes')
        self.resize(1100, max(180, min(500, 205 + 34 * len(views))))
        self.views = views
        self.settings = QtCore.QSettings('QTools', 'BlenderAyonWrites')
        try:
            self.saved = json.loads(str(self.settings.value('views_v1', '{}')))
            if not isinstance(self.saved, dict):
                self.saved = {}
        except (ValueError, TypeError):
            self.saved = {}
        layout = QtWidgets.QVBoxLayout(self)
        prefix_row = QtWidgets.QHBoxLayout()
        prefix_row.addWidget(QtWidgets.QLabel('Global AYON Variant prefix'))
        self.prefix = VariantEdit(str(self.settings.value('variant_prefix_v1', '')), self)
        self.prefix.setPlaceholderText('e.g. Character_01_')
        self.prefix.setMaximumWidth(320)
        prefix_row.addWidget(self.prefix)
        prefix_row.addStretch()
        layout.addLayout(prefix_row)
        layout.addWidget(QtWidgets.QLabel(
            'Choose the RGBA pass and check the original AOVs to retain. '
            'Numbered Cryptomatte layers are kept together.'))
        self.table = QtWidgets.QTableWidget(len(views), 4)
        self.table.setHorizontalHeaderLabels(
            ['View Layer', 'RGBA shuffle', 'AOVs', 'AYON Variant'])
        header = self.table.horizontalHeader()
        for column, width in ((0, 140), (1, 180), (3, 170)):
            header.setSectionResizeMode(column, QtWidgets.QHeaderView.Interactive)
            self.table.setColumnWidth(column, width)
        header.setSectionResizeMode(2, QtWidgets.QHeaderView.Stretch)
        self.table.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
        self.table.verticalHeader().setVisible(False)
        self.rows = []
        for row, (view, passes) in enumerate(views.items()):
            saved = self.saved.get(view, {})
            if not isinstance(saved, dict):
                saved = {}
            name = QtWidgets.QTableWidgetItem(view)
            name.setFlags(name.flags() & ~QtCore.Qt.ItemIsEditable)
            self.table.setItem(row, 0, name)
            combo = QtWidgets.QComboBox()
            # Cryptomatte is retained through the AOV checklist, never RGBA.
            actual = [layer for aov, layers in passes.items()
                      if not blender_passes.has_crypto([aov]) for layer in layers]
            for layer in actual:
                combo.addItem(layer[len(view) + 1:], layer)
            default = passes[blender_passes.default_rgba(passes)][0]
            index = combo.findData(saved.get('rgba', default))
            combo.setCurrentIndex(index if index >= 0 else combo.findData(default))
            self.table.setCellWidget(row, 1, combo)
            aovs = AovPicker(passes, saved.get('aovs', list(passes)), self.table)
            # The shuffled pass already exists in RGBA; avoid duplicating it by default.
            aovs.uncheck_layer(passes, combo.currentData())
            combo.currentIndexChanged.connect(
                lambda _index, picker=aovs, choices=passes, dropdown=combo:
                picker.change_rgba(choices, dropdown.currentData()))
            self.table.setCellWidget(row, 2, aovs)
            variant = VariantEdit(saved.get('variant', view), self.table)
            self.table.setCellWidget(row, 3, variant)
            self.table.setRowHeight(row, 32)
            self.rows.append((view, combo, aovs, variant))
        layout.addWidget(self.table)
        self.variant_preview = QtWidgets.QLabel()
        self.variant_preview.setWordWrap(True)
        layout.addWidget(self.variant_preview)
        self.prefix.textChanged.connect(self.update_variant_preview)
        for _view, _combo, _aovs, variant in self.rows:
            variant.textChanged.connect(self.update_variant_preview)
        self.update_variant_preview()
        buttons = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel)
        buttons.button(QtWidgets.QDialogButtonBox.Ok).setText('Create writes')
        buttons.accepted.connect(self.validate)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def update_variant_preview(self, *_args):
        self.variant_preview.setText('Final variants: ' + ', '.join(
            item['variant'] for item in self.options()))
        for _view, _combo, _aovs, variant in self.rows:
            variant.setToolTip('Final variant: ' + self.prefix.text().strip() + variant.text().strip())

    def options(self, include_prefix=True):
        prefix = self.prefix.text().strip() if include_prefix else ''
        return [dict(view=view, rgba=combo.currentData(),
                     aovs=aovs.selected(), variant=prefix + variant.text().strip())
                for view, combo, aovs, variant in self.rows]

    def validate(self):
        variants = [item['variant'] for item in self.options()]
        row_variants = [item['variant'] for item in self.options(include_prefix=False)]
        if any(not re.fullmatch(r'[A-Za-z0-9_]+', value) for value in variants + row_variants):
            QtWidgets.QMessageBox.warning(self, 'Invalid variant',
                                         'Variants must contain letters, digits or underscores.')
            return
        if len({value.lower() for value in variants}) != len(variants):
            QtWidgets.QMessageBox.warning(self, 'Duplicate variants', 'Use a unique variant for each view layer.')
            return
        self.saved.update({item['view']: item for item in self.options(include_prefix=False)})
        self.settings.setValue('variant_prefix_v1', self.prefix.text().strip())
        self.settings.setValue('views_v1', json.dumps(self.saved))
        self.settings.sync()
        self.accept()


def _write_options(group, crypto):
    writes = nuke.allNodes('Write', group=group)
    if not writes:
        raise RuntimeError('AYON group contains no Write node')
    for write in writes:
        write['file_type'].setValue('exr')
        write['channels'].setValue('all')
        if crypto:
            for knob, value in (('datatype', '32 bit float'), ('metadata', 'all metadata'),
                                ('write_full_layer_names', True),
                                ('standard layer name format', True),
                                ('compression', 'Zip (1 scanline)')):
                if knob not in write.knobs():
                    raise RuntimeError('Write is missing required EXR setting: ' + knob)
                write[knob].setValue(value)


def create_writes():
    selected = list(nuke.selectedNodes())
    if len(selected) != 1:
        nuke.message('Select one Blender multilayer render source.')
        return []
    source = selected[0]
    views = blender_passes.discover(source.channels())
    if not views:
        nuke.message('No Blender view layers found. Expected layers such as Main_Combined.')
        return []
    dialog = BlenderDialog(views)
    if dialog.exec() != QtWidgets.QDialog.Accepted:
        return []
    try:
        api = ayon._ayon_api()
        context = api['CreateContext'](host=api['host'], headless=True,
                                       discover_publish_plugins=False)
        creator = ayon._write_creator(context)
        # Validate every product name before changing the graph.
        for option in dialog.options():
            creator.get_product_name(api['project_name'], api['folder_entity'],
                                     api['task_entity'], option['variant'])
    except Exception as error:
        nuke.message('Could not initialise Blender AYON Writes:\n\n{}'.format(error))
        return []
    created = []
    before = set(nuke.allNodes())
    undo = nuke.Undo()
    undo.begin('Create Blender AYON Writes')
    try:
        centre = source.xpos() + source.screenWidth() // 2
        y = source.ypos() + source.screenHeight() + 160
        previous = source
        for index, option in enumerate(dialog.options()):
            view = option['view']
            x = centre + index * 300
            dot = nuke.nodes.Dot(inputs=[previous])
            dot.setXYpos(int(x - dot.screenWidth() / 2), y)
            previous = dot
            shuffle = nuke.nodes.Shuffle2(inputs=[dot], label=option['rgba'])
            shuffle['in1'].setValue(option['rgba'])
            shuffle['out1'].setValue('rgba')
            shuffle['mappings'].setValue(
                blender_passes.rgba_mappings(source.channels(), option['rgba']))
            shuffle.setXYpos(int(x - shuffle.screenWidth() / 2), y + 90)
            for node in nuke.allNodes():
                node.setSelected(node is shuffle)
            rules = multi_layer_remove.create_group()
            rules.hideControlPanel()
            rules['remove_rules'].setValue('')
            # Exact layer allowlist prevents leakage between overlapping view names.
            rules['keep_rules'].setValue('\n'.join(
                blender_passes.keep_layers(views[view], option['aovs'])))
            channel_rules_runtime.apply_rules(rules)
            rules.setXYpos(int(x - rules.screenWidth() / 2), y + 170)
            write = ayon._create_one(creator, api, rules, option['variant'])
            if write is None:
                raise RuntimeError('AYON did not return its created Write group')
            write.setInput(0, rules)
            crypto = blender_passes.has_crypto(option['aovs'] + [option['rgba']])
            _write_options(write, crypto)
            write.setXYpos(int(x - write.screenWidth() / 2), y + 330)
            nuke.nodes.BackdropNode(xpos=x - 140, ypos=y - 150,
                                    bdwidth=280, bdheight=430, label=view, appearance='Border',
                                    note_font_size=32, tile_color=0x669999FF)
            created.append(write)
    except Exception as error:
        # Remove new nodes together so failed runs do not leave partial products.
        for node in reversed(nuke.allNodes()):
            if node not in before:
                nuke.delete(node)
        created = []
        nuke.message('Could not create Blender AYON Writes:\n\n{}'.format(error))
    finally:
        undo.end()
        for node in nuke.allNodes():
            node.setSelected(node in selected or node in created)
    return created
