"""Channel rule resolution, mask batching, and native graph replacement."""
import importlib
import sys
import types
import unittest
from unittest import mock


class ChannelRulesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with mock.patch.dict(sys.modules, {'nuke': types.ModuleType('nuke')}):
            cls.tool = importlib.import_module('qtools.channel_rules_runtime')

    def test_newlines_and_commas_are_equivalent_in_both_fields(self):
        channels = ['rgba.red', 'light1.red', 'light2.red', 'other.red']
        for text in ('rgba\nlight1\nlight2', 'rgba\r\nlight1, light2',
                     'rgba\rlight1\rlight2', 'rgba,\n light1, \nlight2,'):
            self.assertEqual(self.tool.resolve(channels, '', text),
                             self.tool.resolve(channels, '', 'rgba, light1, light2'))
            self.assertEqual(self.tool.resolve(channels, text, ''),
                             self.tool.resolve(channels, 'rgba, light1, light2', ''))

    def test_negative_patterns_in_either_order_and_field(self):
        channels = ['Channel3Crypto.red', 'Channel3UV.red',
                    'Channel3Denoise.red', 'Channel3Combine.red', 'rgba.red']
        for text in ('Channel3*, !*Combine', '!*Combine\nChannel3*',
                     'Channel3*\r\n!*Combine, ,'):
            selected = channels[:3]
            self.assertEqual(self.tool.resolve(channels, '', text),
                             (sorted(selected), sorted(channels[3:])))
            self.assertEqual(self.tool.resolve(channels, text, ''),
                             (sorted(channels[3:]), sorted(selected)))
        self.assertEqual(self.tool.resolve(channels, 'Channel3*\n!*Crypto', ''),
                         (sorted([channels[0], channels[4]]), sorted(channels[1:4])))

    def test_negative_only_fields_implicitly_select_all(self):
        channels = ['Crypto.red', 'Combine.red', 'rgba.red']
        for text in ('!*Combine, !rgba', '!rgba\n!*Combine'):
            self.assertEqual(self.tool.resolve(channels, '', text),
                             (['Crypto.red'], ['Combine.red', 'rgba.red']))
            self.assertEqual(self.tool.resolve(channels, text, ''),
                             (['Combine.red', 'rgba.red'], ['Crypto.red']))
        self.assertEqual(self.tool.resolve(channels, '!missing', ''), ([], sorted(channels)))
        self.assertEqual(self.tool.resolve(channels, '', '!*'), ([], sorted(channels)))

    def test_component_exclusions_preserve_siblings_and_case(self):
        channels = ['rgba.red', 'rgba.green', 'RGBA.red', 'depth.Z']
        self.assertEqual(self.tool.resolve(channels, '', 'rgba, !rgba.r*'),
                         (['rgba.green'], ['RGBA.red', 'depth.Z', 'rgba.red']))
        self.assertEqual(self.tool.resolve(channels, '*, !rgba.r*, !depth', ''),
                         (['depth.Z', 'rgba.red'], ['RGBA.red', 'rgba.green']))

    def test_keep_still_overrides_remove_with_exclusions(self):
        channels = ['Crypto.red', 'Combine.red', 'rgba.red']
        self.assertEqual(self.tool.resolve(channels, '*', '!*Combine'),
                         (['Crypto.red', 'rgba.red'], ['Combine.red']))
        self.assertEqual(self.tool.resolve(channels, '!Crypto', 'Combine, !rgba'),
                         (['Combine.red'], ['Crypto.red', 'rgba.red']))

    def test_empty_entries_select_nothing(self):
        channels = ['!special.red', 'rgba.red']
        self.assertEqual(self.tool.resolve(channels, ', \r\n,', ' \n,'),
                         (sorted(channels), []))
        self.assertFalse(self.tool.matches('rgba.red', []))

    def test_report_masks_collapse_full_layers_preserve_partial_channels(self):
        channels = ['Emission.red', 'Emission.green', 'Emission.blue',
                    'rgba.red', 'rgba.green']
        batches = self.tool.removal_masks(channels, channels[:-1])
        self.assertEqual([mask for batch in batches for mask in batch],
                         ['Emission', 'rgba.red'])

    def test_blank_rules_preserve_everything(self):
        self.assertEqual(self.tool.resolve(['rgba.red', 'depth.Z'], '', ''),
                         (['depth.Z', 'rgba.red'], []))

    def test_remove_wildcard_matches_layer_suffix(self):
        self.assertEqual(self.tool.resolve(['mainbeauty.red', 'diffuse.red'], '*beauty', ''),
                         (['diffuse.red'], ['mainbeauty.red']))

    def test_keep_is_allowlist_and_overrides_remove(self):
        channels = ['light_ENV.red', 'light_ENV.green', 'light_CHAR.red', 'rgba.red']
        keep, removed = self.tool.resolve(channels, '*', ' *_ENV* , ')
        self.assertEqual(keep, ['light_ENV.green', 'light_ENV.red'])
        self.assertEqual(removed, ['light_CHAR.red', 'rgba.red'])

    def test_individual_channel_and_case_sensitive_patterns(self):
        channels = ['rgba.red', 'rgba.green', 'RGBA.red']
        self.assertEqual(self.tool.resolve(channels, 'rgba.r*', ''),
                         (['RGBA.red', 'rgba.green'], ['rgba.red']))

    def test_nonmatching_keep_removes_all(self):
        self.assertEqual(self.tool.resolve(['rgba.red'], '', 'missing*'), ([], ['rgba.red']))

    def test_six_of_twenty_five_layers_in_five_remove_nodes(self):
        channels = ['aov{}.{}'.format(i, c) for i in range(25) for c in ('red', 'green', 'blue')]
        keep, removed = self.tool.resolve(channels, '', ','.join('aov{}'.format(i) for i in range(6)))
        batches = self.tool.removal_masks(channels, removed)
        self.assertEqual(len(keep), 18)
        self.assertEqual(len(batches), 5)
        self.assertEqual(sum(map(len, batches)), 19)
        self.assertTrue(all(len(batch) <= 4 for batch in batches))

    def test_partial_layer_removal_never_removes_its_siblings(self):
        self.assertEqual(self.tool.removal_masks(
            ['rgba.red', 'rgba.green', 'depth.Z'], ['rgba.red', 'depth.Z']),
            [['depth', 'rgba.red']])

    def test_graph_validation_failure_preserves_previous_output(self):
        group = mock.MagicMock()
        group.input.return_value.channels.return_value = ['rgba.red', 'depth.Z']
        group.__getitem__.side_effect = {
            'remove_rules': mock.Mock(value=lambda: 'depth'),
            'keep_rules': mock.Mock(value=lambda: ''),
        }.__getitem__
        input_node = mock.Mock()
        input_node.Class.return_value = 'Input'
        output = mock.Mock()
        output.Class.return_value = 'Output'
        old = mock.Mock()
        old.Class.return_value = 'Remove'
        group.nodes.return_value = [input_node, output, old]
        nuke = mock.MagicMock()
        new = nuke.nodes.Remove.return_value
        new.channels.return_value = ['wrong.red']
        with mock.patch.object(self.tool, 'nuke', nuke):
            with self.assertRaises(RuntimeError):
                self.tool.apply_rules(group)
        output.setInput.assert_not_called()
        nuke.delete.assert_called_once_with(new)
        group.end.assert_called_once()
        nuke.Undo.return_value.end.assert_called_once()


if __name__ == '__main__':
    unittest.main()
