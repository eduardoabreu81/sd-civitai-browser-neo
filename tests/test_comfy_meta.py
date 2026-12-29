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

    def test_zero_out_negative_is_empty(self):
        # Flux/Krea style: the negative is the positive run through ConditioningZeroOut.
        graph = {
            '6': _encode('a man at a mirror'),
            '68': {'class_type': 'ConditioningZeroOut', 'inputs': {'conditioning': ['6', 0]}},
            '40': {'class_type': 'CFGGuider', 'inputs': {
                'cfg': 1.0, 'model': ['1', 0], 'positive': ['6', 0], 'negative': ['68', 0]}},
        }
        self.assertEqual(comfy_prompts({'prompt': graph}), ('a man at a mirror', ''))

    def test_positive_wired_into_negative(self):
        graph = {'2': _encode('a cat'), '5': _sampler(pos='2', neg='2')}
        self.assertEqual(comfy_prompts({'prompt': graph}), ('a cat', ''))

    def test_concat_with_unknown_part_gives_up(self):
        graph = {
            '48': _encode('masterpiece, best quality'), '12': _encode('worst quality'),
            '55': {'class_type': 'SomePromptUINode', 'inputs': {'clip': ['1', 1]}},
            '49': {'class_type': 'ConditioningConcat', 'inputs': {
                'conditioning_to': ['55', 1], 'conditioning_from': ['48', 0]}},
            '19': _sampler(pos='49', neg='12'),
        }
        self.assertEqual(comfy_prompts({'prompt': graph}), ('', 'worst quality'))

    def test_concat_and_combine_join_all_parts(self):
        graph = {
            '2': _encode('a cat'), '3': _encode('in the rain'), '4': _encode('blurry'),
            '7': {'class_type': 'ConditioningConcat', 'inputs': {
                'conditioning_to': ['2', 0], 'conditioning_from': ['3', 0]}},
            '5': _sampler(pos='7', neg='4'),
        }
        self.assertEqual(comfy_prompts({'prompt': graph})[0], 'a cat\nBREAK\nin the rain')
        graph['7']['class_type'] = 'ConditioningCombine'
        graph['7']['inputs'] = {'conditioning_1': ['2', 0], 'conditioning_2': ['3', 0]}
        self.assertEqual(comfy_prompts({'prompt': graph})[0], 'a cat\nAND\nin the rain')

    def test_encode_node_with_two_outputs(self):
        graph = {
            '471': {'class_type': 'TextEncodeQwenImage21', 'inputs': {
                'prompt': 'a baltic girl', 'negative_prompt': 'lowres', 'clip': ['1', 0]}},
            '478': {'class_type': 'KSampler', 'inputs': {
                'model': ['1', 0], 'positive': ['471', 0], 'negative': ['471', 1]}},
        }
        self.assertEqual(comfy_prompts({'prompt': graph}), ('a baltic girl', 'lowres'))
        graph['471']['inputs']['negative_prompt'] = ''
        self.assertEqual(comfy_prompts({'prompt': graph}), ('a baltic girl', ''))

    def test_wildcard_template_is_not_the_prompt(self):
        graph = {
            '2': {'class_type': 'Wildcard Processor', 'inputs': {
                'prompt': '__my/look-randomizer__\n\nLookDaal', 'seed': ['64', 0]}},
            '8': _encode(['2', 0]), '9': _encode('ugly'), '12': _sampler(pos='8', neg='9'),
        }
        self.assertEqual(comfy_prompts({'prompt': graph}), ('', 'ugly'))
        graph['2']['inputs']['prompt'] = 'a {red|blue} car'
        self.assertEqual(comfy_prompts({'prompt': graph}), ('', 'ugly'))
        # The processed output of Impact's wildcard node is the real text.
        graph['2'] = {'class_type': 'ImpactWildcardProcessor', 'inputs': {
            'wildcard_text': '__colors__ car', 'populated_text': 'a green car'}}
        self.assertEqual(comfy_prompts({'prompt': graph}), ('a green car', 'ugly'))

    def test_leftover_sampler_without_model_is_skipped(self):
        # Real export: KSampler 16 has only a positive link (no model, no latent),
        # so it never ran; the image came from SamplerCustom 63.
        graph = {
            '4': _encode('full prompt that made the image'), '5': _encode(''),
            '101': {'class_type': 'TextEncodeMOSSImageVision', 'inputs': {
                'prompt': 'just a style line', 'negative_prompt': '', 'clip': ['31', 0]}},
            '16': {'class_type': 'KSampler', 'inputs': {'seed': 1, 'positive': ['101', 0]}},
            '63': {'class_type': 'SamplerCustom', 'inputs': {
                'model': ['33', 0], 'positive': ['4', 0], 'negative': ['5', 0]}},
        }
        self.assertEqual(comfy_prompts({'prompt': graph}), ('full prompt that made the image', ''))

    def test_prompt_builder_output_is_unknown(self):
        graph = {
            '54': {'class_type': 'MossImagePromptBuilderKJ', 'inputs': {
                'prompt': 'left hand forming a triangle', 'meta': '2D anime illustration',
                'canvas': 'single', 'output_format': 'compact'}},
            '5': _encode(['54', 0]), '6': _encode('worst quality'), '20': _sampler(pos='5', neg='6'),
        }
        self.assertEqual(comfy_prompts({'prompt': graph}), ('', 'worst quality'))

    def test_bad_input(self):
        for value in (None, '', 'not json', '[1, 2]', '{"prompt": 3}', 42):
            self.assertEqual(comfy_prompts(value), ('', ''))

    def test_nan_in_json(self):
        # ComfyUI writes bare NaN into "is_changed"; json.loads accepts it.
        raw = ('{"prompt": {"2": {"class_type": "CLIPTextEncode", "inputs": {"text": "a cat"}, '
               '"is_changed": [NaN]}, "5": {"class_type": "KSampler", "inputs": '
               '{"model": ["1", 0], "positive": ["2", 0], "negative": ["2", 0]}}}}')
        self.assertEqual(comfy_prompts(raw)[0], 'a cat')

    @staticmethod
    def _weilin(text, **extra):
        return {'class_type': 'WeiLinPromptUI', 'inputs': {
            'positive': text, 'auto_random': False, 'lora_str': '[]', 'temp_str': '[]',
            'random_template': '', 'opt_clip': ['1', 1], 'opt_model': ['1', 0], **extra}}

    def _weilin_prompts(self, text, **extra):
        graph = {'2': self._weilin(text, **extra), '3': _encode('blurry'), '5': _sampler()}
        return comfy_prompts({'prompt': graph})

    def test_weilin_prompt_node(self):
        # CivitAI model 3092401: the editor node feeds the sampler directly.
        self.assertEqual(self._weilin_prompts('<wlr:MOSS\\spp-epoch-09:1:1:1>, a woman, bandages.,'),
                         ('a woman, bandages.', 'blurry'))
        self.assertEqual(self._weilin_prompts('a cat, <wlr:style:0.7:0.8>, rain'),
                         ('a cat, rain', 'blurry'))
        self.assertEqual(self._weilin_prompts('<wlr:style:0.7:0.8>'), ('', 'blurry'))

    def test_weilin_json_and_linked_text(self):
        self.assertEqual(self._weilin_prompts('{"prompt": "a cat", "lora": []}')[0], 'a cat')
        self.assertEqual(self._weilin_prompts('a cat', opt_text='photo')[0], 'photo, a cat')
        # Text linked in from a node we can't read: half a prompt is not shown.
        self.assertEqual(self._weilin_prompts('a cat', opt_text=['99', 0])[0], '')

    def test_weilin_random_template_is_not_guessed(self):
        self.assertEqual(
            self._weilin_prompts('last pick', auto_random=True, random_template='people')[0], '')

    def test_weilin_as_negative_and_as_string(self):
        graph = {'2': _encode(['7', 0]), '7': self._weilin('a cat'),
                 '3': self._weilin('ugly'), '5': _sampler()}
        self.assertEqual(comfy_prompts({'prompt': graph}), ('a cat', 'ugly'))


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
