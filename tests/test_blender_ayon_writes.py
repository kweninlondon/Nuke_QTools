"""Verify Cryptomatte output settings without a running Nuke host."""
import importlib.util
from pathlib import Path
import sys
import types
import unittest
from unittest import mock


class BlenderWriteOptionsTests(unittest.TestCase):
    def setUp(self):
        self.nuke = types.ModuleType('nuke')
        widgets = types.SimpleNamespace(QLineEdit=object, QToolButton=object, QDialog=object)
        ayon = types.ModuleType('qtools.ayon_write_creator')
        ayon.QtCore = types.SimpleNamespace()
        ayon.QtWidgets = widgets
        path = Path(__file__).parents[1] / 'python/qtools/blender_ayon_writes.py'
        spec = importlib.util.spec_from_file_location('blender_write_test_module', path)
        self.tool = importlib.util.module_from_spec(spec)
        # Isolate imports so the mock Qt classes do not escape into other tests.
        with mock.patch.dict(sys.modules, {
            'nuke': self.nuke, 'qtools.ayon_write_creator': ayon,
            'qtools.multi_layer_remove': types.ModuleType('qtools.multi_layer_remove'),
            'qtools.channel_rules_runtime': types.ModuleType('qtools.channel_rules_runtime'),
        }):
            import qtools
            with mock.patch.object(qtools, 'ayon_write_creator', ayon, create=True):
                spec.loader.exec_module(self.tool)
        self.knobs = {name: mock.Mock() for name in (
            'file_type', 'channels', 'datatype', 'metadata', 'compression',
            'write_full_layer_names', 'standard layer name format')}
        self.write = mock.MagicMock()
        self.write.__getitem__.side_effect = self.knobs.__getitem__
        self.write.knobs.return_value = self.knobs
        self.nuke.allNodes = mock.Mock(return_value=[self.write])

    def test_crypto_enables_both_distinct_layer_name_options(self):
        self.tool._write_options(mock.Mock(), True)
        self.knobs['standard layer name format'].setValue.assert_called_once_with(True)
        self.knobs['write_full_layer_names'].setValue.assert_called_once_with(True)
        self.knobs['datatype'].setValue.assert_called_once_with('32 bit float')
        self.knobs['metadata'].setValue.assert_called_once_with('all metadata')
        self.knobs['compression'].setValue.assert_called_once_with('Zip (1 scanline)')

    def test_non_crypto_preserves_ayon_precision_and_metadata_defaults(self):
        self.tool._write_options(mock.Mock(), False)
        self.knobs['file_type'].setValue.assert_called_once_with('exr')
        self.knobs['channels'].setValue.assert_called_once_with('all')
        for name in ('datatype', 'metadata', 'standard layer name format'):
            self.knobs[name].setValue.assert_not_called()

    def test_missing_standard_name_setting_reports_failure(self):
        del self.knobs['standard layer name format']
        with self.assertRaisesRegex(RuntimeError, 'standard layer name format'):
            self.tool._write_options(mock.Mock(), True)

    def test_changing_rgba_rechecks_old_pass_and_excludes_new_pass(self):
        self.tool.QtCore.Qt = types.SimpleNamespace(Checked=2, Unchecked=0)
        choices = {'Combined': ['Main_Combined'], 'Depth': ['Main_Depth'],
                   'UV': ['Main_UV']}
        items = []
        for name in choices:
            item = mock.Mock()
            item.text.return_value = name
            items.append(item)
        picker = mock.Mock()
        picker._rgba_layer = 'Main_Combined'
        picker.list.count.return_value = len(items)
        picker.list.item.side_effect = items.__getitem__
        picker.uncheck_layer.side_effect = lambda passes, layer: (
            self.tool.AovPicker.uncheck_layer(picker, passes, layer))
        self.tool.AovPicker.change_rgba(picker, choices, 'Main_Depth')
        items[0].setCheckState.assert_called_once_with(2)
        items[1].setCheckState.assert_called_once_with(0)
        items[2].setCheckState.assert_not_called()
        self.assertEqual(picker._rgba_layer, 'Main_Depth')

    def test_global_prefix_combines_without_changing_saved_row_variants(self):
        dialog = mock.Mock()
        dialog.prefix.text.return_value = 'Character_01_'
        combo, aovs, variant = mock.Mock(), mock.Mock(), mock.Mock()
        combo.currentData.return_value = 'Main_Combined'
        aovs.selected.return_value = ['Depth']
        variant.text.return_value = 'Main'
        dialog.rows = [('Main', combo, aovs, variant)]
        options = self.tool.BlenderDialog.options
        self.assertEqual(options(dialog)[0]['variant'], 'Character_01_Main')
        self.assertEqual(options(dialog, include_prefix=False)[0]['variant'], 'Main')
        dialog.prefix.text.return_value = ''
        self.assertEqual(options(dialog)[0]['variant'], 'Main')
