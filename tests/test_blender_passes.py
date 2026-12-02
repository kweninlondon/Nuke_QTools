"""Blender view discovery and publish channel isolation."""
import unittest
from qtools import blender_passes as passes


class BlenderPassTests(unittest.TestCase):
    def test_view_names_and_aov_names_with_underscores(self):
        result = passes.discover([
            'Particles_Combined.red', 'Main_Combined.red',
            'Main_Noisy_Image.red', 'view_default_Combined.red',
            'FX_Splash_Combined.red', 'FX_Splash_Noisy_Image.red',
            'rgba.red'])
        self.assertEqual(list(result), ['Main', 'view_default', 'FX_Splash', 'Particles'])
        self.assertEqual(result['FX_Splash']['Noisy_Image'], ['FX_Splash_Noisy_Image'])

    def test_crypto_families_include_all_numbered_layers(self):
        channels = ['Main_Combined.red'] + [
            'Main_{}{:02d}.red'.format(family, i)
            for family in ['CryptoObject', 'CryptoMaterial', 'CyptoObject']
            for i in range(3)]
        result = passes.discover(channels)['Main']
        self.assertEqual(len(result['CryptoObject']), 3)
        self.assertEqual(len(result['CyptoObject']), 3)
        self.assertTrue(passes.has_crypto(['CryptoMaterial']))
        self.assertFalse(passes.has_crypto(['Normal', 'Depth']))

    def test_overlapping_views_do_not_leak_channels(self):
        result = passes.discover(['Main_Combined.red', 'Main_Depth.Z',
                                  'Main_FX_Combined.red', 'Main_FX_Depth.Z'])
        self.assertEqual(passes.keep_layers(result['Main'], ['Depth']),
                         ['rgba', 'Main_Depth'])
        self.assertEqual(passes.default_rgba(result['Main_FX']), 'Combined')

    def test_depth_shuffle_replicates_scalar_and_sets_opaque_alpha(self):
        mapping = passes.rgba_mappings(['Main_Depth.Z'], 'Main_Depth')
        self.assertEqual([value[1] for value in mapping],
                         ['Main_Depth.Z'] * 3 + ['white'])

    def test_uv_shuffle_handles_missing_blue_and_alpha(self):
        mapping = passes.rgba_mappings(['Main_UV.u', 'Main_UV.v'], 'Main_UV')
        self.assertEqual([value[1] for value in mapping],
                         ['Main_UV.u', 'Main_UV.v', 'black', 'white'])

    def test_unrelated_channels_are_not_guessed_as_views(self):
        self.assertEqual(passes.discover(['rgba.red', 'depth.Z', 'normal.X']), {})


if __name__ == '__main__':
    unittest.main()
