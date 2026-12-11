"""Local batch update must respect the grid's Base model filter and never re-download
an up-to-date family; the post-download card refresh must use the grid's colour rule.

Model 2513137 (Abs Slider) has MOSS behind ("Moss-image (fixed)") and Anima current.
With the Local grid filtered to MOSS, "Update selected" also re-downloaded the Anima
file, and the refreshed card stayed orange because an early-access Illustrious
version sits at the top of the version list.
"""

import ast
import os
import sys
import types
import unittest
from pathlib import Path

sys.path.insert(0, os.path.dirname(__file__))

from test_official_tags_integration import _install_stubs  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
DOWNLOAD_PATH = ROOT / 'scripts' / 'civitai_download.py'
JS_PATH = ROOT / 'javascript' / 'civitai-html.js'


def _ver(vid, name, base, sha, availability='Public'):
    return {'id': vid, 'name': name, 'baseModel': base, 'availability': availability,
            'files': [{'name': f'{vid}.safetensors', 'hashes': {'SHA256': sha}}]}


MOSS_FIXED = _ver(3511519, 'Moss-image (fixed)', 'MOSS Image', 'MOSSNEW')
KREA = _ver(3501379, 'Krea2', 'Krea 2', 'KREA')
MOSS_OLD = _ver(3438321, 'Moss-image', 'MOSS Image', 'MOSSOLD')
ANIMA = _ver(3023777, 'Anima', 'Anima', 'ANIMA')
VERSIONS = [MOSS_FIXED, KREA, MOSS_OLD, ANIMA]


def _load_version_resolver():
    saved = dict(sys.modules)
    try:
        for name in [n for n in sys.modules if n == 'scripts' or n.startswith('scripts.')]:
            del sys.modules[name]
        _install_stubs()
        import scripts.civitai_file_manage as file_manage
        extract = file_manage.extract_version_from_ver_name
    finally:
        sys.modules.clear()
        sys.modules.update(saved)
    tree = ast.parse(DOWNLOAD_PATH.read_text(encoding='utf-8'))
    nodes = [n for n in tree.body if isinstance(n, ast.FunctionDef)
             and n.name in {'_pick_filtered_or_first', '_resolve_versions_to_download'}]
    namespace = {'_file': types.SimpleNamespace(extract_version_from_ver_name=extract)}
    exec(compile(ast.Module(body=nodes, type_ignores=[]), str(DOWNLOAD_PATH), 'exec'), namespace)
    return namespace['_resolve_versions_to_download']


class TestLocalBatchUpdateScope(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.resolve = staticmethod(_load_version_resolver())

    def _ids(self, base_filter=None):
        installed = ({'MOSSOLD', 'ANIMA'}, {3438321, 3023777})
        result = self.resolve(VERSIONS, model_folder=None, base_filter=base_filter,
                              installed_scan=installed)
        return [v['id'] for v in result]

    def test_up_to_date_family_is_not_downloaded_again(self):
        self.assertEqual(self._ids(), [3511519])

    def test_base_filter_limits_update_to_selected_family(self):
        self.assertEqual(self._ids(base_filter=['MOSS Image']), [3511519])

    def test_filtered_family_already_current_queues_nothing(self):
        installed = ({'MOSSNEW', 'ANIMA'}, {3511519, 3023777})
        result = self.resolve(VERSIONS, model_folder=None, base_filter=['MOSS Image'],
                              installed_scan=installed)
        self.assertEqual(result, [])

    def test_local_grid_sends_its_scope(self):
        js = JS_PATH.read_text(encoding='utf-8')
        self.assertIn("JSON.stringify({scope: 'local', models: selectedModelsLocal", js)
        self.assertIn("case 'Cross':", js)


class TestCardRefreshAfterDownload(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._saved_modules = dict(sys.modules)
        for name in [n for n in sys.modules if n == 'scripts' or n.startswith('scripts.')]:
            del sys.modules[name]
        _install_stubs()
        import scripts.civitai_api as api
        import scripts.civitai_file_manage as file_manage
        cls.api = api
        cls.file = file_manage

    @classmethod
    def tearDownClass(cls):
        sys.modules.clear()
        sys.modules.update(cls._saved_modules)

    def _suffix(self, choices, versions, base_filter=None):
        name, _value, _choices = self.file.card_update(
            {'choices': choices}, 'Abs Slider (2513137)', 'Moss-image (fixed)', True,
            versions=versions, base_filter=base_filter)
        return name.rsplit('.', 1)[1]

    def test_newer_other_family_on_top_keeps_card_current(self):
        ixl = _ver(3600000, 'IXLV2', 'Illustrious', 'IXL')
        versions = [ixl] + VERSIONS
        choices = ['IXLV2', 'Moss-image (fixed)', 'Krea2', 'Moss-image', 'Anima [Installed]']
        self.assertNotEqual(self._suffix(choices, versions, base_filter=['MOSS Image']), 'Old')

    def test_behind_family_still_outdated(self):
        older_anima = _ver(2000000, 'Anima old', 'Anima', 'ANIMAOLD')
        versions = VERSIONS[:3] + [ANIMA, older_anima]
        choices = ['Moss-image (fixed)', 'Krea2', 'Moss-image', 'Anima', 'Anima old [Installed]']
        self.assertEqual(self._suffix(choices, versions), 'Old')
        self.assertNotEqual(self._suffix(choices, versions, base_filter=['MOSS Image']), 'Old')

    def test_without_versions_keeps_legacy_rule(self):
        name, _value, _choices = self.file.card_update(
            {'choices': ['Moss-image (fixed)', 'Moss-image']}, 'Abs Slider (2513137)',
            'Moss-image (fixed)', True)
        self.assertTrue(name.endswith('.New'))


if __name__ == '__main__':
    unittest.main()
