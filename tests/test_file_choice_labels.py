"""Files of one version that share format, precision and size must stay apart.

A version can ship several files that differ only by name (e.g. two training
epochs, both SafeTensor bf16 with the same size). The File dropdown used to label
them all "Unknown SafeTensor bf16 (138.43 MB)", so the user could not tell them
apart and picking the second one still resolved to the first (same filename,
URL and SHA256). Labels now lead with the file name and are unique.
"""

import os
import tempfile
import unittest

from unittest import mock

from test_civitai_model_ids import _load_civitai_api_with_stubs


def _file(name, sha, primary=False):
    return {'name': name, 'sizeKB': 141755.1640625, 'primary': primary,
            'downloadUrl': f'https://example/dl/{name}', 'hashes': {'SHA256': sha},
            'metadata': {'format': 'SafeTensor', 'fp': 'bf16'}}


FILES = [_file('busty_clothed-14.safetensors', 'aa' * 32, primary=True),
         _file('busty_clothed-10.safetensors', 'bb' * 32)]


class TestFileChoiceLabels(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.api = _load_civitai_api_with_stubs()
        cls.api._download.convert_size = lambda size: '138.43 MB'

    def test_labels_lead_with_the_file_name_and_skip_unknown_parts(self):
        self.assertEqual(self.api.file_choice_labels(FILES), [
            'busty_clothed-14.safetensors (SafeTensor bf16, 138.43 MB)',
            'busty_clothed-10.safetensors (SafeTensor bf16, 138.43 MB)',
        ])

    def test_identical_files_get_a_numbered_suffix(self):
        twins = [_file('a.safetensors', 'aa' * 32), _file('a.safetensors', 'bb' * 32)]
        labels = self.api.file_choice_labels(twins)
        self.assertEqual(labels[1], labels[0] + ' #2')
        self.assertIs(self.api.find_file_by_label(twins, labels[1]), twins[1])

    def test_find_file_by_label_picks_the_second_variant(self):
        label = self.api.file_choice_labels(FILES)[1]
        self.assertIs(self.api.find_file_by_label(FILES, label), FILES[1])
        self.assertIsNone(self.api.find_file_by_label(FILES, 'Unknown SafeTensor bf16 (138.43 MB)'))


class TestUpdateFileInfoPicksTheSelectedVariant(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.api = _load_civitai_api_with_stubs()

    def setUp(self):
        self.model_folder = tempfile.mkdtemp()
        self.addCleanup(os.rmdir, self.model_folder)
        version = {'id': 3519867, 'name': 'v1.0', 'baseModel': 'MOSS Image', 'files': FILES}
        self.api_data = {'items': [{'id': 3085414, 'name': 'Busty and Clothed', 'type': 'LORA',
                                    'description': '', 'nsfw': False, 'creator': {'username': 'x'},
                                    'modelVersions': [version]}]}
        self.api.gl.download_queue = []
        self.api._download.convert_size = lambda size: '138.43 MB'
        self.api._file.convertCustomFolder = lambda folder, *args: folder
        self.api._file._load_sidecar_dict = lambda path: None

    def test_second_file_updates_name_url_and_hash(self):
        label = self.api.file_choice_labels(FILES)[1]
        with mock.patch.object(self.api, 'contenttype_folder', return_value=self.model_folder):
            result = self.api.update_file_info('Busty and Clothed (3085414)', 'v1.0', label, self.api_data)
        self.assertEqual(result[0]['value'], 'busty_clothed-10.safetensors')
        self.assertEqual(result[1]['value'], 'https://example/dl/busty_clothed-10.safetensors')
        self.assertEqual(result[3]['value'], 'BB' * 32)


if __name__ == '__main__':
    unittest.main()
