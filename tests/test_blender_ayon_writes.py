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
