"""Files of one version that share format, precision and size must stay apart.

A version can ship several files that differ only by name (e.g. two training
epochs, both SafeTensor bf16 with the same size). The File dropdown used to label
them all "Unknown SafeTensor bf16 (138.43 MB)", so the user could not tell them
apart and picking the second one still resolved to the first (same filename,
URL and SHA256). Labels now lead with the file name and are unique.
"""

import json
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


class TestInstalledVersionFiles(unittest.TestCase):
    """The Local panel finds which file of the version is on disk from the 1-3
    known installed paths, so the File dropdown can start on it."""

    @classmethod
    def setUpClass(cls):
        cls.api = _load_civitai_api_with_stubs()

    def setUp(self):
        self.folder = tempfile.mkdtemp()
        self.addCleanup(lambda: [os.remove(os.path.join(self.folder, n)) for n in os.listdir(self.folder)]
                        and os.rmdir(self.folder))

    def _install(self, filename, sha=None):
        path = os.path.join(self.folder, filename)
        open(path, 'wb').close()
        if sha:
            with open(os.path.splitext(path)[0] + '.json', 'w', encoding='utf-8') as handle:
                json.dump({'sha256': sha}, handle)
        return path

    def test_sidecar_hash_finds_a_renamed_file(self):
        path = self._install('my-epoch10.safetensors', 'bb' * 32)
        self.assertEqual(self.api.installed_version_files(FILES, [path]), [FILES[1]])

    def test_file_name_is_enough_without_a_sidecar(self):
        path = self._install('busty_clothed-14.safetensors')
        self.assertEqual(self.api.installed_version_files(FILES, [path]), [FILES[0]])

    def test_nothing_known_means_nothing_found(self):
        self.assertEqual(self.api.installed_version_files(FILES, []), [])


class TestAddsFileToInstalledVersion(unittest.TestCase):
    """Downloading another file of an installed version is an addition: the queue
    must not mark the installed file for replacement (Replace installed mode)."""

    @classmethod
    def setUpClass(cls):
        import ast
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        with open(os.path.join(root, 'scripts', 'civitai_download.py'), encoding='utf-8') as handle:
            source = handle.read()
        node = next(n for n in ast.parse(source).body
                    if isinstance(n, ast.FunctionDef) and n.name == '_adds_file_to_installed_version')
        namespace = {}
        exec(compile(ast.Module(body=[node], type_ignores=[]), 'civitai_download.py', 'exec'), namespace)
        cls.fn = staticmethod(namespace['_adds_file_to_installed_version'])
        cls.index = {'ver_ids': {3519867}, 'hashes': {'AA' * 32}}

    def test_other_file_of_installed_version_is_an_addition(self):
        self.assertTrue(self.fn(3519867, 'bb' * 32, self.index))

    def test_installed_file_itself_is_not(self):
        self.assertFalse(self.fn('3519867', 'aa' * 32, self.index))

    def test_version_not_installed_is_a_normal_update(self):
        self.assertFalse(self.fn(999, 'bb' * 32, self.index))

    def test_missing_data_is_not_an_addition(self):
        self.assertFalse(self.fn(3519867, None, self.index))
        self.assertFalse(self.fn(None, 'bb' * 32, self.index))
        self.assertFalse(self.fn(3519867, 'bb' * 32, None))


if __name__ == '__main__':
    unittest.main()
