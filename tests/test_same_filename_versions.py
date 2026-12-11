"""Regression tests: versions that share a filename are told apart by their sidecar.

Model 2006914 publishes ABG.safetensors for MOSS Image, Krea 2 and SDXL. With the
MOSS file installed, the Browser panel matched the Krea version by filename,
showed it as installed and hid its Download button.
"""

import io
import json
import os
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(__file__))

from test_official_tags_integration import _install_stubs  # noqa: E402

MOSS = {'id': 3431825, 'sha256': '2E93EA20E2'}
KREA = {'id': 3146316, 'sha256': '593D8E1390'}


class TestSameFilenameVersions(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._saved_modules = dict(sys.modules)
        for name in [n for n in sys.modules if n == 'scripts' or n.startswith('scripts.')]:
            del sys.modules[name]
        _install_stubs()
        import scripts.civitai_api as api
        cls.api = api

    @classmethod
    def tearDownClass(cls):
        sys.modules.clear()
        sys.modules.update(cls._saved_modules)

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        with io.open(os.path.join(self.tmp, 'ABG.safetensors'), 'w', encoding='utf-8') as handle:
            handle.write('x')

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _sidecar(self, data):
        with io.open(os.path.join(self.tmp, 'ABG.json'), 'w', encoding='utf-8') as handle:
            json.dump(data, handle)

    def _other(self, version):
        return self.api._same_name_is_other_version(self.tmp, 'ABG.safetensors', version['id'], version['sha256'])

    def test_sibling_version_is_not_installed(self):
        self._sidecar({'modelVersionId': MOSS['id'], 'sha256': MOSS['sha256']})
        self.assertTrue(self._other(KREA))
        self.assertFalse(self._other(MOSS))

    def test_hash_only_sidecar(self):
        self._sidecar({'sha256': MOSS['sha256'].lower()})
        self.assertTrue(self._other(KREA))
        self.assertFalse(self._other(MOSS))

    def test_no_sidecar_keeps_filename_match(self):
        self.assertFalse(self._other(KREA))


class TestCardInstalledFlags(unittest.TestCase):
    """Model 2513137 re-uploaded "Moss-image (fixed)" under the same file name as the
    installed "Moss-image". The card matched the new version by name, counted it as
    installed (newest of its baseModel) and never showed the model as outdated."""

    FILE = 'Abs_SldierMoss-held400-noop3-wpA.safetensors'
    VERSIONS = [
        {'id': 3511519, 'baseModel': 'MOSS Image', 'files': [{'name': FILE, 'hashes': {'SHA256': '267440ABF1'}}]},
        {'id': 3501379, 'baseModel': 'Krea 2', 'files': [{'name': 'AbsKrea2-A3.safetensors', 'hashes': {'SHA256': '633EF17F64'}}]},
        {'id': 3438321, 'baseModel': 'MOSS Image', 'files': [{'name': FILE, 'hashes': {'SHA256': '13F57162E0'}}]},
    ]

    @classmethod
    def setUpClass(cls):
        cls._saved_modules = dict(sys.modules)
        for name in [n for n in sys.modules if n == 'scripts' or n.startswith('scripts.')]:
            del sys.modules[name]
        _install_stubs()
        import scripts.civitai_api as api
        cls.api = api

    @classmethod
    def tearDownClass(cls):
        sys.modules.clear()
        sys.modules.update(cls._saved_modules)

    def _flags(self, shas=(), ver_ids=()):
        return self.api.installed_version_flags(
            self.VERSIONS, {self.FILE.lower()}, set(shas), set(ver_ids))

    def test_same_name_reupload_is_not_installed_by_hash(self):
        self.assertEqual(self._flags(shas={'13F57162E0'}), [False, False, True])

    def test_same_name_reupload_is_not_installed_by_version_id(self):
        self.assertEqual(self._flags(ver_ids={3438321}), [False, False, True])

    def test_no_identity_falls_back_to_file_name(self):
        self.assertEqual(self._flags(), [True, False, True])

    def test_find_installed_version_skips_reupload(self):
        found = self.api._find_installed_version(self.VERSIONS, {self.FILE.lower()}, {'13F57162E0'}, set())
        self.assertEqual(found['id'], 3438321)


class TestMultiFamilyCardStatus(unittest.TestCase):
    """Abs Slider installed for Anima (current) AND MOSS (behind "Moss-image (fixed)").
    The up-to-date Anima install made the card green and hid the MOSS update."""

    @classmethod
    def setUpClass(cls):
        cls._saved_modules = dict(sys.modules)
        for name in [n for n in sys.modules if n == 'scripts' or n.startswith('scripts.')]:
            del sys.modules[name]
        _install_stubs()
        import scripts.civitai_api as api
        cls.api = api

    @classmethod
    def tearDownClass(cls):
        sys.modules.clear()
        sys.modules.update(cls._saved_modules)

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self._saved_folder = self.api.contenttype_folder
        self.api.contenttype_folder = lambda *a, **k: self.tmp

    def tearDown(self):
        self.api.contenttype_folder = self._saved_folder
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _install(self, stem, ver_id, sha):
        for ext, body in (('.safetensors', 'x'),
                          ('.json', json.dumps({'modelVersionId': ver_id, 'sha256': sha}))):
            with io.open(os.path.join(self.tmp, stem + ext), 'w', encoding='utf-8') as handle:
                handle.write(body)

    @staticmethod
    def _ver(vid, name, base, fname, sha):
        return {'id': vid, 'name': name, 'baseModel': base, 'publishedAt': '2026-12-10T00:00:00Z',
                'images': [], 'files': [{'name': fname, 'hashes': {'SHA256': sha}}]}

    def _status(self, base_filter=None, anima_newer=False):
        moss = 'Abs_SldierMoss.safetensors'
        versions = [
            self._ver(3511519, 'Moss-image (fixed)', 'MOSS Image', moss, '267440ABF1'),
            self._ver(3438321, 'Moss-image', 'MOSS Image', moss, '13F57162E0'),
            self._ver(3023777, 'Anima', 'Anima', 'Abs-slider-Anima.safetensors', '7818A65E96'),
        ]
        if anima_newer:
            versions.insert(0, self._ver(3600000, 'Anima v2', 'Anima', 'Abs-Anima-v2.safetensors', 'AAAA000000'))
        item = {'id': 2513137, 'name': 'Abs Slider', 'type': 'LORA', 'description': '',
                'creator': {'username': 'x'}, 'tags': [], 'nsfw': False, 'modelVersions': versions}
        html = self.api.model_list_html({'items': [item], 'metadata': {}}, target='local',
                                        base_filter=base_filter)
        for status in ('civmodelcardoutdated', 'civmodelcardcrossfamily', 'civmodelcardinstalled'):
            if status in html:
                return status
        return ''

    def test_behind_family_is_outdated_despite_current_family(self):
        self._install('Abs_SldierMoss', 3438321, '13F57162E0')
        self._install('Abs-slider-Anima', 3023777, '7818A65E96')
        self.assertEqual(self._status(), 'civmodelcardoutdated')
        self.assertEqual(self._status(base_filter=['MOSS Image']), 'civmodelcardoutdated')

    def test_all_families_current_is_installed(self):
        self._install('Abs_SldierMoss', 3511519, '267440ABF1')
        self._install('Abs-slider-Anima', 3023777, '7818A65E96')
        self.assertEqual(self._status(), 'civmodelcardinstalled')

    def test_base_filter_scopes_status_to_selected_family(self):
        # MOSS current, Anima behind: orange overall, but not under a MOSS filter.
        self._install('Abs_SldierMoss', 3511519, '267440ABF1')
        self._install('Abs-slider-Anima', 3023777, '7818A65E96')
        self.assertEqual(self._status(anima_newer=True), 'civmodelcardoutdated')
        self.assertNotEqual(self._status(base_filter=['MOSS Image'], anima_newer=True),
                            'civmodelcardoutdated')


class TestCustomDownloadFilename(unittest.TestCase):
    """The Local tab's editable Model filename box names the downloaded file.

    civitai_download starts aria2 on import, so the helper is loaded on its own.
    """

    @classmethod
    def setUpClass(cls):
        import ast
        import types
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        with io.open(os.path.join(root, 'scripts', 'civitai_download.py'), encoding='utf-8') as handle:
            source = handle.read()
        node = next(n for n in ast.parse(source).body
                    if isinstance(n, ast.FunctionDef) and n.name == 'custom_download_filename')
        saved = dict(sys.modules)
        try:
            for name in [n for n in sys.modules if n == 'scripts' or n.startswith('scripts.')]:
                del sys.modules[name]
            _install_stubs()
            import scripts.civitai_api as api
            namespace = {'os': os, '_api': types.SimpleNamespace(cleaned_name=api.cleaned_name)}
        finally:
            sys.modules.clear()
            sys.modules.update(saved)
        exec(compile(ast.Module(body=[node], type_ignores=[]), 'civitai_download.py', 'exec'), namespace)
        cls.fn = staticmethod(namespace['custom_download_filename'])

    def test_extension_is_added(self):
        self.assertEqual(self.fn('ABG_Krea2', 'ABG.safetensors'), 'ABG_Krea2.safetensors')

    def test_full_name_is_kept(self):
        self.assertEqual(self.fn('ABG_Krea2.safetensors', 'ABG.safetensors'), 'ABG_Krea2.safetensors')

    def test_unchanged_or_empty_keeps_api_name(self):
        self.assertIsNone(self.fn('ABG.safetensors', 'ABG.safetensors'))
        self.assertIsNone(self.fn('  ', 'ABG.safetensors'))
        self.assertIsNone(self.fn(None, 'ABG.safetensors'))

    def test_directories_are_dropped(self):
        self.assertEqual(self.fn('../evil/ABG_x', 'ABG.safetensors'), 'ABG_x.safetensors')
        self.assertEqual(self.fn('..\\evil\\ABG_y.safetensors', 'ABG.safetensors'), 'ABG_y.safetensors')


if __name__ == '__main__':
    unittest.main()
