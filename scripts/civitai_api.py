import urllib.parse
import time
import requests
import platform
import json
import os
import re
import traceback
import gradio as gr
from datetime import datetime, timezone
from collections import defaultdict
from pathlib import Path
from html import escape
from io import BytesIO
from PIL import Image

# === WebUI imports ===
from modules.paths import models_path, extensions_dir, data_path
from modules.images import read_info_from_image
from modules.shared import cmd_opts, opts

# === Import bootstrap ===
# Loaded by absolute path, never as `scripts.civitai_bootstrap`: it repairs the
# very `scripts` namespace package that such an import would rely on. Another
# extension shipping `scripts/__init__.py` breaks it for everyone (issue #5).
import os as _bootstrap_os
import importlib.util as _bootstrap_util

_bootstrap_spec = _bootstrap_util.spec_from_file_location(
    'civitai_bootstrap',
    _bootstrap_os.path.join(
        _bootstrap_os.path.dirname(_bootstrap_os.path.abspath(__file__)),
        'civitai_bootstrap.py',
    ),
)
_bootstrap = _bootstrap_util.module_from_spec(_bootstrap_spec)
_bootstrap_spec.loader.exec_module(_bootstrap)
_bootstrap.ensure_scripts_namespace()

# === Extension imports (E402 is expected: they must follow the bootstrap) ===
import scripts.civitai_download as _download  # noqa: E402
import scripts.civitai_file_manage as _file  # noqa: E402
import scripts.civitai_global as gl  # noqa: E402
from scripts.civitai_global import print, debug_print  # noqa: E402

# Multi-source browser adapters (CivitAI is registered as the default source).
import scripts.browser_sources as _browser_sources  # noqa: E402
from scripts.browser_sources.normalizer import expand_content_type_filter  # noqa: E402
from scripts.organization_paths import LORA_CONTENT_TYPES  # noqa: E402
from scripts.comfy_meta import fill_prompts_from_comfy  # noqa: E402


gl.init()


def _get_browser_source(source_name=None):
    """Return the requested browser source adapter, defaulting to CivitAI."""
    if source_name:
        source = _browser_sources.get_browser_source(source_name)
        if source:
            return source
    return _browser_sources.default_source()


def _source_display_to_name(display_name):
    """Resolve a UI display label back to the source machine name."""
    if not display_name:
        return "civitai"
    name = _browser_sources.source_name_from_display(display_name)
    return name or "civitai"


def _call_browser_source(source_adapter, operation, **kwargs):
    """Run an adapter operation with source-aware debug diagnostics."""
    source_name = getattr(source_adapter, "name", "unknown")
    started = time.monotonic()
    print(
        f"[Browser:{source_name}] {operation} started "
        f"(page={kwargs.get('page', 1)}, search_type={kwargs.get('search_type')!r})"
    )
    try:
        result = getattr(source_adapter, operation)(**kwargs)
    except Exception as exc:
        print(
            f"[Browser:{source_name}] {operation} failed with "
            f"{type(exc).__name__}"
        )
        debug_print(traceback.format_exc())
        return "error"

    if isinstance(result, dict) and isinstance(result.get("items"), list):
        metadata = result.get("metadata") or {}
        print(
            f"[Browser:{source_name}] {operation} returned dict "
            f"(items={len(result['items'])}, current_page={metadata.get('currentPage')}, "
            f"total_pages={metadata.get('totalPages')}, elapsed={time.monotonic() - started:.1f}s)"
        )
    else:
        outcome = result if isinstance(result, str) else type(result).__name__
        print(f"[Browser:{source_name}] {operation} returned {outcome} ({time.monotonic() - started:.1f}s)")
    return result


## === ANXETY EDITs ===
# Mapping for short/clear display names for model types
MODEL_TYPE_DISPLAY_NAMES = {
    'TextualInversion': 'Embedding',
    'AestheticGradient': 'Aesthetic',
    'MotionModule': 'Motion',
    'Workflows': 'Workflow',
    'Wildcards': 'Wildcard',
    'TextEncoder': 'Text Encoder',
    'VisionLanguage': 'Vision LM',
    'CLIPVision': 'CLIP Vision'
}

def get_display_type(type_name):
    """Return short/clear display name for model type"""
    return MODEL_TYPE_DISPLAY_NAMES.get(type_name, type_name)

# Access kinds returned by get_access_kind(). CivitAI gates downloads two very
# different ways and both used to be reported as "Early Access" here:
#   ACCESS_EARLY — a timed window. Buzz buys it now; the file turns free at endsAt.
#   ACCESS_PAID  — a permanent purchase. It never turns free; Buzz is the only way in.
ACCESS_FREE = 'free'
ACCESS_EARLY = 'early_access'
ACCESS_PAID = 'paid'

def get_access_kind(version_data):
    """Classify a version as ACCESS_FREE, ACCESS_EARLY or ACCESS_PAID.

    CivitAI signals the gate three different ways depending on API vintage:
      - `paidAccess: {permanent, endsAt}` (current),
      - `availability == 'EarlyAccess'` (legacy),
      - `earlyAccessEndsAt` in the future (legacy).
    `availability` alone is useless today: the current API answers `'Public'` (or
    `null`) for both gated kinds and hides the real state in `paidAccess`.

    A POPULATED `paidAccess` object is itself the gate signal — its fields only say
    *which* gate. Three shapes exist in the wild (counted over 1660 live versions):
      - `{permanent: true,  endsAt: null}` → permanent purchase           → PAID
      - `{permanent: false, endsAt: <future>}` → timed window             → EARLY
      - `{permanent: false, endsAt: null}` → gated, no published end date → PAID
    The last one is rare but real (model 2830035 / version 3193296 reads as paid on
    the site). Treat it as PAID, not EARLY: with no date there is nothing to wait
    for, so telling the user to wait would be wrong. A `endsAt` in the PAST means the
    window already closed, which is genuinely free again.
    """
    if not isinstance(version_data, dict):
        return ACCESS_FREE

    paid = version_data.get('paidAccess')
    if isinstance(paid, dict) and paid:
        if paid.get('permanent'):
            return ACCESS_PAID
        ends = paid.get('endsAt')
        if _is_future_timestamp(ends):
            return ACCESS_EARLY
        if ends is None:
            return ACCESS_PAID

    if version_data.get('availability') == 'EarlyAccess':
        return ACCESS_EARLY

    if _is_future_timestamp(version_data.get('earlyAccessEndsAt')):
        return ACCESS_EARLY

    return ACCESS_FREE

def is_access_gated(version_data):
    """True when a version cannot be downloaded for free — early access OR paid.

    Use this for anything that must treat both kinds alike (the download pre-flight
    guard, the hide filters). Use get_access_kind() when the two must be told apart.
    """
    return get_access_kind(version_data) != ACCESS_FREE

# Decorations appended to version names in the dropdown. Anything that turns a
# dropdown selection back into an API version name must strip them, so keep the
# list here rather than repeating literals at each call site.
VERSION_NAME_SUFFIXES = (' [Installed]', ' (Early Access)', ' (Paid)')

def strip_version_suffixes(version_display):
    """Recover the raw CivitAI version name from a decorated dropdown label."""
    name = str(version_display or '')
    changed = True
    while changed:
        changed = False
        for suffix in VERSION_NAME_SUFFIXES:
            if name.endswith(suffix):
                name = name[:-len(suffix)]
                changed = True
    return name.strip()

_DOWNLOAD_VERSION_ID_RE = re.compile(r'/api/download/models/(\d+)')

def version_id_from_download_url(url):
    """Return the model-version id embedded in a CivitAI download URL, or None.

    CivitAI file URLs look like `https://civitai.com/api/download/models/{versionId}?fileId=...`.
    """
    match = _DOWNLOAD_VERSION_ID_RE.search(str(url or ''))
    return match.group(1) if match else None

def find_queued_version(versions, version_id=None, dl_url=None, version_name=None):
    """Find the version a queue item is actually downloading, or None.

    Never guesses: a model can mix free and gated versions (e.g. the newest
    versions in early access, older ones free), so falling back to
    `modelVersions[0]` would apply the newest version's gate to an older one.
    Tries, in order: the explicit version id, the id embedded in the download
    URL, then a version name that matches exactly one version.
    """
    versions = [v for v in (versions or []) if isinstance(v, dict)]
    for wanted in (version_id, version_id_from_download_url(dl_url)):
        if wanted:
            match = next((v for v in versions if str(v.get('id')) == str(wanted)), None)
            if match:
                return match
    name = strip_version_suffixes(version_name)
    if name:
        named = [v for v in versions if v.get('name') == name]
        if len(named) == 1:
            return named[0]
    return None

def _base_filter_set(base_filter):
    """Normalize a Browser base-model filter (str, list or None) to a lowercase set."""
    if not base_filter:
        return set()
    values = base_filter if isinstance(base_filter, (list, tuple, set)) else [base_filter]
    return {str(b).strip().lower() for b in values if b and str(b).strip()}

def version_matches_base_filter(version_data, base_filter):
    """True when no base filter is active, or the version's baseModel is in it."""
    wanted = _base_filter_set(base_filter)
    if not wanted:
        return True
    if not isinstance(version_data, dict):
        return False
    return (version_data.get('baseModel') or '').strip().lower() in wanted

def count_page_versions(versions, base_filter=None):
    """Count a model page's downloadable versions as (in_filter, other_bases).

    Only versions that can actually be downloaded count: with files and not early
    access / paid. Counting gated versions made the badge promise versions the
    version checklist could not let you tick (model 2674806 under a MOSS filter:
    badge "3 versions", checklist empty because the other two are early access).
    With no base filter every version is `in_filter` and `other_bases` is 0.
    """
    in_filter = other = 0
    for version in versions or []:
        if not isinstance(version, dict) or not version.get('files'):
            continue
        if is_access_gated(version):
            continue
        if version_matches_base_filter(version, base_filter):
            in_filter += 1
        else:
            other += 1
    return in_filter, other

def version_ids_for_display_names(versions, display_names):
    """Map decorated version labels (dropdown / checklist) back to version ids.

    Labels are matched by raw name, first match wins — the same rule the version
    dropdown already uses. Unknown labels are dropped; order follows the labels.
    """
    ids = []
    for label in display_names or []:
        name = strip_version_suffixes(label)
        match = next((v for v in versions or []
                      if isinstance(v, dict) and v.get('name') == name), None)
        if match and match.get('id') is not None and match['id'] not in ids:
            ids.append(match['id'])
    return ids

def unique_download_filename(install_path, filename, version_name, queued_paths=(), exists=None):
    """Return a filename that collides with neither a queued download nor a file on disk.

    Two versions of one model often share a filename (``ABG.safetensors`` for three
    base models). Adding a second one must not replace the first, so on a clash the
    version name is appended: ``ABG_Bikini MOSS.safetensors``, then ``_2``, ``_3``.
    """
    exists = exists or os.path.exists
    queued = {os.path.normcase(os.path.normpath(str(q))) for q in queued_paths or ()}

    def taken(name):
        path = os.path.join(str(install_path), name)
        return exists(path) or os.path.normcase(os.path.normpath(path)) in queued

    if not taken(filename):
        return filename
    stem, ext = os.path.splitext(filename)
    suffix = cleaned_name(str(version_name or '').strip()) or 'v'
    candidate = f"{stem}_{suffix}{ext}"
    n = 2
    while taken(candidate):
        candidate = f"{stem}_{suffix}_{n}{ext}"
        n += 1
    return candidate

def count_versions_left_behind(versions, queued_ids, base_filter=None, installed_index=None):
    """Count versions in the active base filter that are neither queued nor installed.

    Feeds the batch summary ("N more versions you did not download"). Gated
    versions are not counted: the pre-flight would refuse them anyway.
    `installed_index` is build_installed_index()'s dict ('ver_ids', 'hashes').
    """
    installed_ids = set()
    installed_hashes = set()
    if isinstance(installed_index, dict):
        installed_ids = {str(v) for v in (installed_index.get('ver_ids') or ())}
        installed_hashes = {str(h).upper() for h in (installed_index.get('hashes') or ())}
    queued = {str(v) for v in queued_ids or ()}
    left = 0
    for version in versions or []:
        if not isinstance(version, dict) or not version.get('files'):
            continue
        if str(version.get('id')) in queued or str(version.get('id')) in installed_ids:
            continue
        if not version_matches_base_filter(version, base_filter) or is_access_gated(version):
            continue
        hashes = {str((f.get('hashes') or {}).get('SHA256') or '').upper() for f in version['files']}
        if hashes & installed_hashes:
            continue
        left += 1
    return left

def build_version_checklist(versions, display_choices, displayed, base_filter=None):
    """The detail panel's version checklist: what gets downloaded.

    Lists every version of the page inside the active base filter (the one shown
    in the dropdown included), keeping the dropdown's labels so "[Installed]" and
    "(Early Access)" / "(Paid)" stay visible. Only the shown version is ticked by
    default, and only when it can be downloaded. Returns (choices, default, label).
    """
    choices = []
    default = []
    other_bases = 0
    displayed_label = str(displayed or '')
    for label in display_choices or []:
        name = strip_version_suffixes(label)
        version = next((v for v in versions or []
                        if isinstance(v, dict) and v.get('name') == name), None)
        if not version or not version.get('files'):
            continue
        if not version_matches_base_filter(version, base_filter):
            other_bases += 1
            continue
        if label in choices:
            continue
        choices.append(label)
        if (label == displayed_label and '[Installed]' not in str(label)
                and not is_access_gated(version)):
            default.append(label)

    label_text = f'Versions to download ({len(choices)} on this page'
    if other_bases:
        label_text += f', +{other_bases} in other base models'
    label_text += '):'
    return choices, default, label_text

def downloadable_version_ids(versions, labels):
    """Version ids for checklist labels that can actually be queued.

    Installed versions are dropped (re-queuing one would only duplicate it under a
    suffixed name) and so are early access / paid ones (the pre-flight refuses them).
    """
    ids = []
    for label in labels or []:
        if '[Installed]' in str(label):
            continue
        for vid in version_ids_for_display_names(versions, [label]):
            version = next((v for v in versions or []
                            if isinstance(v, dict) and v.get('id') == vid), None)
            if version is not None and not is_access_gated(version) and vid not in ids:
                ids.append(vid)
    return ids

def get_availability_label(version_data):
    """Human-readable availability for the detail panel.

    CivitAI reports gated versions as `availability: 'Public'` with the real gate in
    `paidAccess`, so echoing `availability` verbatim showed "Public" for a model
    that cannot actually be downloaded. Surface the gate — and, for early access,
    the date it lifts — instead.
    """
    if not isinstance(version_data, dict):
        return 'Unknown'

    kind = get_access_kind(version_data)
    if kind == ACCESS_FREE:
        return version_data.get('availability') or 'Unknown'

    if kind == ACCESS_PAID:
        return 'Paid (Buzz purchase)'

    paid = version_data.get('paidAccess')
    ends = ''
    if isinstance(paid, dict):
        ends = _format_timestamp_date(paid.get('endsAt'))
    if not ends:
        ends = _format_timestamp_date(version_data.get('earlyAccessEndsAt'))
    return f'Early Access (free after {ends})' if ends else 'Early Access'

def _format_timestamp_date(value):
    """Return the YYYY-MM-DD part of an ISO-8601 timestamp, or '' if unusable."""
    if not isinstance(value, str) or not value:
        return ''
    try:
        datetime.fromisoformat(value.replace('Z', '+00:00'))
    except ValueError:
        return ''
    return value.split('T')[0]

def _is_future_timestamp(value):
    """True when an ISO-8601 timestamp is still in the future (UTC)."""
    if not isinstance(value, str) or not value:
        return False
    try:
        parsed = datetime.fromisoformat(value.replace('Z', '+00:00'))
    except ValueError:
        return False
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed > datetime.now(timezone.utc)

# Short abbreviations for base model names used in card badges.
# Keep in sync with get_base_models() (civitai_gui.py) and
# get_model_categories() (civitai_file_manage.py).
BASE_MODEL_SHORT = {
    'sd 1.5':               'SD1',
    'sd 1.5 hyper':         'SD1',
    'sd 1.5 lcm':           'SD1',
    'sd 1.4':               'SD1',
    'sdxl 1.0':             'XL',
    'sdxl 0.9':             'XL',
    'sdxl':                 'XL',
    'sdxl turbo':           'XL',
    'sdxl lightning':       'XL',
    'sdxl hyper':           'XL',
    'sdxl distilled':       'XL',
    'pony':                 'Pony',
    'pony v7':              'Pony',
    'illustrious':          'IL',
    'illustrious xl':       'IL',
    'noobai':               'Nai',
    'noobai xl':            'Nai',
    # Flux.3 and Flux.2 come before the bare 'flux' key so the prefix
    # fallback never labels a newer Flux generation F1.
    'flux.3 klein':         'F3',
    'flux.3 klein-base':    'F3',
    'flux.3':               'F3',
    'flux 3':               'F3',
    'flux.2 d':             'F2',
    'flux.2 klein 4b':      'F2',
    'flux.2 klein 4b-base': 'F2',
    'flux.2 klein 9b':      'F2',
    'flux.2 klein 9b-base': 'F2',
    'flux.2':               'F2',
    'flux.1 s':             'F1',
    'flux.1 d':             'F1',
    'flux.1 krea':          'F1',
    'flux.1 kontext':       'F1',
    'flux.1':               'F1',
    'flux':                 'F1',
    'krea 2':               'Krea2',
    'krea 2 turbo':         'Krea2',
    'krea 3':               'Krea3',
    # Versioned Qwen keys come before the bare 'qwen' key (prefix fallback).
    'qwen 2.1':             'Q21',
    'qwen 2':               'Q2',
    'qwen 3':               'Q3',
    'qwen':                 'Qwen',
    'minimax h3 image':     'H3',
    'minimax h3':           'H3',
    'ming image design layer 0.1': 'Ming',
    'ming image design 0.1':       'Ming',
    'ming image':           'Ming',
    'moss image':           'MOSS',
    'moss image base':      'MOSS',
    'ideogram 4':           'Ideo',
    'pan 2':                'PAN2',
    'sensenova':            'Sense',
    'p-jit':                'PJiT',
    'iris 3b':              'Iris',
    'iris-z':               'IrisZ',
    'z-image':              'ZIB',
    'zimageturbo':          'ZIT',
    'zimagebase':           'ZIT',
    'ernie':                'Ernie',
    'fibo 2.0':             'Fibo',
    'fibo 2.0 turbo':       'Fibo',
    'fibo':                 'Fibo',
    'lumina':               'Lum',
    'anima':                'Anima',
    'chroma':               'Chr',
    'wan video 1.3b t2v':       'T2V',
    'wan video 14b t2v':        'T2V',
    'wan video 14b i2v 480p':   'I2V',
    'wan video 14b i2v 720p':   'I2V',
    'wan video 2.2 t2v-a14b':   'T2V',
    'wan video 2.2 i2v-a14b':   'I2V',
    'wan video 2.2 ti2v-5b':    'TI2V',
    'wan video 2.5 t2v':        'T2V',
    'wan video 2.5 i2v':        'I2V',
    'wan video 1.3':            'Wan',
    'wan':                      'Wan',
    'ltxv2':                    'LTX2',
    'ltxv 2.3':                 'LTX2',
    'ltxv 2.5':                 'LTX2',
    'ltxv 2':                   'LTX2',
    'ltxv':                     'LTX',
    'other':                    'Other',
}

def get_base_model_short(base_model: str) -> str:
    """Return short abbreviation for a base model name, or '' if unknown"""
    if not base_model:
        return ''
    key = base_model.strip().lower()
    if key in BASE_MODEL_SHORT:
        return BASE_MODEL_SHORT[key]
    # Prefix fallback (e.g. "Illustrious XL v0.1" → IL)
    for k, v in BASE_MODEL_SHORT.items():
        if key.startswith(k):
            return v
    return ''


def get_civitai_domain():
    """Return the configured CivitAI domain based on SFW-only toggle."""
    return 'civitai.com' if getattr(opts, 'civitai_sfw_only', False) else 'civitai.red'

# ─────────────────────────────────────────────────────────────────────────────
# v0.8.1 — Local Trigger Words Lookup
# ─────────────────────────────────────────────────────────────────────────────

def get_local_trigger_words(content_type, model_filename, sha256_value=None, allow_legacy=False):
    """Try to load trigger words from local .json sidecar file.

    Priority is the grouped field used to preserve CivitAI rows.
    Legacy flat field can be enabled as fallback with allow_legacy=True.
    """
    try:
        if not content_type or not model_filename:
            return None

        def _extract_groups(data):
            if not isinstance(data, dict):
                return None

            raw_groups = data.get('activation text groups')
            if raw_groups is None:
                raw_groups = data.get('activation_text_groups')

            groups = []
            if isinstance(raw_groups, list):
                groups = [str(g).strip() for g in raw_groups if str(g).strip()]
            elif isinstance(raw_groups, str) and raw_groups.strip():
                # Accept manually edited JSON where groups might be serialized as text.
                parsed = None
                try:
                    parsed = json.loads(raw_groups)
                except Exception:
                    parsed = None
                if isinstance(parsed, list):
                    groups = [str(g).strip() for g in parsed if str(g).strip()]
                else:
                    groups = [g.strip() for g in re.split(r'[\n\r]+', raw_groups) if g.strip()]

            if groups:
                return groups

            if allow_legacy and data.get('activation text'):
                text = data.get('activation text', '')
                return [t.strip() for t in re.split(r'[,;\n\r]+', text) if t.strip()]

            return None

        model_folder = contenttype_folder(content_type)
        if not model_folder:
            return None

        model_folder = Path(model_folder)
        name_stem = Path(model_filename).stem
        candidate_names = [f'{name_stem}.json', f'{model_filename}.json']

        # Fast path: direct files in root folder
        for candidate in candidate_names:
            direct = model_folder / candidate
            if direct.exists():
                data = safe_json_load(str(direct))
                groups = _extract_groups(data)
                if groups:
                    return groups

        # Fallback: recursive search for nested organization paths (e.g. Wan/I2V)
        for candidate in candidate_names:
            matches = list(model_folder.rglob(candidate))
            if not matches:
                continue
            # Prefer shortest path first (usually closest to root / primary install path)
            matches.sort(key=lambda p: len(str(p)))
            for json_file in matches:
                data = safe_json_load(str(json_file))
                groups = _extract_groups(data)
                if groups:
                    return groups

        return None
    except Exception:
        return None

STATUS_BADGE_DAYS = 14  # days window for "New" / "Updated" badges

def get_status_badge_type(item) -> str:
    """Return 'new', 'updated', or '' based on how recently the latest version was published.
    Mirrors CivitAI's logic: 'new' if model has only 1 version (just created),
    'updated' if model has multiple versions and the latest is recent."""
    from datetime import timedelta
    now = datetime.now(timezone.utc)
    threshold = timedelta(days=STATUS_BADGE_DAYS)

    def parse_dt(s):
        if not s:
            return None
        try:
            return datetime.fromisoformat(s.replace('Z', '+00:00'))
        except Exception:
            return None

    versions = item.get('modelVersions', [])
    if not versions:
        return ''

    latest_published = parse_dt(versions[0].get('publishedAt', ''))
    if not latest_published or (now - latest_published) >= threshold:
        return ''  # Latest version is not recent

    # Recent version: New = only 1 version (just created), Updated = multiple versions
    return 'new' if len(versions) == 1 else 'updated'

# This nsfwlevel system is not accurate...
def is_model_nsfw(model_data, nsfw_level=12):
    """Determine if a model is NSFW based on its metadata and first image"""
    if model_data.get('nsfw'):
        return True
    model_versions = model_data.get('modelVersions')
    if model_versions and model_versions[0].get('images'):
        first_image = model_versions[0]['images'][0]
        if first_image.get('nsfwLevel', 0) >= nsfw_level:
            return True
    return False

def normalize_sha256(sha256_hash):
    """Normalize SHA256 hash to uppercase and validate format"""
    if not sha256_hash:
        return None
    return sha256_hash.strip().upper()

def _version_identity_installed(version, existing_files_sha256, existing_version_ids):
    """True when a version is installed by identity: cached modelVersionId or file SHA256."""
    if version.get('id') in (existing_version_ids or set()):
        return True
    for file in version.get('files', []):
        file_sha256 = normalize_sha256(file.get('hashes', {}).get('SHA256', ''))
        if file_sha256 and file_sha256 in (existing_files_sha256 or set()):
            return True
    return False

def _version_name_installed(version, existing_files):
    """True when any file of the version exists on disk under the same file name."""
    return any((file.get('name') or '').lower() in (existing_files or set())
               for file in version.get('files', []))

def installed_version_flags(versions, existing_files, existing_files_sha256, existing_version_ids):
    """Per-version "is installed" flags for one model's version list.

    Identity (cached modelVersionId / SHA256) is authoritative. The file name is
    only a fallback when NO version of the model matched by identity (legacy
    installs without a .json sidecar) — creators often re-upload a fixed version
    under the same file name, and a name match would then flag the new, not yet
    downloaded version as installed and hide the update.
    """
    flags = [_version_identity_installed(v, existing_files_sha256, existing_version_ids)
             for v in versions]
    if any(flags):
        return flags
    return [_version_name_installed(v, existing_files) for v in versions]

def _find_installed_version(versions, existing_files, existing_files_sha256, existing_version_ids):
    """First installed version (newest first), or None."""
    flags = installed_version_flags(versions, existing_files, existing_files_sha256, existing_version_ids)
    return next((v for v, installed in zip(versions, flags) if installed), None)

def install_status(versions, installed_flags, base_filter=None, precise_check=None):
    """Card status class for one model: 'civmodelcardoutdated', 'civmodelcardcrossfamily',
    'civmodelcardinstalled', or '' when no version is installed.

    Shared by the card renderer and the post-download/delete card refresh so both
    always agree. Families are baseModels (one shared family without
    precise_version_check). A family is current when any of its installed versions
    is its newest (an old version kept alongside the new one is fine); the model is
    outdated when ANY installed family is behind, so a current Anima install never
    hides a MOSS update (aligned with version_match). An active base-model filter
    scopes the status to the selected families. Versions are newest-first (index 0).
    Semantic name comparison is only a tie-breaker when both names carry clean
    numbers (v1.0 vs v2.0); free-text names fall back to the array index.
    """
    if precise_check is None:
        precise_check = getattr(opts, 'precise_version_check', True)
    versions = versions or []
    installed = [(idx, (v.get('baseModel') or '').strip(), v.get('name', ''))
                 for idx, (v, flag) in enumerate(zip(versions, installed_flags)) if flag]
    if not installed:
        return ''

    base_newest_idx = {}  # baseModel -> newest (lowest) index
    for idx, version in enumerate(versions):
        base_newest_idx.setdefault((version.get('baseModel') or '').strip(), idx)

    family_current = {}
    for idx, bm, version_name in installed:
        newest_idx = base_newest_idx.get(bm, 0) if precise_check else 0
        newest_name = versions[newest_idx].get('name', '')
        _f1, inst_parts = _file.extract_version_from_ver_name(version_name)
        _f2, newest_parts = _file.extract_version_from_ver_name(newest_name)
        if inst_parts and newest_parts:
            outdated = _file.compare_version_parts(inst_parts, newest_parts) < 0
        else:
            outdated = idx > newest_idx
        family = bm if precise_check else ''
        family_current[family] = family_current.get(family, False) or not outdated

    wanted_bases = _base_filter_set(base_filter) if precise_check else set()
    scoped = {f: c for f, c in family_current.items() if f.lower() in wanted_bases}
    if not all((scoped or family_current).values()):
        return 'civmodelcardoutdated'

    # Cross-family (blue): another baseModel you don't have has a version NEWER
    # than your newest installed one (old/abandoned lineages are ignored).
    installed_bases = {bm for _idx, bm, _n in installed}
    my_newest_idx = min(idx for idx, _bm, _n in installed)
    if precise_check and any(bm not in installed_bases and newest_i < my_newest_idx
                             for bm, newest_i in base_newest_idx.items()):
        return 'civmodelcardcrossfamily'
    return 'civmodelcardinstalled'

def install_status_from_choices(versions, version_choices, base_filter=None):
    """install_status() for a model whose installed versions are known only from its
    version dropdown labels ('[Installed]' suffix), e.g. right after a download.

    Applies the grid's version filters (no files, hidden early-access/paid) so the
    refreshed card gets the same colour a fresh render would give it.
    """
    installed_names = {strip_version_suffixes(c) for c in (version_choices or [])
                       if '[Installed]' in str(c)}
    hide_early = getattr(opts, 'hide_early_access', True)
    hide_paid = getattr(opts, 'hide_paid_models', False)
    visible = []
    for version in versions or []:
        if not version.get('files'):
            continue
        kind = get_access_kind(version)
        if (hide_early and kind == ACCESS_EARLY) or (hide_paid and kind == ACCESS_PAID):
            continue
        visible.append(version)
    flags = [(v.get('name') or '').strip() in installed_names for v in visible]
    return install_status(visible, flags, base_filter=base_filter)

def safe_json_load(file_path):
    """Safely load JSON file with error handling"""
    if not os.path.exists(file_path):
        return None
    try:
        with open(file_path, 'r', encoding='utf-8') as f:
            return json.load(f)
    except Exception as e:
        print(f"Error loading JSON from {file_path}: {e}")
        return None

def safe_json_save(file_path, data):
    """Safely save JSON file with error handling"""
    try:
        # Create directory if it doesn't exist
        os.makedirs(os.path.dirname(file_path), exist_ok=True)
        with open(file_path, 'w', encoding='utf-8') as f:
            json.dump(data, f, indent=4, ensure_ascii=False)
        return True
    except Exception as e:
        print(f"Error saving JSON to {file_path}: {e}")
        return False


# CivitAI content types that Forge Neo loads from another type's folder. They share
# that type's destination, extra directories and default-subfolder setting, the way
# LoCon/DoRA share LORA's. UNet files are diffusion-only checkpoints (Forge Neo picks
# them in the checkpoint dropdown); CLIP, LLM and VisionLanguage uploads are text
# encoders (Qwen3 for Z-Image, Qwen-VL, CLIP-L/G) picked in the VAE / Text Encoder menu.
CONTENT_TYPE_FOLDER_ALIASES = {
    'UNet': 'Checkpoint',
    'CLIP': 'TextEncoder',
    'LLM': 'TextEncoder',
    'VisionLanguage': 'TextEncoder',
}


# CivitAI content types Forge Neo cannot use: ComfyUI workflows (Workflows,
# ComfyWorkflows) and hypernetworks (no loader in Forge Neo). They are not offered
# in the content-type filter, and model_list_html drops them from the grid because
# an unfiltered search (no `types` param) returns every type.
HIDDEN_CONTENT_TYPES = frozenset({'Workflows', 'ComfyWorkflows', 'Hypernetwork'})


def folder_content_type(content_type):
    """The content type whose folder and settings a given type uses."""
    return CONTENT_TYPE_FOLDER_ALIASES.get(content_type, content_type)


def contenttype_folder(content_type, desc=None, custom_folder=None):
    """
    Returns the appropriate folder path for a given content type.
    Args:
        content_type (str): The type of content/model.
        desc (str, optional): Description or additional info for type-specific logic.
        custom_folder (str or Path, optional): Custom base folder to use instead of defaults.
    Returns:
        Path: The resolved folder path for the content type, or None if not found.
    """
    content_type = folder_content_type(content_type)                            # UNet -> Checkpoint, LLM -> TextEncoder, ...
    desc_upper  = (desc or 'PLACEHOLDER').upper()                               # Uppercase description for type checks
    main_models = Path(custom_folder) if custom_folder else Path(models_path)   # Main models folder path
    main_data   = Path(custom_folder) if custom_folder else Path(data_path)     # Main data folder path (WebUI root)
    ext_dir     = Path(extensions_dir)                                          # Extensions directory path

    def resolve_path(attr, fallback):
        # Returns a Path from cmd_opts if set, otherwise fallback.
        # Forge Neo's directory args (--ckpt-dirs, --lora-dirs, --text-encoder-dirs)
        # use argparse action="append", so they arrive as lists rather than strings.
        # Take the first entry — Path() raises TypeError when handed a list.
        # Their default is [], which is falsy, so unset args still hit the fallback.
        value = getattr(cmd_opts, attr, None)
        if value and not custom_folder:
            if isinstance(value, (list, tuple)):
                value = value[0] if value else None
            if value:
                return Path(value)
        return fallback

    # Mapping for content types
    content_type_map = {
        'modelFolder': lambda: main_models,
        'Checkpoint': lambda: resolve_path('ckpt_dir', resolve_path('ckpt_dirs', main_models / 'Stable-diffusion')),
        'TextualInversion': lambda: resolve_path('embeddings_dir', _resolve_embeddings_folder(main_models, main_data)),
        'AestheticGradient': lambda: (Path(custom_folder) if custom_folder else ext_dir / 'stable-diffusion-webui-aesthetic-gradients') / 'aesthetic_embeddings',
        'LORA': lambda: resolve_path('lora_dirs', resolve_path('lora_dir', main_models / 'Lora')),
        'LoCon': lambda: resolve_path('lora_dirs', resolve_path('lora_dir', main_models / 'Lora')), # 💩
        'DoRA': lambda: resolve_path('lora_dirs', resolve_path('lora_dir', main_models / 'Lora')),  # 💩
        'VAE': lambda: resolve_path('vae_dirs', resolve_path('vae_dir', main_models / 'VAE')),
        # Forge Neo only has the plural --text-encoder-dirs flag (no singular form).
        'TextEncoder': lambda: resolve_path('text_encoder_dirs', main_models / 'text_encoder'),
        # Built-in IP-Adapter loads its image encoders from <preprocessor dir>/clip_vision.
        'CLIPVision': lambda: resolve_path('controlnet_preprocessor_models_dir', main_models / 'ControlNetPreprocessor') / 'clip_vision',
        'Controlnet': lambda: resolve_path('controlnet_dir', main_models / 'ControlNet'),
        'Poses': lambda: main_models / 'Poses',
        'MotionModule': lambda: ext_dir / 'sd-webui-animatediff' / 'model',
        'Workflows': lambda: main_models / 'Workflows',
        'Detection': lambda: main_models / 'adetailer',
        'Other': lambda: main_models / 'adetailer' if 'ADETAILER' in desc_upper else main_models / 'Other',
        'Wildcards': lambda: ext_dir / 'sd-dynamic-prompts' / 'wildcards',
        'Upscaler': lambda: _resolve_upscaler_folder(desc_upper, main_models, resolve_path)
    }

    def _resolve_embeddings_folder(main_models, main_data):
        """Detect embeddings folder: new Neo puts it inside models/, old Forge at webui root.
        If both exist with content, prefer new layout (models/embeddings) and warn the user."""
        new_path = main_models / 'embeddings'   # Forge Neo (new): models/embeddings
        old_path = main_data / 'embeddings'     # Forge classic / old: <webui_root>/embeddings
        new_exists = new_path.exists()
        old_exists = old_path.exists()
        if new_exists and old_exists:
            new_has_files = any(new_path.iterdir())
            old_has_files = any(old_path.iterdir())
            if new_has_files and old_has_files:
                debug_print(
                    f"[Embeddings] Both '{new_path}' and '{old_path}' exist and have files. "
                    f"Using '{new_path}' (Forge Neo layout). "
                    f"Consider moving files from '{old_path}' to '{new_path}'."
                )
            return new_path  # always prefer new layout when both exist
        if new_exists:
            return new_path
        if old_exists:
            return old_path
        return new_path  # default to new layout when neither exists yet

    def _resolve_upscaler_folder(desc, main_models, resolve_path):
        """Detect upscaler folder: new Neo consolidates everything under ESRGAN/.
        Falls back to ESRGAN/ when the specific subfolder doesn't exist on disk."""
        esrgan = resolve_path('esrgan_models_path', main_models / 'ESRGAN')
        if 'SWINIR' in desc:
            specific = resolve_path('swinir_models_path', main_models / 'SwinIR')
            return specific if specific.exists() else esrgan
        if 'REALESRGAN' in desc:
            specific = resolve_path('realesrgan_models_path', main_models / 'RealESRGAN')
            return specific if specific.exists() else esrgan
        if 'GFPGAN' in desc:
            specific = resolve_path('gfpgan_models_path', main_models / 'GFPGAN')
            return specific if specific.exists() else esrgan
        if 'BSRGAN' in desc:
            specific = resolve_path('bsrgan_models_path', main_models / 'BSRGAN')
            return specific if specific.exists() else esrgan
        return esrgan

    # Get the folder resolver function for the content type
    folder_resolver = content_type_map.get(content_type)
    if folder_resolver:
        try:
            result = folder_resolver()
            if result is None:
                debug_print(f"Warning: Folder resolver returned None for content_type '{content_type}'")
                return None
            return result
        except Exception as e:
            debug_print(f"Error resolving folder for content_type '{content_type}': {e}")
            return None

    debug_print(f"Warning: Unknown content_type '{content_type}', no folder mapping found")
    return None


# cmd_opts attributes that can hold several directories for one content type.
# Forge Neo declares --ckpt-dirs / --lora-dirs / --vae-dirs with argparse
# action="append" (modules/cmd_args.py) and scans all of them alongside the
# singular flag: sd_forge_lora/networks.py walks [lora_dir, *lora_dirs].
#   (content type): (singular cmd_opts attr or None, plural cmd_opts attr)
_MULTI_DIR_CONTENT_TYPES = {
    'Checkpoint': ('ckpt_dir', 'ckpt_dirs'),
    'LORA':       ('lora_dir', 'lora_dirs'),
    'LoCon':      ('lora_dir', 'lora_dirs'),
    'DoRA':       ('lora_dir', 'lora_dirs'),
    'VAE':        ('vae_dir', 'vae_dirs'),
    'TextEncoder': (None, 'text_encoder_dirs'),
}


def contenttype_folders(content_type, desc=None, custom_folder=None):
    """Every on-disk folder configured for a content type, primary destination first.

    contenttype_folder() answers "where does a new download go" and so must return a
    single path. Anything that READS the library — installed detection, the model-tree
    walks, organization, the Local Models tab — needs the full set instead: a user who
    launches Forge Neo with --lora-dirs "G:\\LORAS" keeps LoRAs there AND in the default
    models/Lora, and Forge itself lists both. Resolving only the primary would make
    every model in the other folders look uninstalled.

    Returns a list of Paths with duplicates removed, order preserved. For content types
    without multi-directory support this is just [contenttype_folder(...)].
    """
    folders = []

    def _add(value):
        if not value:
            return
        path = Path(value)
        if path not in folders:
            folders.append(path)

    _add(contenttype_folder(content_type, desc, custom_folder))

    # A custom folder is an explicit override; do not widen it with cmd_opts paths.
    if custom_folder:
        return folders

    single_attr, plural_attr = _MULTI_DIR_CONTENT_TYPES.get(folder_content_type(content_type), (None, None))
    if single_attr:
        _add(getattr(cmd_opts, single_attr, None))
    if plural_attr:
        extra = getattr(cmd_opts, plural_attr, None) or []
        if isinstance(extra, (str, Path)):
            extra = [extra]
        for value in extra:
            _add(value)

    return folders


def update_mode_page_html(content_type_filter, base_filter, tile_count, current_page):
    """Render the update-mode card grid from gl.update_items (no API call)."""

    def _fam_matches(fam, bf_lower):
        if fam is None:
            return False
        fam_l = fam.lower()
        return any(fam_l in b or b in fam_l for b in bf_lower)

    def _type_short(model_type):
        _map = {
            'Checkpoint': 'CKPT', 'LORA': 'LORA', 'LoCon': 'LORA', 'DoRA': 'LORA',
            'TextualInversion': 'TI', 'Controlnet': 'CTRL', 'VAE': 'VAE',
            'Upscaler': 'UPSCL', 'Wildcards': 'WILD', 'Workflows': 'WFLOW',
            'UNet': 'UNET', 'TextEncoder': 'TE', 'CLIP': 'CLIP', 'LLM': 'LLM',
            'VisionLanguage': 'VLM', 'CLIPVision': 'CLIPV',
        }
        return _map.get(model_type, (model_type or 'UNK')[:4].upper())

    items = list(gl.update_items)

    if not items:
        return ('<div style="font-size:24px;text-align:center;margin:50px">'
                'No updates found.</div>', 1, 1, False, False)

    # Content-type filter
    if content_type_filter:
        ct_list = expand_content_type_filter(content_type_filter)
        if ct_list:
            items = [i for i in items if i['model_type'] in ct_list]

    # Base-model / family filter
    if base_filter:
        bf_list = base_filter if isinstance(base_filter, list) else [base_filter]
        if bf_list:
            bf_lower = [b.lower() for b in bf_list]
            items = [i for i in items if _fam_matches(i.get('family'), bf_lower)]

    if not items:
        return ('<div style="font-size:24px;text-align:center;margin:50px">'
                'No updates match the current filters.</div>', 1, 1, False, False)

    # Pagination
    tile_count = int(tile_count or 27)
    total = len(items)
    total_pages = max(1, (total + tile_count - 1) // tile_count)
    current_page = max(1, min(int(current_page or 1), total_pages))
    page_items = items[(current_page - 1) * tile_count: current_page * tile_count]

    cards_html = []
    for item in page_items:
        model_id  = item['model_id']
        model_name = item['model_name']
        model_type = item['model_type']
        family     = item.get('family') or ''
        inst_ver   = item.get('installed_ver', '?')
        new_ver    = item.get('latest_ver', '?')
        preview_url = item.get('preview_url') or ''
        inst_ver_id = item.get('installed_ver_id')
        latest_ver_id = item.get('latest_ver_id')
        available_versions = item.get('available_versions', [])

        type_badge  = _type_short(model_type)
        fam_up      = family.upper()
        fam_slug    = family.lower().replace(' ', '-') if family else ''

        thumb_html = (
            f'<img src="{preview_url}" loading="lazy" onerror="this.style.display=\'none\'">'
            if preview_url
            else '<div class="update-card-no-thumb">🖼</div>'
        )
        family_badge_html = (
            f'<span class="update-badge update-badge-family {fam_slug}">{fam_up}</span>'
            if family else ''
        )
        type_badge_html = f'<span class="update-badge update-badge-type">{type_badge}</span>'
        js_update = f"updateSingleModel('{model_id}','{fam_up}')"
        chk_id    = f"upchk-{model_id}-{fam_up}"
        model_str = f"{model_name} ({model_id})"

        # Build version checkbox list (revamp: user-selectable versions)
        ver_options = []
        for ver in available_versions:
            ver_id = ver.get('id')
            ver_name = ver.get('name', '?')
            is_checked = 'checked' if ver_id == latest_ver_id else ''
            badge_html = ''
            if ver_id == inst_ver_id:
                badge_html = '<span class="ver-badge installed">installed</span>'
            elif ver_id == latest_ver_id:
                badge_html = '<span class="ver-badge latest">latest</span>'
            ver_options.append(
                f'<label class="ver-option">'
                f'<input type="checkbox" class="ver-checkbox" data-ver-id="{ver_id}" {is_checked}> '
                f'{ver_name}{badge_html}</label>'
            )
        ver_list_html = (
            '<div class="update-card-ver-list">' + ''.join(ver_options) + '</div>'
            if ver_options else ''
        )

        cards_html.append(f'''<figure class="civmodelcard update-mode-card" data-model-id="{model_id}" data-family="{fam_up}">
  <div class="civ-checkbox-container">
    <input type="checkbox" class="model-checkbox" id="{chk_id}" onchange="multi_model_select('{model_str}', '{model_type}', this.checked, this); syncUpdateBtn()">
    <label for="{chk_id}" class="custom-checkbox"><span class="checkbox-checkmark"></span></label>
  </div>
  <div class="civmodelcard-img-wrapper update-card-thumb">{thumb_html}</div>
  <figcaption class="update-card-caption">
    <div class="update-card-name" title="{model_name}">{model_name}</div>
    <div class="update-card-badges">{type_badge_html}{family_badge_html}</div>
    <div class="update-card-versions"><span class="ver-old">{inst_ver}</span><span class="ver-arrow"> → </span><span class="ver-new">{new_ver}</span></div>
    {ver_list_html}
    <button class="update-card-btn" onclick="{js_update}" title="Update this model">⬆</button>
  </figcaption>
</figure>''')

    html = f'<div class="civmodelcards update-mode-grid">{"".join(cards_html)}</div>'
    return (html, total_pages, current_page,
            current_page > 1, current_page < total_pages)


def model_list_html(json_data, target='', *, direct_url=False, base_filter=None):
    def filter_versions(item, hide_early_access, hide_paid, current_time):
        """Filter model versions by file presence and by the two paid-gate kinds.

        Early access and permanent paid are hidden independently: a user may accept
        a version that turns free in a few days while still wanting the
        never-free ones out of the grid.
        """
        versions = []
        for version in item.get('modelVersions', []):
            if not version.get('files'):
                continue
            kind = get_access_kind(version)
            if hide_early_access and kind == ACCESS_EARLY:
                continue
            if hide_paid and kind == ACCESS_PAID:
                continue
            versions.append(version)
        return versions

    def collect_existing_files(model_folders):
        """Collect installed file names, SHA256 hashes AND cached modelVersionIds from
        the model folders. The version id is a second identity signal (aligned with
        version_match / _resolve_versions_to_download): when a sidecar lacks a sha256
        (or the file was renamed), matching by the cached modelVersionId still detects
        the installed version so the card border isn't lost.

        Also returns path lookups so the card renderer can read the on-disk .json
        sidecar (e.g. for manual LoRA category overrides)."""
        files_set = set()
        sha256_set = set()
        version_ids_set = set()
        file_to_path = {}
        sha256_to_path = {}
        version_id_to_path = {}
        model_extensions = {'.safetensors', '.ckpt', '.pt', '.pth', '.bin', '.gguf'}
        for folder in model_folders:
            if folder is None:
                continue
            for root, _, files in os.walk(folder, followlinks=True):
                for file in files:
                    file_lower = file.lower()
                    files_set.add(file_lower)
                    full_path = os.path.join(root, file)
                    if os.path.splitext(file_lower)[1] in model_extensions:
                        file_to_path[file_lower] = full_path
                    if file.endswith('.json'):
                        json_data = safe_json_load(full_path)
                        if json_data and isinstance(json_data, dict):
                            sha256 = normalize_sha256(json_data.get('sha256'))
                            if sha256:
                                sha256_set.add(sha256)
                                # The .json sidecar belongs to a model file with the same stem.
                                # Store the model path if it exists; otherwise the json path.
                                model_path = file_to_path.get(file_lower[:-5] + '.safetensors') \
                                    or file_to_path.get(file_lower[:-5] + '.ckpt') \
                                    or file_to_path.get(file_lower[:-5] + '.gguf')
                                sha256_to_path[sha256] = model_path or full_path
                            vid = json_data.get('modelVersionId')
                            if vid is not None:
                                try:
                                    vid_int = int(vid)
                                    version_ids_set.add(vid_int)
                                    version_id_to_path[vid_int] = sha256_to_path.get(sha256, full_path) if sha256 else full_path
                                except (ValueError, TypeError):
                                    pass
        return files_set, sha256_set, version_ids_set, file_to_path, sha256_to_path, version_id_to_path

    ## === ANXETY EDITs ===
    def get_model_card(item, existing_files, existing_files_sha256, existing_version_ids, playback, favorite_creators,
                       file_to_path=None, sha256_to_path=None, version_id_to_path=None):
        """Build HTML for a single model card (civmodelcard - Browser Card)"""
        model_id = item.get('id')
        model_name = item.get('name', '')
        is_nsfw = is_model_nsfw(item)
        nsfw_class = 'civcardnsfw' if is_nsfw else ''

        # Creator info for favorite/ban display
        _creator_data = item.get('creator', {}) or {}
        model_uploader_card = (_creator_data.get('username', '') or '').strip()
        fav_class = ' civcard-favorite' if model_uploader_card in favorite_creators else ''

        # Find the first installed version or fallback to the first version.
        # Identity (cached version id / SHA256) wins over the file name: creators
        # often re-upload a fixed version under the SAME file name, and a name
        # match would then wrongly mark the new version as the installed one.
        display_version = _find_installed_version(
            item.get('modelVersions', []), existing_files, existing_files_sha256, existing_version_ids)

        # Fallback to first version if no installed version found
        if not display_version and item['modelVersions']:
            display_version = item['modelVersions'][0]

        base_model = display_version.get('baseModel', 'Not Found') if display_version else 'Not Found'

        # Find the on-disk path for the installed version so we can read any
        # manual LoRA category override from its .json sidecar.
        installed_path = None
        if display_version:
            version_id = display_version.get('id')
            if version_id in (existing_version_ids or set()):
                installed_path = (version_id_to_path or {}).get(int(version_id))
            if not installed_path:
                for file in display_version.get('files', []):
                    file_sha256 = normalize_sha256(file.get('hashes', {}).get('SHA256', ''))
                    if file_sha256 and file_sha256 in (existing_files_sha256 or set()):
                        installed_path = (sha256_to_path or {}).get(file_sha256)
                        break
                    file_name = file.get('name', '').lower()
                    if file_name in (existing_files or set()):
                        installed_path = (file_to_path or {}).get(file_name)
                        break

        if display_version and 'publishedAt' in display_version:
            published_at = display_version.get('publishedAt')
            if published_at:
                date = published_at.split('T')[0]
            else:
                date = 'Not Found'
        else:
            date = 'Not Found'

        access_kind = get_access_kind(display_version) if display_version else ACCESS_FREE
        # State marker on the <figure>. It carries no styling of its own anymore
        # (the badge does the signalling); kept as a stable hook for user CSS and
        # for querying gated cards from JS. `.access-gated` matches both kinds.
        access_class = {
            ACCESS_EARLY: 'access-gated early-access',
            ACCESS_PAID: 'access-gated paid-access',
        }.get(access_kind, '')

        # Status badges: New / Updated + base model abbreviation (optional setting)
        show_status_badges = getattr(opts, 'show_civitai_status_badges', True)
        if show_status_badges:
            base_model_short = get_base_model_short(base_model)
            status_badge_type = get_status_badge_type(item)
        else:
            base_model_short = ''
            status_badge_type = ''

        # Image or video preview
        images = display_version.get('images', []) if display_version else []
        if images:
            media_type = images[0].get('type')
            image_url = images[0].get('url')

            # Apply resize if enabled
            resize_preview = getattr(opts, 'resize_preview_cards', True)
            resize_size = getattr(opts, 'resize_preview_size', 512)

            if resize_preview and media_type == 'image':
                # For images, modify the URL to request specific size
                image_url = re.sub(r'/width=\d+', f"/width={resize_size}", image_url)

            if media_type == 'video':
                if resize_preview:
                    # For videos, replace or add width parameter
                    if '/width=' in image_url:
                        image_url = re.sub(r'/width=\d+', f"/width={resize_size}", image_url)
                    else:
                        image_url = image_url.replace('transcode=true,', f"transcode=true,width={resize_size},")
                else:
                    image_url = image_url.replace('width=', 'transcode=true,width=')
                imgtag = f'<video class="video-bg" loop muted playsinline><source src="{image_url}" type="video/mp4"></video>'
            else:
                imgtag = f'<img src="{image_url}"></img>'
        else:
            # Try PNG first, then fallback to JPEG if PNG does not exist
            imgtag = f'<img src="{gl.FILE_ROUTE}html/card-no-preview.png" onerror="this.onerror=null;this.src=\'{gl.FILE_ROUTE}html/card-no-preview.jpg\';"></img>'

        # Install status - check if model is installed and whether it's outdated.
        # Strategy (unified with version_match): group by the reliable `baseModel`
        # field and use the array index (0 = newest) instead of fragile version-name
        # parsing. Semantic name comparison is used only as a tie-breaker when BOTH
        # the installed and the newest names carry clean numeric versions (e.g. v1.0
        # vs v2.0); free-text names ("Pearl", "Last", "Nu") fall back to array index.
        installstatus = ''
        installed_file_sha256 = None  # Track SHA256 of installed file for delete functionality
        installed_versions_count = 0
        model_versions = item.get('modelVersions', [])
        if model_versions:
            precise_check = getattr(opts, 'precise_version_check', True)

            installed_entries = []     # (idx, baseModel, version_name)
            installed_basemodels = []  # ordered unique baseModels installed
            installed_versions_found = set()

            # --- Collect installation info ---
            # Identity first, file name only as a fallback (see installed_version_flags):
            # a same-named re-upload must not count as installed.
            installed_flags = installed_version_flags(
                model_versions, existing_files, existing_files_sha256, existing_version_ids)
            for idx, version in enumerate(model_versions):
                version_name = version.get('name', '')
                version_installed = installed_flags[idx]
                if version_installed and not installed_file_sha256:
                    # Store SHA256 of the installed version's file (for delete button):
                    # the file whose hash is on disk, else the version's first file.
                    _shas = [normalize_sha256(f.get('hashes', {}).get('SHA256', ''))
                             for f in version.get('files', [])]
                    installed_file_sha256 = next(
                        (s for s in _shas if s and s in existing_files_sha256),
                        _shas[0] if _shas else None)
                if version_installed:
                    bm = (version.get('baseModel') or '').strip()
                    installed_entries.append((idx, bm, version_name))
                    installed_versions_found.add(version_name)
                    if bm not in installed_basemodels:
                        installed_basemodels.append(bm)

            installed_versions_count = len(installed_versions_found)

            if installed_entries:
                installstatus = install_status(model_versions, installed_flags,
                                               base_filter=base_filter, precise_check=precise_check)

            # Multi-family badge: when versions of multiple distinct baseModels are
            # installed on the same model (e.g. Pony AND Illustrious), show all
            # abbreviations: "PONY · IL"
            if show_status_badges and len(installed_basemodels) > 1:
                shorts = []
                seen_shorts = set()
                for bm in installed_basemodels:
                    short = get_base_model_short(bm)
                    if short and short not in seen_shorts:
                        shorts.append(short)
                        seen_shorts.add(short)
                if len(shorts) > 1:
                    base_model_short = ' · '.join(shorts)

        # Model name for JS and HTML
        model_name_js = model_name.replace("'", "\\'")
        model_string = escape(f"{model_name_js} ({model_id})")
        display_name = escape(model_name[:35] + '...' if len(model_name) > 35 else model_name)
        full_name = escape(model_name)

        ## Badges
        # Base model suffix for type badge (e.g. "| IL")
        bm_suffix = (
            f' <span class="base-model-sep">|</span>'
            f' <span class="base-model-short">{base_model_short}</span>'
        ) if base_model_short else ''

        # Model Type Badge ( + base model abbreviation)
        model_type_badge = f'<div class="model-type-badge {item["type"].lower()}">{get_display_type(item["type"])}{bm_suffix}</div>'

        # Access Badge — a standalone labelled pill next to the type badge. The two
        # gated kinds get different pills because they mean different things to the
        # user: aqua "Early Access" turns free on its own, gold "Paid" never does.
        if access_kind == ACCESS_EARLY:
            access_badge = (
                '<div class="early-access-badge" title="Early Access — costs Buzz now, free once the window ends">'
                '<svg class="early-access-icon" viewBox="0 0 24 24" xmlns="http://www.w3.org/2000/svg" fill="currentColor">'
                '<path d="M13 2L3 14h9l-1 8 10-12h-8z"/>'
                '</svg>'
                'Early Access'
                '</div>'
            )
        elif access_kind == ACCESS_PAID:
            access_badge = (
                '<div class="paid-badge" title="Paid — permanent purchase with Buzz, it never becomes free">'
                '<svg class="paid-badge-icon" viewBox="0 0 24 24" xmlns="http://www.w3.org/2000/svg" fill="currentColor">'
                '<path d="M12 2a10 10 0 1 0 0 20 10 10 0 0 0 0-20zm1 15.5v1.2h-2v-1.2c-1.6-.2-2.8-1.1-3-2.6h1.9c.1.7.8 1.2 2.1 1.2 1.2 0 1.9-.5 1.9-1.2 0-.7-.5-1-2.2-1.4-2.1-.5-3.4-1.2-3.4-2.9 0-1.4 1.1-2.4 2.7-2.7V6.3h2v1.6c1.6.3 2.5 1.3 2.6 2.6h-1.9c-.1-.7-.6-1.2-1.7-1.2s-1.7.5-1.7 1.1c0 .6.5.9 2.2 1.3 2.1.5 3.4 1.2 3.4 3 0 1.5-1.1 2.5-2.9 2.8z"/>'
                '</svg>'
                'Paid'
                '</div>'
            )
        else:
            access_badge = ''

        # Versions Badge — the page holds more than one downloadable version inside
        # the active base-model filter. Download only takes the selected one, so say
        # so on the card. Browser grid only; the list is already access-filtered.
        versions_badge = ''
        if target != 'local' and getattr(opts, 'civitai_neo_show_versions_badge', True):
            in_filter, other_bases = count_page_versions(item.get('modelVersions'), base_filter)
            if in_filter > 1:
                tip = f'{in_filter} downloadable versions on this page'
                if other_bases:
                    tip += f' (+{other_bases} in other base models)'
                versions_badge = (
                    f'<div class="versions-badge" title="{tip}">{in_filter} versions</div>'
                )

        # Status Badge (New / Updated)
        if status_badge_type:
            status_badge = f'<div class="status-badge {status_badge_type}">{status_badge_type.capitalize()}</div>'
        else:
            status_badge = ''

        # NSFW Badge - only show for nsfw cards and if setting is enabled
        show_nsfw_badge = getattr(opts, 'show_nsfw_badge', True)
        if is_nsfw and show_nsfw_badge:
            nsfw_badge = (
                '<div class="nsfw-badge">'
                '<svg class="nsfw-badge-icon" viewBox="0 0 20 20" xmlns="http://www.w3.org/2000/svg" fill="currentColor">'
                '<circle cx="10" cy="10" r="10"/>'
                '<text x="10" y="11" font-size="12" text-anchor="middle" dominant-baseline="middle" font-family="Arial" font-weight="bold" fill="#fff">!</text>'
                '</svg>'
                'NSFW'
                '</div>'
            )
        else:
            nsfw_badge = ''

        # Source Badge — CivitAI, CivArchive, etc.  Hidden for legacy CivitAI data.
        browser_source = item.get('browserSource') or 'civitai'
        if browser_source and browser_source != 'civitai':
            source_badge = f'<div class="source-badge source-{browser_source.lower()}">{escape(browser_source)}</div>'
        else:
            source_badge = ''

        # LoRA category badge: only a category the user actually confirmed is
        # shown. The heuristic is deliberately NOT used as a fallback here — the
        # same policy build_native_card_badge_map documents, so an unconfirmed
        # guess never appears on every card in the grid. ('None' is the user
        # opting out, so it is blank too.)
        lora_category_badge = ''
        if item.get('type') in ('LORA', 'LoCon', 'DoRA'):
            category = None
            if installed_path:
                category = _file.get_lora_category_from_sidecar(installed_path)
            if category and str(category).strip().lower() in ('auto', 'none'):
                category = None
            if category:
                lora_category_badge = (
                    f'<div class="lora-category-badge {category.lower()}">{category}</div>'
                )

        # Card click handler. For the local-models browser (target='local') the card
        # routes selection to the local hidden textbox via select_model's targetPrefix.
        if target:
            select_onclick = f"select_model('{model_string}', event, false, null, false, '{target}')"
        else:
            select_onclick = f"select_model('{model_string}', event)"

        # ModelCard HTML (Header)
        card_html = (
            f'<figure class="civmodelcard {nsfw_class} {access_class} {installstatus}{fav_class}" '
            f'base-model="{base_model}" date="{date}" data-model-id="{model_id}" data-creator="{escape(model_uploader_card)}" '
            f'onclick="{select_onclick}">'
            f'<div class="card-header">'
            f'<div class="badges-container">{model_type_badge}{access_badge}{versions_badge}{status_badge}{nsfw_badge}{source_badge}</div>'
        )

        # Marker for Local Models checkboxes so JS can detect them without relying
        # solely on DOM ancestry (Gradio 4 may wrap HTML content in ways that break
        # el.closest('#local_list_html')).
        local_checkbox_attr = ' data-local="true"' if target == 'local' else ''

        # The Browser grid (#list_html) and the Local grid (#local_list_html) are BOTH
        # mounted at once — a Gradio tab only hides its content, it never unmounts it.
        # Keying the checkbox id on model_string alone therefore produced two elements
        # with the SAME id whenever a model appeared in both grids, and per HTML
        # semantics <label for> always activates the FIRST match in document order. The
        # Local card's label then toggled the Browser card's hidden input: the visible
        # checkbox never checked, while multi_model_select fired with isLocal=false.
        # Scoping the id per grid keeps every checkbox addressable by its own label.
        checkbox_scope = target or 'browser'
        checkbox_id = f'checkbox-{checkbox_scope}-{model_string}'

        # Show delete button for up-to-date installed models;
        # For outdated: both delete (hidden below tile size 11) + checkbox stacked
        # For non-installed: checkbox only
        if installstatus == 'civmodelcardinstalled':
            sha256_attr = f'data-sha256="{installed_file_sha256}"' if installed_file_sha256 else ''
            card_html += (
                f'<div class="delete-button-container">'
                f'<button class="delete-model-btn" {sha256_attr} data-model-name="{model_name_js}" data-installed-count="{installed_versions_count}" '
                f'onclick="deleteInstalledModel(event, \'{model_string}\', \'{installed_file_sha256 or ""}\', {installed_versions_count})" title="Delete model">'
                f'<svg viewBox="0 0 24 24" xmlns="http://www.w3.org/2000/svg" fill="currentColor">'
                f'<path d="M6 19c0 1.1.9 2 2 2h8c1.1 0 2-.9 2-2V7H6v12zM19 4h-3.5l-1-1h-5l-1 1H5v2h14V4z"/>'
                f'</svg>'
                f'</button>'
                f'</div>'
            )
        elif installstatus == 'civmodelcardoutdated':
            # Both delete (hides at tile < 11) + checkbox for batch update selection
            sha256_attr = f'data-sha256="{installed_file_sha256}"' if installed_file_sha256 else ''
            card_html += (
                f'<div class="outdated-card-actions">'
                f'<button class="delete-model-btn" {sha256_attr} data-model-name="{model_name_js}" data-installed-count="{installed_versions_count}" '
                f'onclick="deleteInstalledModel(event, \'{model_string}\', \'{installed_file_sha256 or ""}\', {installed_versions_count})" title="Delete model">'
                f'<svg viewBox="0 0 24 24" xmlns="http://www.w3.org/2000/svg" fill="currentColor">'
                f'<path d="M6 19c0 1.1.9 2 2 2h8c1.1 0 2-.9 2-2V7H6v12zM19 4h-3.5l-1-1h-5l-1 1H5v2h14V4z"/>'
                f'</svg>'
                f'</button>'
                f'<div class="civ-checkbox-container">'
                f'<input type="checkbox" class="model-checkbox"{local_checkbox_attr} id="{checkbox_id}" '
                f'onchange="multi_model_select(\'{model_string}\', \'{item["type"]}\', this.checked, this)">'
                f'<label for="{checkbox_id}" class="custom-checkbox">'
                f'<span class="checkbox-checkmark"></span>'
                f'</label>'
                f'</div>'
                f'</div>'
            )
        else:
            # Non-installed: checkbox for batch download
            card_html += (
                f'<div class="civ-checkbox-container">'
                f'<input type="checkbox" class="model-checkbox"{local_checkbox_attr} id="{checkbox_id}" '
                f'onchange="multi_model_select(\'{model_string}\', \'{item["type"]}\', this.checked, this)">'
                f'<label for="{checkbox_id}" class="custom-checkbox">'
                f'<span class="checkbox-checkmark"></span>'
                f'</label>'
                f'</div>'
            )

        # ModelCard HTML (Footer)
        lora_category_ribbon = (
            f'<div class="lora-category-ribbon">{lora_category_badge}</div>'
            if lora_category_badge else ''
        )
        card_html += (
            f'</div>'
            f'{lora_category_ribbon}'
            f'{imgtag}'
            f'<figcaption title="{full_name}">{display_name}</figcaption></figure>'
        )
        return card_html, date

    # Main function logic
    video_playback = getattr(opts, 'video_playback', True)
    playback = 'autoplay loop' if video_playback else ''
    hide_early_access = not direct_url and getattr(opts, 'hide_early_access', True)
    hide_paid_models = not direct_url and getattr(opts, 'hide_paid_models', False)
    current_time = datetime.now(timezone.utc)

    # Filter model versions and items
    filtered_items = []
    for item in json_data.get('items', []):
        if item.get('type') in HIDDEN_CONTENT_TYPES:
            continue
        versions = filter_versions(item, hide_early_access, hide_paid_models, current_time)
        if versions:
            item['modelVersions'] = versions
            filtered_items.append(item)
    json_data['items'] = filtered_items

    if not filtered_items:
        print('[Browser] No models to display: empty API result or no versions with files after access filters.')
        return api_error_msg('no_results')

    # Collect model folders
    model_folders = set()
    for item in json_data['items']:
        folder = contenttype_folder(item['type'], item['description'])
        if folder is not None:
            model_folders.add(str(folder))
    existing_files, existing_files_sha256, existing_version_ids, file_to_path, sha256_to_path, version_id_to_path = collect_existing_files(model_folders)

    # Build HTML
    direct_attr = ' data-direct-url="true"' if direct_url else ''
    HTML = f'<div class="column civmodellist"{direct_attr}>'
    # The Browser's "sort by date" toggle (gl.sortNewest) groups cards into dated
    # sections. The Local Models grid renders in its own order (set by render_local_browser's
    # Sort by:), so it deliberately ignores gl.sortNewest — keeping the two tabs isolated.
    group_by_date = gl.sortNewest and target != 'local'
    sorted_models = {} if group_by_date else None
    favorite_creators = set(_file.FavoriteCreators.get_as_list())

    for item in json_data['items']:
        model_card, date = get_model_card(
            item, existing_files, existing_files_sha256, existing_version_ids,
            playback, favorite_creators,
            file_to_path=file_to_path, sha256_to_path=sha256_to_path, version_id_to_path=version_id_to_path
        )
        if group_by_date:
            if date not in sorted_models:
                sorted_models[date] = []
            sorted_models[date].append(model_card)
        else:
            HTML += model_card

    if group_by_date:
        HTML += '<div class="date-sections-container">'
        for date, cards in sorted(sorted_models.items(), reverse=True):
            if not cards:
                continue

            if date == 'Not Found':
                formatted_date = 'Unknown Date'
            else:
                try:
                    date_obj = datetime.strptime(date, '%Y-%m-%d')
                    formatted_date = date_obj.strftime('%B %d, %Y')
                except:
                    formatted_date = date  # Fallback to original format

            # Add card counter (only show if more than 1 card)
            card_count = len(cards)
            counter_html = f' <span class="card-counter">{card_count}</span>' if card_count > 1 else ''
            HTML += (
                f'<div class="date-section">'
                f'<h4>{formatted_date}{counter_html}</h4>'
                '<div class="card-row">'
            )
            for card in cards:
                HTML += card
            HTML += '</div></div>'
        HTML += '</div>'
    HTML += '</div>'

    return HTML

def _search_by_sha256(sha256_hash):
    """Search for a model by SHA256 hash"""
    # Normalize and validate hash format
    normalized_hash = normalize_sha256(sha256_hash)
    if not normalized_hash or not re.match(r'^[A-F0-9]{64}$', normalized_hash):
        return 'invalid_hash'

    # Search for model version by hash across both civitai.com and civitai.red
    headers = get_headers()
    proxies, ssl = get_proxies()

    candidates = []
    domains = ['https://civitai.com', 'https://civitai.red']
    try:
        for domain in domains:
            api_url = f"{domain}/api/v1/model-versions/by-hash/{normalized_hash}"
            try:
                response = requests.get(api_url, headers=headers, timeout=(60, 30), proxies=proxies, verify=ssl)
            except requests.exceptions.RequestException:
                continue

            if response.status_code == 200:
                data = response.json()
                if not data or 'error' in data:
                    continue

                # Validate returned version contains file with matching SHA
                files = data.get('files', []) or []
                for f in files:
                    file_sha = (f.get('hashes', {}) or {}).get('SHA256', '')
                    if file_sha and file_sha.strip().upper() == normalized_hash:
                        candidates.append({
                            'domain': domain,
                            'modelId': data.get('modelId'),
                            'versionId': data.get('id'),
                            'version_name': data.get('name'),
                            'file_name': f.get('name'),
                            'downloadUrl': f.get('downloadUrl') or data.get('downloadUrl')
                        })
                        break
            elif response.status_code == 404:
                continue
            elif response.status_code == 503:
                return 'offline'

    except Exception:
        return 'error'

    # Interpret results
    if not candidates:
        return 'sha256_not_found'
    if len(candidates) == 1:
        candidate = candidates[0]
        model_id = candidate.get('modelId')
        if not model_id:
            return 'not_found'
        model_url = f"https://{get_civitai_domain()}/api/v1/models/{model_id}"
        try:
            model_response = requests.get(model_url, headers=headers, timeout=(60, 30), proxies=proxies, verify=ssl)
            if model_response.status_code == 200:
                model_data = model_response.json()
                return {
                    'items': [model_data],
                    'metadata': {
                        'totalItems': 1,
                        'currentPage': 1,
                        'pageSize': 1,
                        'totalPages': 1
                    }
                }
            else:
                return 'not_found'
        except requests.exceptions.RequestException:
            return 'error'

    # Multiple candidates -> return list for disambiguation
    return {'ambiguous': candidates}

def create_api_url(content_type=None, sort_type=None, period_type=None, use_search_term=None, base_filter=None, only_liked=None, tile_count=None, search_term=None, nsfw=None, exact_search=None, isNext=None):
    base_url = f'https://{get_civitai_domain()}/api/v1/models'
    version_url = f'https://{get_civitai_domain()}/api/v1/model-versions'

    if isNext != None:
        api_url = gl.json_data['metadata']['nextPage' if isNext else 'prevPage']
        debug_print(api_url)
        return api_url

    params = {'limit': tile_count, 'sort': sort_type, 'period': period_type.replace(' ', '') if period_type else None}

    if content_type:
        params['types'] = expand_content_type_filter(content_type)

    ## === ANXETY EDITs ===
    if use_search_term != 'None' and search_term:
        search_term = search_term.replace('\\', '\\\\').lower()

        # Apply exact search logic - wrap search term in quotes if exact_search is True
        if exact_search and use_search_term in ['Model name', 'User name', 'Tag']:
            # Only wrap in quotes if not already wrapped and contains spaces
            if not (search_term.startswith('"') and search_term.endswith('"')) and ' ' in search_term:
                search_term = f'"{search_term}"'

        if 'civitai.com' in search_term or 'civitai.red' in search_term:
            if '/api/download/models' in search_term:
                # Extract version ID from download URL
                version_match = re.search(r'models/(\d+)', search_term)
                if version_match:
                    version_id = version_match.group(1)
                    # Make API request to get model version information
                    version_api_url = f"https://{get_civitai_domain()}/api/v1/model-versions/{version_id}"
                    version_data = request_civit_api(version_api_url, skip_error_check=True)

                    if isinstance(version_data, dict) and 'modelId' in version_data:
                        model_id = version_data['modelId']
                        params = {'ids': str(model_id)}
            else:
                model_match = re.search(r'models/(\d+)', search_term)
                if model_match:
                    model_number = model_match.group(1)
                    params = {'ids': model_number}
        elif use_search_term == 'SHA256':
            # SHA256 search is handled separately in initial_model_page
            pass
        else:
            key_map = {'User name': 'username', 'Tag': 'tag'}
            search_key = key_map.get(use_search_term, 'query')
            params[search_key] = search_term

    if base_filter:
        params['baseModels'] = base_filter

    if only_liked:
        params['favorites'] = 'true'

    params['nsfw'] = 'true' if nsfw else 'false'

    query_parts = []
    for key, value in params.items():
        if isinstance(value, list):
            for item in value:
                query_parts.append((key, item))
        else:
            query_parts.append((key, value))

    query_string = urllib.parse.urlencode(query_parts, doseq=True, quote_via=urllib.parse.quote)
    api_url = f"{base_url}?{query_string}"

    debug_print(api_url)
    return api_url


## === ANXETY EDITs ===
def initial_model_page(content_type=None, sort_type=None, period_type=None, use_search_term=None, search_term=None, current_page=None, base_filter=None, only_liked=None, nsfw=None, exact_search=None, tile_count=None, source='CivitAI', deleted_from_civitai=False, *, from_update_tab=False, target=''):
    source_name = _source_display_to_name(source)
    source_adapter = _get_browser_source(source_name)
    direct_url = bool(search_term and not from_update_tab and not gl.update_mode and (
        use_search_term == 'URL' or _browser_sources.is_model_url(search_term)
    ))

    debug_print(
        f"[Browser:{source_name}] initial_model_page "
        f"(page={current_page!r}, from_update_tab={from_update_tab}, target={target!r})"
    )

    current_inputs = (content_type, sort_type, period_type, use_search_term, search_term, tile_count, base_filter, nsfw, exact_search, source_name, deleted_from_civitai)
    if direct_url or current_inputs != gl.previous_inputs and gl.previous_inputs != None or not current_page:
        current_page = 1
    gl.previous_inputs = current_inputs
    gl.current_browser_source = source_name
    print(
        f"[Browser:{source_name}] request context: mode={'URL' if direct_url else use_search_term}, "
        f"content_type={content_type!r}, base_model={base_filter!r}, nsfw={nsfw!r}, "
        f"liked_only={only_liked!r}, direct_url={direct_url}"
    )

    # ── Update Mode: render from gl.update_items, no API call ──
    if gl.update_mode:
        # When triggered from outside the Update tab (e.g. pressRefresh/page slider),
        # ignore Browser-tab filters so they don't cross-filter Update Mode results.
        _ct = content_type if from_update_tab else None
        _bf = base_filter if from_update_tab else None
        html, max_page, current_page, hasPrev, hasNext = update_mode_page_html(
            _ct, _bf, tile_count, current_page)
        return (
            gr.update(choices=[], value='', interactive=True),
            gr.update(choices=[], value=''),
            gr.update(value=html),
            gr.update(interactive=hasPrev),
            gr.update(interactive=hasNext),
            gr.update(value=current_page, maximum=max(max_page, 2)),
            gr.update(interactive=False),
            gr.update(interactive=False),
            gr.update(interactive=False, visible=False if gl.isDownloading else True),
            gr.update(interactive=False, visible=False),
            gr.update(interactive=False, value=None, visible=True),
            gr.update(choices=[], value='', interactive=False),
            gr.update(choices=[], value='', interactive=False),
            gr.update(value='<div style="min-height: 0px;"></div>'),
            gr.update(value=None),
            gr.update(value=None),
            gr.update(value=None)
        )

    if not from_update_tab:
        gl.from_update_tab = False
        gl.update_mode = False

        if current_page == 1:
            # Handle SHA256 search specially
            if use_search_term == 'SHA256' and search_term and not direct_url:
                debug_print(f"Performing SHA256 search for hash: {search_term}")
                gl.json_data = _call_browser_source(
                    source_adapter,
                    'get_version_by_hash',
                    sha256=search_term,
                )
                if gl.json_data is None:
                    gl.json_data = 'sha256_not_found'
                gl.url_list = {1: f"sha256_search_{search_term.strip().upper()}" if isinstance(gl.json_data, dict) else 'error'}
            elif direct_url:
                print(f"[Browser:URL] Fetching {_safe_api_url(search_term)}; listing filters ignored.")
                try:
                    gl.json_data = _browser_sources.parse_model_url(search_term.strip())
                except Exception as exc:
                    print(f"[Browser:URL] Lookup failed with {type(exc).__name__}")
                    debug_print(traceback.format_exc())
                    gl.json_data = 'error'
                if isinstance(gl.json_data, dict):
                    print(f"[Browser:URL] Lookup returned {len(gl.json_data.get('items', []))} model(s).")
                else:
                    print(f"[Browser:URL] Lookup returned {gl.json_data}.")
                gl.url_list = {1: f"url_search_{search_term.strip()}"}
            else:
                gl.json_data = _call_browser_source(
                    source_adapter,
                    'search',
                    query=search_term or '',
                    search_type=use_search_term,
                    content_type=content_type,
                    base_filter=base_filter,
                    sort=sort_type,
                    period=period_type,
                    nsfw=nsfw,
                    exact=exact_search,
                    page=current_page,
                    page_size=tile_count,
                    only_liked=only_liked,
                    deleted_from_civitai=deleted_from_civitai,
                )
                # CivitAI adapter exposes the underlying API url so legacy pagination works.
                civitai_page_url = gl.json_data.get('metadata', {}).get('_civitaiPageUrl') if isinstance(gl.json_data, dict) else None
                gl.url_list = {1: civitai_page_url or f"browser_source://{source_name}/page/1"}
        else:
            api_url = gl.url_list.get(current_page)
            if api_url and api_url.startswith('browser_source://'):
                gl.json_data = _call_browser_source(
                    source_adapter,
                    'search',
                    query=search_term or '',
                    search_type=use_search_term,
                    content_type=content_type,
                    base_filter=base_filter,
                    sort=sort_type,
                    period=period_type,
                    nsfw=nsfw,
                    exact=exact_search,
                    page=current_page,
                    page_size=tile_count,
                    only_liked=only_liked,
                    deleted_from_civitai=deleted_from_civitai,
                    page_url=api_url,
                )
            else:
                # Fallback for legacy CivitAI urls still in gl.url_list.
                gl.json_data = request_civit_api(api_url)
    else:
        api_url = gl.url_list.get(current_page)
        gl.from_update_tab = True
        if api_url and api_url.startswith('local_only://'):
            gl.json_data = {'items': [], 'metadata': {}}
        elif api_url and api_url.startswith('browser_source://'):
            gl.json_data = _call_browser_source(
                source_adapter,
                'search',
                query=search_term or '',
                search_type=use_search_term,
                content_type=content_type,
                base_filter=base_filter,
                sort=sort_type,
                period=period_type,
                nsfw=nsfw,
                exact=exact_search,
                page=current_page,
                page_size=tile_count,
                only_liked=only_liked,
                deleted_from_civitai=deleted_from_civitai,
                page_url=api_url,
            )
        elif api_url and not api_url.startswith('sha256_search_'):
            gl.json_data = request_civit_api(api_url)

        fallback_items = getattr(gl, 'local_browser_fallback_items', [])
        if isinstance(gl.json_data, dict) and fallback_items and current_page == 1:
            existing_ids = {item.get('id') for item in gl.json_data.get('items', [])}
            merged_items = list(gl.json_data.get('items', []))
            for fallback_item in fallback_items:
                if fallback_item.get('id') not in existing_ids:
                    merged_items.append(fallback_item)
            gl.json_data['items'] = merged_items
            if 'metadata' not in gl.json_data or not isinstance(gl.json_data['metadata'], dict):
                gl.json_data['metadata'] = {}

    max_page = 1
    model_list = []
    hasPrev, hasNext = False, False

    if not isinstance(gl.json_data, dict) or 'items' not in gl.json_data or 'metadata' not in gl.json_data:
        # Defensive: SHA256 search may return {'ambiguous': ...} or an error string
        err_key = gl.json_data if not isinstance(gl.json_data, dict) else 'sha256_not_found'
        HTML = api_error_msg(err_key)
    else:
        gl.json_data = insert_metadata(current_page)

        metadata = gl.json_data['metadata']
        hasNext = metadata.get('nextPage') is not None
        hasPrev = metadata.get('prevPage') is not None

        # Check for empty results when searching by User Name
        if use_search_term == 'User name' and (not gl.json_data.get('items') or len(gl.json_data['items']) == 0):
            HTML = api_error_msg('user_not_found')
        else:
            for item in gl.json_data['items']:
                if len(item.get('modelVersions', [])) > 0:
                    model_list.append(f"{item['name']} ({item['id']})")

            # For browser-source results, derive max page from metadata; legacy path uses gl.url_list.
            if gl.url_list and any(isinstance(v, str) and v.startswith('browser_source://') for v in gl.url_list.values()):
                max_page = max(metadata.get('totalPages', 1), current_page)
            else:
                max_page = max(gl.url_list.keys())
            HTML = model_list_html(gl.json_data, target=target, direct_url=direct_url, base_filter=base_filter)

    return (
        gr.update(choices=model_list, value='', interactive=True),     # Model List
        gr.update(choices=[], value=''),                               # Version List
        gr.update(value=HTML),                                             # HTML Tiles
        gr.update(interactive=hasPrev),                                  # Prev Page Button
        gr.update(interactive=hasNext),                                  # Next Page Button
        gr.update(value=current_page, maximum=max(max_page, 2)),                 # Page Slider
        gr.update(interactive=False),                                    # Save Tags
        gr.update(interactive=False),                                    # Save Images
        gr.update(interactive=False, visible=False if gl.isDownloading else True),  # Download Button
        gr.update(interactive=False, visible=False),                     # Delete Button
        gr.update(interactive=False, value=None, visible=True),         # Install Path
        gr.update(choices=[], value='', interactive=False),            # Sub Folder List
        gr.update(choices=[], value='', interactive=False),            # File List
        gr.update(value='<div style="min-height: 0px;"></div>'),           # Preview HTML
        gr.update(value=None),                                          # Trained Tags
        gr.update(value=None),                                          # Base Model
        gr.update(value=None)                                           # Model Filename
    )

def prev_model_page(content_type, sort_type, period_type, use_search_term, search_term, current_page, base_filter, only_liked, nsfw, exact_search, tile_count, source='CivitAI', deleted_from_civitai=False):
    return next_model_page(content_type, sort_type, period_type, use_search_term, search_term, current_page, base_filter, only_liked, nsfw, exact_search, tile_count, source=source, deleted_from_civitai=deleted_from_civitai, isNext=False)

def next_model_page(content_type, sort_type, period_type, use_search_term, search_term, current_page, base_filter, only_liked, nsfw, exact_search, tile_count, source='CivitAI', deleted_from_civitai=False, *, isNext=True):
    source_name = _source_display_to_name(source)
    source_adapter = _get_browser_source(source_name)

    current_inputs = (content_type, sort_type, period_type, use_search_term, search_term, tile_count, base_filter, nsfw, exact_search, source_name, deleted_from_civitai)
    if current_inputs != gl.previous_inputs and gl.previous_inputs != None:
        return initial_model_page(content_type, sort_type, period_type, use_search_term, search_term, current_page, base_filter, only_liked, nsfw, exact_search, tile_count, source=source, deleted_from_civitai=deleted_from_civitai)

    next_page = current_page
    model_list = []
    max_page = 1
    hasPrev, hasNext = False, False

    target_page = current_page + 1 if isNext else current_page - 1
    api_url = gl.url_list.get(next_page if isNext else current_page)

    # Prefer the source adapter for all browser-source pagination.  The adapter
    # will validate any cached page_url and either reuse it or rebuild from the
    # search parameters when it doesn't match the requested target_page.
    if source_name != 'civitai' or (api_url and api_url.startswith('browser_source://')):
        gl.json_data = _call_browser_source(
            source_adapter,
            'search',
            query=search_term or '',
            search_type=use_search_term,
            content_type=content_type,
            base_filter=base_filter,
            sort=sort_type,
            period=period_type,
            nsfw=nsfw,
            exact=exact_search,
            page=target_page,
            page_size=tile_count,
            only_liked=only_liked,
            deleted_from_civitai=deleted_from_civitai,
            page_url=api_url,
        )
    else:
        # Legacy CivitAI pagination path (real CivitAI URLs still in url_list).
        api_url = create_api_url(isNext=isNext)
        gl.json_data = request_civit_api(api_url)

    if not isinstance(gl.json_data, dict):
        HTML = api_error_msg(gl.json_data)
    else:
        next_page = target_page

        gl.json_data = insert_metadata(next_page, api_url)

        metadata = gl.json_data['metadata']
        hasNext = metadata.get('nextPage') is not None
        hasPrev = metadata.get('prevPage') is not None

        # Cache the real CivitAI page URL for this page so future direct page
        # jumps can reuse it when it matches the requested page number.
        civitai_page_url = metadata.get('_civitaiPageUrl')
        if civitai_page_url:
            gl.url_list[next_page] = civitai_page_url

        for item in gl.json_data['items']:
            if len(item.get('modelVersions', [])) > 0:
                model_list.append(f"{item['name']} ({item['id']})")

        if gl.url_list and any(isinstance(v, str) and v.startswith('browser_source://') for v in gl.url_list.values()):
            max_page = max(metadata.get('totalPages', 1), next_page)
        else:
            max_page = max(gl.url_list.keys())
        HTML = model_list_html(gl.json_data, base_filter=base_filter)

    return (
        gr.update(choices=model_list, value='', interactive=True),  # Model List
        gr.update(choices=[], value=''),  # Version List
        gr.update(value=HTML),  # HTML Tiles
        gr.update(interactive=hasPrev),  # Prev Page Button
        gr.update(interactive=hasNext),  # Next Page Button
        gr.update(value=next_page, maximum=max(max_page, 2)),  # Current Page
        gr.update(interactive=False),  # Save Tags
        gr.update(interactive=False),  # Save Images
        gr.update(interactive=False, visible=False if gl.isDownloading else True),  # Download Button
        gr.update(interactive=False, visible=False),  # Delete Button
        gr.update(interactive=False, value=None),  # Install Path
        gr.update(choices=[], value='', interactive=False),  # Sub Folder List
        gr.update(choices=[], value='', interactive=False),  # File List
        gr.update(value='<div style="min-height: 0px;"></div>'),  # Preview HTML
        gr.update(value=None),  # Trained Tags
        gr.update(value=None),  # Base Model
        gr.update(value=None)  # Model Filename
    )

def insert_metadata(page_nr, api_url=None):
    metadata = gl.json_data['metadata']

    # Browser-source adapters already supply complete metadata with next/prev
    # pages. Legacy CivitAI urls need to be recorded in gl.url_list.
    if api_url and isinstance(api_url, str) and api_url.startswith('browser_source://'):
        return gl.json_data

    if not metadata.get('prevPage', None) and page_nr > 1:
        metadata['prevPage'] = gl.url_list.get((page_nr - 1))

    if gl.from_update_tab:
        if gl.url_list.get((page_nr + 1), None):
            metadata['nextPage'] = gl.url_list.get((page_nr + 1))

    elif page_nr not in gl.url_list:
        gl.url_list[page_nr] = api_url

    return gl.json_data

## === ANXETY EDITs ===
def _match_installed_versions_from_paths(file_paths, version_files, installed_versions):
    """Mark installed versions by inspecting only the known installed file paths.

    Cheap alternative to walking (and json.load-ing) the whole content-type tree:
    for each known file, match its name against the version filenames and its
    sidecar's sha256 against the version hashes. Used by the Local detail panel,
    which already knows which 1-3 files back the clicked model.
    """
    for file_path in file_paths or []:
        base = os.path.basename(file_path).lower()
        for version_name, version_filename, file_sha256, version_id in version_files:
            if base == version_filename.lower() and not _same_name_is_other_version(
                    os.path.dirname(file_path), os.path.basename(file_path), version_id, file_sha256):
                installed_versions.add(version_name)
                break
        sidecar = os.path.splitext(file_path)[0] + '.json'
        try:
            if os.path.exists(sidecar):
                with open(sidecar, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                sha256 = normalize_sha256(data.get('sha256')) if isinstance(data, dict) else None
                if sha256:
                    for version_name, _, file_sha256, _ in version_files:
                        if sha256 == file_sha256:
                            installed_versions.add(version_name)
                            break
        except Exception as e:
            debug_print(f"[Local installed-match] {sidecar}: {e}")

def update_model_versions(model_id, json_input=None, base_filter=None, installed_file_paths=None):
    if json_input:
        api_json = json_input
    else:
        api_json = gl.json_data

    if not api_json or 'items' not in api_json:
        return None

    for item in api_json['items']:
        if model_id_matches(item.get('id'), model_id):
            content_type = item['type']
            desc = item.get('description', 'None')

            versions_dict = defaultdict(list)
            installed_versions = set()

            model_folder = os.path.join(contenttype_folder(content_type, desc))
            gl.main_folder = model_folder
            versions = item['modelVersions']

            version_files = set()
            for version in versions:
                versions_dict[version['name']].append(item['name'])
                for version_file in version['files']:
                    file_sha256 = normalize_sha256(version_file.get('hashes', {}).get('SHA256', ''))
                    version_filename = version_file['name']
                    version_files.add((version['name'], version_filename, file_sha256, version.get('id')))

            if installed_file_paths is not None:
                # Local detail panel: we already know this model's installed file(s),
                # so match just those instead of walking the whole content-type tree
                # (thousands of json.load calls per click on large libraries).
                _match_installed_versions_from_paths(installed_file_paths, version_files, installed_versions)
            else:
                for root, _, files in os.walk(model_folder, followlinks=True):
                    for file in files:
                        if file.endswith('.json'):
                            try:
                                json_path = os.path.join(root, file)
                                with open(json_path, 'r', encoding='utf-8') as f:
                                    json_data = json.load(f)
                                    if isinstance(json_data, dict):
                                        sha256 = normalize_sha256(json_data.get('sha256'))
                                        if sha256:
                                            for version_name, _, file_sha256, _ in version_files:
                                                if sha256 == file_sha256:
                                                    installed_versions.add(version_name)
                                                    break
                            except Exception as e:
                                print(f"failed to read: '{file}': {e}")

                        # filename_check
                        for version_name, version_filename, file_sha256, version_id in version_files:
                            if file.lower() == version_filename.lower() and not _same_name_is_other_version(
                                    root, file, version_id, file_sha256):
                                installed_versions.add(version_name)
                                break

            version_names = list(versions_dict.keys())
            # Build display names with [Installed] and (Early Access) if applicable
            display_version_names = []
            for v in version_names:
                # Find the version object for this name
                version_obj = next((ver for ver in versions if ver['name'] == v), None)
                name = v
                installed = v in installed_versions
                access_kind = get_access_kind(version_obj) if version_obj else ACCESS_FREE
                if installed:
                    name += ' [Installed]'
                if access_kind == ACCESS_EARLY:
                    name += ' (Early Access)'
                elif access_kind == ACCESS_PAID:
                    name += ' (Paid)'
                display_version_names.append(name)
            default_installed = next((name for name in display_version_names if '[Installed]' in name), None)

            # Always prioritize an installed version as default so delete actions remain available.
            if default_installed:
                default_value = default_installed
            elif base_filter:
                filter_normalized = [b.lower() for b in base_filter]
                default_value = None
                for i, v in enumerate(version_names):
                    version_obj = next((ver for ver in versions if ver['name'] == v), None)
                    if version_obj and (version_obj.get('baseModel') or '').lower() in filter_normalized:
                        default_value = display_version_names[i]
                        break
                if default_value is None:
                    default_value = display_version_names[0] if display_version_names else None
            else:
                default_value = display_version_names[0] if display_version_names else None

            return gr.update(choices=display_version_names, value=default_value, interactive=True)  # Version List

    return gr.update(choices=[], value=None, interactive=False)  # Version List

def cleaned_name(file_name):
    if platform.system() == "Windows":
        illegal_chars_pattern = r'[\\/:*?"<>|]'
    else:
        illegal_chars_pattern = r'/'

    name, extension = os.path.splitext(file_name)
    clean_name = re.sub(illegal_chars_pattern, '', name)
    clean_name = re.sub(r'\s+', ' ', clean_name.strip())
    # splitext treats everything after the last dot as the extension, so a
    # version name like 'v1.5?' yields ext '.5?' — clean it as well.
    extension = re.sub(illegal_chars_pattern, '', extension)
    if not extension.strip('. '):
        extension = ''

    # Limit to 246 bytes (UTF-8) to avoid filesystem limits on Linux (ext4 max: 255 bytes)
    # Reserve bytes for the extension
    ext_bytes = len(extension.encode('utf-8'))
    max_name_bytes = 246 - ext_bytes
    name_encoded = clean_name.encode('utf-8')
    if len(name_encoded) > max_name_bytes:
        clean_name = name_encoded[:max_name_bytes].decode('utf-8', errors='ignore').rstrip()

    result = f"{clean_name}{extension}"
    if platform.system() == "Windows":
        # Windows silently drops trailing dots and spaces, so the path we build
        # would not match the one actually created on disk.
        result = result.rstrip('. ')
    return result

def _swarmui_to_a1111(geninfo):
    """Convert SwarmUI-embedded JSON params to an A1111 infotext string.

    SwarmUI (StableSwarmUI) stores generation params as JSON under
    'sui_image_params'. The WebUI '#paste' parser only understands the A1111
    text format, so left as-is the whole JSON gets dumped into the prompt (the
    "giant text" symptom). Returns an A1111-format string, or None when the
    input isn't SwarmUI JSON (so callers fall back to the original geninfo).
    """
    try:
        data = json.loads(geninfo)
    except (ValueError, TypeError):
        return None
    params = data.get('sui_image_params') if isinstance(data, dict) else None
    if not isinstance(params, dict):
        return None

    positive = str(params.get('prompt') or '').strip()
    negative = str(params.get('negativeprompt') or '').strip()

    # SwarmUI keeps LoRAs as parallel name/weight lists → A1111 inline tags.
    loras = params.get('loras') or []
    weights = params.get('loraweights') or []
    if isinstance(loras, list):
        tags = []
        for i, name in enumerate(loras):
            w = weights[i] if isinstance(weights, list) and i < len(weights) else '1'
            tags.append(f"<lora:{name}:{w}>")
        if tags:
            positive = (positive + ' ' + ' '.join(tags)).strip()

    parts = []
    for label, key in (('Steps', 'steps'), ('Sampler', 'sampler'),
                       ('CFG scale', 'cfgscale'), ('Seed', 'seed')):
        val = params.get(key)
        if val is not None and str(val) != '':
            parts.append(f"{label}: {val}")
    width, height = params.get('width'), params.get('height')
    if width and height:
        try:
            parts.append(f"Size: {int(float(width))}x{int(float(height))}")
        except (ValueError, TypeError):
            pass
    model = params.get('model')
    if model:
        parts.append(f"Model: {model}")

    lines = [positive]
    if negative:
        lines.append(f"Negative prompt: {negative}")
    if parts:
        lines.append(', '.join(parts))
    return '\n'.join(lines)


def fetch_and_process_image(image_url):
    proxies, ssl = get_proxies()
    try:
        parsed_url = urllib.parse.urlparse(image_url)
        if parsed_url.scheme and parsed_url.netloc:
            response = requests.get(image_url, proxies=proxies, verify=ssl)
            if response.status_code == 200:
                image = Image.open(BytesIO(response.content))
                geninfo, _ = read_info_from_image(image)
                return (_swarmui_to_a1111(geninfo) or geninfo) if geninfo else geninfo
        else:
            image = Image.open(image_url)
            geninfo, _ = read_info_from_image(image)
            return (_swarmui_to_a1111(geninfo) or geninfo) if geninfo else geninfo
    except:
        return None

def extract_model_info(input_string):
    last_open_parenthesis = input_string.rfind('(')
    last_close_parenthesis = input_string.rfind(')')

    name = input_string[:last_open_parenthesis].strip()
    id_number = input_string[last_open_parenthesis + 1:last_close_parenthesis]

    return name, parse_model_id(id_number)

def parse_model_id(model_id):
    """Return numeric CivitAI ids as int and external source ids as strings."""
    if model_id is None:
        return None
    model_id = str(model_id).strip()
    if re.fullmatch(r'-?\d+', model_id):
        return int(model_id)
    return model_id

def model_id_matches(left, right):
    """Compare model ids without assuming every browser source uses integers."""
    if left is None or right is None:
        return False
    left_value = parse_model_id(left)
    right_value = parse_model_id(right)
    return left_value == right_value

def _file_size_bytes(file_info):
    """Return file size in bytes, accepting missing or string ``sizeKB`` values."""
    return _file_size_kb(file_info) * 1024

def _file_size_kb(file_info):
    """Return file size in KiB, accepting missing or string ``sizeKB`` values."""
    if not isinstance(file_info, dict):
        return 0
    size_kb = file_info.get('sizeKB')
    if size_kb in (None, ''):
        return 0
    try:
        return float(size_kb)
    except (TypeError, ValueError):
        return 0


def file_choice_labels(files):
    """Return the File dropdown label of each file of a version, in order.

    The label leads with the file name: a version can carry several files with the
    same format, precision and size (e.g. two training epochs), and a label built
    only from those would be identical for all of them. Duplicate labels get a
    ' #N' suffix so every file stays selectable.
    """
    labels = []
    for file in files or []:
        meta = file.get('metadata') or {}
        details = ' '.join(
            str(part) for part in (meta.get('size'), meta.get('format') or file.get('format'), meta.get('fp'))
            if part and str(part) != 'Unknown'
        )
        filesize = _download.convert_size(_file_size_kb(file) * 1024)
        name = file.get('name') or 'Unnamed file'
        base = f"{name} ({details}, {filesize})" if details else f"{name} ({filesize})"
        label, n = base, 2
        while label in labels:
            label = f"{base} #{n}"
            n += 1
        labels.append(label)
    return labels


def installed_version_files(files, installed_paths):
    """Return the files of a version that are on disk, judged only from the known
    installed paths (no tree walk): a sidecar SHA256 match, or the same file name."""
    names, shas = set(), set()
    for path in installed_paths or []:
        names.add(os.path.basename(path).lower())
        sidecar = os.path.splitext(path)[0] + '.json'
        try:
            if os.path.exists(sidecar):
                with open(sidecar, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                sha = normalize_sha256(data.get('sha256')) if isinstance(data, dict) else None
                if sha:
                    shas.add(sha)
        except Exception as e:
            debug_print(f"[Local installed-file] {sidecar}: {e}")
    found = []
    for file in files or []:
        sha = normalize_sha256((file.get('hashes') or {}).get('SHA256'))
        if (sha and sha in shas) or (file.get('name') or '').lower() in names:
            found.append(file)
    return found


def find_file_by_label(files, label):
    """Return the file whose file_choice_labels() entry equals ``label``, or None."""
    if not label:
        return None
    for file, file_label in zip(files or [], file_choice_labels(files)):
        if file_label == label:
            return file
    return None


def update_model_info(model_string=None, model_version=None, only_html=False, input_id=None, json_input=None, from_preview=False, prefer_cached_images=False):
    video_playback = getattr(opts, 'video_playback', True)
    meta_btn = getattr(opts, 'individual_meta_btn', True)
    playback = ''
    if video_playback:
        playback = 'autoplay loop'

    if json_input:
        api_data = json_input
    else:
        api_data = gl.json_data

    BtnDownInt = True
    BtnDel = False
    BtnImage = False
    model_id = None

    if not input_id:
        _, model_id = extract_model_info(model_string)
    else:
        model_id = input_id

    if model_version:
        model_version = strip_version_suffixes(model_version)
    if model_id:
        output_html = ''
        output_training = ''
        output_basemodel = ''
        img_html = ''
        dl_dict = {}
        is_LORA = False
        file_list = []
        file_dict = []
        default_file = None
        model_filename = None
        sha256_value = None
        model_folder = None
        model_name = ''
        content_type = ''
        desc = ''
        is_nsfw = False
        model_uploader = 'Unknown'
        version_name = ''
        version_id = None
        if not isinstance(api_data, dict) or 'items' not in api_data:
            # gl.json_data may be in an invalid state (e.g. after a SHA256 ambiguity result)
            return (
                gr.update(value=None),
                gr.update(value=None, interactive=False),
                gr.update(value=''),
                gr.update(visible=True, value='Download model'),
                gr.update(interactive=False),
                gr.update(visible=False, interactive=False),
                gr.update(choices=None, value=None, interactive=False),
                gr.update(value=None, interactive=False),
                gr.update(value=None),
                gr.update(value=None),
                gr.update(value=None),
                gr.update(interactive=False, value=None),
                gr.update(choices=None, value=None, interactive=False)
            )
        for item in api_data['items']:
            if model_id_matches(item.get('id'), model_id):
                is_local_only = bool(item.get('local_only'))
                content_type = item['type']
                if content_type in LORA_CONTENT_TYPES:
                    is_LORA = True
                desc = item['description']

                model_name = item['name']
                model_folder = os.path.join(contenttype_folder(content_type, desc))
                model_uploader = None
                uploader_avatar = None

                # Use a dedicated function to check if the model is NSFW
                is_nsfw = is_model_nsfw(item)

                creator = item.get('creator', None)
                if creator:
                    model_uploader = creator.get('username', None)
                    uploader_avatar = creator.get('image', None)
                if not model_uploader:
                    model_uploader = 'User not found'
                    uploader_avatar = 'https://rawcdn.githack.com/gist/BlafKing/8d3f7a19e3f72cfddab46ae835037ee6/raw/296e81afbdd268200278beef478f3018b15936de/profile_placeholder.svg'
                uploader_avatar = (f'<div class="avatar"><img src={uploader_avatar}></div>')
                tags = item.get('tags', '')
                model_desc = item.get('description', '')
                if model_desc:
                    model_desc = model_desc.replace('<img', '<img style="max-width: -webkit-fill-available;"')
                    model_desc = model_desc.replace('<code>', '<code style="text-wrap: wrap">')
                if model_version is None:
                    selected_version = item['modelVersions'][0]
                else:
                    selected_version = None
                    for model in item['modelVersions']:
                        if model['name'] == model_version:
                            selected_version = model
                            break
                    if selected_version == None and item['modelVersions']:
                        selected_version = item['modelVersions'][0]  # fallback to first version

                model_availability = get_availability_label(selected_version)
                published_at = selected_version.get('publishedAt')
                model_date_published = published_at.split('T')[0] if published_at else 'Unknown'
                version_name = selected_version['name']
                version_id = selected_version['id']
                version_about = selected_version.get('description', '')
                if version_about is not None and version_about.strip():
                    version_about = version_about.replace('<code>', '<code style="text-wrap: wrap">')
                    if model_desc:
                        model_desc += '\n<hr>\n<h3>About this version:</h3>\n' + version_about.strip()
                    else:
                        model_desc = '<h3>About this version:</h3>\n' + version_about.strip()

                if selected_version.get('trainedWords'):
                    output_training = ','.join(selected_version['trainedWords'])
                    output_training = re.sub(r'<[^>]*:[^>]*>', '', output_training)
                    output_training = re.sub(r', ?', ', ', output_training)
                    output_training = output_training.strip(', ')
                if selected_version['baseModel']:
                    output_basemodel = selected_version['baseModel']
                selected_file_info = None
                version_files = selected_version['files']
                for file, unique_file_name in zip(version_files, file_choice_labels(version_files)):
                    dl_dict[file['name']] = file['downloadUrl']

                    if not model_filename:
                        model_filename = file['name']
                        default_file = unique_file_name
                        selected_file_info = file
                        dl_url = file['downloadUrl']
                        gl.json_info = item
                        sha256_value = normalize_sha256(file['hashes'].get('SHA256')) or 'Unknown'

                    file_metadata = file.get('metadata') or {}
                    format = file_metadata.get('format') or file.get('format') or 'Unknown'
                    size_kb = _file_size_kb(file)
                    size_bytes = size_kb * 1024

                    is_primary = file.get('primary', False)
                    file_list.append(unique_file_name)
                    file_dict.append({
                        'format': format,
                        'sizeKB': size_kb,
                        'sizeB': size_bytes,
                    })
                    if is_primary:
                        default_file = unique_file_name
                        model_filename = file['name']
                        selected_file_info = file
                        dl_url = file['downloadUrl']
                        gl.json_info = item
                        sha256_value = normalize_sha256(file['hashes'].get('SHA256')) or 'Unknown'

                safe_tensor_found = False
                pickle_tensor_found = False
                if is_LORA and file_dict:
                    for file_info in file_dict:
                        file_format = file_info.get('format', '')
                        if 'SafeTensor' in file_format:
                            safe_tensor_found = True
                        if 'PickleTensor' in file_format:
                            pickle_tensor_found = True

                    if safe_tensor_found and pickle_tensor_found:
                        if 'PickleTensor' in file_dict[0].get('format', ''):
                            if file_dict[0].get('sizeKB', 0) <= 100:
                                model_folder = os.path.join(contenttype_folder('TextualInversion'))

                model_url = selected_version.get('downloadUrl', '')
                model_main_url = f"https://{get_civitai_domain()}/models/{item['id']}" if not is_local_only else ''

                if is_local_only:
                    # A file resolved via CivArchive (see _recover_orphan_via_civarchive)
                    # carries real preview images on its version — use those instead
                    # of the empty state. True local-only files have none, so this
                    # is a no-op for them.
                    api_version = {'images': selected_version.get('images', []) or []}
                elif prefer_cached_images:
                    # Local tab: render purely from the images the grid already cached
                    # in gl.local_json_data — zero network, instant click. The per-image
                    # generation meta (prompt/sampler/...) is intentionally skipped here;
                    # it's only consumed by the txt2img/img2img "CivitAI" button card,
                    # not the Local detail panel.
                    api_version = {'images': selected_version.get('images', []) or []}
                else:
                    url = f"https://{get_civitai_domain()}/api/v1/model-versions/{selected_version['id']}"
                    api_version = request_civit_api(url)
                    # A freshly-published version can 404/error on this dedicated endpoint
                    # before CivitAI's search index catches up. Retry via by-hash first —
                    # proven (see the .api_info.json fetch elsewhere) to stay in sync even
                    # when the by-id endpoint lags, and unlike selected_version's images
                    # (from the /models listing response) it still carries full per-image
                    # generation meta (prompt/sampler/steps/...), not just the thumbnail.
                    if not (isinstance(api_version, dict) and 'images' in api_version):
                        if sha256_value and sha256_value != 'Unknown':
                            by_hash_url = f"https://{get_civitai_domain()}/api/v1/model-versions/by-hash/{sha256_value}"
                            retry_version = request_civit_api(by_hash_url)
                            if isinstance(retry_version, dict) and 'images' in retry_version:
                                api_version = retry_version
                    # Last resort: selected_version's own images have no per-image meta,
                    # but showing them beats the "Unable to load preview images" empty state.
                    if not (isinstance(api_version, dict) and 'images' in api_version):
                        fallback_images = selected_version.get('images', []) or []
                        if fallback_images:
                            api_version = {'images': fallback_images}

                ## === ANXETY EDITs ===
                # --- HTML Generation ---
                BtnImage = True
                # Build image block
                img_html = '<div class="sampleimgs">'

                key_map = {
                    'prompt': 'Prompt',
                    'negativePrompt': 'Negative Prompt',
                    'Model': 'Model',
                    'sampler': 'Sampler',
                    'steps': 'Steps',
                    'cfgScale': 'CFG Scale',
                    'clipSkip': 'Clip Skip',
                    'seed': 'Seed',
                    'Size': 'Size',
                }
                preferred_order = ['prompt', 'negativePrompt', 'Model', 'sampler', 'steps', 'cfgScale', 'Clip skip', 'seed', 'Size']

                # Check if api_version is a valid dictionary (not an error string)
                if isinstance(api_version, dict) and 'images' in api_version:
                    for idx, pic in enumerate(api_version['images']):
                        index = f"preview_{idx}" if from_preview else idx
                        # ComfyUI images whose prompt comes from a wildcard / file /
                        # concat node have no 'prompt' in the meta: recover it from
                        # the graph so the card shows it and gets "Send to txt2img".
                        prompt_dict = fill_prompts_from_comfy(pic.get('meta', {}) or {})
                        image_url = re.sub(r'/width=\d+', f"/width={pic.get('width', '')}", pic['url'])
                        is_video = pic.get('type') == 'video'

                        img_html += (
                            f'<div class="image-block">'
                            f'<div class="civitai-image-container">'
                        )

                        if is_video:
                            video_url = image_url.replace('width=', 'transcode=true,width=')
                            img_html += (
                                f'<video class="preview-media" data-sampleimg="true" {playback} muted playsinline onclick="openImageViewer(\'{escape(video_url)}\', \'video\')">'
                                f'<source src="{video_url}" type="video/mp4"></video>'
                            )
                            meta_button = False
                            prompt_dict = {}
                        else:
                            img_html += (
                                f'<img class="preview-media" data-sampleimg="true" src="{image_url}" alt="Model preview" onclick="openImageViewer(\'{escape(image_url)}\', \'image\')">'
                            )
                            meta_button = bool(prompt_dict.get('prompt'))

                        if meta_button:
                            img_html += (
                                '<div class="civitai_txt2img">'
                                f'<label onclick="sendToTxt2img(this, \'{escape(image_url)}\')" class="civitai-txt2img-btn">Send to txt2img</label>'
                                '</div>'
                            )
                        img_html += '</div>'  # close .civitai-image-container

                        if prompt_dict:
                            img_html += (
                                '<div id="image_info">'
                                '<dl>'
                            )
                            for key in preferred_order:
                                if key in prompt_dict:
                                    value = prompt_dict[key]
                                    key_disp = key_map.get(key, key)
                                    if meta_btn:
                                        img_html += (
                                            f'<div class="civitai-meta-btn" data-key="{key}" title="Click to replace \u00b7 Shift+click to append" onclick="metaToTxt2Img(event, \'{escape(str(key_disp))}\', this)">'
                                            f'<dt>{escape(str(key_disp))}</dt><dd>{escape(str(value))}</dd></div>'
                                        )
                                    else:
                                        img_html += (
                                            f'<div class="civitai-meta" data-key="{key}"><dt>{escape(str(key_disp))}</dt><dd>{escape(str(value))}</dd></div>'
                                        )
                            # Check if there are remaining keys in meta
                            remaining_keys = [k for k in prompt_dict if k not in preferred_order]

                            # Add the rest
                            if remaining_keys:
                                img_html += (
                                    '<div class="tabs">'
                                    '<div class="tab">'
                                    f'<input type="checkbox" class="accordionCheckbox" id="chck{index}">'
                                    f'<label class="tab-label" for="chck{index}">More details...</label>'
                                    '<div class="tab-content">'
                                )
                                for key in remaining_keys:
                                    value = prompt_dict[key]
                                    img_html += (
                                        f'<div class="civitai-meta" data-key="{key}"><dt>{escape(str(key).capitalize())}</dt><dd>{escape(str(value))}</dd></div>'
                                    )
                                img_html += '</div></div></div>'
                            img_html += '</dl></div>'
                        else:
                            # Show beautiful empty state when no metadata is available
                            if is_video:
                                no_meta_type = "video"
                                icon_svg = (
                                    '<svg width="48" height="48" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round">'
                                    '<rect x="3" y="5" width="18" height="14" rx="2" ry="2"></rect>'
                                    '<polygon points="10,9 16,12 10,15"></polygon>'
                                    '</svg>'
                                )
                            else:
                                no_meta_type = "image"
                                icon_svg = (
                                    '<svg width="48" height="48" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round">'
                                    '<path d="M14.5 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V7.5L14.5 2z"></path>'
                                    '<polyline points="14,2 14,8 20,8"></polyline>'
                                    '<path d="M12 18v-4"></path>'
                                    '<path d="M12 10h.01"></path>'
                                    '</svg>'
                                )
                            # Best-effort workaround: the API returned no meta for this
                            # image, but the image FILE may still carry embedded PNG-info.
                            # Offer to try reading it (images only — video has no PNG-info).
                            # CivitAI often strips embedded data, so this is "Try", not a promise.
                            retry_btn = ''
                            if not is_video:
                                retry_btn = (
                                    f'<label onclick="sendImgUrl(\'{escape(image_url)}\')" '
                                    'class="civitai-txt2img-btn civitai-meta-retry" '
                                    'title="The card has no metadata; attempt to read parameters embedded in the image file">'
                                    '&#128269; Try reading params from image file</label>'
                                )
                            img_html += (
                                '<div class="image-metadata-empty">'
                                '<div class="empty-state-icon">'
                                f'{icon_svg}'
                                '</div>'
                                '<div class="empty-state-text">'
                                f'<h4>No metadata available</h4>'
                                f'<p>No generation settings are available for this {no_meta_type}.</p>'
                                f'{retry_btn}'
                                '</div>'
                                '</div>'
                            )
                        img_html += '</div>'  # close .image-block
                    img_html += '</div>'
                else:
                    # Handle API error case - show error message instead of images
                    img_html += (
                        '<div class="image-block-empty">'
                            '<div class="image-metadata-empty">'
                                '<div class="empty-state-icon">'
                                    '<svg width="48" height="48" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round">'
                                    '<circle cx="12" cy="12" r="10"></circle>'
                                    '<line x1="12" y1="8" x2="12" y2="12"></line>'
                                    '<line x1="12" y1="16" x2="12.01" y2="16"></line>'
                                    '</svg>'
                                '</div>'
                                '<div class="empty-state-text">'
                                    '<h4>Unable to load preview images</h4>'
                                    '<p>There was an error loading the model preview. The model information may still be available.</p>'
                                '</div>'
                            '</div>'
                        '</div>'
                    )
                img_html += '</div>'

                # (Image viewer overlay is created dynamically in JavaScript)

                tags_html = ''.join([f'<span class="civitai-tag">{escape(str(tag))}</span>' for tag in tags])

                # Build permissions block
                allow_svg = '<svg width="16" height="16" viewBox="0 1.5 24 24" stroke-width="4" stroke-linecap="round" stroke="lime"><path d="M5 12l5 5l10 -10"></path></svg>'
                deny_svg = '<svg width="16" height="16" viewBox="0 1.5 24 24" stroke-width="4" stroke-linecap="round" stroke="red"><path d="M18 6l-12 12"></path><path d="M6 6l12 12"></path></svg>'
                allowCommercialUse = item.get('allowCommercialUse', [])

                perms_html = (
                    '<p>'
                        f'{allow_svg if item.get("allowNoCredit") else deny_svg} Use the model without crediting the creator<br/>'
                        f'{allow_svg if "Image" in allowCommercialUse else deny_svg} Sell images they generate<br/>'
                        f'{allow_svg if "Rent" in allowCommercialUse else deny_svg} Run on services that generate images for money<br/>'
                        f'{allow_svg if "RentCivit" in allowCommercialUse else deny_svg} Run on Civitai<br/>'
                        f'{allow_svg if item.get("allowDerivatives") else deny_svg} Share merges using this model<br/>'
                        f'{allow_svg if "Sell" in allowCommercialUse else deny_svg} Sell this model or merges using this model<br/>'
                        f'{allow_svg if item.get("allowDifferentLicense") else deny_svg} Have different permissions when sharing merges'
                    '</p>'
                )

                # Build header block
                if is_local_only:
                    civarchive_url = item.get('civarchive_url')
                    if civarchive_url:
                        model_page = (
                            '<div class="model-page-line">'
                                '<span class="page-label">Model Source:</span>'
                                f'<a href="{civarchive_url}" target="_blank">{escape(str(model_name))}</a>'
                                ' <span style="opacity:0.7;">(recovered via CivArchive)</span>'
                            '</div>'
                        )
                    else:
                        model_page = (
                            '<div class="model-page-line">'
                                '<span class="page-label">Model Source:</span>'
                                f'<span>{escape(str(model_name))} (Local file only)</span>'
                            '</div>'
                        )
                else:
                    model_page = (
                        '<div class="model-page-line">'
                            '<span class="page-label">Model Page:</span>'
                            f'<a href={model_main_url}?modelVersionId={selected_version["id"]} target="_blank">{escape(str(model_name))}</a>'
                        '</div>'
                    )

                if not creator or model_uploader == 'User not found':
                    uploader_page = (
                        '<div class="model-uploader-line">'
                            '<span class="uploader-label">Uploaded Unknown:</span>'
                            f'<span>{escape(str(model_uploader))}</span>'
                            f'{uploader_avatar}'
                        '</div>'
                    )
                else:
                    uploader_page = (
                        '<div class="model-uploader-line">'
                            '<span class="uploader-label">Uploaded by:</span>'
                            f'<a href="https://{get_civitai_domain()}/user/{escape(str(model_uploader))}" target="_blank">{escape(str(model_uploader))}</a>'
                            f'{uploader_avatar}'
                        '</div>'
                    )

                # Build version info block
                _sha256_row = (
                    f'<dt>SHA256</dt>'
                    f'<dd><span style="font-family:monospace;font-size:11px;word-break:break-all;user-select:all;">{escape(sha256_value)}</span></dd>'
                ) if sha256_value and sha256_value != 'Unknown' else ''

                version_info = (
                    '<div class="version-info-block">'
                        '<h3 class="block-header">Version Information</h3>'
                        '<dl>'
                            '<dt>Type</dt>'
                            f'<dd>{get_display_type(content_type)}</dd>'
                            '<dt>Version</dt>'
                            f'<dd>{escape(str(model_version))}</dd>'
                            '<dt>Base Model</dt>'
                            f'<dd>{escape(str(output_basemodel))}</dd>'
                            '<dt>Availability</dt>'
                            f'<dd>{model_availability}</dd>'
                            '<dt>Published</dt>'
                            f'<dd>{model_date_published}</dd>'
                            '<dt>CivitAI Tags</dt>'
                            '<dd>'
                                '<div class="civitai-tags-container">'
                                    f'{tags_html}'
                                '</div>'
                            '</dd>'
                            f'{_sha256_row}'
                            f'{"<dt>Download Link</dt>" if model_url else ""}'
                            f'{f"<dd><a href={model_url} target=_blank>{model_url}</a></dd>" if model_url else ""}'
                        '</dl>'
                    '</div>'
                )

                # Build browser-source block — only shown for non-CivitAI sources
                browser_source = item.get('browserSource') or 'civitai'
                source_info = ''
                if browser_source.lower() != 'civitai':
                    browser_source_id = item.get('browserSourceId') or item.get('id', '')
                    source_dl_rows = []
                    if selected_file_info:
                        raw_file = selected_file_info.get('browserSourceFileRaw') or {}
                        mirrors = raw_file.get('mirrors') or []
                        if mirrors:
                            for mirror in mirrors:
                                if not isinstance(mirror, dict):
                                    continue
                                m_url = mirror.get('url', '')
                                deleted_at = mirror.get('deletedAt')
                                status = 'deleted' if deleted_at else 'active'
                                status_label = 'Deleted' if deleted_at else 'Active'
                                display_url = escape(m_url[:80] + '...' if len(m_url) > 80 else m_url)
                                source_dl_rows.append(
                                    f'<li class="mirror-row mirror-{status}">'
                                    f'<a href="{escape(m_url)}" target="_blank" rel="noopener" class="mirror-url">{display_url}</a>'
                                    f'<span class="mirror-status">{status_label}</span>'
                                    f'</li>'
                                )

                    note_row = ''
                    if browser_source.lower() == 'civarchive':
                        note_row = (
                            '<dt>Note</dt>'
                            '<dd class="source-note">Mirrored backup from CivArchive. '
                            'The original model may no longer be available on CivitAI.</dd>'
                        )

                    mirrors_section = ''
                    if source_dl_rows:
                        mirrors_section = (
                            '<dt>Download Mirrors</dt>'
                            '<dd>'
                            '<ul class="mirror-list">'
                            f'{"".join(source_dl_rows)}'
                            '</ul>'
                            '</dd>'
                        )

                    source_info = (
                        '<div class="browser-source-block">'
                            '<h3 class="block-header">Browser Source</h3>'
                            '<dl>'
                                '<dt>Source</dt>'
                                f'<dd><span class="source-badge source-{escape(browser_source.lower())}">{escape(browser_source)}</span></dd>'
                                '<dt>External ID</dt>'
                                f'<dd><span class="source-id">{escape(str(browser_source_id))}</span></dd>'
                                f'{note_row}'
                                f'{mirrors_section}'
                            '</dl>'
                        '</div>'
                    )

                # Build permissions block
                version_permissions = (
                    '<div class="permissions-block">'
                        '<h3 class="block-header">Permissions</h3>'
                        f'{perms_html}'
                    '</div>'
                )

                # Build description section
                prefix = "preview-" if from_preview else ""
                description_section = (
                    '<div class="description-block">'
                        '<h2 class="block-header">Model Description</h2>'
                        '<div class="description-wrapper">'
                            f'<div class="description-content" id="{prefix}description-content">'
                                f'{model_desc}'
                            '</div>'
                            f'<div class="description-overlay" id="{prefix}description-overlay"></div>'
                            f'<button class="description-toggle-btn" id="{prefix}description-toggle-btn" onclick="toggleDescription(\'{prefix}\')">Show More</button>'
                        '</div>'
                    '</div>'
                )

                # Build trigger words block — per-group rows with individual copy/add buttons
                # v0.8.1: Try to load local consolidated trigger words from .json first, fallback to API
                local_trigger_words = None
                if model_filename and content_type:
                    local_trigger_words = get_local_trigger_words(content_type, model_filename, sha256_value)
                
                # Use local consolidated words if available, otherwise fall back to API
                if local_trigger_words is not None:
                    raw_trained_words = local_trigger_words
                else:
                    raw_trained_words = selected_version.get('trainedWords', [])
                
                def _sanitize_tw(s):
                    s = re.sub(r'<[^>]*:[^>]*>', '', s)
                    s = re.sub(r', ?', ', ', s)
                    return s.strip(', ')
                sanitized_groups = [_sanitize_tw(g) for g in raw_trained_words if g and _sanitize_tw(g)]

                if sanitized_groups or is_LORA:
                    rows_html = ''
                    all_onclick_parts = []

                    if is_LORA and model_filename:
                        lora_stem = os.path.splitext(model_filename)[0]
                        safe_stem_js = lora_stem.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;').replace("'", '&#39;')
                        lora_tag_display = f'&lt;lora:{escape(lora_stem)}:1&gt;'
                        lora_tag_onclick = f'&lt;lora:{safe_stem_js}:1&gt;'
                        rows_html += (
                            f'<div class="trigger-word-row lora-tag-row">'
                                f'<div class="trigger-word-actions">'
                                    f'<button class="tw-copy-btn" onclick="copyTriggerWord(\'{lora_tag_onclick}\', this)" title="Copy">📋</button>'
                                    f'<button class="tw-add-btn" onclick="sendTagsToPrompt(\'{lora_tag_onclick}\')" title="Add to prompt">➕</button>'
                                f'</div>'
                                f'<span class="trigger-word-text">{lora_tag_display}</span>'
                            f'</div>'
                        )
                        all_onclick_parts.append(lora_tag_onclick)

                    for group in sanitized_groups:
                        safe_group = escape(group).replace("'", '&#39;')
                        rows_html += (
                            f'<div class="trigger-word-row">'
                                f'<div class="trigger-word-actions">'
                                    f'<button class="tw-copy-btn" onclick="copyTriggerWord(\'{safe_group}\', this)" title="Copy">📋</button>'
                                    f'<button class="tw-add-btn" onclick="sendTagsToPrompt(\'{safe_group}\')" title="Add to prompt">➕</button>'
                                f'</div>'
                                f'<span class="trigger-word-text">{escape(group)}</span>'
                            f'</div>'
                        )
                        all_onclick_parts.append(safe_group)

                    all_onclick = ', '.join(all_onclick_parts)
                    add_all_label = '➕ Add all to prompt' if len(all_onclick_parts) > 1 else '➕ Add to prompt'
                    trained_words_section = (
                        '<div class="trained-words-block">'
                            '<h3 class="block-header">Trigger Words</h3>'
                            f'{rows_html}'
                            f'<button class="add-to-prompt-btn" onclick="sendTagsToPrompt(\'{all_onclick}\')">{add_all_label}</button>'
                        '</div>'
                    )
                else:
                    trained_words_section = ''

                # Companion files banner — shown when required VAE/text_encoder files are missing
                companion_banner = _file.get_companion_banner(
                    output_basemodel,
                    model_filename=model_filename or '',
                    model_name=model_name or '',
                )

                # Build main HTML structure
                output_html = (
                    '<div class="main-container">'
                        '<div class="info-section">'
                            '<div class="header-block">'
                                f'{model_page}'
                                '<div class="uploader-divider"></div>'
                                f'{uploader_page}'
                            '</div>'
                            '<div class="info-permissions-container">'
                                f'{version_info}'
                                f'{source_info}'
                                f'{version_permissions}'
                            '</div>'
                            f'{companion_banner}'
                            f'{trained_words_section}'
                            f'{description_section}'
                        '</div>'
                        '<div class="images-section">'
                            f'{img_html}'
                        '</div>'
                    '</div>'
                )

        if only_html:
            return output_html

        if model_folder is None:
            # Model not found in api_data (e.g. lazy fetch with stale gl.json_data)
            return (
                gr.update(value=None),
                gr.update(value=None, interactive=False),
                gr.update(value=''),
                gr.update(visible=True, value='Download model'),
                gr.update(interactive=False),
                gr.update(visible=False, interactive=False),
                gr.update(choices=None, value=None, interactive=False),
                gr.update(value=None, interactive=False),
                gr.update(value=None),
                gr.update(value=None),
                gr.update(value=None),
                gr.update(interactive=False, value=None),
                gr.update(choices=None, value=None, interactive=False)
            )

        folder_location = 'None'
        default_subfolder = 'None'
        sub_folders = _file.getSubfolders(
            model_folder,
            output_basemodel,
            is_nsfw,
            model_uploader,
            model_name,
            model_id,
            version_name,
            version_id
        )

        # === ANXETY EDIT ===
        installed_model_filename = None
        extensions = ['.pt', '.ckpt', '.pth', '.safetensors', '.th', '.zip', '.vae', '.gguf']

        for root, dirs, files in os.walk(model_folder, followlinks=True):
            for filename in files:
                if filename.endswith('.json'):
                    json_file_path = os.path.join(root, filename)
                    with open(json_file_path, 'r', encoding='utf-8') as f:
                        try:
                            data = json.load(f)
                            sha256 = normalize_sha256(data.get('sha256'))
                            if sha256 and sha256 == sha256_value:
                                folder_location = root
                                BtnDownInt = False
                                BtnDel = True

                                # Find the actual model file with same base name
                                base_name = os.path.splitext(filename)[0]
                                for model_file in files:
                                    if os.path.splitext(model_file)[0] == base_name:
                                        file_ext = os.path.splitext(model_file)[1].lower()
                                        if file_ext in extensions:
                                            installed_model_filename = model_file
                                            break
                                break
                        except Exception as e:
                            print(f"Error decoding JSON: {str(e)}")
            else:
                # filename_check
                for filename in files:
                    if (filename.lower() == model_filename.lower() or filename.lower() == cleaned_name(model_filename).lower()) \
                            and not _same_name_is_other_version(root, filename, version_id, sha256_value):
                        folder_location = root
                        BtnDownInt = False
                        BtnDel = True
                        installed_model_filename = filename
                        break

            if folder_location != 'None':
                break

        auto_subfolder = (_auto_organize_subfolder(content_type, model_folder, output_basemodel)
                          if folder_location == 'None' else None)
        if auto_subfolder is not None:
            # Auto-organization: the subfolder comes from the baseModel
            default_subfolder = auto_subfolder
            folder_path = str(model_folder) + (auto_subfolder if auto_subfolder != 'None' else '')
        else:
            # Original behavior: use custom subfolders or default
            default_subfolder = sub_folder_value(content_type, desc)
            if default_subfolder != 'None':
                default_subfolder = _file.convertCustomFolder(default_subfolder, output_basemodel, is_nsfw, model_uploader, model_name, model_id, version_name, version_id)
            if folder_location == 'None':
                folder_location = model_folder
                if default_subfolder != 'None':
                    folder_path = str(folder_location) + default_subfolder
                else:
                    folder_path = str(folder_location)
            else:
                folder_path = folder_location

            relative_path = os.path.relpath(folder_location, model_folder)
            default_subfolder = f"{os.sep}{relative_path}" if relative_path != '.' else default_subfolder if BtnDel == False else 'None'

        # Use installed filename if model is installed
        if installed_model_filename and BtnDel:
            display_model_filename = installed_model_filename
        else:
            display_model_filename = cleaned_name(model_filename)

        if gl.isDownloading:
            item = gl.download_queue[0]
            if model_id_matches(model_id, item.get('model_id')):
                BtnDel = False
        BtnDownTxt = 'Download model'
        if len(gl.download_queue) > 0:
            BtnDownTxt = 'Add to queue'
            for item in gl.download_queue:
                if item['version_name'] == model_version and model_id_matches(item.get('model_id'), model_id):
                    BtnDownInt = False
                    break

        return (
            gr.update(value=output_html),                                                      # Preview HTML
            gr.update(value=output_training, interactive=True),                             # Trained Tags
            gr.update(value=output_basemodel),                                              # Base Model Number
            gr.update(visible=False if BtnDel else True, interactive=BtnDownInt, value=BtnDownTxt),  # Download Button
            gr.update(interactive=BtnImage),                                                 # Images Button
            gr.update(visible=BtnDel, interactive=BtnDel),                                   # Delete Button
            gr.update(choices=file_list, value=default_file, interactive=True),            # File List
            gr.update(value=display_model_filename, interactive=True),                      # Model File Name
            gr.update(value=dl_url),                                                        # Download URL
            gr.update(value=model_id),                                                      # Model ID
            gr.update(value=sha256_value),                                                  # SHA256
            gr.update(interactive=True, value=folder_path if model_name else None),         # Install Path
            gr.update(choices=sub_folders, value=default_subfolder, interactive=True)      # Sub Folder List
        )
    else:
        return (
            gr.update(value=None),                                         # Preview HTML
            gr.update(value=None, interactive=False),                   # Trained Tags
            gr.update(value=''),                                        # Base Model Number
            gr.update(visible=False if BtnDel else True, value='Download model'),  # Download Button
            gr.update(interactive=False),                                # Images Button
            gr.update(visible=BtnDel, interactive=BtnDel),               # Delete Button
            gr.update(choices=None, value=None, interactive=False),    # File List
            gr.update(value=None, interactive=False),                   # Model File Name
            gr.update(value=None),                                      # Download URL
            gr.update(value=None),                                      # Model ID
            gr.update(value=None),                                      # SHA256
            gr.update(interactive=False, value=None),                   # Install Path
            gr.update(choices=None, value=None, interactive=False)     # Sub Folder List
        )

def sub_folder_value(content_type, desc=None):
    # LoCon and DoRA share the LoRA folder and its settings; only LORA has a setting.
    if content_type in LORA_CONTENT_TYPES:
        folder = getattr(opts, 'LORA_default_subfolder', 'None')
    elif content_type == 'Upscaler':
        folder = getattr(opts, 'ESRGAN_default_subfolder', 'None')  # default
        desc_upper = (desc or '').upper()
        for upscale_type in ['SWINIR', 'REALESRGAN', 'GFPGAN', 'BSRGAN']:
            if upscale_type in desc_upper:
                folder = getattr(opts, f"{upscale_type}_default_subfolder", folder)
                break  # stop at first match — was missing before, caused ESRGAN to always win
    else:
        folder = getattr(opts, f"{folder_content_type(content_type)}_default_subfolder", 'None')
    if folder is None:
        return 'None'
    return folder

def _converted_default_subfolder(content_type, desc, item, version):
    """Default subfolder with {BASEMODEL}/{AUTHOR}/... filled in, or 'None'.

    Mirrors what update_model_info() passes to convertCustomFolder, so changing
    the selected file does not show the raw placeholders in the install path.
    """
    default_sub = sub_folder_value(content_type, desc)
    if default_sub == 'None':
        return default_sub
    creator = item.get('creator') or {}
    uploader = creator.get('username') or 'User not found'
    return _file.convertCustomFolder(
        default_sub, version.get('baseModel') or '', is_model_nsfw(item), uploader,
        item.get('name'), item.get('id'), version.get('name'), version.get('id'))


def _auto_organize_subfolder(content_type, model_folder, base_model):
    """Base-model subfolder for a not-yet-installed model when auto-organize applies.

    Returns '/<Family>' (e.g. '/SDXL'), 'None' when the model belongs in the type
    root (unrecognized baseModel with the "Other" folder disabled), or None when
    auto-organization does not apply and the default-subfolder setting rules.
    Shared by update_model_info() and update_file_info() so picking another file
    does not drop the base-model subfolder from the install path.
    """
    if not getattr(opts, 'civitai_neo_auto_organize', False) or not base_model:
        return None
    # Detect wildcards by content_type OR by resolved folder path (double protection
    # in case content_type is None or uses an unexpected casing/variant)
    is_wildcard_path = (content_type == 'Wildcards') or ('wildcard' in str(model_folder).lower())
    if is_wildcard_path and not getattr(opts, 'civitai_neo_wildcard_organize_by_base', False):
        return None
    base_folder = _file.base_model_folder(model_folder, base_model)
    if not base_folder:
        return 'None'
    if not base_folder.startswith(os.sep):
        base_folder = os.sep + base_folder
    return base_folder


def _same_name_is_other_version(root, filename, version_id, sha256):
    """True when a same-named installed file is recorded by its sidecar as another version.

    Authors often reuse one filename across a model's versions (a LoRA published for
    MOSS Image and Krea 2 as ABG.safetensors in both), so a filename match alone would
    mark every sibling version as installed and block its download. A file without
    sidecar identity still counts as a match, as before.
    """
    data = _file._load_sidecar_dict(os.path.join(root, os.path.splitext(filename)[0] + '.json'))
    if not data:
        return False
    info = _file._sidecar_install_info(data)
    if info['ver_id'] is not None and version_id is not None:
        try:
            return info['ver_id'] != int(version_id)
        except (TypeError, ValueError):
            pass
    sha256 = normalize_sha256(sha256)
    if info['sha256'] and sha256 and sha256 != 'UNKNOWN':
        return info['sha256'] != sha256
    return False


def update_file_info(model_string, model_version, selected_file_label, json_input=None):
    is_LORA = False
    embed_check = False
    model_name = None
    model_id = None
    model_name, model_id = extract_model_info(model_string)

    if model_version:
        model_version = strip_version_suffixes(model_version)
    api_data = json_input if json_input is not None else gl.json_data
    if model_id and model_version and isinstance(api_data, dict) and 'items' in api_data:
        for item in api_data['items']:
            if model_id_matches(item.get('id'), model_id):
                content_type = item['type']
                if content_type in LORA_CONTENT_TYPES:
                    is_LORA = True
                desc = item['description']
                for model in item['modelVersions']:
                    if model['name'] == model_version:
                        if is_LORA and model['files']:
                            extracted_formats = [
                                (file.get('metadata') or {}).get('format') or file.get('format') or 'Unknown'
                                for file in model['files']
                            ]
                            if 'SafeTensor' in extracted_formats and 'PickleTensor' in extracted_formats:
                                embed_check = True

                        selected_file = find_file_by_label(model['files'], selected_file_label)
                        for file in model['files']:
                            model_id = item['id']
                            file_name = file.get('name', 'Unknown')
                            sha256 = normalize_sha256(file['hashes'].get('SHA256')) or 'Unknown'
                            metadata = file.get('metadata') or {}
                            file_format = metadata.get('format', 'Unknown')
                            sizeKB = _file_size_kb(file)

                            if file is selected_file:
                                installed = False
                                folder_location = 'None'
                                model_folder = os.path.join(contenttype_folder(content_type, desc))
                                if embed_check and file_format == 'PickleTensor':
                                    if sizeKB <= 100:
                                        model_folder = os.path.join(contenttype_folder('TextualInversion'))
                                dl_url = file['downloadUrl']
                                gl.json_info = item
                                for root, _, files in os.walk(model_folder, followlinks=True):
                                    if file_name in files and not _same_name_is_other_version(root, file_name, model.get('id'), sha256):
                                        installed = True
                                        folder_location = root
                                        break

                                if not installed:
                                    for root, _, files in os.walk(model_folder, followlinks=True):
                                        for filename in files:
                                            if filename.endswith('.json'):
                                                with open(os.path.join(root, filename), 'r', encoding='utf-8') as f:
                                                    try:
                                                        data = json.load(f)
                                                        sha256_value = normalize_sha256(data.get('sha256'))
                                                        if sha256_value and sha256_value == sha256:
                                                            folder_location = root
                                                            installed = True
                                                            break
                                                    except Exception as e:
                                                        print(f"Error decoding JSON: {str(e)}")
                                default_sub = _converted_default_subfolder(content_type, desc, item, model)
                                if folder_location == 'None':
                                    # Same auto-organize rule as update_model_info(), or picking
                                    # another file would drop the base-model subfolder.
                                    auto_sub = _auto_organize_subfolder(content_type, model_folder, model.get('baseModel'))
                                    if auto_sub is not None:
                                        default_sub = auto_sub
                                    folder_location = model_folder
                                    if default_sub != 'None':
                                        folder_path = str(folder_location) + default_sub
                                    else:
                                        folder_path = str(folder_location)
                                else:
                                    folder_path = folder_location
                                relative_path = os.path.relpath(folder_location, model_folder)
                                default_subfolder = f"{os.sep}{relative_path}" if relative_path != '.' else default_sub if installed == False else 'None'
                                BtnDownInt = not installed
                                BtnDownTxt = 'Download model'
                                if len(gl.download_queue) > 0:
                                    BtnDownTxt = 'Add to queue'
                                    for item in gl.download_queue:
                                        if item['version_name'] == model_version:
                                            BtnDownInt = False
                                            break

                                return (
                                    gr.update(value=cleaned_name(file['name']), interactive=True),  # Model File Name Textbox
                                    gr.update(value=dl_url),  # Download URL Textbox
                                    gr.update(value=model_id),  # Model ID Textbox
                                    gr.update(value=sha256),  # sha256 textbox
                                    gr.update(interactive=BtnDownInt, visible=False if installed else True, value=BtnDownTxt),  # Download Button
                                    gr.update(interactive=True if installed else False, visible=True if installed else False),  # Delete Button
                                    gr.update(interactive=True, value=folder_path if model_name else None),  # Install Path
                                    gr.update(value=default_subfolder, interactive=True)  # Sub Folder List
                                )

    return (
        gr.update(value=None, interactive=False),  # Model File Name Textbox
        gr.update(value=None),  # Download URL Textbox
        gr.update(value=None),  # Model ID Textbox
        gr.update(value=None),  # sha256 textbox
        gr.update(interactive=False, visible=True),  # Download Button
        gr.update(interactive=False, visible=False),  # Delete Button
        gr.update(interactive=False, value=None),  # Install Path
        gr.update(choices=None, value=None, interactive=False)  # Sub Folder List
    )

def get_proxies():
    custom_proxy = getattr(opts, 'custom_civitai_proxy', '')
    disable_ssl = getattr(opts, 'disable_sll_proxy', False)
    cabundle_path = getattr(opts, 'cabundle_path_proxy', '')

    ssl = True
    proxies = {}
    if custom_proxy:
        if not disable_ssl:
            if cabundle_path:
                ssl = os.path.exists(cabundle_path)  # Check if cabundle_path is a valid file
        else:
            ssl = False
        proxies = {
            'http': custom_proxy,
            'https': custom_proxy,
        }
    return proxies, ssl

def get_headers(referer=None, no_api=None):
    api_key = getattr(opts, 'custom_api_key', '')
    headers = {
        'Connection': 'keep-alive',
        'Sec-Ch-Ua-Platform': 'Windows',
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/121.0.0.0 Safari/537.36',
        'Content-Type': 'application/json'
    }
    if referer:
        headers['Referer'] = f"https://{get_civitai_domain()}/models/{referer}"
    if api_key and not no_api:
        headers['Authorization'] = f"Bearer {api_key}"

    return headers

def _safe_api_url(api_url):
    """Log a request endpoint without credentials, query tokens or fragments."""
    value = str(api_url or '')
    if not value.startswith(('http://', 'https://')):
        value = f'https://{value}'
    try:
        parsed = urllib.parse.urlsplit(value)
        return f'{parsed.scheme}://{parsed.hostname or "unknown"}{parsed.path}'
    except ValueError:
        return '<invalid URL>'


def request_civit_api(api_url=None, skip_error_check=False):
    headers = get_headers()
    proxies, ssl = get_proxies()
    max_attempts = 3
    base_backoff_seconds = 2
    endpoint = _safe_api_url(api_url)

    for attempt in range(1, max_attempts + 1):
        started = time.monotonic()
        print(f'[CivitAI API] GET {endpoint} (attempt {attempt}/{max_attempts})')
        try:
            response = requests.get(api_url, headers=headers, timeout=(60, 30), proxies=proxies, verify=ssl)
            print(f'[CivitAI API] HTTP {response.status_code} for {endpoint} ({time.monotonic() - started:.1f}s)')
            if response.status_code == 429:
                retry_after = response.headers.get('Retry-After', 'not provided')
                print(f'[CivitAI API] Rate limited (HTTP 429); Retry-After={retry_after}. Wait before searching again.')
                return 'rate_limited'
            # Even legacy skip_error_check callers must see HTTP failures.
            response.raise_for_status()
            if not response.text or response.text.strip() == '':
                print(f"CivitAI API returned empty response for: {endpoint}")
                return 'error'
            response.encoding = 'utf-8'
            try:
                data = json.loads(response.text)
            except json.JSONDecodeError:
                print(f'[CivitAI API] Non-JSON response for {endpoint}. The service may be unavailable.')
                return 'offline'
            return data

        except requests.exceptions.HTTPError as e:
            if e.response.status_code == 404:
                print(f"Model not found (404): {endpoint}")
                return 'not_found'
            
            if e.response.status_code in [500, 502, 503, 504]:
                if attempt < max_attempts:
                    wait_time = base_backoff_seconds * (2 ** (attempt - 1))
                    print(f"[CivitAI Browser Neo] - HTTP {e.response.status_code} Error (attempt {attempt}/{max_attempts}). Retrying in {wait_time}s...")
                    time.sleep(wait_time)
                    continue
            
            print(f"HTTP Error {e.response.status_code}: {endpoint}")
            return 'error'

        except requests.exceptions.Timeout:
            if attempt < max_attempts:
                wait_time = base_backoff_seconds * attempt
                print(f"Request timed out (attempt {attempt}/{max_attempts}). Retrying in {wait_time}s...")
                time.sleep(wait_time)
                continue
            print('The request timed out. Please try again later.')
            return 'timeout'

        except requests.exceptions.RequestException as e:
            error_text = str(e)
            dns_resolution_error = (
                'NameResolutionError' in error_text
                or 'Failed to resolve' in error_text
                or 'Temporary failure in name resolution' in error_text
                or ('Max retries exceeded' in error_text and 'NameResolutionError' in error_text)
                or ('Max retries exceeded' in error_text and 'Failed to resolve' in error_text)
            )

            if dns_resolution_error and attempt < max_attempts:
                wait_time = base_backoff_seconds * attempt
                print(f"[CivitAI Browser Neo] - DNS resolution failed (attempt {attempt}/{max_attempts}). Retrying in {wait_time}s...")
                time.sleep(wait_time)
                continue

            print(f"[CivitAI API] {type(e).__name__} while requesting {endpoint}")
            if dns_resolution_error:
                print(f"[CivitAI Browser Neo] - DNS resolution failed (attempt {max_attempts}/{max_attempts}). No more retries.")
                return 'dns_error'
            return 'error'

    return 'error'

## === ANXETY EDITs ===
def inject_removed_banner(html: str) -> str:
    """Prepend a 'removed by owner' warning banner to existing model HTML."""
    banner = (
        '<div style="background:rgba(229,115,115,0.15);border:1px solid #e57373;border-radius:8px;'
        'padding:12px 16px;margin:0 0 16px 0;display:flex;align-items:center;gap:10px;">'
        '<span style="font-size:20px;">&#9888;&#65039;</span>'
        '<div>'
        '<strong style="color:#e57373;">This resource has been removed by its owner</strong><br>'
        '<span style="font-size:12px;color:var(--body-text-color-subdued);">'
        'Showing cached local data. The model file is still available locally.'
        '</span></div></div>'
    )
    target = '<div class="info-section"'
    if target in html:
        return html.replace(target, banner + target, 1)
    # fallback: prepend to body content
    return banner + html


def api_error_msg(input_string):
    div = '<div style="color: white; font-family: var(--font); font-size: 24px; text-align: center; margin: 50px !important;">'
    if input_string == 'not_found':
        return div + 'Model ID not found on CivitAI.<br>Maybe the model doesn\'t exist on CivitAI?</div>'
    elif input_string == 'removed':
        return div + 'This resource has been removed by its owner.<br>No local cached data was found for this model.</div>'
    elif input_string == 'path_not_found':
        return div + 'Local model not found.<br>Could not locate the model path.</div>'
    elif input_string == 'timeout':
        return div + 'The CivitAI-API has timed out, please try again.<br>The servers might be too busy or down if the issue persists.</div>'
    elif input_string == 'offline':
        return div + 'The CivitAI servers are currently offline.<br>Please try again later.</div>'
    elif input_string == 'no_items':
        return div + 'Failed to retrieve any models from CivitAI<br>The servers might be too busy or down if the issue persists.</div>'
    elif input_string == 'no_results':
        return div + 'No models to display.<br>Check the search filters; versions without downloadable files are not shown.</div>'
    elif input_string == 'rate_limited':
        return div + 'CivitAI rate limit reached (HTTP 429).<br>Wait before searching again. Check the terminal for Retry-After.</div>'
    elif input_string == 'invalid_url':
        return div + 'Invalid or unsupported model URL.<br>Paste a model link from a supported browser source.</div>'
    elif input_string == 'invalid_hash':
        return div + 'Invalid SHA256 hash format.<br>Please enter a valid 64-character hexadecimal hash.</div>'
    elif input_string == 'sha256_not_found':
        return div + 'No model found with this SHA256 hash.<br>The model might not exist on CivitAI or the hash might be incorrect.</div>'
    elif input_string == 'user_not_found':
        return div + 'No models found for this user on CivitAI.<br>Please check the correctness of the user name.</div>'
    elif input_string == 'dns_error':
        return div + 'Temporary DNS resolution failure while contacting CivitAI.<br>Please check your network/DNS and try again in a few seconds.</div>'
    else:
        return div + 'The selected browser source failed to respond due to an error.<br>Check the logs for more details.</div>'
