import subprocess
import threading
import hashlib
import requests
import urllib.parse
import platform
import random
import stat
import json
import time
import re
import os
from html import escape
from pathlib import Path

import gradio as gr

# === WebUI imports ===
from modules.shared import opts, cmd_opts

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
import scripts.civitai_file_manage as _file  # noqa: E402
import scripts.civitai_global as gl  # noqa: E402
import scripts.civitai_api as _api  # noqa: E402
import scripts.download_log as _dl_log  # noqa: E402
from scripts.civitai_api import is_model_nsfw  # noqa: E402
from scripts.civitai_global import print, debug_print  # noqa: E402

try:
    from zip_unicode import ZipHandler
except ImportError:
    print('Python module "ZipUnicode" has not been imported correctly, please try to restart or install it manually.')


total_count = 0
current_count = 0
dl_manager_count = 0

# threading.Event: SET = not downloading (safe to cancel/cleanup), CLEARED = download in progress
_not_downloading = threading.Event()
_not_downloading.set()

def random_number(prev=None):
    number = str(random.randint(10000, 99999))
    while number == prev:
        number = str(random.randint(10000, 99999))

    return number


def resolve_ambiguity(choice_index):
    """Resolve a queued item's ambiguous SHA choice and trigger resume of download thread.

    Returns outputs: download_progress HTML, current_model, download_finish trigger, queue_trigger
    """
    try:
        idx = int(str(choice_index).strip())
    except Exception:
        return gr.update(value=''), gr.update(value=None), gr.update(value=None), gr.update(value=None)

    for item in gl.download_queue:
        if item.get('ambiguous_candidates') and not item.get('ambiguous_selected'):
            candidates = item.get('ambiguous_candidates')
            if idx < 0 or idx >= len(candidates):
                break
            c = candidates[idx]
            # Apply chosen candidate
            try:
                item['dl_url'] = c.get('downloadUrl') or item.get('dl_url')
                item['model_id'] = int(c.get('modelId')) if c.get('modelId') else item.get('model_id')
            except Exception:
                pass
            item['version_name'] = c.get('version_name') or item.get('version_name')
            # Update sha256 and filename if the chosen candidate differs (defensive:
            # candidate may reference a different file within the same version)
            cand_sha = c.get('sha256')
            if cand_sha and cand_sha.upper() != (item.get('model_sha256') or '').upper():
                item['model_sha256'] = cand_sha.upper()
                debug_print(f"[Ambiguity] Updated SHA256 for '{item.get('model_name')}': {cand_sha[:12]}…")
            cand_fname = c.get('file_name')
            if cand_fname and cand_fname != item.get('model_filename'):
                item['model_filename'] = _api.cleaned_name(cand_fname)
                debug_print(f"[Ambiguity] Updated filename for '{item.get('model_name')}': {item['model_filename']}")
            item['ambiguous_selected'] = True

            # Clear ambiguity HTML and resume download by nudging download_finish
            return gr.update(value=''), gr.update(value=item.get('model_name')), gr.update(value=random_number()), gr.update(value=None)

    return gr.update(value=''), gr.update(value=None), gr.update(value=None), gr.update(value=None)


gl.init()


rpc_secret = "R7T5P2Q9K6"
try:
    queue = not cmd_opts.no_gradio_queue
except AttributeError:
    queue = not cmd_opts.disable_queue
except:
    queue = True


## === ANXETY EDITs ===

def start_aria2_rpc():
    if not getattr(opts, "use_aria2", True):
        return

    start_file = os.path.join(aria2path, '_')
    running_file = os.path.join(aria2path, 'running')
    null = open(os.devnull, 'w')

    if os.path.exists(running_file):
        try:
            if os_type == 'Linux':
                env = os.environ.copy()
                env['PATH'] = '/usr/bin:' + env['PATH']
                subprocess.Popen('pkill aria2', shell=True, env=env)
            else:
                subprocess.Popen(stop_rpc, stdout=null, stderr=null)
            time.sleep(1)
        except Exception as e:
            print(f"Failed to stop Aria2 RPC : {e}")
    else:
        if os.path.exists(start_file):
            os.rename(start_file, running_file)
            return
        else:
            with open(start_file, 'w', encoding='utf-8'):
                pass

    try:
        show_log = getattr(opts, 'show_log', False)
        aria2_flags = getattr(opts, 'aria2_flags', '')
        cmd = f'"{aria2}" --enable-rpc --rpc-listen-all --rpc-listen-port=24000 --rpc-secret {rpc_secret} --check-certificate=false --ca-certificate=" " --file-allocation=none {aria2_flags}'
        subprocess_args = {'shell': True}
        if not show_log:
            subprocess_args.update({'stdout': subprocess.DEVNULL, 'stderr': subprocess.DEVNULL})

        subprocess.Popen(cmd, **subprocess_args)
        if os.path.exists(running_file):
            print('Aria2 RPC restarted')
        else:
            print('Aria2 RPC started')
    except Exception as e:
        print(f"Failed to start Aria2 RPC server: {e}")

aria2path = Path(__file__).resolve().parents[1] / 'aria2'
os_type = platform.system()

if os_type == 'Windows':
    aria2 = os.path.join(aria2path, 'win', 'aria2.exe')
    stop_rpc = 'taskkill /im aria2.exe /f'
    start_aria2_rpc()
elif os_type == 'Linux':
    aria2 = os.path.join(aria2path, 'lin', 'aria2')
    st = os.stat(aria2)
    os.chmod(aria2, st.st_mode | stat.S_IEXEC)
    stop_rpc = 'pkill aria2'
    start_aria2_rpc()

class TimeOutFunction(Exception):
    pass

def create_model_item(dl_url, model_filename, install_path, model_name, version_name, model_sha256, model_id, create_json, from_batch=False, old_file_path=None, version_id=None, origin='browser'):
    global dl_manager_count
    if model_sha256:
        model_sha256 = model_sha256.upper()
    if model_sha256 == 'UNKNOWN':
        model_sha256 = None

    filtered_items = []
    main_folder = None

    for item in _all_known_items(origin):
        if _api.model_id_matches(item.get('id'), model_id):
            filtered_items.append(item)
            content_type = item['type']
            desc = item['description']
            main_folder = _api.contenttype_folder(content_type, desc)
            break

    if main_folder is None:
        debug_print(f"create_model_item: model {model_id} not found in any tab dataset — skipped")
        return None

    sub_folder = os.path.normpath(os.path.relpath(install_path, main_folder))

    model_json = {'items': filtered_items}

    # Duplicate guard
    for item in gl.download_queue:
        if item['dl_url'] == dl_url:
            return None

    dl_manager_count += 1

    item = {
        'dl_id': dl_manager_count,
        'dl_url': dl_url,
        'model_filename': model_filename,
        'install_path': install_path,
        'model_name': model_name,
        'version_name': version_name,
        'model_sha256': model_sha256,
        'model_id': model_id,
        'version_id': version_id,
        'create_json': create_json,
        'model_json': model_json,
        'model_versions': None,        # fetched lazily in download_create_thread
        'preview_html': '',            # fetched lazily in download_create_thread
        'existing_path': install_path, # fetched lazily in download_create_thread
        'from_batch': from_batch,
        'sub_folder': sub_folder,
        '_api_ready': False,
        'old_file_path': old_file_path,  # retention: path of old file being replaced (may differ from new filename)
        'origin': origin,  # which tab started this download ('browser' | 'local') — drives per-tab progress bars
    }

    _dl_log.log_queued(item)
    return item


def _pick_filtered_or_first(versions_list, base_filter):
    """Newest version whose baseModel is in base_filter, else the first version.

    versions_list is newest-first, so the first match is the newest match. Keeps a
    filtered bulk download from grabbing a newer version of an UNSELECTED base
    (e.g. Anima/Chroma when the user filtered Illustrious/NoobAI in the search).
    """
    if base_filter:
        base_values = (
            base_filter
            if isinstance(base_filter, (list, tuple, set))
            else [base_filter]
        )
        wanted = {str(b).strip().lower() for b in base_values if b}
        if wanted:
            for ver in versions_list:
                if (ver.get('baseModel') or '').strip().lower() in wanted:
                    return ver
    return versions_list[0]


def _resolve_versions_to_download(versions_list, model_folder, base_filter=None, installed_scan=None):
    """Return the list of model versions to download for a batch update.

    For models with multiple installed families (e.g. Pony V1 AND Illustrious V1
    on the same page), returns the latest available version for each installed
    family so every family is updated in one batch action.

    Falls back to [versions_list[0]] (original behaviour) when:
    - The model folder cannot be scanned, or
    - No family-tagged installed versions are detected.
    """
    if not versions_list:
        return []

    # Collect SHA256 hashes AND cached modelVersionIds from local JSON files in the
    # model folder. The cached versionId is a second identity signal: when a sidecar
    # lacks a sha256 (or it diverges), matching by versionId still lets us detect the
    # installed family/baseModel — aligning this with version_match, so an installed
    # model never falls through to the global-newest version (wrong family) fallback.
    if installed_scan is not None:
        # Batch path: reuse the index built once for the whole download (no per-model walk).
        installed_hashes, installed_cached_ver_ids = installed_scan
    else:
        installed_hashes = set()
        installed_cached_ver_ids = set()
        if model_folder and os.path.isdir(str(model_folder)):
            for root, _, files in os.walk(str(model_folder), followlinks=True):
                for fname in files:
                    if fname.endswith('.json'):
                        try:
                            data = _api.safe_json_load(os.path.join(root, fname))
                            if data:
                                sha = data.get('sha256', '')
                                if sha:
                                    installed_hashes.add(sha.upper())
                                vid = data.get('modelVersionId')
                                if vid is not None:
                                    try:
                                        installed_cached_ver_ids.add(int(vid))
                                    except (ValueError, TypeError):
                                        pass
                        except Exception:
                            pass

    if not installed_hashes and not installed_cached_ver_ids:
        return [_pick_filtered_or_first(versions_list, base_filter)]

    # An active Browser base-model filter is an explicit download choice. Resolve
    # that lineage before considering other installed families; otherwise an
    # up-to-date SDXL version on disk can suppress a selected Pony/Illustrious
    # version from the filtered Browser results.
    base_values = (
        base_filter
        if isinstance(base_filter, (list, tuple, set))
        else ([base_filter] if base_filter else [])
    )
    wanted_bases = {
        str(base).strip().lower()
        for base in base_values
        if base
    }
    if wanted_bases:
        filtered_versions = [
            version
            for version in versions_list
            if (version.get('baseModel') or '').strip().lower() in wanted_bases
        ]
        if filtered_versions:
            candidate = filtered_versions[0]
            candidate_installed = candidate.get('id') in installed_cached_ver_ids
            if not candidate_installed:
                candidate_installed = any(
                    (file_entry.get('hashes', {}).get('SHA256') or '').upper()
                    in installed_hashes
                    for file_entry in candidate.get('files', [])
                )
            return [] if candidate_installed else [candidate]

    # Build two parallel maps:
    #  - family  (extracted from version name) — more precise when it works
    #  - baseModel (CivitAI field)             — reliable fallback when author renames
    latest_by_family = {}
    latest_by_base   = {}
    installed_families = set()
    installed_bases    = set()
    installed_ver_ids  = set()   # version IDs that are already on disk

    for ver in versions_list:
        ver_name = ver.get('name', '')
        family, _ = _file.extract_version_from_ver_name(ver_name)
        bm = (ver.get('baseModel') or '').strip()
        vid = ver.get('id')

        if family and family not in latest_by_family:
            latest_by_family[family] = ver
        if bm and bm not in latest_by_base:
            latest_by_base[bm] = ver

        is_installed = vid in installed_cached_ver_ids
        if not is_installed:
            for file_entry in ver.get('files', []):
                sha = file_entry.get('hashes', {}).get('SHA256', '').upper()
                if sha and sha in installed_hashes:
                    is_installed = True
                    break
        if is_installed:
            installed_ver_ids.add(vid)
            if family:
                installed_families.add(family)
            if bm:
                installed_bases.add(bm)

    # --- Phase 1: family-based resolution (preferred, more precise) ---
    seen_ids = set()
    family_result = []
    for fam in installed_families:
        ver = latest_by_family.get(fam)
        if ver:
            vid = ver.get('id')
            if vid not in seen_ids:
                family_result.append(ver)
                seen_ids.add(vid)

    # If family resolution finds something NEW (different from installed), use it.
    family_updates_anything = any(
        ver.get('id') not in installed_ver_ids for ver in family_result
    )
    if family_updates_anything:
        # Only the families that actually have something new: an up-to-date family
        # (e.g. Anima next to a behind MOSS) must not be re-downloaded.
        return [ver for ver in family_result if ver.get('id') not in installed_ver_ids]

    # --- Phase 2: baseModel fallback (author renamed version scheme) ---
    seen_ids = set()
    base_result = []
    for bm in installed_bases:
        ver = latest_by_base.get(bm)
        if ver:
            vid = ver.get('id')
            if vid not in seen_ids:
                base_result.append(ver)
                seen_ids.add(vid)

    # Mirror Phase 1: only return the base-resolved versions when at least one is NEW.
    # Without this, an already-installed up-to-date model (Phase 1 found nothing new)
    # falls through here and re-downloads its newest version (which is the installed
    # one) — the "Download all selected re-downloads an installed model" bug.
    base_updates_anything = any(
        ver.get('id') not in installed_ver_ids for ver in base_result
    )
    if base_updates_anything:
        return [ver for ver in base_result if ver.get('id') not in installed_ver_ids]

    # Installed but already up to date across every detected family/base → nothing to do.
    # (Only reachable when some version of THIS model is on disk.)
    if installed_families or installed_bases:
        return []

    # Not installed at all → fresh download of the newest (filtered) version.
    return [_pick_filtered_or_first(versions_list, base_filter)]


def _all_known_items(preferred_origin=None):
    """Return model items without leaking Local filters into Browser downloads.

    Browser selections are valid only against the Browser page that rendered their
    checkboxes. Falling back to ``gl.local_json_data`` made a stale hidden Browser
    selection resolve only the subset currently present under the Local filters.

    Local/update actions still keep the Browser dataset as a compatibility fallback
    for the legacy Update Mode, but prefer their own self-contained dataset first.
    """
    browser_data = gl.json_data if isinstance(gl.json_data, dict) else {}
    local_data = getattr(gl, 'local_json_data', None)
    local_data = local_data if isinstance(local_data, dict) else {}

    browser_items = list(browser_data.get('items', []))
    local_items = list(local_data.get('items', []))

    if preferred_origin == 'browser':
        return browser_items
    if preferred_origin == 'local':
        return local_items + browser_items
    return browser_items + local_items


def custom_download_filename(requested, api_filename):
    """Sanitized user-chosen filename for a download, or None to keep the API name.

    Only the basename is used, and the API file's extension is appended when the
    user typed the name without it (e.g. 'ABG_Krea2' -> 'ABG_Krea2.safetensors').
    """
    requested = os.path.basename((requested or '').strip().replace('\\', '/'))
    if not requested or not api_filename:
        return None
    ext = os.path.splitext(api_filename)[1]
    if ext and os.path.splitext(requested)[1].lower() != ext.lower():
        requested += ext
    name = _api.cleaned_name(requested)
    if not os.path.splitext(name)[0] or name == api_filename:
        return None
    return name


def _unique_queue_filename(install_path, filename, version_name):
    """Queue-aware wrapper around _api.unique_download_filename."""
    queued = [os.path.join(str(it.get('install_path') or ''), str(it.get('model_filename') or ''))
              for it in gl.download_queue]
    return _api.unique_download_filename(install_path, filename, version_name, queued)


def _adds_file_to_installed_version(version_id, file_sha256, installed_index):
    """True when the queued file belongs to a version that is already installed but
    is not itself on disk: one version can ship several files (two training epochs,
    fp16 and fp8...), and downloading one more of them must not replace the one the
    user already has."""
    if not installed_index or version_id is None or not file_sha256:
        return False
    try:
        installed_version = int(version_id) in installed_index.get('ver_ids', set())
    except (TypeError, ValueError):
        return False
    return installed_version and str(file_sha256).upper() not in installed_index.get('hashes', set())


def selected_to_queue(model_list, subfolder, download_start, create_json, current_html, forced_version_ids=None, keep_installed=False, origin='browser', base_filter=None, forced_file_labels=None, forced_file_names=None, extra_version_ids=None, extras_only=False):
    """Enqueue models for download.

    Args:
        forced_version_ids: Optional dict mapping model_id (str) -> list of version IDs.
            When provided, those specific versions are used instead of auto-resolution.
        forced_file_names: Optional dict mapping model_id (str) -> filename to save as.
            Applied only when a single version is queued for that model, so two
            versions never end up under the same name.
        keep_installed: When True, do NOT resolve/pass the old installed file path, so the
            currently-installed version is kept alongside the newly downloaded one
            (retention is skipped). Default False = replace the old version.
        origin: which tab initiated the download ('browser' | 'local') — carried on each
            queue item so the UI can show progress only in the originating tab.
        extra_version_ids: Optional dict mapping model_id (str) -> version IDs the user
            ticked in the detail panel's version checklist. For those models they
            replace auto-resolution and are queued as ADDITIONS: no retention (nothing
            installed is replaced), the API filename, and a version suffix when the
            name would collide with another queued or existing file.
        extras_only: queue only the extra versions (the panel already queued the
            version it shows through download_start).
    """
    global total_count, current_count
    if gl.download_queue:
        number = download_start
    else:
        number = random_number(download_start)
        total_count = 0
        current_count = 0

    model_list = json.loads(model_list)
    requested_count = len(model_list)
    enqueued_count = 0
    skipped_names = []
    already_current_names = []
    left_behind = []  # (model_name, count) — other versions on the page not queued

    ## === ANXETY EDITs ===
    known_items = _all_known_items(origin)
    # Scan the model tree ONCE for the whole batch (installed hashes/version-ids for
    # version resolution + modelId->paths for retention), instead of re-walking it
    # per model in _resolve_versions_to_download and find_installed_file_by_model_id.
    _batch_index = _file.build_installed_index()
    _batch_scan = (_batch_index['hashes'], _batch_index['ver_ids'])
    for model_string in model_list:
        model_name, model_id = _api.extract_model_info(model_string)
        item_found = None
        for item in known_items:
            if _api.model_id_matches(item.get('id'), model_id):
                item_found = item
                break

        if not item_found:
            skipped_names.append(model_name)
            debug_print(f"Skipped model {model_name} ({model_id}) — not found in json_data")
            continue

        desc = item_found['description']
        content_type = item_found['type']
        is_nsfw = is_model_nsfw(item_found)
        creator = item_found.get('creator', {})
        model_uploader = creator.get('username', 'Unknown')
        versions_list = item_found.get('modelVersions', [])

        if not versions_list:
            skipped_names.append(model_name)
            continue

        model_folder = _api.contenttype_folder(content_type, desc)

        # Resolve which versions to download
        if extras_only or str(model_id) in (extra_version_ids or {}):
            # Ticked in the panel's version checklist: those versions ARE the choice
            # for this model, so auto-resolution steps aside.
            versions_to_download = []
        elif forced_version_ids and str(model_id) in forced_version_ids:
            # Revamp: user selected specific versions from the update-mode card
            selected_ids = forced_version_ids[str(model_id)]
            versions_to_download = [v for v in versions_list if v.get('id') in selected_ids]
        else:
            # Auto-resolve: one per installed family for multi-family models
            versions_to_download = _resolve_versions_to_download(
                versions_list, model_folder, base_filter=base_filter, installed_scan=_batch_scan)

        wanted_extras = [str(x) for x in (extra_version_ids or {}).get(str(model_id), [])]
        resolved_ids = {str(v.get('id')) for v in versions_to_download}
        extra_versions = [v for v in versions_list
                          if str(v.get('id')) in wanted_extras and str(v.get('id')) not in resolved_ids]

        if not versions_to_download and not extra_versions:
            if forced_version_ids and str(model_id) in forced_version_ids:
                skipped_names.append(model_name)
                debug_print(
                    f"Skipped model {model_name} ({model_id}) — selected version not found"
                )
            else:
                already_current_names.append(model_name)
                debug_print(
                    f"Skipped model {model_name} ({model_id}) — already installed and up to date"
                )
            continue

        queued_ids_for_model = set()
        for version, is_extra in ([(v, False) for v in versions_to_download]
                                  + [(v, True) for v in extra_versions]):
            version_name = version.get('name')
            version_id = version.get('id')
            output_basemodel = version.get('baseModel')
            files = version.get('files', [])
            chosen_file = None

            forced_label = None if is_extra else (forced_file_labels or {}).get(str(model_id))
            if forced_label and files:
                chosen_file = _api.find_file_by_label(files, forced_label)

            if not chosen_file:
                chosen_file = next((f for f in files if f.get('primary', False)), None)
            if not chosen_file and files:
                chosen_file = files[0]

            if chosen_file:
                model_filename = _api.cleaned_name(chosen_file.get('name'))
                if len(versions_to_download) == 1 and not is_extra:
                    model_filename = custom_download_filename(
                        (forced_file_names or {}).get(str(model_id)), model_filename) or model_filename
                model_sha256 = chosen_file.get('hashes', {}).get('SHA256')
                dl_url = chosen_file.get('downloadUrl')
            else:
                skipped_names.append(f"{model_name} ({version_name})")
                continue

            # Check if auto-organization is enabled
            auto_organize = getattr(opts, 'civitai_neo_auto_organize', False)
            # Detect wildcards by content_type OR by resolved folder path (double protection
            # in case content_type is None or uses an unexpected casing/variant)
            is_wildcard = (content_type == 'Wildcards') or ('wildcard' in str(model_folder).lower())
            wildcard_by_base = getattr(opts, 'civitai_neo_wildcard_organize_by_base', False)
            from_batch = True  # default: treat as batch (no manual subfolder)

            if auto_organize and output_basemodel and (not is_wildcard or wildcard_by_base):
                # Use auto-organization: determine folder from baseModel
                from scripts.civitai_file_manage import base_model_folder, categorize_lora_by_tags, get_lora_category_from_sidecar
                base_folder = base_model_folder(model_folder, output_basemodel)
                if base_folder:
                    # Optional LoRA category subfolder based on tags
                    lora_category_sort = getattr(opts, 'civitai_neo_lora_category_sort', False)
                    if lora_category_sort and content_type in _api.LORA_CONTENT_TYPES:
                        tags = version.get('tags', []) or []
                        # Honor any manual category saved on an existing installed file,
                        # and fall back to persisted modelTags if the API response has none.
                        manual_category = None
                        installed_paths = (
                            _batch_index.get('by_model_id', {}).get(int(model_id), [])
                            if _batch_index and str(model_id).lstrip('-').isdigit()
                            else []
                        )
                        for installed_path in installed_paths:
                            manual_category = get_lora_category_from_sidecar(installed_path)
                            if manual_category:
                                break
                            if not tags:
                                tags = _file._read_model_tags_from_sidecar(installed_path)
                        # manual_category stays None for a model that is not
                        # installed yet, which is the common case for a download.
                        # That used to disable the heuristic outright, so this
                        # option only ever sorted re-downloads of LoRAs the user
                        # had already categorized by hand; None now means "auto".
                        category = categorize_lora_by_tags(tags, manual_category=manual_category)
                        if category:
                            base_folder = os.path.join(base_folder, category)
                    if not base_folder.startswith(os.sep):
                        base_folder = os.sep + base_folder
                    install_path = str(model_folder) + base_folder
                else:
                    install_path = str(model_folder)
            else:
                # Original behavior: use custom subfolders or default
                default_subfolder = _api.sub_folder_value(content_type, desc)
                if default_subfolder != 'None':
                    default_subfolder = _file.convertCustomFolder(default_subfolder, output_basemodel, is_nsfw, model_uploader, model_name, model_id, version_name, version_id)

                if subfolder and subfolder != 'None' and subfolder != 'Only available if the selected files are of the same model type':
                    from_batch = False
                    if platform.system() == 'Windows':
                        subfolder = re.sub(r'[/:*?"<>|]', '', subfolder)
                    if not subfolder.startswith(os.sep):
                        subfolder = os.sep + subfolder
                    install_path = str(model_folder) + subfolder
                else:
                    from_batch = True
                    if default_subfolder != 'None':
                        install_path = str(model_folder) + default_subfolder
                    else:
                        install_path = str(model_folder)

            # Wildcards: place each download into its own subfolder
            # (e.g. wildcards/emotion-pack/emotion-pack.txt)
            # compatible with sd-dynamic-prompts __subfolder/name__ syntax
            if is_wildcard and getattr(opts, 'civitai_neo_wildcard_own_folder', True):
                safe_name = re.sub(r'[<>:"/\\|?*]', '', model_name).strip()
                safe_name = re.sub(r'_{2,}', '_', safe_name)  # avoid __ delimiter collision with sd-dynamic-prompts
                if safe_name:
                    install_path = os.path.join(install_path, safe_name)

            # For update-mode queuing: find the old installed file path from gl.update_items
            # so retention can be applied even when old and new filenames differ.
            # keep_installed=True skips this entirely → old version is kept alongside the new.
            # Retention never crosses baseModel: one model page can hold an Anima and a
            # MOSS Image version, and downloading one must never delete the other. Only an
            # installed file of the SAME baseModel counts as the old version; anything we
            # cannot classify is kept.
            old_file_path = None
            if is_extra or _adds_file_to_installed_version(version_id, model_sha256, _batch_index):
                # An extra version is an addition, never an update: keep whatever
                # is installed and never overwrite a same-named file. The same goes for
                # another file of a version that is already installed (e.g. a second
                # training epoch): it sits next to the installed file, never replaces it.
                model_filename = _unique_queue_filename(install_path, model_filename, version_name)
            elif not keep_installed and output_basemodel:
                if gl.update_items:
                    for _upd in gl.update_items:
                        if not _api.model_id_matches(_upd.get('model_id'), model_id):
                            continue
                        candidate = _upd.get('old_file', '') or None
                        if candidate and _file.same_base_model(
                                _file.installed_base_model(candidate, versions_list, index=_batch_index),
                                output_basemodel):
                            old_file_path = candidate
                            break

                # Fallback: no update-scan ran (e.g. update triggered from Local Models), so
                # locate the currently-installed file for this model on disk so retention can
                # still remove/trash the old version when the new filename differs.
                if not old_file_path:
                    old_file_path = _file.find_installed_file_by_model_id(
                        model_id, model_filename, index=_batch_index,
                        base_model=output_basemodel, versions_list=versions_list) or None

            model_item = create_model_item(dl_url, model_filename, install_path, model_name, version_name, model_sha256, model_id, create_json, from_batch, old_file_path=old_file_path, version_id=version_id, origin=origin)
            if model_item:
                gl.download_queue.append(model_item)
                total_count += 1
                enqueued_count += 1
                queued_ids_for_model.add(version_id)
            else:
                skipped_names.append(f"{model_name} ({version_name})")
                debug_print(f"Skipped model {model_name} ({model_id}){f' version {version_name}' if version_name else ''} due to processing error")

        if origin == 'browser' and queued_ids_for_model and not extras_only:
            left = _api.count_versions_left_behind(versions_list, queued_ids_for_model, base_filter, _batch_index)
            if left:
                left_behind.append((model_name, left))

    html = download_manager_html(current_html)
    notices = []
    if already_current_names:
        names_str = ', '.join(escape(str(name)) for name in already_current_names[:5])
        names_str += '…' if len(already_current_names) > 5 else ''
        notices.append(
            f'<div style="background:#172d3a;border:1px solid #34708f;border-radius:6px;'
            f'padding:8px 12px;margin:4px 0;color:#9fdcff;font-size:13px;">'
            f'ℹ️ {len(already_current_names)} selected model(s) already installed and up to date: {names_str}'
            f'</div>'
        )
    if skipped_names:
        names_str = ', '.join(escape(str(name)) for name in skipped_names[:5])
        names_str += '…' if len(skipped_names) > 5 else ''
        notices.append(
            f'<div style="background:#3a1a1a;border:1px solid #8b3030;border-radius:6px;'
            f'padding:8px 12px;margin:4px 0;color:#ff9999;font-size:13px;">'
            f'⚠️ Skipped {len(skipped_names)} model(s) — could not load info: {names_str}'
            f'</div>'
        )
    if left_behind and requested_count > 1:
        rows = ''.join(
            f'<div>• {escape(str(name))} — {n} more version{"s" if n != 1 else ""}</div>'
            for name, n in left_behind[:8]
        )
        more = f'<div>…and {len(left_behind) - 8} more</div>' if len(left_behind) > 8 else ''
        notices.append(
            f'<div style="background:#1e1b3a;border:1px solid #4f46e5;border-radius:6px;'
            f'padding:8px 12px;margin:4px 0;color:#c7d2fe;font-size:13px;">'
            f'📚 {len(left_behind)} queued model(s) have other versions you did not download. '
            f'Open the model and tick them under "Versions to download" to add them.{rows}{more}'
            f'</div>'
        )
    if notices:
        html = html.rsplit('</div>', 1)[0] + ''.join(notices) + '</div>'

    print(
        f"[batch:{origin}] received={requested_count} enqueued={enqueued_count} "
        f"already_current={len(already_current_names)} skipped={len(skipped_names)}"
    )

    return (
        gr.update(interactive=False, visible=False),  # Download Button
        gr.update(interactive=True, visible=True),  # Cancel Button
        gr.update(interactive=True if len(gl.download_queue) > 1 else False, visible=True),  # Cancel All Button
        gr.update(value=number),  # Download Start Trigger
        gr.update(value='<div style="min-height: 100px;"></div>'),  # Download Progress
        gr.update(value=html)  # Download Manager HTML
    )


def _build_model_list_for_update(items):
    """Convert gl.update_items entries into a JSON model_list for selected_to_queue."""
    model_list = []
    for item in items:
        # Each entry needs to look like "Model Name (model_id)"
        model_list.append(f"{item['model_name']} ({item['model_id']})")
    return json.dumps(model_list)


def update_all_models(download_start, create_json, current_html, keep_installed=False):
    """Enqueue all models in gl.update_items for update (respects retention policy)."""
    items = list(gl.update_items)
    if not items:
        html = download_manager_html(current_html)
        number = download_start
        return (
            gr.update(interactive=False, visible=False),
            gr.update(interactive=False, visible=False),
            gr.update(interactive=False, visible=False),
            gr.update(value=number),
            gr.update(value='<div style="min-height: 100px;"></div>'),
            gr.update(value=html)
        )
    model_list_json = _build_model_list_for_update(items)
    return selected_to_queue(model_list_json, None, download_start, create_json, current_html, keep_installed=keep_installed, origin='local')


def _keep_from_mode(update_mode):
    """'Keep installed...' radio value -> keep_installed bool. Default = replace."""
    return str(update_mode or '').strip().lower().startswith('keep')


def update_selected_models(trigger_value, download_start, create_json, current_html, update_mode='Replace installed'):
    """Enqueue only the checked/selected models (by model string list) from Update Mode."""
    keep = _keep_from_mode(update_mode)
    print(f"[CivitAI Browser Neo] update_selected_models triggered with {trigger_value!r}")
    try:
        # Browser Update Mode: plain list of "Name (id)" strings.
        # Local grid: {"scope": "local", "models": [...]} — honors its Base model filter.
        model_list = json.loads(trigger_value)
    except Exception as e:
        print(f"[CivitAI Browser Neo] update_selected_models: failed to parse trigger_value: {e}")
        return update_all_models(download_start, create_json, current_html, keep_installed=keep)
    base_filter = None
    if isinstance(model_list, dict):
        if model_list.get('scope') == 'local':
            base_filter = local_grid_base_filter()
        model_list = model_list.get('models') or []
    if not isinstance(model_list, list):
        model_list = []
    # Defensive: reject empty entries so a race/pagination bug doesn't enqueue a
    # phantom item with an empty model_string.
    filtered = [s for s in model_list if isinstance(s, str) and s.strip()]
    if len(filtered) != len(model_list):
        print(f"[CivitAI Browser Neo] update_selected_models: removed {len(model_list) - len(filtered)} empty entries from {model_list}")
        model_list = filtered
    if not model_list:
        print("[CivitAI Browser Neo] update_selected_models: model_list empty after filtering, falling back to update_all_models")
        return update_all_models(download_start, create_json, current_html, keep_installed=keep)
    print(f"[CivitAI Browser Neo] update_selected_models: enqueuing {len(model_list)} model(s): {model_list}"
          + (f" (base filter {base_filter})" if base_filter else ""))
    return selected_to_queue(json.dumps(model_list), None, download_start, create_json, current_html,
                             keep_installed=keep, origin='local', base_filter=base_filter)


def local_grid_base_filter():
    """Base model filter the Local grid was loaded with (render_local_browser), or None."""
    data = getattr(gl, 'local_json_data', None)
    metadata = (data.get('metadata') or {}) if isinstance(data, dict) else {}
    return list(metadata.get('local_base_filter') or []) or None


def download_single_update(trigger_value, download_start, create_json, current_html, update_mode='Replace installed'):
    """Enqueue a single model update.

    trigger_value formats:
      - Legacy:  'model_id|family'
      - Revamp:  'model_id|family|[456, 789]'  (JSON array of selected version IDs)
      - Revamp+: 'model_id|family|[456]|file_label'  (also forces a specific file)
      - Named:   'model_id|family|[456]|file_label|file_name'  (saves under file_name)
    """
    keep = _keep_from_mode(update_mode)
    if not trigger_value or '|' not in trigger_value:
        html = download_manager_html(current_html)
        number = download_start
        return (
            gr.update(interactive=False, visible=False),
            gr.update(interactive=False, visible=False),
            gr.update(interactive=False, visible=False),
            gr.update(value=number),
            gr.update(value='<div style="min-height: 100px;"></div>'),
            gr.update(value=html)
        )

    # Parse trigger value: model_id|family|json_version_ids|file_label
    try:
        parts = trigger_value.split('|', 4)
        model_id_str = parts[0].strip()
        family_str   = parts[1].strip().upper() if len(parts) > 1 else ''
        version_ids_json = parts[2] if len(parts) > 2 else '[]'
        file_label = (parts[3].strip() or None) if len(parts) > 3 else None
        file_name = (parts[4].strip() or None) if len(parts) > 4 else None
        model_id_int = int(model_id_str)
        selected_version_ids = json.loads(version_ids_json) if version_ids_json else []
    except Exception:
        return update_all_models(download_start, create_json, current_html, keep_installed=keep)  # fallback

    # Resolve the model fresh from the current datasets (the Local browser publishes to
    # gl.local_json_data). We deliberately do NOT consult gl.update_items here: it is a
    # Browser/Maintenance-scan artifact, and a stale entry would otherwise leak a wrong
    # version/retention target into a Local update ("updates misturados"). selected_to_queue
    # auto-resolves the newest version per installed family (or the forced version below).
    item = next((it for it in _all_known_items('local')
                 if str(it.get('id')) == str(model_id_int)), None)
    # 'partial' items only carry the installed version (recovered via by-hash) —
    # "updating" them would re-download the installed version itself. Refuse.
    if item and item.get('partial'):
        print(f"Model {model_id_int} has no full version list (recovered card) — update skipped.")
        item = None
    if not item:
        html = download_manager_html(current_html)
        return (
            gr.update(interactive=False, visible=False),
            gr.update(interactive=False, visible=False),
            gr.update(interactive=False, visible=False),
            gr.update(value=download_start),
            gr.update(value='<div style="min-height: 100px;"></div>'),
            gr.update(value=html)
        )
    model_name = item.get('name') or f'Model {model_id_int}'
    model_list_json = json.dumps([f"{model_name} ({model_id_int})"])

    # If user selected specific versions (revamp), pass them to selected_to_queue
    forced_version_ids = None
    if selected_version_ids:
        forced_version_ids = {str(model_id_int): selected_version_ids}

    forced_file_labels = None
    if file_label:
        forced_file_labels = {str(model_id_int): file_label}

    forced_file_names = None
    if file_name:
        forced_file_names = {str(model_id_int): file_name}

    return selected_to_queue(model_list_json, None, download_start, create_json, current_html, forced_version_ids=forced_version_ids, forced_file_labels=forced_file_labels, forced_file_names=forced_file_names, keep_installed=keep, origin='local')


def gr_progress_threadable():
    """
    Gradio progress bars can no longer be updated from a separate thread,
    so we need to use this to update them from the main thread.
    """

    # Gradio 3 does not need a wrapper
    if not hasattr(gr, '__version__') or int(gr.__version__.split('.')[0]) <= 3:
        return gr.Progress()

    gr_progress = gr.Progress()
    value = [0, None, False]  # progress, desc, has_update

    def progress(p, desc=None):
        value[0] = p
        value[1] = desc
        value[2] = True

    def _update_progress():
        if value[2]:
            try:
                gr_progress(value[0], desc=value[1])
            except Exception:
                # SSE/WebSocket connection dropped (e.g. screen lock, browser lost focus).
                # Silently ignore — the download thread continues unaffected.
                pass
            value[2] = False

    def join(thread):
        _update_progress()
        while thread.is_alive():
            thread.join(timeout=0.1)
            _update_progress()

    progress.join = join

    return progress


def _version_base_model(versions, version_id=None):
    """baseModel of the chosen version, else of the first version that has one.

    One page can publish the same LoRA for several families, so the newest
    version's base model is only a guess when the chosen one is unknown.
    """
    versions = versions or []
    if version_id is not None:
        for ver in versions:
            if str(ver.get('id')) == str(version_id) and ver.get('baseModel'):
                return ver['baseModel']
    return next((ver['baseModel'] for ver in versions if ver.get('baseModel')), None)


def _resolve_auto_organize_path(model_id, install_path, version_id=None):
    """If auto-organize is enabled and the chosen install path is the raw content-type
    root (e.g. Stable-diffusion/), fetch the model's baseModel and return the proper
    subfolder. This guards against race conditions where the detail panel has not yet
    updated install_path when the user clicks Download."""
    if not getattr(opts, 'civitai_neo_auto_organize', False):
        return install_path
    if not model_id:
        return install_path

    # Determine which content-type root we are under
    root_folder = None
    content_type = None
    for ct in ['Checkpoint', 'LORA', 'TextualInversion', 'Poses', 'Controlnet', 'VAE', 'TextEncoder', 'CLIPVision', 'Wildcards', 'AestheticGradient', 'MotionModule', 'Upscaler', 'Detection', 'Other']:
        folder = _api.contenttype_folder(ct)
        if folder and os.path.normpath(install_path).lower() == os.path.normpath(folder).lower():
            root_folder = folder
            content_type = ct
            break
    if not root_folder:
        return install_path

    # Fetch baseModel from cached API data or a fresh single-model request
    base_model = None
    json_data = getattr(gl, 'json_info', None) or {}
    if isinstance(json_data, dict):
        for item in json_data.get('items', []):
            if _api.model_id_matches(item.get('id'), model_id):
                base_model = _version_base_model(item.get('modelVersions'), version_id)
            if base_model:
                break

    if not base_model:
        try:
            url = f"https://{_api.get_civitai_domain()}/api/v1/models/{model_id}"
            proxies, ssl = _api.get_proxies()
            response = requests.get(url, headers=_api.get_headers(), timeout=(15, 15), proxies=proxies, verify=ssl)
            if response.status_code == 200:
                data = response.json()
                base_model = _version_base_model(data.get('modelVersions'), version_id)
        except Exception as e:
            debug_print(f"[auto-organize defense] failed to fetch baseModel for {model_id}: {e}")

    if not base_model:
        return install_path

    base_folder = _file.base_model_folder(root_folder, base_model)
    if not base_folder:
        return install_path
    if not base_folder.startswith(os.sep):
        base_folder = os.sep + base_folder
    return str(root_folder) + base_folder


def download_start(download_start, dl_url, model_filename, install_path, model_string, version_name, model_sha256, model_id, create_json, current_html):
    global total_count, current_count
    if model_string:
        model_name, _ = _api.extract_model_info(model_string)
    # The single-download path has no explicit version id; recover it from the
    # download URL so the folder and the early-access pre-flight follow the
    # selected version.
    version_id = _api.version_id_from_download_url(dl_url)
    install_path = _resolve_auto_organize_path(model_id, install_path, version_id)
    model_item = create_model_item(dl_url, model_filename, install_path, model_name, version_name, model_sha256, model_id, create_json, version_id=version_id)

    if model_item:
        gl.download_queue.append(model_item)
    else:
        return (
            gr.update(interactive=True, visible=True),  # Download Button
            gr.update(interactive=False, visible=False),  # Cancel Button
            gr.update(interactive=False, visible=False),  # Cancel All Button
            gr.update(value=download_start),  # Download Start Trigger
            gr.update(value='<div style="min-height: 100px;"></div>'),  # Download Progress
            gr.update(value=current_html)  # Download Manager HTML
        )

    if len(gl.download_queue) > 1:
        number = download_start
        total_count += 1
    else:
        number = random_number(download_start)
        total_count = 1
        current_count = 0

    html = download_manager_html(current_html)

    return (
        gr.update(interactive=False, visible=True),  # Download Button
        gr.update(interactive=True, visible=True),  # Cancel Button
        gr.update(interactive=True if len(gl.download_queue) > 1 else False, visible=True),  # Cancel All Button
        gr.update(value=number),  # Download Start Trigger
        gr.update(value='<div style="min-height: 100px;"></div>'),  # Download Progress
        gr.update(value=html)  # Download Manager HTML
    )

def download_with_extras(download_start_value, dl_url, model_filename, install_path, model_string, version_name, model_sha256, model_id, create_json, current_html, checked_labels=None, base_filter=None):
    """Download button of the Browser panel: download what the version checklist ticks.

    The version shown in the dropdown goes through download_start exactly as before
    (its file, filename and folder come from the panel) when it is ticked. Every
    other ticked version is queued as an addition through selected_to_queue. With
    nothing ticked (or no checklist, i.e. a single-version page) the shown version
    is downloaded, as it always was.
    """
    if not checked_labels or not model_string:
        return download_start(download_start_value, dl_url, model_filename, install_path, model_string,
                              version_name, model_sha256, model_id, create_json, current_html)

    model_name, mid = _api.extract_model_info(model_string)
    item = next((it for it in _all_known_items('browser') if _api.model_id_matches(it.get('id'), mid)), None)
    versions = (item or {}).get('modelVersions', [])
    shown_name = _api.strip_version_suffixes(version_name)
    shown_ticked = any(_api.strip_version_suffixes(label) == shown_name for label in checked_labels)
    other_labels = [label for label in checked_labels if _api.strip_version_suffixes(label) != shown_name]
    other_ids = _api.downloadable_version_ids(versions, other_labels)
    getattr(gl, 'panel_extra_selections', {}).pop(str(mid), None)

    result = None
    number, html = download_start_value, current_html
    if shown_ticked:
        result = download_start(download_start_value, dl_url, model_filename, install_path, model_string,
                                version_name, model_sha256, model_id, create_json, current_html)
        if isinstance(result[3], dict):
            number = result[3].get('value', number)
        if isinstance(result[5], dict):
            html = result[5].get('value', html)
    if not other_ids:
        return result if result is not None else download_start(
            download_start_value, dl_url, model_filename, install_path, model_string,
            version_name, model_sha256, model_id, create_json, current_html)
    return selected_to_queue(
        json.dumps([f"{model_name} ({mid})"]), None, number, create_json, html,
        keep_installed=True, origin='browser', base_filter=base_filter,
        extra_version_ids={str(mid): other_ids}, extras_only=True)


def download_finish(model_filename, version, model_id):
    if model_id:
        model_versions = _api.update_model_versions(model_id)
    else:
        model_versions = None
    if model_versions:
        version_choices = model_versions.get('choices', [])
    else:
        version_choices = []
    prev_version = f"{gl.last_version} [Installed]" if gl.last_version else None

    if prev_version and prev_version in version_choices:
        version = prev_version
        Del = True
        Down = False
    else:
        Del = False
        Down = True

    if gl.cancel_status:
        Del = False
        Down = True

    gl.download_fail = False
    gl.cancel_status = False

    return (
        gr.update(interactive=model_filename, visible=Down, value="Download model"),  # Download Button
        gr.update(interactive=False, visible=False),  # Cancel Button
        gr.update(interactive=False, visible=False),  # Cancel All Button
        gr.update(interactive=Del, visible=Del),  # Delete Button
        gr.update(value='<div style="min-height: 0px;"></div>'),  # Download Progress
        gr.update(value=version, choices=version_choices),  # Version Dropdown
        list(version_choices),  # Version choices state (refreshes the version checklist)
    )

def download_cancel():
    gl.cancel_status = True
    gl.download_fail = True
    if gl.download_queue:
        item = gl.download_queue[0]
    else:
        item = None

    _not_downloading.wait(timeout=60)
    if item:
        model_string = f"{item['model_name']} ({item['model_id']})"
        _file.delete_model(0, item['model_filename'], model_string, item['version_name'], False, model_ver=item['model_versions'], model_json=item['model_json'])
    return

def download_cancel_all():
    gl.cancel_status = True
    gl.download_fail = True

    if gl.download_queue:
        item = gl.download_queue[0]
    else:
        item = None

    _not_downloading.wait(timeout=60)
    if item:
        model_string = f"{item['model_name']} ({item['model_id']})"
        _file.delete_model(0, item['model_filename'], model_string, item['version_name'], False, model_ver=item['model_versions'], model_json=item['model_json'])
    _dl_log.log_all_cancelled()
    gl.download_queue = []
    return

def convert_size(size):
    for unit in ['bytes', 'KB', 'MB', 'GB']:
        if size < 1024:
            return f"{size:.2f} {unit}"
        size /= 1024
    return f"{size:.2f} GB"


def _is_signed_civitai_download(url):
    try:
        host = urllib.parse.urlparse(url).netloc.lower()
    except Exception:
        return False
    return 'civitai.red' in host or 'b2.civitai.com' in host or 'b2.civitai.red' in host

# CivitAI answers /api/download/models/{id} with a 3xx whose Location is either
# the real CDN/file URL or an HTML page explaining why the file cannot be
# downloaded (login wall, purchase/early-access page, or the version page
# itself). Those page redirects are RELATIVE — e.g. "/model-versions/3188880" —
# and handing them straight to Aria2 fails with
# "Unrecognized URI or unsupported protocol", which hides the real reason.
_CIVITAI_PAGE_HOSTS = ('civitai.com', 'civitai.red')
_CIVITAI_PAGE_PATHS = ('/login', '/models/', '/model-versions/', '/purchase', '/checkout', '/buzz', '/user/')

def _classify_download_redirect(link):
    """Classify a resolved redirect target: 'file', 'no_api', 'page' or 'invalid'."""
    try:
        parsed = urllib.parse.urlparse(link)
    except Exception:
        return 'invalid'

    if parsed.scheme not in ('http', 'https') or not parsed.netloc:
        return 'invalid'

    host = parsed.netloc.lower().split(':')[0]
    if not any(host == h or host.endswith('.' + h) for h in _CIVITAI_PAGE_HOSTS):
        # Any other host (R2/B2 CDN, mirrors) is a real file URL.
        return 'file'

    path = (parsed.path or '/').lower()
    if path.startswith('/login') or 'returnurl' in (parsed.query or '').lower():
        return 'no_api'
    if any(path.startswith(p) for p in _CIVITAI_PAGE_PATHS):
        return 'page'
    return 'file'

# Why CivitAI refused the last download request, when it said so itself.
# A 401 is not always about the API key: CivitAI also answers 401 with e.g.
# "The creator of this asset has disabled downloads on this file", with or
# without a valid key. get_download_link() returns 'DENIED' for those and
# leaves the server's reason here for the caller to show.
last_denied_reason = ''

# 401 messages that really mean "authenticate first".
_AUTH_HINTS = ('log in', 'logged in', 'login', 'sign in', 'signed in', 'api key', 'apikey', 'token', 'authenticat')

def _classify_unauthorized(response):
    """Tell 'needs an API key' apart from 'refused for another reason' on a 401/403."""
    global last_denied_reason
    message = ''
    try:
        body = response.json()
        if isinstance(body, dict):
            message = str(body.get('message') or '').strip()
    except ValueError:
        pass
    if message and not any(h in message.lower() for h in _AUTH_HINTS):
        last_denied_reason = message
        return 'DENIED'
    if response.status_code == 403:
        return None
    return 'NO_API'

def get_download_link(url, model_id):
    global last_denied_reason
    last_denied_reason = ''
    headers = _api.get_headers(model_id)
    proxies, ssl = _api.get_proxies()

    response = requests.get(url, headers=headers, allow_redirects=False, proxies=proxies, verify=ssl)

    if response.status_code in (401, 403):
        return _classify_unauthorized(response)

    if 300 <= response.status_code <= 308:
        if 'login?returnUrl' in response.text and 'reason=download-auth' in response.text:
            return 'NO_API'

        location = response.headers.get('Location')
        if not location:
            debug_print(f"[Download] {url} answered {response.status_code} without a Location header")
            return None

        # Resolve relative Locations against the request URL before anything
        # downstream (Aria2 / requests) ever sees them.
        download_link = urllib.parse.urljoin(url, location)
        kind = _classify_download_redirect(download_link)

        if kind == 'no_api':
            return 'NO_API'
        if kind == 'invalid':
            debug_print(f"[Download] {url} redirected to an unusable target: {location}")
            return None
        if kind == 'page':
            print(f"CivitAI redirected the download to a web page ({download_link}) instead of a file — "
                  f"the model likely requires a purchase, an API key, or is no longer downloadable.")
            return None

        return download_link
    else:
        return None

def download_file(url, file_path, install_path, model_id, progress=gr.Progress() if queue else None):
    try:
        disable_dns = getattr(opts, 'disable_dns', False)
        split_aria2 = getattr(opts, 'split_aria2', 64)
        max_retries = 5
        gl.download_fail = False
        aria2_rpc_url = "http://localhost:24000/jsonrpc"

        file_name = os.path.basename(file_path)

        ## === ANXETY EDITs ===
        # Find the model item in the download queue (by model_id and file_name)
        access_kind = _api.ACCESS_FREE
        gated_version = None
        for item in gl.download_queue:
            if _api.model_id_matches(item.get('model_id'), model_id):
                model_json = item.get('model_json', {})
                items = model_json.get('items', [])
                if items and 'modelVersions' in items[0]:
                    # Check the version actually queued, never modelVersions[0]:
                    # a model can mix free and gated versions, so the first entry
                    # says nothing about the one being downloaded. When the queued
                    # version can't be identified, skip the local pre-flight and
                    # let CivitAI's redirect decide (get_download_link catches the
                    # purchase/early-access page).
                    version = _api.find_queued_version(
                        items[0]['modelVersions'],
                        version_id=item.get('version_id'),
                        dl_url=item.get('dl_url') or url,
                        version_name=item.get('version_name'),
                    )
                    if version:
                        access_kind = _api.get_access_kind(version)
                        gated_version = version
                break

        if access_kind != _api.ACCESS_FREE:
            # Tell the two gates apart: waiting is a real option for early access,
            # never for a permanent paid version.
            label = _api.get_availability_label(gated_version)
            if access_kind == _api.ACCESS_PAID:
                msg = (f"File: '{file_name}' is a paid model on CivitAI ({label}). "
                       f"You need to buy it with Buzz before it can be downloaded.")
            else:
                msg = (f"File: '{file_name}' is in Early Access on CivitAI ({label}). "
                       f"Spend Buzz to unlock it now, or wait until the early-access window ends.")
            print(msg)
            gl.download_fail = 'EARLY_ACCESS'
            if progress is not None:
                progress(0, desc=msg)
                time.sleep(5)
            return

        download_link = get_download_link(url, model_id)
        if not download_link:
            msg = f"File: '{file_name}' not found on CivitAI servers, it looks like the file is not available for download."
            print(msg)
            gl.download_fail = True
            return

        elif download_link == 'DENIED':
            msg = f"File: '{file_name}' can't be downloaded, CivitAI refused it: {last_denied_reason}"
            print(msg)
            gl.download_fail = 'NO_API'  # never started: keep any existing file
            if progress is not None:
                progress(0, desc=msg)
                time.sleep(5)
            return

        elif download_link == 'NO_API':
            if _api.get_headers().get('Authorization'):
                msg = (f"File: '{file_name}' requires a personal CivitAI API key to be downloaded, "
                       f"and CivitAI rejected the configured key — check it in Settings → CivitAI Browser Neo")
            else:
                msg = f"File: '{file_name}' requires a personal CivitAI API key to be downloaded, you can set your own API key in Settings → CivitAI Browser Neo"
            print(msg)
            gl.download_fail = 'NO_API'
            if progress is not None:
                progress(0, desc=msg)
                time.sleep(5)
            return

        signed_download = _is_signed_civitai_download(download_link)

        if os.path.exists(file_path):
            _file.handle_existing_model_file(file_path)
        if signed_download:
            aria2_sidecar = file_path + '.aria2'
            if os.path.exists(aria2_sidecar):
                try:
                    os.remove(aria2_sidecar)
                except Exception:
                    pass

        if disable_dns:
            dns = 'false'
        else:
            dns = 'true'

        options = {
            'dir': install_path,
            'max-connection-per-server': '1' if signed_download else str(f"{split_aria2}"),
            'split': '1' if signed_download else str(f"{split_aria2}"),
            'async-dns': dns,
            'continue': 'false' if signed_download else 'true',
            'out': file_name
        }

        def _aria2_add_uri(uri):
            payload = json.dumps({
                'jsonrpc': '2.0',
                'id': '1',
                'method': 'aria2.addUri',
                'params': ['token:' + rpc_secret, [uri], options]
            })
            response = requests.post(aria2_rpc_url, data=payload)
            data = json.loads(response.text)
            if 'result' not in data:
                raise ValueError(f"Failed to start download: {data}")
            return data['result']

        try:
            gid = _aria2_add_uri(download_link)
        except Exception as e:
            print(f"Failed to start download: {e}")
            gl.download_fail = True
            return

        # Rate-limit handling: Aria2 errorCode 29 with HTTP 429 in errorMessage
        rate_limit_retries = 5

        while True:
            if gl.cancel_status:
                payload = json.dumps({
                    'jsonrpc': '2.0',
                    'id': '1',
                    'method': 'aria2.remove',
                    'params': ['token:' + rpc_secret, gid]
                })
                requests.post(aria2_rpc_url, data=payload)
                if progress != None:
                    progress(0, desc="Download cancelled.")
                return

            try:
                payload = json.dumps({
                    'jsonrpc': '2.0',
                    'id': '1',
                    'method': 'aria2.tellStatus',
                    'params': ['token:' + rpc_secret, gid]
                })

                response = requests.post(aria2_rpc_url, data=payload)
                status_info = json.loads(response.text)['result']

                total_length = int(status_info['totalLength'])
                completed_length = int(status_info['completedLength'])
                download_speed = int(status_info['downloadSpeed'])

                progress_percent = (completed_length / total_length) * 100 if total_length else 0

                remaining_size = total_length - completed_length
                if download_speed > 0:
                    eta_seconds = remaining_size / download_speed
                    eta_formatted = time.strftime("%H:%M:%S", time.gmtime(eta_seconds))
                else:
                    eta_formatted = "XX:XX:XX"
                if progress != None:
                    progress(progress_percent / 100, desc=f"Downloading: {file_name} - {convert_size(completed_length)}/{convert_size(total_length)} - Speed: {convert_size(download_speed)}/s - ETA: {eta_formatted} - Queue: {current_count}/{total_count}")

                if status_info['status'] == 'complete':
                    msg = f"Model saved to: {file_path}"
                    print(msg)
                    if progress != None:
                        progress(1, desc=msg)
                    gl.download_fail = False
                    return

                if status_info['status'] == 'error':
                    error_code = str(status_info.get('errorCode', ''))
                    error_message = str(status_info.get('errorMessage', '')).lower()
                    is_rate_limited = error_code == '29' and ('429' in error_message or 'too many requests' in error_message)

                    if is_rate_limited and rate_limit_retries > 0:
                        rate_limit_retries -= 1
                        backoff = min(2 ** (5 - rate_limit_retries), 60)
                        print(f"Rate limited by CivitAI ({file_name}), retrying in {backoff}s... ({rate_limit_retries} retries left)")
                        if progress != None:
                            progress(0, desc=f"Rate limited by CivitAI, retrying in {backoff}s... ({rate_limit_retries} retries left)")

                        # Remove failed download from Aria2
                        try:
                            requests.post(aria2_rpc_url, data=json.dumps({
                                'jsonrpc': '2.0', 'id': '1', 'method': 'aria2.remove',
                                'params': ['token:' + rpc_secret, gid]
                            }))
                        except Exception:
                            pass

                        time.sleep(backoff)

                        # Refresh signed download link and re-add
                        try:
                            download_link = get_download_link(url, model_id)
                            if not download_link or download_link in ('NO_API', 'DENIED'):
                                raise ValueError("Could not refresh download link")
                            gid = _aria2_add_uri(download_link)
                            print(f"Retrying download of '{file_name}' with fresh link.")
                            continue
                        except Exception as e:
                            print(f"Failed to retry download: {e}")
                            gl.download_fail = True
                            return

                    if progress != None:
                        progress(0, desc=f"Encountered an error during download of: '{file_name}' Please try again.")
                    gl.download_fail = True
                    return

                time.sleep(0.25)

            except Exception as e:
                print(f"Error occurred during Aria2 status update: {e}")
                max_retries -= 1
                if max_retries == 0:
                    if progress != None:
                        progress(0, desc=f"Encountered an error during download of: '{file_name}' Please try again.")
                    gl.download_fail = True
                    return
                # #5 Aria2 RPC unreachable — restart and re-add the download
                print("Aria2 RPC unreachable, attempting to reconnect...")
                start_aria2_rpc()
                time.sleep(3)
                try:
                    gid = _aria2_add_uri(download_link)
                    print(f"Aria2 reconnected, resumed download of '{file_name}'.")
                except Exception:
                    pass
                time.sleep(2)
    except Exception:
        if progress != None:
            progress(0, desc=f"Encountered an error during download of: '{file_name}' Please try again.")
        gl.download_fail = True
        if os.path.exists(file_path):
            os.remove(file_path)
        time.sleep(5)

def _model_tags_from_response(model_json):
    """Pull the model-level tags out of a /api/v1/models response.

    The payload is {'items': [model, ...]}; tags live on the model object, not
    on the version. Returns [] for anything unexpected.
    """
    if not isinstance(model_json, dict):
        return []
    items = model_json.get('items')
    if not isinstance(items, list) or not items:
        return []
    first = items[0]
    if not isinstance(first, dict):
        return []
    tags = first.get('tags')
    if isinstance(tags, list):
        return [str(t).strip() for t in tags if str(t).strip()]
    if isinstance(tags, str):
        return [t.strip() for t in tags.split(',') if t.strip()]
    return []


def info_to_json(install_path, model_id, model_sha256, unpackList=None, model_json=None):
    json_file = os.path.splitext(install_path)[0] + '.json'
    data = _api.safe_json_load(json_file) or {}
    data.update({
        'modelId': model_id,
        'sha256': model_sha256
    })
    if unpackList:
        data['unpackList'] = unpackList

    # Persist the model-level tags while we still have the API response in hand.
    # save_model_info() also writes these, but only when "Save info after
    # download" is enabled — with it off the sidecar was created here anyway and
    # carried just modelId/sha256, leaving LoRAs with no tags at all. The LoraDex
    # heuristic weights tags above every other signal, so a tagless library gets
    # nothing but low-confidence guesses from filenames and descriptions.
    # Free: no extra request, the payload is already in memory.
    if not data.get('modelTags'):
        model_tags = _model_tags_from_response(model_json)
        if model_tags:
            data['modelTags'] = model_tags

    _api.safe_json_save(json_file, data)

def download_file_old(url, file_path, model_id, progress=gr.Progress() if queue else None):
    try:
        gl.download_fail = False
        max_retries = 5
        if os.path.exists(file_path):
            os.remove(file_path)

        downloaded_size = 0
        tokens = re.split(re.escape(os.sep), file_path)
        file_name_display = tokens[-1]
        start_time = time.time()
        last_update_time = 0
        update_interval = 0.25

        download_link = get_download_link(url, model_id)
        if not download_link:
            msg = f"File: '{file_name_display}' not found on CivitAI servers, it looks like the file is not available for download."
            print(msg)
            if progress != None:
                progress(0, desc=msg)
                time.sleep(5)
            gl.download_fail = True
            return

        elif download_link == 'DENIED':
            msg = f"File: '{file_name_display}' can't be downloaded, CivitAI refused it: {last_denied_reason}"
            print(msg)
            gl.download_fail = 'NO_API'
            if progress != None:
                progress(0, desc=msg)
                time.sleep(5)
            return

        elif download_link == 'NO_API':
            msg = f"File: '{file_name_display}' requires a personal CivitAI API key to be downloaded, you can set your own API key in the CivitAI Browser+ settings in the SD-WebUI settings tab"
            print(msg)
            gl.download_fail = 'NO_API'
            if progress != None:
                progress(0, desc=msg)
                time.sleep(5)
            return

        headers = _api.get_headers(model_id, True)
        proxies, ssl = _api.get_proxies()

        while True:
            if gl.cancel_status:
                if progress != None:
                    progress(0, desc='Download cancelled.')
                return
            if os.path.exists(file_path):
                downloaded_size = os.path.getsize(file_path)
                headers['Range'] = f"bytes={downloaded_size}-"

            with open(file_path, 'ab') as f:
                while gl.isDownloading:
                    try:
                        if gl.cancel_status:
                            if progress != None:
                                progress(0, desc='Download cancelled.')
                            return
                        try:
                            if gl.cancel_status:
                                if progress != None:
                                    progress(0, desc='Download cancelled.')
                                return
                            response = requests.get(download_link, headers=headers, stream=True, timeout=10, proxies=proxies, verify=ssl)
                            if response.status_code == 404:
                                if progress != None:
                                    progress(0, desc=f"Encountered an error during download of: {file_name_display}, file is not found on CivitAI servers.")
                                gl.download_fail = True
                                return
                            total_size = int(response.headers.get('Content-Length', 0))
                        except Exception:
                            raise TimeOutFunction('Timed Out')

                        if total_size == 0:
                            total_size = downloaded_size

                        for chunk in response.iter_content(chunk_size=1024):
                            if chunk:
                                if gl.cancel_status:
                                    if progress != None:
                                        progress(0, desc='Download cancelled.')
                                    return
                                f.write(chunk)
                                downloaded_size += len(chunk)
                                elapsed_time = time.time() - start_time
                                download_speed = downloaded_size / elapsed_time
                                remaining_size = total_size - downloaded_size
                                if download_speed > 0:
                                    eta_seconds = remaining_size / download_speed
                                    eta_formatted = time.strftime("%H:%M:%S", time.gmtime(eta_seconds))
                                else:
                                    eta_formatted = 'XX:XX:XX'
                                current_time = time.time()
                                if current_time - last_update_time >= update_interval:
                                    if progress != None:
                                        progress(downloaded_size / total_size, desc=f"Downloading: {file_name_display} {convert_size(downloaded_size)} / {convert_size(total_size)} - Speed: {convert_size(int(download_speed))}/s - ETA: {eta_formatted} - Queue: {current_count}/{total_count}")
                                    last_update_time = current_time
                                if gl.isDownloading == False:
                                    response.close
                                    break
                        downloaded_size = os.path.getsize(file_path)
                        break

                    except TimeOutFunction:
                        if progress != None:
                            progress(0, desc='CivitAI API did not respond, retrying...')
                        max_retries -= 1
                        if max_retries == 0:
                            if progress != None:
                                progress(0, desc=f"Encountered an error during download of: {file_name_display}, please try again.")
                            gl.download_fail = True
                            return
                        time.sleep(5)

            if (gl.isDownloading == False):
                break

            gl.isDownloading = False
            downloaded_size = os.path.getsize(file_path)
            if downloaded_size >= total_size:
                if not gl.cancel_status:
                    msg = f"Model saved to: {file_path}"
                    print(msg)
                    if progress != None:
                        progress(1, desc=msg)
                    gl.download_fail = False
                    return

            else:
                if progress != None:
                    progress(0, desc=f"Encountered an error during download of: {file_name_display}, please try again.")
                print(f"File download failed: {file_name_display}")
                gl.download_fail = True
                if os.path.exists(file_path):
                    os.remove(file_path)
    except Exception:
        if progress != None:
            progress(0, desc=f"Encountered an error during download of: {file_name_display}, please try again.")
        gl.download_fail = True
        if os.path.exists(file_path):
            os.remove(file_path)
        time.sleep(5)

def download_create_thread(download_finish, queue_trigger, progress=gr_progress_threadable() if queue else None):
    global current_count
    current_count += 1

    if not gl.download_queue:
        return (
            gr.update(),  # Download Progress HTML
            gr.update(value=None),  # Current Model
            gr.update(value=random_number(download_finish)),  # Download Finish Trigger
            gr.update(value=queue_trigger)  # Queue Trigger
        )

    item = gl.download_queue[0]
    gl.cancel_status = False
    use_aria2 = getattr(opts, 'use_aria2', True)
    unpack_zip = getattr(opts, 'unpack_zip', False)
    save_all_images = getattr(opts, 'auto_save_all_img', False)
    gl.recent_model = item['model_name']
    gl.last_version = item['version_name']

    # #2 Lazy API fetch: deferred from enqueue time for batch performance.
    # Resolve against the item's OWN model_json (carried from whichever tab started
    # the download), NOT the default gl.json_data — that holds only the Browser tab's
    # current search, so a Local-tab update whose model isn't in that search would
    # resolve to nothing, leaving preview_html empty and making save_images silently
    # download no gallery images.
    if not item.get('_api_ready'):
        _mj = item.get('model_json')
        _mj = _mj if isinstance(_mj, dict) and _mj.get('items') else None
        _lazy_versions = _api.update_model_versions(item['model_id'], json_input=_mj)
        if _lazy_versions:
            item['model_versions'] = _lazy_versions
        try:
            # Resolve preview_html for the version we actually queued (item['version_name']),
            # NOT update_model_versions()'s default choice. That default prioritizes whichever
            # version is currently marked [Installed] on disk — and for an update-in-progress
            # the OLD file is still on disk at this point (the new one hasn't replaced it yet),
            # so the dropdown's "value" pointed at the OLD version. That silently regenerated
            # the .html/.json sidecar with the previous version's data on every "Replace
            # installed" update, making it look like the update never refreshed anything.
            _target_version = item.get('version_name') or (item['model_versions'] or {}).get('value')
            _lazy_result = _api.update_model_info(None, _target_version, False, item['model_id'], json_input=_mj)
            item['preview_html'] = _lazy_result[0].get('value', '') if isinstance(_lazy_result[0], dict) else ''
            item['existing_path'] = (_lazy_result[11].get('value') if isinstance(_lazy_result[11], dict) else None) or item['install_path']
        except Exception as _e:
            debug_print(f"[Lazy fetch] Could not load API data for {item['model_name']}: {_e}")
        item['_api_ready'] = True

    # === Ambiguity check for SHA256: query both civitai.com and civitai.red by-hash
    try:
        if item.get('model_sha256') and not item.get('ambiguous_checked'):
            sha = item.get('model_sha256')
            candidates = []
            try:
                # helper: ask both domains for candidates
                def _find_sha_candidates(sha_val):
                    res = []
                    seen = set()
                    for domain in ('https://civitai.com', 'https://civitai.red'):
                        try:
                            url = f"{domain}/api/v1/model-versions/by-hash/{sha_val}"
                            data = _api.request_civit_api(url)
                            if isinstance(data, dict) and data.get('id'):
                                vid = data.get('id')
                                mid = data.get('modelId')
                                vname = data.get('name')
                                files = data.get('files', [])
                                # use first file entry as representative
                                for f in files:
                                    file_sha = (f.get('hashes', {}) or {}).get('SHA256', '')
                                    dl = f.get('downloadUrl') or data.get('downloadUrl') or ''
                                    fname = f.get('name')
                                    key = (mid, vid)
                                    if key in seen:
                                        continue
                                    seen.add(key)
                                    res.append({
                                        'modelId': mid,
                                        'versionId': vid,
                                        'version_name': vname,
                                        'file_name': fname,
                                        'sha256': (file_sha or '').upper(),
                                        'downloadUrl': dl,
                                        'domain': domain
                                    })
                        except Exception:
                            pass
                    return res

                candidates = _find_sha_candidates(sha)
            except Exception:
                candidates = []

            item['ambiguous_checked'] = True
            item['ambiguous_candidates'] = candidates

            # Log ambiguity for debugging and traceability
            try:
                _label = 'Ambiguous SHA detected' if len(candidates) > 1 else 'SHA lookup'
                debug_print(f"[Debug] {_label} for {sha}: {len(candidates)} candidates")
                for c in candidates:
                    debug_print(f"[Debug] Candidate -> modelId={c.get('modelId')} versionId={c.get('versionId')} file={c.get('file_name')} domain={c.get('domain')}")
            except Exception:
                pass

            # If multiple distinct candidates exist and none matches the queued model id/version, pause and ask user
            if len(candidates) > 1:
                match = False
                for c in candidates:
                    if _api.model_id_matches(c.get('modelId'), item.get('model_id')):
                        # prefer candidate that matches the queued model id
                        item['dl_url'] = c.get('downloadUrl') or item['dl_url']
                        match = True
                        break

                if not match:
                    try:
                        debug_print(f"[Debug] No matching queued model for SHA {sha}; prompting user to choose candidate for '{item.get('model_name')}'")
                    except Exception:
                        pass
                    # Prepare an HTML chooser and return early so the UI can show selection
                    html = '<div style="padding:12px;background:#1f1f1f;border-radius:8px;color:#fff">'
                    html += '<h3>Ambiguous SHA256 detected</h3>'
                    html += '<p>More than one model/version matches this SHA. Please choose which one to download:</p>'
                    html += '<ul style="list-style:none;padding:0;margin:0">'
                    for i, c in enumerate(candidates):
                        display = f"{c.get('modelId')} / {c.get('versionId')} — {c.get('version_name') or ''} — {c.get('file_name') or ''} ({c.get('domain')})"
                        # radio inputs; when confirmed they set hidden ambiguity_choice and click hidden confirm button
                        html += f'<li style="margin:6px 0;padding:6px;border:1px solid #333;border-radius:6px;background:#111"><label style="cursor:pointer"><input type="radio" name="ambig_choice" value="{i}"> {display}</label></li>'
                    html += '</ul>'
                    html += '<div style="margin-top:10px"><button onclick="(function(){let v=document.querySelector(\'input[name=\\\'ambig_choice\\\']:checked\'); if(v){let ta=document.getElementById(\'ambiguity_choice\'); if(ta){ta.value=v.value; ta.dispatchEvent(new Event(\'input\'));} let btn=document.getElementById(\'ambiguity_confirm\'); if(btn){btn.click();}} else {alert(\'Please select an option to continue\');}})()">Confirm selection</button></div>'
                    html += '</div>'

                    return (
                        gr.update(value=html),  # Download Progress HTML -> shows chooser
                        gr.update(value=item.get('model_name')),  # Current Model
                        gr.update(value=None),  # Download Finish Trigger (no-op)
                        gr.update(value=None)  # Queue Trigger (no-op)
                    )
    except Exception:
        pass

    # Fix #3: do not mutate item dict — use a local effective path
    # Fallback to install_path if existing_path is None (e.g. lazy fetch returned value=None)
    effective_install_path = (item['existing_path'] or item['install_path']) if item['from_batch'] else item['install_path']

    gl.isDownloading = True
    _not_downloading.clear()  # signal: download in progress
    _dl_log.log_downloading(item['dl_id'])
    _file.make_dir(effective_install_path)

    path_to_new_file = os.path.join(effective_install_path, item['model_filename'])

    if use_aria2 and os_type != 'Darwin':
        thread = threading.Thread(target=download_file, args=(item['dl_url'], path_to_new_file, effective_install_path, item['model_id'], progress))
    else:
        thread = threading.Thread(target=download_file_old, args=(item['dl_url'], path_to_new_file, item['model_id'], progress))
    thread.start()
    try:
        if progress != None and hasattr(progress, 'join'):
            progress.join(thread)
        else:
            thread.join()
    except Exception:
        # If the progress channel throws (client disconnected / screen locked),
        # fall back to a plain join so download always completes before cleanup.
        thread.join()

    # Fix #1: SHA256 integrity check after download
    if not gl.cancel_status and not gl.download_fail and item.get('model_sha256') and os.path.exists(path_to_new_file):
        if progress is not None:
            progress(0.99, desc=f"Verifying integrity: {item['model_filename']}...")
        sha256_hash = hashlib.sha256()
        with open(path_to_new_file, 'rb') as _f:
            for _chunk in iter(lambda: _f.read(1024 * 1024), b''):
                sha256_hash.update(_chunk)
        actual_sha256 = sha256_hash.hexdigest().upper()
        if actual_sha256 != item['model_sha256'].upper():
            sha_mismatch_resolved = False
            version_id = item.get('version_id')
            if version_id:
                try:
                    domain = _api.get_civitai_domain()
                    api_url = f"https://{domain}/api/v1/model-versions/{version_id}"
                    proxies, ssl = _api.get_proxies()
                    response = requests.get(api_url, headers=_api.get_headers(), timeout=(60, 30), proxies=proxies, verify=ssl)
                    if response.status_code == 200:
                        data = response.json()
                        files = data.get('files', [])
                        primary_file = next((f for f in files if f.get('primary', False)), None)
                        if not primary_file and files:
                            primary_file = files[0]
                        if primary_file:
                            api_sha = primary_file.get('hashes', {}).get('SHA256', '').upper()
                            if api_sha and api_sha == actual_sha256:
                                print(f"SHA256 updated silently for '{item['model_filename']}': old={item['model_sha256'][:12]}…, new={actual_sha256[:12]}…")
                                item['model_sha256'] = actual_sha256
                                sha_mismatch_resolved = True
                except Exception as e:
                    debug_print(f"[SHA256 recheck] API error for version {version_id}: {e}")

            if not sha_mismatch_resolved:
                file_size = os.path.getsize(path_to_new_file)
                print(f"SHA256 mismatch for '{item['model_filename']}': expected {item['model_sha256'][:12]}…, got {actual_sha256[:12]}… (size: {file_size} bytes)")
                gl.download_fail = True
                if progress is not None:
                    progress(0, desc=f"Integrity check failed for '{item['model_filename']}' — file may be corrupted.")

    # Only save metadata / run post-processing when the download actually succeeded.
    # The previous condition `or gl.download_fail` was a logic error: truthy fail values
    # (e.g. 'EARLY_ACCESS') caused saves to run even though nothing was downloaded.
    if not gl.cancel_status and not gl.download_fail:
        if os.path.exists(path_to_new_file):
            # Determine content type once — used for both zip extraction and post-download saves
            _item_content_type = ((item.get('model_json') or {}).get('items') or [{}])[0].get('type', '')
            _is_wildcard_dl = _item_content_type == 'Wildcards'
            unpackList = []
            if unpack_zip:
                try:
                    if path_to_new_file.endswith('.zip'):
                        directory = Path(os.path.dirname(path_to_new_file))
                        if _is_wildcard_dl:
                            # Wildcards: flat extraction — files only, no internal folder structure.
                            # Prevents double-nesting (e.g. wildcards/pack/pack/file.txt).
                            import zipfile as _zipfile
                            with _zipfile.ZipFile(path_to_new_file, 'r') as zf:
                                for member in zf.infolist():
                                    if member.is_dir():
                                        continue
                                    filename = os.path.basename(member.filename)
                                    if not filename:
                                        continue
                                    target_path = os.path.join(str(directory), filename)
                                    with zf.open(member) as src, open(target_path, 'wb') as dst:
                                        dst.write(src.read())
                                    unpackList.append(filename)
                        else:
                            zip_handler = ZipHandler(path_to_new_file)

                            for _, decoded_name in zip_handler.name_map.items():
                                unpackList.append(decoded_name)

                            zip_handler.extract_all(directory)
                            zip_handler.zip_ref.close()

                        print(f"Successfully extracted {item['model_filename']} to {directory}")
                        os.remove(path_to_new_file)
                except ImportError:
                    print('Python module "ZipUnicode" has not been imported correctly, cannot extract zip file. Please try to restart or install it manually.')
                except Exception as e:
                    print(f"Failed to extract {item['model_filename']} with error: {e}")
            if not gl.cancel_status:
                if item['create_json']:
                    _file.save_model_info(effective_install_path, item['model_filename'], item['sub_folder'], item['model_sha256'], item['preview_html'], overwrite_toggle=True, api_response=item['model_json'])
                info_to_json(path_to_new_file, item['model_id'], item['model_sha256'], unpackList,
                             model_json=item.get('model_json'))

                if _api.folder_content_type(_item_content_type) == 'Checkpoint' and os.path.exists(path_to_new_file):
                    sidecar_path = os.path.splitext(path_to_new_file)[0] + '.json'
                    sidecar_data = _api.safe_json_load(sidecar_path) if os.path.exists(sidecar_path) else {}
                    sidecar_data = sidecar_data if isinstance(sidecar_data, dict) else {}
                    _file.sync_checkpoint_sha256_on_download(
                        path_to_new_file,
                        sidecar_data.get('sha256') or item.get('model_sha256'),
                        model_id=sidecar_data.get('modelId') or item.get('model_id'),
                        model_version_id=sidecar_data.get('modelVersionId')
                    )

                if not _is_wildcard_dl:
                    _file.save_preview(path_to_new_file, item['model_json'], True, item['model_sha256'])
                    if save_all_images:
                        _file.save_images(item['preview_html'], item['model_filename'], effective_install_path, item['sub_folder'], api_response=item['model_json'])

                # Retention policy for updates where old and new filenames differ.
                # (Same-filename case is already handled inside download_file via handle_existing_model_file.)
                old_fp = item.get('old_file_path', '')
                if old_fp and os.path.exists(old_fp) and os.path.abspath(old_fp) != os.path.abspath(path_to_new_file):
                    _file.handle_existing_model_file(old_fp)

    base_name = os.path.splitext(item['model_filename'])[0]
    base_name_preview = base_name + '.preview'

    if gl.download_fail:
        # EARLY_ACCESS and NO_API: download never started, no file was created by
        # this attempt — preserve any pre-existing file from a previous good download.
        download_never_started = gl.download_fail in ('EARLY_ACCESS', 'NO_API')
        if not download_never_started:
            for root, dirs, files in os.walk(effective_install_path, followlinks=True):
                for file in files:
                    file_base_name = os.path.splitext(file)[0]
                    if file_base_name == base_name or file_base_name == base_name_preview:
                        path_file = os.path.join(root, file)
                        os.remove(path_file)

        if gl.cancel_status:
            print(f"Cancelled download of '{item['model_filename']}'")
        else:
            if gl.download_fail not in ('NO_API', 'EARLY_ACCESS'):
                print(f"Error occured during download of '{item['model_filename']}'")

    if gl.cancel_status:
        card_name = None
    else:
        model_string = f"{item['model_name']} ({item['model_id']})"
        # Full version list + the Local grid's filter, so the refreshed card gets the
        # same colour as a fresh render (per family, not "is the first version installed").
        _model_items = (item.get('model_json') or {}).get('items') or []
        _versions = next((it.get('modelVersions') for it in _model_items
                          if _api.model_id_matches(it.get('id'), item['model_id'])), None)
        _card_filter = local_grid_base_filter() if item.get('origin') == 'local' else None
        (card_name, _, _) = _file.card_update(item['model_versions'], model_string, item['version_name'], True,
                                              versions=_versions, base_filter=_card_filter)

    # Log final download status before removing from queue
    if gl.cancel_status:
        _dl_log.log_cancelled(item['dl_id'])
    elif gl.download_fail:
        _dl_log.log_failed(item['dl_id'])
    else:
        _dl_log.log_completed(item['dl_id'])

    if len(gl.download_queue) != 0:
        gl.download_queue.pop(0)
    gl.isDownloading = False
    _not_downloading.set()  # signal: download finished, safe to cancel/cleanup
    time.sleep(2)

    if len(gl.download_queue) == 0:
        finish_nr = random_number(download_finish)
        queue_nr = queue_trigger
    else:
        finish_nr = download_finish
        queue_nr = random_number(queue_trigger)
    return (
        gr.update(),  # Download Progress HTML
        gr.update(value=card_name),  # Current Model
        gr.update(value=finish_nr),  # Download Finish Trigger
        gr.update(value=queue_nr),  # Queue Trigger
    )

def remove_from_queue(dl_id):
    global total_count
    for item in gl.download_queue:
        if int(dl_id) == int(item['dl_id']):
            gl.download_queue.remove(item)
            total_count -= 1
            _dl_log.log_cancelled(int(dl_id))
            return

def arrange_queue(input):
    id_and_index = input.split('.')
    dl_id = int(id_and_index[0])
    index = int(id_and_index[1]) + 1
    for item in gl.download_queue:
        if int(item['dl_id']) == dl_id:
            current_item = gl.download_queue.pop(gl.download_queue.index(item))
            gl.download_queue.insert(index, current_item)
            break

def get_style(size, left_border):
    return f"flex-grow: {size};" + ("border-left: 1px solid var(--border-color-primary);" if left_border else '') + "padding: 5px 10px 5px 10px;width: 0;align-self: center;"

def download_manager_html(current_html):
    html = current_html.rsplit('</div>', 1)[0]
    pattern = r'dl_id="(\d+)"'
    matches = re.findall(pattern, html)
    existing_item_ids = [int(match) for match in matches]

    for item in gl.download_queue:
        if item['dl_id'] not in existing_item_ids:
            download_item = (
                f'<div class="civitai_dl_item" dl_id="{item["dl_id"]}" dl_origin="{item.get("origin") or "browser"}" style="display: flex; font-size: var(--section-header-text-size);">'
                f'<div class="dl_name" style="{get_style(1, False)}"><span title="{item["model_name"]}">{item["model_name"]}</span></div>'
                f'<div class="dl_ver" style="{get_style(0.75, True)}"><span title="{item["version_name"]}">{item["version_name"]}</span></div>'
                f'<div class="dl_path" style="{get_style(1.5, True)}"><span title="{item["install_path"]}">{item["install_path"]}</span></div>'
                f'<div class="dl_stat" style="{get_style(1.5, True)}"><div class="dl_progress_bar" style="width:0%">In queue...</div></div>'
                f'<div class="dl_action_btn" style="{get_style(0.3, True)}text-align: center;"><span onclick="removeDlItem({item["dl_id"]}, this)" class="civitai-btn-text" style="font-size: larger;">Remove</span></div>'
                '</div>'
            )
            html += download_item
    html += '</div>'

    return html


# ─── Queue Restore  (called from civitai_gui.py) ─────────────────────────────

def get_interrupted_downloads_json():
    """Called by Gradio .load() on every page load.
    Returns a JSON string of interrupted items, or '' if none.
    Also purges stale completed/cancelled entries from the log file."""
    _dl_log.purge_old_entries(days=7)
    interrupted = _dl_log.get_interrupted()
    if not interrupted:
        return ''

    # Filter out false positives: if the file already exists on disk
    # and there is no Aria2 sidecar (.aria2), the download actually
    # completed and only the log wasn't updated (e.g. WebUI restarted
    # during post-processing).
    genuinely_interrupted = []
    for entry in interrupted:
        install_path = entry.get('install_path', '')
        filename = entry.get('model_filename', '')
        file_path = os.path.join(install_path, filename) if install_path and filename else ''
        aria2_path = file_path + '.aria2' if file_path else ''

        if file_path and os.path.exists(file_path) and not os.path.exists(aria2_path):
            # File is complete — auto-mark as completed in the log
            try:
                _dl_log.log_completed(entry.get('dl_id'))
            except Exception:
                pass
            continue  # skip from interrupted list

        genuinely_interrupted.append(entry)

    if not genuinely_interrupted:
        return ''
    import json as _json
    return _json.dumps(genuinely_interrupted)


def dismiss_interrupted_downloads():
    """Called when the user dismisses the restore banner without restoring."""
    _dl_log.dismiss_interrupted()
    return ''


def _restore_queue_item(data):
    """Rebuild a full queue item dict from a log entry, fetching fresh API data."""
    model_id = int(data['model_id'])

    # Duplicate guard
    for existing in gl.download_queue:
        if existing.get('dl_url') == data['dl_url']:
            return None

    # Fetch from API first — gl.json_data may be empty/None at restore time
    api_url = f'https://{_api.get_civitai_domain()}/api/v1/models/{model_id}'
    raw = _api.request_civit_api(api_url)
    model_json = {'items': [raw]} if raw and isinstance(raw, dict) else {'items': []}

    model_versions = _api.update_model_versions(model_id, json_input=model_json if model_json['items'] else None)
    if not model_versions:
        return None

    preview_html_val = ''
    existing_path_val = data['install_path']

    try:
        result = _api.update_model_info(None, model_versions.get('value'), False, model_id, json_input=model_json if model_json['items'] else None)
        # update_model_info returns a 13-tuple; index 0 = preview_html, index 11 = existing_path
        preview_html_val = result[0].get('value', '') if isinstance(result[0], dict) else ''
        existing_path_val = (result[11].get('value') if isinstance(result[11], dict) else None) or data['install_path']
    except Exception as e:
        debug_print(f"[Restore] Could not fetch API data for model {model_id}: {e}")

    global dl_manager_count
    dl_manager_count += 1

    return {
        'dl_id':          dl_manager_count,
        'dl_url':         data['dl_url'],
        'model_filename': data['model_filename'],
        'install_path':   data['install_path'],
        'model_name':     data['model_name'],
        'version_name':   data.get('version_name', ''),
        'model_sha256':   data.get('model_sha256'),
        'model_id':       model_id,
        'create_json':    data.get('create_json', True),
        'model_json':     model_json,
        'model_versions': model_versions,
        'preview_html':   preview_html_val,
        'existing_path':  existing_path_val,
        'from_batch':     data.get('from_batch', False),
        'sub_folder':     data.get('sub_folder', ''),
        '_api_ready':     True,  # already fetched above
    }


def restore_interrupted_to_queue(current_html):
    """Re-enqueue all interrupted downloads and kick off the download chain.
    Returns the same 6-tuple as download_start / selected_to_queue so the GUI
    wires up identically."""
    global total_count, current_count

    interrupted = _dl_log.get_interrupted()
    if not interrupted:
        return (
            gr.update(), gr.update(), gr.update(),
            gr.update(), gr.update(),
            gr.update(value=current_html),
        )

    number = random_number()
    total_count = 0
    current_count = 0

    for data in interrupted:
        item = _restore_queue_item(data)
        if item:
            gl.download_queue.append(item)
            total_count += 1

    _dl_log.dismiss_interrupted()  # don't show banner again unless new interruptions

    if not gl.download_queue:
        return (
            gr.update(), gr.update(), gr.update(),
            gr.update(), gr.update(),
            gr.update(value=current_html),
        )

    html = download_manager_html(current_html)

    return (
        gr.update(interactive=False, visible=False),   # Download Button
        gr.update(interactive=True, visible=True),     # Cancel Button
        gr.update(interactive=len(gl.download_queue) > 1, visible=True),  # Cancel All Button
        gr.update(value=number),                       # Download Start Trigger
        gr.update(value='<div style="min-height: 100px;"></div>'),  # Download Progress
        gr.update(value=html),                         # Download Manager HTML
    )
