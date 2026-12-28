"""Organization checks the file header before trusting CivitAI's baseModel.

Real cases from the library: three Anima LoRAs listed on CivitAI as Krea 2 /
Illustrious were proposed for Krea/ and Illustrious/; FIBO 2 and FLUX 3 files
already in the user's Fibo2/ and Flux3/ folders were proposed for new family and
Flux.3/ folders; a FIBO 2 GGUF listed as "Other" was proposed for Other/.
"""

import os
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(__file__))

from test_official_tags_integration import _install_stubs  # noqa: E402

SDXL = ('SDXL 1.0', 'Pony', 'Illustrious', 'NoobAI')


class _ScriptsTestCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._saved_modules = dict(sys.modules)
        for name in [n for n in sys.modules if n == 'scripts' or n.startswith('scripts.')]:
            del sys.modules[name]
        _install_stubs()
        import scripts.civitai_file_manage as file_manage
        import scripts.model_arch.detect as detect
        cls.fm = file_manage
        cls.detect = detect

    @classmethod
    def tearDownClass(cls):
        sys.modules.clear()
        sys.modules.update(cls._saved_modules)


class TestReconcileBaseModel(_ScriptsTestCase):
    def test_header_overrides_conflicting_civitai(self):
        self.assertEqual(self.fm.reconcile_base_model('Krea 2', ('Anima',), 'Anima'), ('Anima', 'header'))
        self.assertEqual(self.fm.reconcile_base_model('Illustrious', ('Anima',), 'Anima'), ('Anima', 'header'))

    def test_agreement_keeps_civitai_name(self):
        self.assertEqual(self.fm.reconcile_base_model('Krea 2', ('Krea 2',)), ('Krea 2', 'civitai'))
        # SDXL header cannot tell fine-tunes apart: CivitAI's Illustrious wins.
        self.assertEqual(self.fm.reconcile_base_model('Illustrious', SDXL), ('Illustrious', 'civitai'))

    def test_header_alone_organizes_files_without_metadata(self):
        self.assertEqual(self.fm.reconcile_base_model(None, ('Anima',)), ('Anima', 'header'))

    def test_ambiguous_header_keeps_a_matching_folder(self):
        self.assertEqual(self.fm.reconcile_base_model(None, SDXL, 'Pony'), ('Pony', 'header'))
        self.assertEqual(self.fm.reconcile_base_model(None, SDXL, ''), (None, 'header'))

    def test_unknown_header_falls_back_to_civitai(self):
        self.assertEqual(self.fm.reconcile_base_model('Fibo 2.0 Turbo', ()), ('Fibo 2.0 Turbo', 'civitai'))

    def test_other_never_pulls_a_file_out_of_its_family_folder(self):
        self.assertEqual(self.fm.reconcile_base_model('Other', (), 'Fibo2'), (None, 'civitai'))
        self.assertEqual(self.fm.reconcile_base_model('Other', (), ''), ('Other', 'civitai'))


class TestExistingFamilyFolder(_ScriptsTestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()
        for name in ('Fibo2', 'Flux3', 'Qwen 2.1', 'Anima'):
            os.makedirs(os.path.join(self.root, name))

    def tearDown(self):
        shutil.rmtree(self.root, ignore_errors=True)

    def _folder(self, target, bases=()):
        return self.fm.existing_family_folder(self.root, target, bases, {})

    def test_users_spelling_of_the_same_family(self):
        self.assertEqual(self._folder('Flux.3', ['Flux.3 Klein']), 'Flux3')

    def test_more_specific_version_the_file_also_carries(self):
        self.assertEqual(self._folder('Fibo', ['Fibo 2.0 Turbo']), 'Fibo2')

    def test_downloads_pick_the_same_folder_as_the_organizer(self):
        for base, folder in (('Fibo 2.0', 'Fibo2'), ('Flux.3 Klein', 'Flux3'), ('Anima Turbo', 'Anima'),
                             ('Krea 2 Turbo', 'Krea 2'), ('Qwen', 'Qwen')):
            with self.subTest(base=base):
                self.assertEqual(self.fm.base_model_folder(self.root, base), folder)

    def test_unversioned_krea_folder_is_not_reused(self):
        # Krea/ would mix generations again; the organizer moves its files.
        os.makedirs(os.path.join(self.root, 'Krea'))
        self.assertEqual(self.fm.base_model_folder(self.root, 'Krea 2'), 'Krea 2')
        self.assertEqual(self.fm.base_model_folder(self.root, 'Krea 3'), 'Krea 3')

    def test_other_versions_are_not_aliased(self):
        # A Qwen (v1) file must not land in the Qwen 2.1 folder.
        self.assertEqual(self._folder('Qwen', ['Qwen']), 'Qwen')

    def test_existing_target_and_other_are_kept(self):
        self.assertEqual(self._folder('Anima', ['Anima']), 'Anima')
        self.assertEqual(self._folder('Other', ['Other']), 'Other')


class TestHeaderDetection(_ScriptsTestCase):
    def test_lora_training_metadata(self):
        header = {'__metadata__': {'ss_base_model_version': 'anima'}}
        self.assertEqual(self.detect.lora_bases(header), ('Anima',))

    def test_lora_ignores_nothing_known(self):
        self.assertEqual(self.detect.lora_bases({}), ())

    def test_checkpoint_uses_forge_detector_class_name(self):
        class Anima:
            pass

        header = {'net.blocks.0.attn.qkv.weight': {'shape': [6144, 2048], 'dtype': 'BF16'}}
        self.assertEqual(self.detect.checkpoint_bases(header, guess=lambda sd: Anima()), ('Anima',))

        def broken(sd):
            raise AttributeError('needs tensor values')
        self.assertEqual(self.detect.checkpoint_bases(header, guess=broken), ())

    def test_only_safetensors_loras_and_checkpoints(self):
        self.assertEqual(self.detect.detect_bases('x.gguf', 'checkpoint'), ())
        self.assertEqual(self.detect.detect_bases('x.safetensors', None), ())

    def test_text_encoders_have_no_base_model_folder(self):
        self.assertIn('TextEncoder', self.fm.BASE_LESS_CONTENT_TYPES)
        self.assertIsNone(self.fm._header_kind('TextEncoder'))
        self.assertEqual(self.fm._header_kind('LORA'), 'lora')
        self.assertEqual(self.fm._header_kind('Checkpoint'), 'checkpoint')


if __name__ == '__main__':
    unittest.main()
