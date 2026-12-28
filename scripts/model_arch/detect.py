"""Which base model a file was built for, read from the file itself.

CivitAI's ``baseModel`` describes the *listing*, and listings are often wrong
or mixed (an Anima LoRA filed as Krea 2, a checkpoint labelled "Other"). The
safetensors header is the file: its tensor names and shapes tell the
architecture without reading any weights.

* LoRA / LyCORIS: ``lora_arch`` (vendored from sd-webui-merge-studio), using
  only the key fingerprint and the training metadata. The user "sd version"
  input of ``lora_arch.classify`` is deliberately NOT passed: this extension
  writes CivitAI's baseModel into the sidecar's "sd version", so feeding it
  back would make the check agree with the very value it is meant to verify.
* Checkpoint: Forge's own detector (``huggingface_guess``, the one Forge uses
  to pick the engine), driven from the header with shape-only stand-ins.
  Architectures registered by extensions (FIBO 2, FLUX 3, MiniMax H3...) are
  only known inside a Forge that has them installed; elsewhere: unknown.
* GGUF and everything else: unknown. GGUF ``general.architecture`` is not
  trustworthy (the FIBO 2 GGUFs declare "flux").

Results are base-model *names* in CivitAI's vocabulary, so the organizer maps
them to folders with the same ``normalize_base_model`` it uses for CivitAI.
Several names mean the header cannot tell them apart (SDXL vs its fine-tunes
Pony / Illustrious / NoobAI); an empty tuple means unknown. Detection never
raises: any failure is "unknown", which leaves the caller on CivitAI's answer.
"""

import json
import os
import struct

from scripts.model_arch import lora_arch

# lora_arch label -> base-model names (CivitAI vocabulary, first = canonical).
LORA_LABEL_BASES = {
    'sd': ('SD 1.5',),
    'xl': ('SDXL 1.0', 'Pony', 'Illustrious', 'NoobAI'),
    'flux': ('Flux.1 D', 'Chroma'),
    'klein': ('Flux.2 Klein',),
    'qwen': ('Qwen',),
    'qwen21': ('Qwen 2.1',),
    'lumina': ('Lumina',),
    'zit': ('Z-Image',),
    'wan': ('Wan Video',),
    'anima': ('Anima',),
    'ernie': ('Ernie',),
    'krea': ('Krea 2',),
    'moss': ('MOSS Image',),
    'fibo2': ('Fibo 2',),
    'flux3': ('Flux.3',),
    'h3': ('MiniMax H3',),
}

# huggingface_guess class name -> base-model names.
CHECKPOINT_BASES = {
    'SD15': ('SD 1.5',),
    'SDXL': ('SDXL 1.0', 'Pony', 'Illustrious', 'NoobAI'),
    'SDXLRefiner': ('SDXL 1.0',),
    'Mugen': ('SDXL 1.0', 'Pony', 'Illustrious', 'NoobAI'),
    'Flux': ('Flux.1 D',),
    'FluxSchnell': ('Flux.1 S',),
    'Chroma': ('Chroma',),
    'Flux2K4B': ('Flux.2 Klein',),
    'Flux2K9B': ('Flux.2 Klein',),
    'Lumina2': ('Lumina',),
    'ZImage': ('Z-Image',),
    'Anima': ('Anima',),
    'WAN21_T2V': ('Wan Video',),
    'WAN21_I2V': ('Wan Video',),
    'QwenImage': ('Qwen',),
    'QwenImage21': ('Qwen 2.1',),
    'MOSSImage': ('MOSS Image',),
    'MossImage': ('MOSS Image',),
    'Krea2': ('Krea 2',),
    'ErnieImage': ('Ernie',),
    'Flux3': ('Flux.3',),
    'Fibo2': ('Fibo 2',),
    'MiniMaxH3': ('MiniMax H3',),
    'Iris': ('Iris 3B',),
    'MingImage': ('Ming Image',),
    'Ideogram': ('Ideogram 4.0',),
    'PAN2': ('PAN 2',),
    'SenseNova': ('SenseNova U1.6',),
    'PJiT': ('P-JiT 21K',),
    'IrisZ': ('Iris-Z',),
}

MAX_HEADER = 100 * 1024 * 1024
_DIFFUSION_NAMESPACES = ('model.diffusion_model.', 'net.')
_cache = {}  # (path, size, mtime, kind) -> tuple of base names


def read_safetensors_header(path):
    """The raw safetensors header dict (tensor data is never read)."""
    with open(path, 'rb') as handle:
        raw = handle.read(8)
        if len(raw) < 8:
            raise ValueError('file shorter than 8 bytes')
        length = struct.unpack('<Q', raw)[0]
        if length > MAX_HEADER:
            raise ValueError(f'header length {length} too large')
        return json.loads(handle.read(length))


def lora_bases(header):
    """Base-model names for a LoRA header, from its key fingerprint + training metadata."""
    header = dict(header)
    metadata = header.pop('__metadata__', None) or {}
    tensors = {k: v.get('shape') for k, v in header.items() if isinstance(v, dict)}
    labels = lora_arch.classify(tensors, metadata, None)
    return _merge(LORA_LABEL_BASES.get(label, ()) for label in sorted(labels))


class _ShapeOnly:
    """A tensor stand-in carrying only shape/dtype: enough for Forge's detector,
    which branches on key names and widths. Paths that need values fail, and the
    caller treats that as unknown."""

    __slots__ = ('shape', 'dtype')

    def __init__(self, shape, dtype='F16'):
        self.shape = tuple(shape)
        self.dtype = dtype

    def __len__(self):
        return len(self.shape)

    def view(self, *shape):
        return _ShapeOnly(shape[0] if len(shape) == 1 and not isinstance(shape[0], int) else shape, self.dtype)

    reshape = view

    def to(self, *args, **kwargs):
        return self


def checkpoint_bases(header, guess=None):
    """Base-model names for a checkpoint header via Forge's huggingface_guess."""
    if guess is None:
        try:
            import huggingface_guess  # vendored in Forge (modules_forge/packages)
        except Exception:
            return ()
        guess = huggingface_guess.guess
    state_dict = {
        key: _ShapeOnly(entry['shape'], entry.get('dtype', 'F16'))
        for key, entry in header.items()
        if key != '__metadata__' and isinstance(entry, dict) and 'shape' in entry
    }
    if not any(k.startswith(_DIFFUSION_NAMESPACES) for k in state_dict):
        # Forge's loader namespaces root-level weights the same way (Krea2, Ernie...).
        state_dict = {f'model.diffusion_model.{k}': v for k, v in state_dict.items()}
    try:
        result = guess(state_dict)
    except Exception:
        return ()
    name = type(result).__name__ if result is not None else ''
    return CHECKPOINT_BASES.get(name, ())


def detect_bases(path, kind):
    """Base-model names the file at ``path`` was built for; () when unknown.

    kind: 'lora' or 'checkpoint'. Anything else, and any non-safetensors file,
    is unknown. Cached per (path, size, mtime).
    """
    if kind not in ('lora', 'checkpoint') or not str(path).lower().endswith('.safetensors'):
        return ()
    try:
        stat = os.stat(path)
    except OSError:
        return ()
    key = (os.path.normcase(os.path.abspath(path)), stat.st_size, stat.st_mtime, kind)
    if key in _cache:
        return _cache[key]
    try:
        header = read_safetensors_header(path)
        result = lora_bases(header) if kind == 'lora' else checkpoint_bases(header)
    except Exception:
        result = ()
    _cache[key] = result
    return result


def _merge(groups):
    out = []
    for group in groups:
        for name in group:
            if name not in out:
                out.append(name)
    return tuple(out)
