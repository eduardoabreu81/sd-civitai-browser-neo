"""Base-model families recognised by repository name, shared by the hub sources.

Hugging Face and ModelScope have no base-model field with CivitAI's vocabulary,
so it is read from repository names and tags. Names are compared with every
separator folded to "-" and only on word limits: "z-image" matches
``Tongyi-MAI/Z-Image`` and ``Z_Image`` but not ``quiz-image``.

Labels are CivitAI's where it has one. PAN 2, SenseNova, P-JiT and the Iris
models run in Forge Neo through extensions but have no CivitAI label.
"""

from __future__ import annotations

import re
from typing import Optional

# Name -> label. The first match wins, so the specific names come first.
_FAMILY_HINTS = {
    "krea-2-turbo": "Krea 2 Turbo",
    "krea2-turbo": "Krea 2 Turbo",
    "krea-2": "Krea 2",
    "krea2": "Krea 2",
    "krea-3": "Krea 3",
    "krea3": "Krea 3",
    "qwen-image-2.1-turbo": "Qwen 2.1 Turbo",
    "qwen-2.1-turbo": "Qwen 2.1 Turbo",
    "anima-turbo": "Anima Turbo",
    "ernie-image-turbo": "Ernie Turbo",
    "ernie-turbo": "Ernie Turbo",
    "ernie-image": "Ernie",
    "z-image-turbo": "ZImageTurbo",
    "z-image": "ZImageBase",
    "ideogram-4.6": "Ideogram 4.6",
    "ideogram-4.5": "Ideogram 4.5",
    "ideogram-4": "Ideogram 4.0",
    "ideogram4": "Ideogram 4.0",
    "chroma1": "Chroma",
    "lumina-image": "Lumina",
    "neta-lumina": "Lumina",
    "ltx-video": "LTXV",
    "pan2": "PAN 2",
    "fastpan2": "PAN 2",
    "sensenova-u1.6": "SenseNova U1.6",
    "pjit-21k": "P-JiT 21K",
    "p-jit-21k": "P-JiT 21K",
    "iris-z": "Iris-Z",
}

# Built on another family (Iris-Z on FLUX.2), so the parent a repository
# declares would file it in the wrong place.
_OWN_FAMILY = frozenset({"Iris-Z"})


def _fold(text: str) -> str:
    return re.sub(r"[\s_.\-]+", "-", str(text or "").lower())


_FAMILY_PATTERNS = tuple(
    (re.compile(rf"(?<![a-z0-9]){re.escape(_fold(hint))}(?![a-z0-9])"), label)
    for hint, label in _FAMILY_HINTS.items()
)

# A field that already holds the label itself ("ZImageBase", "PAN 2").
_LABELS = {_fold(label): label for label in _FAMILY_HINTS.values()}


def match_family(text: str) -> Optional[str]:
    """The base-model label a repository name or label belongs to, or None."""
    folded = _fold(text)
    if folded in _LABELS:
        return _LABELS[folded]
    for pattern, label in _FAMILY_PATTERNS:
        if pattern.search(folded):
            return label
    return None


def refine_by_repo_name(declared: Optional[str], repo_id: str) -> Optional[str]:
    """The repository's own label when it is more exact than its declared parent.

    krea/Krea-2-Turbo declares Krea-2-Raw as its base model: the parent says
    "Krea 2", the name says "Krea 2 Turbo".
    """
    own = match_family(repo_id)
    if own and (own in _OWN_FAMILY or not declared or own.startswith(declared + " ")):
        return own
    return declared
