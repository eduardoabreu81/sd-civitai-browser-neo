"""Recover positive / negative prompts from a ComfyUI graph in CivitAI image meta.

CivitAI keeps the whole ComfyUI job of an image under ``meta['comfy']`` (a JSON
string holding the API graph ``prompt`` and the editor ``workflow``). When the
prompt text does not sit as plain text in the sampler's text-encode node (it
comes from a string primitive, a concat node, a conditioning chain...), CivitAI
often leaves ``prompt`` out of the meta, so the card shows no positive prompt and
no "Send to txt2img" button. This module walks the API graph to get it back.

Only text that is actually in the graph is returned. The editor ``workflow`` is
never used: when a text widget is fed by a link, the widget keeps the last text
typed by hand, not the text that went into the image, so it would be a guess.
Text read at run time (a prompt file, a random wildcard pick) is not in the
graph at all, and is left empty.

Pure Python, no WebUI imports, so it can be unit tested on its own.
"""

import json
import re

# Inputs that hold prompt text in common text-encode and string nodes, best first.
_TEXT_KEYS = (
    'text', 'populated_text', 't5xxl', 'text_g', 'prompt', 'string', 'value',
    'clip_l', 'text_l', 'wildcard_text', 'user_text', 'external_text',
    'text_a', 'text_b', 'string_a', 'string_b',
)
# Inputs a conditioning node passes through (ConditioningCombine, FluxGuidance,
# ControlNetApply, ConditioningSetArea...). The role ('positive' / 'negative')
# is tried first, for nodes that carry both, like ControlNetApplyAdvanced.
_COND_KEYS = ('conditioning', 'conditioning_to', 'conditioning_from',
              'conditioning_1', 'conditioning_2', 'cond')

# Negative text in encode nodes that output both conditionings.
_NEG_TEXT_KEYS = ('negative_prompt', 'neg_prompt', 'text_negative')
# String nodes whose output is assembled, not one of their inputs.
_BUILDER_WORDS = ('builder', 'template', 'format', 'json')
# Wildcard / dynamic-prompt syntax: __name__ or {a|b}.
_WILDCARD = re.compile(r'__[\w./\- ]+__|\{[^{}]*\|[^{}]*\}')
# WeiLin prompt editor (WeiLinPromptUI, WeiLinPromptUIWithoutLora): prompt text and
# text encoder in one node. LoRAs are typed in the text as <wlr:name:model:clip> or
# <wlr:name:model:clip:trigger>, and the node takes the tags out before encoding.
_WEILIN_CLASS = 'WeiLinPromptUI'
_WEILIN_LORA = re.compile(r'<wlr:[^>]*>')

_MAX_DEPTH = 24


def _is_link(value):
    return (isinstance(value, list) and len(value) == 2
            and isinstance(value[0], (str, int)) and isinstance(value[1], int))


def _clean(text):
    return text.strip() if isinstance(text, str) else ''


def _load(comfy):
    if isinstance(comfy, dict):
        return comfy
    if not isinstance(comfy, str) or not comfy.strip().startswith('{'):
        return None
    try:
        data = json.loads(comfy)
    except (ValueError, TypeError):
        return None
    return data if isinstance(data, dict) else None


class _Graph:
    def __init__(self, nodes):
        self.nodes = nodes

    def node(self, node_id):
        node = self.nodes.get(str(node_id))
        return node if isinstance(node, dict) else None

    def string(self, node_id, depth=0):
        """Text a string-producing node outputs, or None when it can't be known."""
        node = self.node(node_id)
        if node is None or depth > _MAX_DEPTH:
            return None
        if any(word in str(node.get('class_type', '')).lower() for word in _BUILDER_WORDS):
            # Prompt builders / formatters assemble their output from many fields
            # (MossImagePromptBuilderKJ outputs a JSON): one field is not the prompt.
            return None
        if self._is_weilin(node):
            return self._weilin_text(node, depth)
        inputs = node.get('inputs') or {}
        found = None
        for key in _TEXT_KEYS:
            if key not in inputs:
                continue
            value = inputs[key]
            if _is_link(value):
                text = self.string(value[0], depth + 1)
                if text is None:
                    # One part comes from somewhere unknown (a file, a random
                    # pick): a partial text would be wrong, so give up here.
                    return None
            else:
                text = _clean(value)
            if text and found is None:
                found = text
        if found and _WILDCARD.search(found):
            # A wildcard template (__name__, {a|b}) is expanded at run time, so
            # the text that went into the image is not this one.
            return None
        return found

    @staticmethod
    def _is_weilin(node):
        inputs = node.get('inputs') or {}
        return str(node.get('class_type', '')).startswith(_WEILIN_CLASS) and 'positive' in inputs

    def _weilin_text(self, node, depth):
        """Text a WeiLin prompt node encodes, or None when it can't be known.

        Its text input is named 'positive' whatever the node is wired to, so the same
        text is right for a node that feeds the negative.
        """
        inputs = node.get('inputs') or {}
        if inputs.get('auto_random') and inputs.get('random_template'):
            return None  # the prompt is drawn from a template at run time
        parts = []
        for key in ('opt_text', 'positive'):  # the node's own order
            value = inputs.get(key)
            if _is_link(value):
                value = self.string(value[0], depth + 1)
                if value is None:
                    return None
            text = _clean(value)
            if key == 'positive' and text.startswith('{'):
                # The editor can also store {"prompt": ..., "lora": [...]}.
                data = _load(text)
                if data is not None:
                    text = _clean(data.get('prompt'))
            if text:
                parts.append(text)
        text = ', '.join(parts)
        if _WEILIN_LORA.search(text):
            text = _WEILIN_LORA.sub('', text)
            text = re.sub(r',\s*,', ',', text).strip().strip(',').strip()
        return text or None

    def encoded_text(self, node_id, role, depth=0):
        """Prompt text behind a conditioning output, following pass-through nodes."""
        node = self.node(node_id)
        if node is None or depth > _MAX_DEPTH:
            return None
        if self._is_weilin(node):
            return self._weilin_text(node, depth)
        inputs = node.get('inputs') or {}
        neg_keys = [k for k in _NEG_TEXT_KEYS if k in inputs]
        if role == 'negative' and neg_keys:
            # One node, two outputs (TextEncodeQwenImage21: prompt + negative_prompt).
            text_keys = neg_keys
        else:
            text_keys = [k for k in _TEXT_KEYS if k in inputs]
        if text_keys:
            for key in text_keys:
                value = inputs[key]
                if isinstance(value, str) and _clean(value):
                    return _clean(value)
            for key in text_keys:
                value = inputs[key]
                if _is_link(value):
                    text = self.string(value[0])
                    if text:
                        return text
            return None
        class_type = str(node.get('class_type', ''))
        if 'ZeroOut' in class_type:
            # ConditioningZeroOut: an empty negative built from the positive. Its
            # input is the positive prompt, which must not show up as the negative.
            return None
        if _is_link(inputs.get(role)):
            # Nodes that carry both roles (ControlNetApplyAdvanced...): follow ours.
            return self.encoded_text(inputs[role][0], role, depth + 1)
        links = [inputs[k] for k in _COND_KEYS if _is_link(inputs.get(k))]
        if not links:
            return None
        if len(links) == 1:
            return self.encoded_text(links[0][0], role, depth + 1)
        # Several conditionings joined (Concat / Combine / Average): every part
        # must be known, or the result would be half a prompt. Written in A1111
        # terms: Concat appends a chunk (BREAK), Combine adds a prompt (AND).
        parts = []
        for link in links:
            text = self.encoded_text(link[0], role, depth + 1)
            if not text:
                return None
            parts.append(text)
        joiner = '\nBREAK\n' if 'Concat' in class_type else '\nAND\n'
        return joiner.join(parts)


def _sort_key(item):
    node_id = item[0]
    return (0, int(node_id)) if str(node_id).isdigit() else (1, str(node_id))


def comfy_prompts(comfy):
    """Return ``(positive, negative)`` recovered from CivitAI's ``meta['comfy']``.

    Either may be '' when it can't be found. Accepts the JSON string or a dict.
    """
    data = _load(comfy)
    if not data:
        return '', ''
    nodes = data.get('prompt')
    if not isinstance(nodes, dict):
        return '', ''
    graph = _Graph(nodes)

    positive = negative = ''
    # The first sampler (lowest node id) is normally the base pass; a hires or
    # refiner pass reuses the same conditioning anyway.
    for _, node in sorted(nodes.items(), key=_sort_key):
        if not isinstance(node, dict):
            continue
        inputs = node.get('inputs') or {}
        if not _is_link(inputs.get('model')):
            # Every real sampler / guider has a model. One without it is a leftover
            # in the export (it can't have run), often wired to another prompt.
            continue
        pos_link = inputs.get('positive')
        if not _is_link(pos_link):
            pos_link = inputs.get('conditioning')  # BasicGuider (Flux, no negative)
            if not _is_link(pos_link) or 'Guider' not in str(node.get('class_type', '')):
                continue
        neg_link = inputs.get('negative')
        if not positive:
            positive = graph.encoded_text(pos_link[0], 'positive') or ''
        if not negative and _is_link(neg_link):
            negative = graph.encoded_text(neg_link[0], 'negative') or ''
        if positive and negative:
            break
    if negative == positive:
        # Positive wired into the negative too (CFG 1 workflows): no real negative.
        negative = ''
    return positive, negative


def fill_prompts_from_comfy(meta):
    """Return ``meta`` with a missing ``prompt`` / ``negativePrompt`` filled in from
    its ComfyUI graph. Leaves the original dict untouched; returns it as is when
    nothing is missing or nothing can be recovered."""
    if not isinstance(meta, dict) or not meta.get('comfy'):
        return meta
    if meta.get('prompt') and meta.get('negativePrompt'):
        return meta
    positive, negative = comfy_prompts(meta['comfy'])
    add_positive = bool(positive and not meta.get('prompt'))
    add_negative = bool(negative and not meta.get('negativePrompt'))
    if not (add_positive or add_negative):
        return meta
    filled = dict(meta)
    if add_positive:
        filled['prompt'] = positive
    if add_negative:
        filled['negativePrompt'] = negative
    return filled
