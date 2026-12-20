"""Tests for scripts/comfy_meta.py: prompts recovered from CivitAI's ComfyUI meta."""

import json
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from scripts.comfy_meta import comfy_prompts, fill_prompts_from_comfy  # noqa: E402


def _encode(text):
    return {'class_type': 'CLIPTextEncode', 'inputs': {'text': text, 'clip': ['1', 0]}}


def _sampler(pos='2', neg='3'):
    return {'class_type': 'KSampler', 'inputs': {
        'seed': 1, 'steps': 20, 'model': ['1', 0],
        'positive': [pos, 0], 'negative': [neg, 0], 'latent_image': ['9', 0]}}


class TestComfyPrompts(unittest.TestCase):
    def test_plain_text_encode_nodes(self):
        graph = {'2': _encode('a cat'), '3': _encode('blurry'), '5': _sampler()}
        self.assertEqual(comfy_prompts(json.dumps({'prompt': graph})), ('a cat', 'blurry'))

    def test_text_from_string_primitive(self):
        graph = {
            '2': _encode(['7', 0]), '3': _encode('blurry'), '5': _sampler(),
            '7': {'class_type': 'PrimitiveStringMultiline', 'inputs': {'value': 'a red fox'}},
        }
        self.assertEqual(comfy_prompts({'prompt': graph}), ('a red fox', 'blurry'))

    def test_follows_conditioning_pass_through(self):
        graph = {
            '2': _encode('a dog'), '3': _encode('ugly'),
            '4': {'class_type': 'FluxGuidance', 'inputs': {'guidance': 3.5, 'conditioning': ['2', 0]}},
            '6': {'class_type': 'ControlNetApplyAdvanced', 'inputs': {
                'positive': ['4', 0], 'negative': ['3', 0], 'strength': 1.0}},
            '5': _sampler(pos='6', neg='6'),
        }
        self.assertEqual(comfy_prompts({'prompt': graph}), ('a dog', 'ugly'))

    def test_basic_guider_without_negative(self):
        graph = {
            '2': _encode('a castle'),
            '5': {'class_type': 'BasicGuider', 'inputs': {'model': ['1', 0], 'conditioning': ['2', 0]}},
        }
        self.assertEqual(comfy_prompts({'prompt': graph}), ('a castle', ''))

    def test_prompt_read_from_file_is_not_guessed(self):
        # Same chain as a real CivitAI upload: the prompt comes from a prompt-file
        # iterator through a styles node and a wildcard node. The editor workflow
        # still shows some old typed text for node 2, which must NOT be used.
        graph = {
            '2': _encode(['40', 0]), '3': _encode('bad, worst quality'), '16': _sampler(),
            '36': {'class_type': 'PromptFileIterator', 'inputs': {'file_path': 'prompts.txt', 'advance': True}},
            '41': {'class_type': 'StylesConcat', 'inputs': {
                'style': 'None', 'user_text': '', 'external_text': ['36', 0]}},
            '40': {'class_type': 'WildcardReplace', 'inputs': {
                'wildcards_dir': 'wildcards', 'text': ['41', 0]}},
        }
        workflow = {'nodes': [{'id': 2, 'type': 'CLIPTextEncode',
                               'widgets_values': ['an old prompt typed by hand'],
                               'widgets_values_named': {'text': 'an old prompt typed by hand'}}]}
        self.assertEqual(comfy_prompts(json.dumps({'prompt': graph, 'workflow': workflow})),
                         ('', 'bad, worst quality'))

    def test_partial_concat_gives_up(self):
        graph = {
            '2': _encode(['8', 0]), '3': _encode('blurry'), '5': _sampler(),
            '8': {'class_type': 'StringConcatenate', 'inputs': {
                'string_a': 'masterpiece', 'string_b': ['36', 0]}},
            '36': {'class_type': 'PromptFileIterator', 'inputs': {'file_path': 'p.txt'}},
        }
        self.assertEqual(comfy_prompts({'prompt': graph}), ('', 'blurry'))

    def test_bad_input(self):
        for value in (None, '', 'not json', '[1, 2]', '{"prompt": 3}', 42):
            self.assertEqual(comfy_prompts(value), ('', ''))

    def test_nan_in_json(self):
        # ComfyUI writes bare NaN into "is_changed"; json.loads accepts it.
        raw = ('{"prompt": {"2": {"class_type": "CLIPTextEncode", "inputs": {"text": "a cat"}, '
               '"is_changed": [NaN]}, "5": {"class_type": "KSampler", "inputs": '
               '{"positive": ["2", 0], "negative": ["2", 0]}}}}')
        self.assertEqual(comfy_prompts(raw)[0], 'a cat')


class TestFillPromptsFromComfy(unittest.TestCase):
    def setUp(self):
        graph = {'2': _encode('a cat'), '3': _encode('blurry'), '5': _sampler()}
        self.comfy = json.dumps({'prompt': graph})

    def test_fills_missing_prompt_only(self):
        meta = {'negativePrompt': 'from civitai', 'comfy': self.comfy}
        filled = fill_prompts_from_comfy(meta)
        self.assertEqual(filled['prompt'], 'a cat')
        self.assertEqual(filled['negativePrompt'], 'from civitai')
        self.assertNotIn('prompt', meta)  # original left untouched

    def test_keeps_existing_prompts(self):
        meta = {'prompt': 'x', 'negativePrompt': 'y', 'comfy': self.comfy}
        self.assertIs(fill_prompts_from_comfy(meta), meta)

    def test_no_comfy(self):
        meta = {'seed': 1}
        self.assertIs(fill_prompts_from_comfy(meta), meta)
        self.assertEqual(fill_prompts_from_comfy({}), {})


if __name__ == '__main__':
    unittest.main()
