"""Prepare Blender multilayer renders as per-view-layer AYON products."""
import json
import re

import nuke
from qtools import ayon_write_creator as ayon
from qtools import blender_passes, multi_layer_remove, channel_rules_runtime

QtCore, QtWidgets = ayon.QtCore, ayon.QtWidgets


class BlenderDialog(QtWidgets.QDialog):
    def __init__(self, views):
        super(BlenderDialog, self).__init__()
        self.setWindowTitle('Create Blender AYON Writes')
        self.resize(950, 580)
        self.views = views
        self.settings = QtCore.QSettings('QTools', 'BlenderAyonWrites')
        try:
            self.saved = json.loads(str(self.settings.value('views_v1', '{}')))
            if not isinstance(self.saved, dict):
                self.saved = {}
        except (ValueError, TypeError):
            self.saved = {}
        layout = QtWidgets.QVBoxLayout(self)
        layout.addWidget(QtWidgets.QLabel(
            'Choose the RGBA pass and check the original AOVs to retain. '
            'Numbered Cryptomatte layers are kept together.'))
        self.table = QtWidgets.QTableWidget(len(views), 4)
        self.table.setHorizontalHeaderLabels(
            ['View Layer', 'RGBA shuffle', 'AOVs', 'AYON Variant'])
        self.table.horizontalHeader().setSectionResizeMode(QtWidgets.QHeaderView.Stretch)
        self.rows = []
        for row, (view, passes) in enumerate(views.items()):
            saved = self.saved.get(view, {})
            if not isinstance(saved, dict):
                saved = {}
            name = QtWidgets.QTableWidgetItem(view)
            name.setFlags(name.flags() & ~QtCore.Qt.ItemIsEditable)
            self.table.setItem(row, 0, name)
            combo = QtWidgets.QComboBox()
            # A Cryptomatte family has multiple actual layers, so expose each.
            actual = [layer for layers in passes.values() for layer in layers]
            for layer in actual:
                combo.addItem(layer[len(view) + 1:], layer)
            default = passes[blender_passes.default_rgba(passes)][0]
            index = combo.findData(saved.get('rgba', default))
            combo.setCurrentIndex(index if index >= 0 else combo.findData(default))
            self.table.setCellWidget(row, 1, combo)
            aovs = QtWidgets.QListWidget()
            for aov in passes:
                item = QtWidgets.QListWidgetItem(aov)
                item.setFlags(item.flags() | QtCore.Qt.ItemIsUserCheckable)
                item.setCheckState(QtCore.Qt.Checked if aov in saved.get('aovs', list(passes))
                                   else QtCore.Qt.Unchecked)
                aovs.addItem(item)
            self.table.setCellWidget(row, 2, aovs)
            self.table.setItem(row, 3, QtWidgets.QTableWidgetItem(saved.get('variant', view)))
            self.table.setRowHeight(row, 170)
            self.rows.append((view, combo, aovs))
        layout.addWidget(self.table)
        buttons = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel)
        buttons.button(QtWidgets.QDialogButtonBox.Ok).setText('Create writes')
        buttons.accepted.connect(self.validate)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def options(self):
        return [dict(view=view, rgba=combo.currentData(),
                     aovs=[aovs.item(i).text() for i in range(aovs.count())
                           if aovs.item(i).checkState() == QtCore.Qt.Checked],
                     variant=self.table.item(row, 3).text().strip())
                for row, (view, combo, aovs) in enumerate(self.rows)]

    def validate(self):
        variants = [item['variant'] for item in self.options()]
        if any(not re.fullmatch(r'[A-Za-z0-9_]+', value) for value in variants):
            QtWidgets.QMessageBox.warning(self, 'Invalid variant',
                                         'Variants must contain letters, digits or underscores.')
            return
        if len({value.lower() for value in variants}) != len(variants):
            QtWidgets.QMessageBox.warning(self, 'Duplicate variants', 'Use a unique variant for each view layer.')
            return
        self.saved.update({item['view']: item for item in self.options()})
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
                                    bdwidth=280, bdheight=430, label=view,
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
