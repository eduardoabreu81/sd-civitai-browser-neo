"""Tests for the CivitAI content types added for Forge Neo's newer architectures.

CivitAI's /api/v1/models now accepts UNet, TextEncoder, CLIP, LLM, VisionLanguage
and CLIPVision. Forge Neo has no dedicated folder for most of them: diffusion-only
UNets load from the checkpoint folder, and CLIP / LLM / VisionLanguage uploads are
text encoders (Qwen3 for Z-Image, Qwen-VL, CLIP-L/G) picked in the VAE / Text
Encoder menu, which scans models/text_encoder plus --text-encoder-dirs.
"""

import unittest
from pathlib import Path

from test_model_dir_args import _DirArgsTestCase


class TestNewContentTypeFolders(_DirArgsTestCase):

    def setUp(self):
        super().setUp()
        self.api.cmd_opts.text_encoder_dirs = []
        if hasattr(self.api.cmd_opts, 'controlnet_preprocessor_models_dir'):
            delattr(self.api.cmd_opts, 'controlnet_preprocessor_models_dir')

    def test_unet_shares_the_checkpoint_folder(self):
        self.assertEqual(self.api.contenttype_folder('UNet'),
                         self.api.contenttype_folder('Checkpoint'))
        self.api.cmd_opts.ckpt_dirs = ['D:/checkpoints']
        self.assertEqual(self.api.contenttype_folder('UNet'), Path('D:/checkpoints'))

    def test_text_encoder_defaults_to_models_text_encoder(self):
        folder = self.api.contenttype_folder('TextEncoder')
        self.assertEqual(folder.name, 'text_encoder')

    def test_text_encoder_dirs_is_honoured(self):
        self.api.cmd_opts.text_encoder_dirs = ['E:/te', 'F:/te2']
        self.assertEqual(self.api.contenttype_folder('TextEncoder'), Path('E:/te'))
        folders = self.api.contenttype_folders('TextEncoder')
        self.assertIn(Path('E:/te'), folders)
        self.assertIn(Path('F:/te2'), folders)

    def test_clip_llm_and_vlm_go_to_the_text_encoder_folder(self):
        self.api.cmd_opts.text_encoder_dirs = ['E:/te', 'F:/te2']
        expected = self.api.contenttype_folders('TextEncoder')
        for content_type in ('CLIP', 'LLM', 'VisionLanguage'):
            with self.subTest(content_type=content_type):
                self.assertEqual(self.api.contenttype_folder(content_type), Path('E:/te'))
                self.assertEqual(self.api.contenttype_folders(content_type), expected)

    def test_clip_vision_lives_under_the_preprocessor_folder(self):
        folder = self.api.contenttype_folder('CLIPVision')
        self.assertEqual(folder.name, 'clip_vision')
        self.assertEqual(folder.parent.name, 'ControlNetPreprocessor')
        self.api.cmd_opts.controlnet_preprocessor_models_dir = 'X:/preproc'
        self.assertEqual(self.api.contenttype_folder('CLIPVision'), Path('X:/preproc/clip_vision'))

    def test_folder_content_type_is_identity_for_real_folders(self):
        for content_type in ('Checkpoint', 'LORA', 'TextEncoder', 'CLIPVision', 'VAE'):
            self.assertEqual(self.api.folder_content_type(content_type), content_type)


class TestHiddenContentTypes(_DirArgsTestCase):
    """Workflows, ComfyWorkflows and Hypernetwork never reach the card grid.

    An unfiltered Browser search sends no `types` param, so CivitAI returns every
    type; Forge Neo can use none of these, so model_list_html drops them.
    """

    @staticmethod
    def _item(model_type):
        return {
            'id': 1, 'name': model_type, 'type': model_type, 'description': '',
            'modelVersions': [{'id': 2, 'name': 'v1', 'files': [{'name': 'x.json'}]}],
        }

    def test_hidden_types_are_dropped_before_rendering(self):
        data = {'items': [self._item(t) for t in ('Workflows', 'ComfyWorkflows', 'Hypernetwork')]}
        result = self.api.model_list_html(data)
        self.assertEqual(data['items'], [])
        self.assertEqual(result, self.api.api_error_msg('no_results'))

    def test_new_supported_types_are_not_hidden(self):
        for content_type in ('UNet', 'TextEncoder', 'CLIP', 'LLM', 'VisionLanguage', 'CLIPVision'):
            self.assertNotIn(content_type, self.api.HIDDEN_CONTENT_TYPES)


if __name__ == '__main__':
    unittest.main()
