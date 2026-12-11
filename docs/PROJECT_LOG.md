# PROJECT_LOG

## Current Scope (v1.1.2)

- **Extension para Forge Neo** — Browse, download e organize modelos do CivitAI diretamente no WebUI com suporte a Gradio 4+
- **Auto-organização inteligente** — Modelos organizados por base model (SDXL/, Pony/, FLUX/, Wan/, etc.) com backup/rollback automático e suporte a subpastas por subtipo Wan (I2V/T2V/TI2V)
- **Download robusto com Aria2** — Queue persistente, hash validation, auto-reconnect e multi-connection
- **Dashboard e estatísticas** — Análise de disco por categoria/arquitetura, top files, orphan detection, export CSV/JSON
- **Curadoria de criadores** — Sistema de favoritos ⭐ e ban 🚫 com persistência em disco

---

## Estado Rápido

**Stack:** Python 3.x + Gradio 4.40.0 + Forge Neo + Aria2 + JavaScript vanilla  
**Features ativas:** Multi-Source Browser (CivitAI/CivArchive/ModelScope/Arc en Ciel + URL paste), Download Queue, Local Models (self-contained, paginated, Update Models merged in), LoraDex, Auto-Organization, Metadata Maintenance (Verify / Resolve issues / Mark for review), Native Extra Networks cards, Dashboard, Creator Management  
**Status (main):** v1.1.2 — Content Types in Sync. The content-type filter was re-checked against CivitAI's `/api/v1/models` types: UNet, TextEncoder, CLIP, LLM, VisionLanguage and CLIPVision added (UNet → Checkpoint folder, CLIP/LLM/VisionLanguage → TextEncoder folder via `CONTENT_TYPE_FOLDER_ALIASES`); Workflows, ComfyWorkflows and Hypernetwork removed and hidden from the grid.  
**Status (branch `revamp`):** promoted to `main` as v1.0.0. The branch is no longer a separate development line; its history is kept under "Linha do Tempo — Branch `revamp`".  
**Twin project:** sd-civitai-browser-ex (Gradio 3, A1111/Forge Classic) — mudanças específicas do Neo não devem migrar automaticamente

---

## Linha do Tempo

### 2026-12-11 — Organization reads the file header before trusting CivitAI

**Why:** Validate Organization moved files by CivitAI's listing `baseModel` alone. On the real library: three Anima LoRAs listed as Krea 2 / Illustrious (Niji-listic, Sexy-Anima-v8, andrd_peekaboostring) were proposed for Krea/ and Illustrious/; FIBO 2 and FLUX 3 checkpoints already in the user's `Fibo2/` and `Flux3/` were proposed for new `Fibo/` and `Flux.3/` folders; a FIBO 2 GGUF listed as "Other" was proposed for `Other/`.

**What changed:**
- New package `scripts/model_arch/`: `lora_arch.py` vendored byte-identical from sd-webui-merge-studio (commit 7632480, MIT, `CLASSIFIER_VERSION = 6`) and `detect.py`, which maps its labels, and Forge's `huggingface_guess` checkpoint classes (driven from the safetensors header with shape-only stand-ins), to base-model names. The sidecar "sd version" is NOT passed to `lora_arch.classify`: this extension writes CivitAI's value there. GGUF is not read (the FIBO 2 GGUFs declare `general.architecture = flux`).
- `reconcile_base_model()`: the header wins when it disagrees with CivitAI; CivitAI is kept when compatible (names SDXL fine-tunes); an ambiguous header keeps a file that already sits in one candidate folder; "Other" never pulls a file out of the family folder it sits in; files without CivitAI data are organized by the header when it names one family.
- `existing_family_folder()`: when the target folder does not exist, reuse a unique existing folder of the same family (`Flux3` for `Flux.3`; `Fibo2` for `Fibo` when the file's base is "Fibo 2.x"). A Qwen v1 file is never aliased into `Qwen 2.1`.
- Text encoders (`TextEncoder`) are excluded from base-model organization and from the totals; Validate shows how many were left in place. Header-driven moves are marked "· file header" in the Validate table.

**Validation:** full suite 593 passed. Re-ran the decision on 24 files of the real report (Forge detector on the share, Merge Studio torch stub): the 3 Anima LoRAs and all Fibo2/Flux3 files now stay, the GGUF is skipped, the rest unchanged. Inside Forge, FIBO 2 / FLUX 3 / MiniMax H3 checkpoints are recognised by their extensions; outside they fall back to CivitAI. WebUI smoke test pending.

### 2026-12-11 — Local batch update honors the Base model filter; card refresh uses the grid rule

**Why:** With the Local grid filtered to MOSS Image, "Update selected" on the slider cards downloaded the newest version of EVERY installed family: Anima files were re-downloaded even when already current (Abs Slider "Anima" in the queue log) and Anima/Krea updates were queued although only MOSS was in view. After a download the card also turned orange again: `card_update` marked it current only when the FIRST version of the whole list was installed, and an early-access Illustrious "IXLV2" sits on top of Breasts gravity slider.

**What changed:**
- `updateSelectedLocalModels` sends `{"scope": "local", "models": [...]}`; `update_selected_models` then passes the filter the Local grid was loaded with (`local_grid_base_filter()`, from `gl.local_json_data['metadata']`) to `selected_to_queue`. The Browser Update Mode keeps sending a plain list (no filter).
- `_resolve_versions_to_download` returns only versions that are not installed yet, so an up-to-date family next to a behind one is never re-downloaded.
- The card colour rule moved to `_api.install_status()` (shared by `get_model_card`); `install_status_from_choices()` applies it from the dropdown labels plus the grid's access filters. `card_update` uses it when given the model's versions (download completion and delete), returning `.Old` / `.New` / `.Cross` (new JS case → `civmodelcardcrossfamily`) / `.None`; without versions it keeps the legacy rule.

**Open:** Thighs slider ended up as only `Thighs_SldierMoss2-held-remap15.1.safetensors` (the fixed version, by size) with no sidecar/preview; the original file and sidecars are gone. The `.1` suffix matches aria2 auto-renaming over an existing file; the root cause is not confirmed from the queue log.

**Files changed:** `scripts/civitai_api.py`, `scripts/civitai_download.py`, `scripts/civitai_file_manage.py`, `javascript/civitai-html.js`, `tests/test_local_update_scope.py`, `docs/PROJECT_LOG.md`.

**Validation:** full suite 578 passed. WebUI smoke test pending.

### 2026-12-10 — An up-to-date family no longer hides another family's update

**Why:** After the same-name fix, the Browser (searched with a MOSS filter) showed Abs/Waist/Thighs/Hips/Mature/Breasts-gravity sliders as outdated, but the Local tab (Base model: MOSS Image) kept them green and "Only models with updates" never listed them. These models are installed for two families (e.g. Abs Slider: Anima current + MOSS behind "Moss-image (fixed)"). `get_model_card` used "has_latest wins": any installed version that was newest for its baseModel made the whole card green. The Browser only looked right because a filtered API search returns only the MOSS versions.

**What changed:** Card status is now evaluated per family (baseModel; a single family without `precise_version_check`): a family is current when any of its installed versions is its newest (keeping an old version alongside is fine), and the card is outdated when any family is behind, aligned with `version_match`. An active base-model filter scopes the status to the selected families (MOSS current + Anima behind stays green under a MOSS filter). The Local grid stores its filter in `gl.local_json_data['metadata']['local_base_filter']` and `_render_local_slice` passes it to `model_list_html`, so every page and re-sort keeps it.

**Files changed:** `scripts/civitai_api.py`, `scripts/civitai_file_manage.py`, `tests/test_same_filename_versions.py`, `docs/PROJECT_LOG.md`.

**Validation:** full suite 571 passed; re-rendered the real Forge LoRA folder for 9 MOSS sliders: the 6 with a pending "(fixed)" version are outdated, the 3 current ones installed. WebUI smoke test pending.

### 2026-12-10 — Same-named re-uploads no longer hide the update on cards

**Why:** Model 2513137 ("Abs Slider") published "Moss-image (fixed)" with the same file name as the installed "Moss-image" (different SHA256). The card matched the new version by file name, counted it as installed and as the newest MOSS Image version, so the card stayed green and offered no update. The Browser panel already handled this (`_same_name_is_other_version`); the card did not.

**What changed:** New `installed_version_flags()` / `_find_installed_version()` in `civitai_api.py`: identity (cached `modelVersionId` or file SHA256) is authoritative, and the file name is only a fallback when no version of the model matched by identity (legacy installs without a sidecar). `get_model_card` uses it for both the displayed version and the install status (outdated/crossfamily/installed border). Download already handles same-name replacement via `handle_existing_model_file`.

**Files changed:** `scripts/civitai_api.py`, `tests/test_same_filename_versions.py`, `docs/PROJECT_LOG.md`.

**Validation:** full suite 568 passed. WebUI smoke test pending.

### 2026-12-09 — Content-type pickers show display names

**Why:** The content-type checkboxes and dropdowns showed the raw CivitAI ids ("TextualInversion", "TextEncoder", "CLIPVision"), while cards already used the display names.

**What changed:** New `_type_choices()` in `civitai_gui.py` turns a type list into Gradio `(label, value)` pairs via `_api.get_display_type()`. Used by the Browser and Local Models "Content type" dropdowns, Organization "Content types to scan" and Dashboard "Content types to analyze". Values stay the CivitAI ids, so callbacks, saved Browser defaults and `get_content_choices()` (also used as a folder list) are unchanged. Labels now read Embedding, Text Encoder, CLIP Vision, Vision LM, Aesthetic, Motion, Wildcard.

**Files changed:** `scripts/civitai_gui.py`, `docs/PROJECT_LOG.md`.

**Validation:** full suite 564 passed. WebUI smoke test pending.

### 2026-12-09 — CivArchive scan summary lists the models it could not find

**Why:** "Update info & tags" / "Update previews" in Organization reported e.g. "4 updated from CivArchive, 28 not found on CivArchive", but never said which files those were. The user had no way to find them.

**What changed:**
- `_civarchive_scan()` keeps the paths it could not resolve (`not_archived_files`) and the ones that raised (`error_files`), and prints each unresolved path to the terminal. The one-line counts dict print is now a plain summary line.
- `_civarchive_scan_summary_html()` adds collapsible `<details>` lists ("Show models not found on CivArchive (N)", "Show models that failed (N)"). Paths are shown relative to the models root (`gl.main_folder`) when they live under it, sorted by file name, HTML-escaped.

**Files changed:** `scripts/civitai_file_manage.py`, `tests/test_civarchive_scan.py`, `docs/PROJECT_LOG.md`.

**Validation:** full suite 564 passed (summary test now checks the list). WebUI smoke test pending.

### 2026-12-05 — "Send to txt2img" switches to the txt2img tab and drops ComfyUI JSON blobs

**Why:** From the CivitAI Browser tab, "Send to txt2img" filled the prompt but left the user on the Browser tab, so it looked like nothing was sent. The helper only clicked `#txt2img_extra_tabs > div > button` (txt2img's inner "Generation" sub-tab), which is enough from the model-info overlay opened on a txt2img card but never switched the main tab. Also, images generated in ComfyUI carry the whole workflow under the `comfy` meta key (~70 KB) plus `resources` / `civitaiResources` / `hashes` / `models` / `vaes` as JSON. All of that went into the infotext, so `#paste` sometimes took 4–5 s to apply.

**What changed:**
- New `goToTxt2imgGeneration()` in `civitai-html.js`: calls the WebUI's `switch_to_txt2img()` when txt2img is not the visible tab, then clicks the Generation sub-tab and scrolls the prompt into view. Used by `sendToTxt2img` and `sendImgUrl`. Per-param meta clicks (`metaToTxt2Img`) and trigger-word sends do not switch tabs, so the user can still compose from several rows.
- `sendToTxt2img` skips `comfy`, `workflow` and any value that starts with `{` or `[`, and merges ComfyUI's separate `width`/`height` into A1111's `Size: WxH`.

**Files changed:** `javascript/civitai-html.js`, `docs/PROJECT_LOG.md`.

**Validation:** Tested on the desktop-casa WebUI with the new functions injected into the page. A real click from the Browser tab now switches to txt2img with the prompt applied. On the three LoRAs whose images have `comfy` meta, 9 of 9 sends applied in ≤1.2 s, and the infotext dropped from ~70 KB to under 1 KB. The deployed copy still runs the old file until it is updated.

### 2026-12-05 — Content types re-synced with CivitAI (UNet, Text Encoder, CLIP, LLM, Vision LM, CLIP Vision; Workflows removed)

**Why:** The base-model list was refreshed on 2026-12-01 but the content-type list had not changed in a long time. CivitAI's `/api/v1/models` now accepts 23 types; 7 were missing here. Uploads for the newer architectures (MiniMax H3 / Krea 2 / MOSS UNets, Qwen3 text encoders for Z-Image, Qwen-VL) could not be filtered and had no download folder.

**What changed:**
- **Added:** `UNet`, `TextEncoder`, `CLIP`, `LLM`, `VisionLanguage`, `CLIPVision` in the Browser content-type filter.
- **Folders (checked against the local Forge Neo install):** `TextEncoder` → `models/text_encoder` + `--text-encoder-dirs` (Neo has only the plural flag), `CLIPVision` → `<--controlnet-preprocessor-models-dir>/clip_vision` (where the built-in IP-Adapter loads image encoders). New `CONTENT_TYPE_FOLDER_ALIASES` + `folder_content_type()` in `civitai_api.py`: `UNet` → Checkpoint folder, `CLIP`/`LLM`/`VisionLanguage` → TextEncoder folder; they share destination, extra dirs and default-subfolder setting (like LoCon/DoRA with LORA). The post-download checkpoint SHA256 sync also runs for UNet.
- Local tab, Organization scan and Dashboard list only the folder types (`get_content_choices(folders_only=True)` / `scan_choices=True`): aliased types cannot be told apart on disk and would count the same files twice. TextEncoder / CLIPVision added to Dashboard, model-folder walk, path → type detection (CLIPVision tested before Controlnet: `models/ControlNet` is a string prefix of `models/ControlNetPreprocessor`), auto-organize root detection, and Settings default subfolders.
- Display names `Text Encoder`, `Vision LM`, `CLIP Vision`; update-card short labels UNET/TE/CLIP/LLM/VLM/CLIPV.
- **Removed / hidden:** `Workflows` (the existing type; on CivitAI it is almost all ComfyUI workflows), `ComfyWorkflows` and `Hypernetwork`; Forge Neo can use none of them. New `HIDDEN_CONTENT_TYPES` in `civitai_api.py`: `model_list_html` drops these items from the grid, because an unfiltered search sends no `types` param and CivitAI returns every type. `Workflows` is gone from the filter, Dashboard (and its `.json`/`.workflow` scan branch), model-folder walk, path detection, auto-organize roots and Settings default subfolders. Its `contenttype_folder` entry (`models/Workflows`) and display name stay, so legacy sidecars never resolve to `None`. A saved Browser default that still holds a removed type is filtered on load (Gradio 4 rejects values outside `choices`).

**Files changed:** `scripts/civitai_api.py`, `scripts/civitai_file_manage.py`, `scripts/civitai_download.py`, `scripts/civitai_gui.py`, `tests/test_new_content_types.py`, `docs/PROJECT_LOG.md`.

**Validation:** `tests/test_new_content_types.py` 8 passed; full suite 564 passed. WebUI smoke test pending.

### 2026-12-01 — Base-model dropdown re-synced with CivitAI and the Forge Neo extensions

**Why:** The curated list (`get_base_models()`) was last checked on 2026-10-17. CivitAI's `/api/v1/enums` now has 83 active labels (plus 40 retired ones), and new Forge Neo extensions cover more architectures. Support was checked against the Forge Neo README (SD2 and SD3 are removed upstream; Ernie-Image is native) and the extensions in eduardoabreu81's repositories (fibo2, flux3-image, minimax-h3, ming-image, moss-image, iris-3b, ltx-video, qwen2.1).

**What changed:**
- **Added:** `MiniMax H3 Image` (minimax-h3-forge-neo v0.9.0), `Fibo 2.0` / `Fibo 2.0 Turbo` (fibo2-forge-neo; retired from CivitAI's own filter, but the API still returns models), `Ming Image Design 0.1` / `Ming Image Design Layer 0.1` (ming-image-forge-neo).
- **Removed:** `SDXL Turbo` (retired, the API returns 0), `MOSS Image Base` (CivitAI folded it into `MOSS Image`; HF/ModelScope now label the MOSS-Image-Base repo `MOSS Image`), `Flux.2 D` (Forge Neo runs Flux.2 Klein only, not Dev) and `Wan Video 2.2 TI2V-5B` (Forge Neo runs Wan 2.2 14B only). Their badges and organization folders stay, so files already on disk keep working.
- **Kept out on purpose:** `Flux.3` (plain; CivitAI's "Flux 3" checkpoint has no files, only Klein runs through flux3-image-forge-neo), SD 2.x / SD 3.x (removed from Forge Neo).
- New organization folders `Fibo` and `Ming Image`; badges `Fibo`, `Ming`, `H3` for H3 Image. HF/ModelScope hints for H3 Image (ahead of the H3 video hints), Fibo 2.0 and Ming (versioned or owner-anchored, since a bare `ming-image` also matches `gaming-image`).

**Files changed:** `scripts/civitai_gui.py`, `scripts/civitai_api.py`, `scripts/civitai_file_manage.py`, `scripts/browser_sources/huggingface.py`, `scripts/browser_sources/modelscope.py`, `tests/test_new_base_models.py`, `docs/PROJECT_LOG.md`.

**Validation:** `tests/test_new_base_models.py` 10 passed. Full suite: 67 failures, the same set as before the change (pre-existing). WebUI smoke test pending.

### 2026-11-29 — Multi-version pages: "N versions" badge, "Also download" checklist, batch summary

**Why:** Many creators publish several models or variants on one page (model 2674806: four poses × MOSS Image / Krea 2 / Klein 9B). Download only took the selected version (or the newest, in a batch), and nothing told the user there was more on the page. Telling iterations apart from variants by name was dropped: names follow no pattern. Everything just counts versions, and respects the active base-model filter as the dropdown already does.

**What changed:**
- **Card badge:** `N versions` (indigo, `.versions-badge`) when the page has more than one downloadable version inside the base filter. Browser grid only. The count runs on the list `model_list_html` has already trimmed by the early-access/paid hide settings. `model_list_html` gains `base_filter`, passed from `initial_model_page` / `next_model_page`. New setting `civitai_neo_show_versions_badge` (default on).
- **Detail panel:** a `gr.CheckboxGroup` "Also download" under Model/Version/File. The dropdown still drives the whole panel; the checklist lists the page's other versions inside the base filter that are not shown, not installed and not gated (`build_version_checklist`). Its choices come from the dropdown's labels (`version_choices_state`), so no extra tree walk. It refreshes on model select, version select and after each finished download (`download_finish` returns the choices as a 7th output).
- **Download button:** `download_with_extras` queues the shown version through `download_start` (file, filename and folder from the panel, unchanged), then the ticked extras through `selected_to_queue(extra_version_ids=…, extras_only=True, keep_installed=True)`.
- **Extras are additions:** no retention, API filename, and `unique_download_filename` appends the version name (then `_2`, `_3`) when the name clashes with a queued item or a file on disk, so a same-named version never replaces another.
- **Batch:** ticks are remembered per model (`gl.panel_extra_selections`). "Download all selected" queues them on top of the auto-resolved version, then forgets them. When the batch has more than one model, a summary lists models that still have free, uninstalled versions in the filter (`count_versions_left_behind`).

**Files changed:** `scripts/civitai_api.py`, `scripts/civitai_download.py`, `scripts/civitai_gui.py`, `scripts/civitai_global.py`, `style.css`, `tests/test_multi_version.py`, `docs/PROJECT_LOG.md`.

**Validation:** `tests/test_multi_version.py` 13 passed (counts, checklist, label→id mapping, left-behind, filename dedupe). Full suite: 554 passed. Dropdown callback returns 19 values for 19 outputs. WebUI smoke test pending — the Gradio wiring is not covered by tests.

**Follow-up (same day):** the badge counted early-access/paid versions while the checklist cannot offer them, so model 2674806 under a MOSS filter showed "3 versions" with no checklist. `count_page_versions` now skips gated versions too.

**Follow-up 2 (same day, after the first WebUI test):** the checklist now lists EVERY version of the page inside the base filter — the shown one, installed ones and early-access/paid ones — with the dropdown's labels, renamed "Versions to download". The ticked set is what Download queues: the shown version through `download_start` when ticked, the rest as additions (`downloadable_version_ids` drops installed and gated ticks). Only the shown free version starts ticked; nothing ticked falls back to the old single download. A tick on another version also reveals the Download button, which the panel hides while the shown version is installed. In a batch, a model's remembered ticks now REPLACE its auto-resolved version instead of being added on top.

**Known limits:** Deleting a model from the panel refreshes the dropdown but not the checklist (until the next version/model select). Extras use the primary file and the batch folder rules (auto-organize or default subfolder), not the panel's folder box.

### 2026-11-29 — Free versions no longer blocked by early-access successors

**What changed:** Downloading "Bikini MOSS" (version 3487714, free) of model 2674806 from the Browser failed with "is in Early Access", because the two newest versions of the model are in early access. Root cause: `download_start` (the single Browser download) called `create_model_item` without `version_id`. The pre-flight check in `download_file` then fell back to `modelVersions[0]`, which is the newest version, and applied that version's gate to the version actually selected. The batch path (`selected_to_queue`) already passed the id. Fixes: `download_start` now gets the id from the download URL with the new `_api.version_id_from_download_url()`. `download_file` uses the new `_api.find_queued_version()`, which tries the explicit id, then the id in the URL, then a version name matching exactly one version. If none matches it returns None, and the local pre-flight is skipped: CivitAI's redirect decides, and `get_download_link` already catches purchase pages. Side effect: single downloads now carry `version_id`, so the SHA-mismatch recheck in `download_file` also runs for them.

**Files changed:** `scripts/civitai_api.py`, `scripts/civitai_download.py`, `tests/test_early_access.py`, `docs/PROJECT_LOG.md`.

**Validation:** `TestFindQueuedVersion` (6 tests, built on the real version layout of model 2674806). Full suite: 541 passed (535 before). WebUI smoke test pending: Bikini MOSS should download, and Cock Near Face MOSS should still be blocked until 2026-12-02.

### 2026-11-15 — Ported three fixes from the kumapo0313 fork + auto-organize on file switch

**Ported (credit: [kumapo0313](https://github.com/kumapo0313/sd-civitai-browser-neo), cherry-picked with `-x`, original authorship kept):**
- `293cce8` — `sub_folder_value()`, `update_model_info()`, `update_file_info()` and the LoRA category sort in `selected_to_queue()` compared `content_type == 'LORA'`, so LoCon/DoRA ignored `LORA_default_subfolder` and category sorting. They now use `LORA_CONTENT_TYPES`.
- `aedb08c` — `cleaned_name()` left illegal characters in the `splitext` "extension" (`v1.5?` → ext `.5?`), which breaks file creation on Windows. The extension part is now cleaned too, and on Windows trailing dots/spaces are stripped so the built path matches the one created on disk.
- `4511002` — `update_file_info()` appended the raw default-subfolder setting, so switching files showed `{BASEMODEL}`/`{AUTHOR}` literally. New `_converted_default_subfolder()` resolves the placeholders with the same values as `update_model_info()`.

**Gap fixed on top (ours):** `update_file_info()` had no equivalent of the `civitai_neo_auto_organize` branch in `update_model_info()`, so with auto-organize on, switching files on a not-yet-installed model moved the install path from `<type>/<Family>/` back to the type root (or the default subfolder). The branch is now the shared `_auto_organize_subfolder(content_type, model_folder, base_model)` — returns `'/<Family>'`, `'None'` (type root), or `None` (setting rules) — used by both callbacks. Wildcard rule unchanged.

**Tests:** `tests/test_cleaned_name.py`, `tests/test_file_info_subfolder.py`, `TestSubFolderValue` in `tests/test_model_dir_args.py` (fork); `tests/test_file_info_auto_organize.py` (ours — the integration case fails on the pre-fix code with `'/ignored' != '\SDXL'`). Full suite: 528 passed. Not yet smoke-tested in the WebUI.

**Files changed:** `scripts/civitai_api.py`, `scripts/civitai_download.py`, `tests/`, `README.md`, `docs/PROJECT_LOG.md`.

### 2026-10-27 — Local "Download selected version" honors the edited filename

**What changed:** The Local panel's Model filename box is editable, but "⬇️ Download selected version" only sent model id, version and file label, so a typed name was dropped and the API filename was always used. The button now also sends `local_filename`. The trigger gains an optional fifth field (`model_id|family|[ver]|file_label|file_name`), `download_single_update` parses it, and `selected_to_queue` takes `forced_file_names`. The new `custom_download_filename` keeps only the basename, appends the API extension when it was left out, runs `cleaned_name`, and returns None when the name is empty or unchanged. The forced name applies only when one version is queued for the model, so two versions never share it.

**Files changed:** `scripts/civitai_gui.py`, `scripts/civitai_download.py`, `tests/test_same_filename_versions.py`, `docs/PROJECT_LOG.md`.

**Validation:** `tests/test_same_filename_versions.py` 7 passed (extension appended, full name kept, empty/unchanged ignored, directory parts dropped). Full suite: 513 passed. WebUI smoke test pending.

**Sensitive points:** The Browser tab's single download already used its File name box through `download_start`; that path was not changed and still passes the raw value without sanitizing.

### 2026-10-27 — Sibling versions with the same filename are no longer shown as installed

**What changed:** Model 2006914 publishes `ABG.safetensors` for MOSS Image, Krea 2 and SDXL. With the MOSS file installed, the Browser panel showed the Krea version as installed and hid its Download button. The "Keep installed" radio did not help, because it only controls retention in the Local tab. Root cause: three installed-detection paths in `civitai_api.py` (`update_model_info`, `update_file_info`, and the `[Installed]` labels in `update_model_versions` / `_match_installed_versions_from_paths`) accepted a filename match on its own. A new helper, `_same_name_is_other_version`, rejects a filename match when the file's `.json` sidecar records a different `modelVersionId`, or a different SHA256 if it has no version id. A file without sidecar identity still counts as a match, as before.

**Files changed:** `scripts/civitai_api.py`, `tests/test_same_filename_versions.py`, `docs/PROJECT_LOG.md`.

**Validation:** `tests/test_same_filename_versions.py` 3 passed. Full suite: 509 passed. `git diff --check` clean. WebUI smoke test pending.

**Sensitive points:** Without auto-organize, both versions resolve to the same folder and filename. Downloading the second one then replaces the first (`handle_existing_model_file`). The user has to rename the file in the File name box first. Even in separate subfolders, two LoRAs named `ABG` share one Forge alias, so renaming is advisable anyway.

### 2026-10-25 — Retention no longer deletes another baseModel's file

**What changed:** Downloading a version of a multi-family model deleted the installed version of a *different* family. Example from the user's log: a creator publishes `male_bottom_pov` for Anima and for MOSS Image on the same model page (same modelId). Downloading the MOSS version from the Browser picked `Lora/Anima/male_bottom_pov_Anima.safetensors` as the "old version" and the default `replace` policy deleted it (`os.remove`, not the recycle bin), plus its sidecars and images. Three Anima LoRAs were lost in one batch. Root cause: the retention fallback `find_installed_file_by_model_id` matched by modelId only. The `gl.update_items` path was also permissive (`family=None` from a non-precise scan matched any download). Now retention never crosses baseModel. `selected_to_queue` accepts an old file only when `installed_base_model(old) == output_basemodel`, for both the update-scan candidate and the on-disk fallback. `installed_base_model` takes the installed version's baseModel from the API version list (by sidecar `modelVersionId`, then by file SHA256) and only falls back to the sidecar's `baseModel`/`sd version`. `same_base_model` is a strict case-insensitive equality, and an unknown base never matches, so a file that cannot be classified is kept. `build_installed_index` gains `info_by_path` so the batch path stays walk-free.

**Files changed:** `scripts/civitai_file_manage.py`, `scripts/civitai_download.py`, `tests/test_retention_family.py`, `docs/PROJECT_LOG.md`.

**Validation:** `tests/test_retention_family.py` 9 passed (other family not chosen, same-family older version still replaced, same family chosen when both are installed, API version wins over stale sidecar, hash fallback, unknown family kept, unfiltered delete lookup unchanged, source guard on `selected_to_queue`). Full suite: 506 passed. WebUI smoke test pending.

**Sensitive points:** Behavior change: an update that moves to a different baseModel (for example a non-precise "update to latest" from Pony to Illustrious) now keeps the old file next to the new one instead of replacing it. This is intentional: losing data is worse than a duplicate. `delete_installed_by_sha256` still falls back to an unfiltered modelId lookup when the SHA256 is not found. That path is a user-initiated delete, not retention, and was left as is. The deleted Anima `.safetensors` files did not go to the recycle bin (`replace` uses `os.remove`); only their sidecars and images did.

### 2026-10-17 — Flux.2/Flux.3 companion files and Hugging Face labels

**What changed:** The companion-files banner in the model panel no longer suggests the FLUX.1 VAE, CLIP-L and T5-XXL for every Flux label. `_COMPANION_FILES` gains versioned keys ahead of the generic `FLUX`. `FLUX.3` → `flux2-vae` + Qwen3-VL 4B. `FLUX.2 KLEIN 9B` → `flux2-vae` + Qwen3-8B. `FLUX.2 KLEIN 4B` → `flux2-vae` + Qwen3-4B. `FLUX.2` is empty, so Flux.2 Dev (not supported by Forge Neo) shows no banner. A new optional `alternatives` list counts any accepted variant (bf16 / int8 / fp8 / fp4) as present, so users are not asked to download a file they already have in another precision. HF and ModelScope now map Flux.2 Klein 4B/9B (and -base, fp8 repos, Comfy file names) and Flux.2 Dev to their CivitAI labels instead of `FLUX.1`, so they are organized into `Flux.2/`. The UI-value space forms keep `_normalize_base_model_value` from collapsing `Flux.2 Klein 4B` into `FLUX.1`.

**Evidence:** File names and sizes verified on Hugging Face: `black-forest-labs/flux-3-image-klein-comfy` (`vae/flux2-vae`, `text_encoders/qwen3vl_4b_{int8_convrot,bf16}`), `Comfy-Org/Qwen3-VL` (`qwen3vl_4b_fp8_scaled`, accepted per the flux3 extension README), and `Comfy-Org/vae-text-encorder-for-flux-klein-{4b,9b}` (`qwen_3_4b`, `qwen_3_4b_fp4_flux2`, `qwen_3_8b{,_fp8mixed,_fp4mixed}`, `flux2-vae`). Forge Neo README: Flux.2-Klein 4B/9B supported, not Flux.2-Dev.

**Files changed:** `scripts/civitai_file_manage.py`, `scripts/browser_sources/{huggingface,modelscope}.py`, `tests/test_new_base_models.py`, `docs/PROJECT_LOG.md`.

**Validation:** `tests/test_new_base_models.py` 11 passed (new: companion files per Flux generation, alternative encoder counts as present, Flux.2 repo detection for HF/ModelScope). Full suite from the repo root: 497 passed. `git diff --check` clean. A Python rewrite briefly turned both source files to CRLF; that was restored to LF before validation. WebUI smoke test still pending.

**Sensitive points:** MOSS Image, Iris 3B and LTX 2 still have no companion entries, so their panels show no banner. Flux.1 HF labels stay `FLUX.1` and still go to `Flux.1/` through the generic pattern.

### 2026-10-17 — Curated base models for FLUX 3, MOSS Image, Iris 3B, Krea 2 Turbo and LTX 2

**What changed:** Added `Flux.3 Klein`, `Flux.3 Klein-base`, `MOSS Image`, `MOSS Image Base`, `Iris 3B`, `Krea 2 Turbo`, `LTXV2`, `LTXV 2.3` and `LTXV 2.5` to the shared base-model filters (Browser, Local Models, LoraDex). `get_base_models()` now returns a curated list only. Default organization uses one folder per generation: `Flux.1/`, `Flux.2/`, `Flux.3/` replace `FLUX/`, `LTX 2/` sits next to `LTX/`, and `MOSS Image/` and `Iris 3B/` are new. Badges: F1/F2/F3 (Flux.2 and Flux.3 keys moved ahead of the bare `flux` prefix fallback), `Q21` replaces `Q2.1`, Krea 2 and Krea 2 Turbo share `Krea`, LTX 2.x is `LTX2`, plus `MOSS` and `Iris`. Hugging Face and ModelScope detect the official repositories and map them to the same names. LTX 2.x searches on HF use the video pipelines.

**Evidence:** CivitAI `/api/v1/enums` (`ActiveBaseModel`, identical on civitai.com and civitai.red) lists 42 active base models missing from the old list. The old `baseModels=GetModels` trick that read the enum from a validation error no longer works: the API now ignores unknown values and returns `{"items": []}`, so the dropdown always fell back to the static list. Filtering by `Flux.3 Klein`, `MOSS Image Base` and `LTXV 2.5` returns matching models. `Iris 3B` has no CivitAI label. An unknown `baseModels` value is ignored next to a valid one and returns nothing on its own. Forge Neo support was checked against the Forge Neo README (Krea 2 points to `krea/Krea-2-Turbo`) and the user's extensions (`flux3-image-forge-neo` covers Klein and Klein-base only, plus `moss-image-forge-neo`, `iris-3b-forge-neo` and `ltx-video-forge-neo` for LTX-2/2.3/2.5). HF repos confirmed: `black-forest-labs/flux-3-image-klein[-base]`, `OpenMOSS-Team/MOSS-Image-{SFT,Base}`, `speridlabs/iris-3b`, `krea/Krea-2-Turbo`, `Lightricks/LTX-2{,.3,.5}`.

**Decisions (user):** The list is not synced from CivitAI, because CivitAI lists models Forge Neo cannot run. Ideogram, Boogu, HiDream, Hunyuan, Qwen 2/3, Wan 2.7/3.0 and full `Flux.3` stay out. Flux badges are F1/F2/F3 only, and Qwen is split into Qwen/Q21. Each model generation gets its own folder.

**Files changed:** `scripts/civitai_gui.py`, `scripts/civitai_api.py`, `scripts/civitai_file_manage.py`, `scripts/browser_sources/{huggingface,modelscope}.py`, `tests/test_new_base_models.py`, `README.md`, `docs/PROJECT_LOG.md`.

**Validation:** `tests/test_new_base_models.py` 8 passed. Full suite from the repo root: 495 passed. Manual smoke test in the WebUI is still pending.

**Sensitive points:** Users who organized before this change keep Flux files in `FLUX/`. Running Organize again moves them into `Flux.1/`/`Flux.2/`. Custom `civitai_neo_model_categories` still overrides every default. The two pre-existing Flux gaps found here (companion files, HF Flux.2 labels) are fixed in the entry above.

### 2026-10-04 — Add Qwen 2.1 and MiniMax H3 base models

**O que mudou (pt-BR):** Adicionados os base models `Qwen 2.1` (nome solicitado pelo usuário) e `MiniMax H3` à lista compartilhada dos filtros de Browser, Local Models e LoraDex. A lista mantém os defaults quando recebe opções antigas da API. Badges próprios `Q2.1`/`H3` e organização padrão em `Qwen 2.1/` e `MiniMax H3/`; Qwen 2.1 é identificado antes do padrão genérico Qwen. ModelScope e Hugging Face normalizam os nomes e identificam os repositórios oficiais. A descoberta de checkpoints H3 no Hugging Face inclui o pipeline `image-text-to-video`.

**Evidências:** Consultas reais a `https://civitai.com/api/v1/models` com `baseModels=Qwen%202.1` e `baseModels=MiniMax%20H3` retornaram modelos com esses valores em `modelVersions[].baseModel`. A API pública do Hugging Face confirmou os repositórios `Qwen/Qwen-Image-2.1` e `MiniMaxAI/MiniMax-H3`, com pipelines `text-to-image` e `image-text-to-video`. Antes da alteração, os testes novos reproduziram opções ausentes, Qwen 2.1 classificado como Qwen, H3 em Other e identificação/filtro incorretos nos adapters.

**Arquivos alterados:** `scripts/civitai_gui.py`, `scripts/civitai_api.py`, `scripts/civitai_file_manage.py`, `scripts/browser_sources/{huggingface,modelscope}.py`, `tests/test_new_base_models.py`, `README.md`, `AGENTS.local.md`, `docs/PROJECT_LOG.md`.

**Decisões:** Alteração limitada à descoberta, identificação e organização no CivitAI Browser Neo; nomes do CivitAI preservados nas consultas a CivitAI/CivArchive. Sem alteração no carregador do Forge ou nas dependências. Categorias customizadas continuam sendo respeitadas. Novidade registrada no README em v1.0.1, sem bump de versão.

**Validação:** 8 testes novos passaram; suíte completa Python com 495 testes passou; `git diff --check` passou. Sem Forge nas portas 7860–7862: smoke manual na WebUI pendente; o usuário fará o teste local.

**Entrega:** Commit `ebbb64880ab87daf0fbeb30742a2e57f31600982` (`feat(python): add Qwen 2.1 and MiniMax H3 base models`) enviado para `origin/main`; SHA remoto confirmado via `git ls-remote`. Apenas código, testes e README entraram no commit; documentação privada preservada localmente.

**Pontos sensíveis:** Oferecer base model no Browser não valida geração/carregamento. Qwen 2.1 e H3 dependem das integrações de modelo instaladas no Forge; contratos de geração estão fora deste ajuste.

### 2026-10-04 — Group LoCon and DoRA under the LORA filter

**O que mudou (pt-BR):** A opção única `LORA` passa a incluir `LORA`, `LoCon` e `DoRA` nas consultas e filtros do Browser, usando um helper compartilhado pelos adapters CivitAI, CivArchive, Arc en Ciel, ModelScope e Hugging Face. O construtor legado de consultas e o filtro da grade de updates usam a mesma expansão. CivArchive aceita um tipo por consulta: os resultados das consultas são unidos antes da deduplicação por model ID e da paginação já existente.

**Evidências anteriores à correção:** Issue #7 reproduzido na API pública com o modelo SFW `47085` (`EnvyBetterHands LoCon`): sem filtro → 1 item; `types=LORA` → 0 itens; `types=LORA&types=LoCon` → 1 item. `types=LyCORIS` retorna HTTP 400; `LORA`, `LoCon` e `DoRA` são aceitos. Os testes novos falharam por exclusão de LoCon/DoRA nos filtros remotos e de updates antes da mudança. Local Models e LoraDex já incluíam os três tipos por suas pastas compartilhadas; os testes de varredura passaram antes da alteração.

**Arquivos alterados:** `scripts/browser_sources/{normalizer,civitai,civarchive,arcenciel,modelscope,huggingface}.py`, `scripts/civitai_api.py`, `tests/test_lora_type_filter.py`, `tests/test_civitai_model_ids.py`, `README.md`, `AGENTS.local.md`, `docs/PROJECT_LOG.md`.

**Decisões:** Manter uma opção `LORA`, seu valor salvo e os tipos originais dos modelos. A expansão não modifica a seleção recebida, não duplica tipos e preserva filtros de outros tipos. Nenhuma mudança nas varreduras de Local Models/LoraDex: usam as pastas de LoRA e `--lora-dirs`. Preservar a consulta direta de URLs. Falhas de uma consulta CivArchive são propagadas, evitando apresentar resultados parciais como uma busca completa. O stub de `browser_sources` nos testes de IDs passa a expor seu caminho de pacote para carregar o helper real.

**Validação:** Nove testes focados passaram após a correção, incluindo paginação CivArchive, filtros dos demais sources, updates, varredura local e LoraDex com DoRA em pasta extra. `python -m unittest discover -s tests`: **487 passed**; `node --test tests/test_browser_card_filters.cjs`: **3 passed**. `git diff --check`: OK.

**Publicação (autorizada pelo usuário):** README atualizado também em What's New → v1.0.1, sem bump de versão. Commit `a1342be67762e125eec34899c8d92b4c6c48812b` (`fix(python): include LoCon and DoRA in the LORA filter`) enviado a `origin/main`; SHA remoto confirmado por `git ls-remote`. Issue #7 respondido em inglês com link do commit e orientação de atualizar/reiniciar o Forge: https://github.com/eduardoabreu81/sd-civitai-browser-neo/issues/7#issuecomment-5983803465. Publicação do comentário confirmada pela leitura posterior da API. Documentos locais ficam fora do commit, conforme regra do projeto.

**Pontos sensíveis:** CivArchive faz uma consulta de busca por tipo selecionado, mantendo a limitação pré-existente da janela de resultados do serviço. Sem Forge escutando nas portas locais 7860–7862 durante a verificação; smoke test na WebUI pendente.

### 2026-10-01 — Direct URL search and visible request diagnostics

**O que mudou (pt-BR):** Links colados entram automaticamente na consulta direta do provider, independentemente do search type/source selecionado, sem filtros de listagem (tipo, base, NSFW, favoritos/período) ou de ocultação (installed/banned/early/paid). As preferências ficam preservadas para buscas por nome. Logs normais mostram contexto, contagem de resultados e falhas dos adapters, além de endpoint sem query/credenciais, tentativa, tempo e status HTTP do CivitAI. HTTP 429 ganha diagnóstico de rate limit e Retry-After no terminal e mensagem na UI. Timeout e rate limit não viram falsos `not_found` ao resolver URLs. Resultados vazios deixam de renderizar apenas um grid em branco.

**Evidências anteriores à correção:** API pública do modelo `2857451` em ambos os domínios: `ids=2857451&nsfw=true` → HTTP 200 / 1 item (Anima); acrescentar `baseModels=FLUX.1 D` ou trocar para `nsfw=false` → HTTP 200 / 0 itens. O usuário identificou Checkpoint selecionado, mas o construtor deste checkout gera a mesma consulta com tipo Checkpoint/LoRA/nenhum para o mesmo link; portanto esse filtro isolado não foi confirmado como causa. Simulações com funções reais comprovaram ausência de log normal em exceções de adapter com debug desligado e HTTP 429 com `skip_error_check=True`; Hide paid removeu o único modelo sem explicação.

**Arquivos alterados:** `scripts/civitai_api.py`, `scripts/browser_sources/{__init__,url_parser,civitai}.py`, `javascript/civitai-html.js`, `tests/test_browser_url_search.py`, `tests/test_browser_card_filters.cjs`, `tests/test_browser_sources.py`, `tests/test_civarchive_scan.py`, `README.md`, `AGENTS.local.md`.

**Decisões:** Consultar o ID pelo endpoint de detalhe, sem apagar filtros da UI nem alterar configurações globais. Preservar o domínio definido por SFW only e as regras de autorização de downloads pagos. `preserve_errors=True` só no parser CivitAI; demais callers de `get_model` mantêm dict/None. Não repetir automaticamente HTTP 429; orientar espera conforme header. `skip_error_check` mantém a assinatura por compatibilidade, mas não omite mais falhas HTTP. Testes usam respostas reais de `requests.Response`, sem executar Aria2 ou consultas externas.

**Validação:** Testes de regressão Python falharam antes da correção; teste JS de card direto também falha com o código do HEAD anterior. `python -m unittest discover -s tests`: **478 passed**; `node --test tests/test_browser_card_filters.cjs`: **3 passed**; `node --check javascript/civitai-html.js` e `git diff --check`: OK.

**Pontos sensíveis:** A causa da intermitência e o comportamento no Forge em execução não foram comprovados; testar ao vivo depois de reiniciar o Forge e recarregar a página para carregar Python/JS atualizados. Nenhum commit/push/release nesta sessão.

### 2026-09-25 — Local base-model filter follows the installed version

**What changed**
- Runtime report: after downloading (and later deleting) a Z-Image version of an Anima model, Anima models showed under the Local **Z-Image** filter. The folder `Stable-diffusion/Z-Image/` was left behind empty by the download's auto-organize. No sidecar said Z-Image: all 616 `.json` / 624 `.api_info.json` read Anima or Krea 2.
- Cause: `render_local_browser` kept a card if **any** version of its CivitAI listing matched the filter. Multi-base listings are common — 28 of the user's installed listings also publish a `ZImageTurbo`/`ZImageBase` version (e.g. "Smug Face [ANIMA & IL & ZIT]"), and many more a Krea 2 one. The deletion only made the problem visible; the card badge was already right (it uses the installed version).
- Fix: `_installed_base_models(item, paths)` matches the installed version(s) by the sidecar's `modelVersionId`, then by file SHA256, and the filter tests those only. If nothing matches, every version counts, so a card never drops out of all filters. `_item_local_paths()` is shared with the mtime stamping.
- Real-data check: under a Z-Image filter, 28 → 0. Real Dream (Anima + Krea 2 files installed) shows under both.

**Files:** `scripts/civitai_file_manage.py`, `tests/test_local_base_filter.py` (new, 6 cases). `tests/` 465 passed.
**Not changed:** the empty `Z-Image/` folder a deleted download leaves behind.

### 2026-09-25 — Scan option: update models missing from CivitAI using CivArchive

**What changed**
- New scan option in Organization → Scan options: **"Also update models missing from CivitAI using CivArchive"** (off by default: it writes sidecars and can send old `.html` pages to the recycle bin). `file_scan(..., create_html, use_civarchive=False, progress, organize_by_base, organize_by_category)`. The Local inputs list passes the same checkbox only to keep its positional slots aligned.
- With it on, **Update info & tags** and **Update previews** run as before against CivitAI, then do a second pass (`_civarchive_scan()`) over the files CivitAI could not serve (`_outside_civitai_files()`):
  - cached id not returned by the scan → re-checked with `_bulk_fetch_models_by_ids()` first. An id that errors or answers late is **not** treated as delisted, because that would overwrite a live model's metadata with archive data;
  - files `get_models()` marked `Model not found` (CivitAI by-hash 404).
- For each one, `_civarchive_listing_for()` uses the saved recovery or looks it up by SHA256 through `_recover_orphan_via_civarchive()` (same ID check and writes as Resolve). Then:
  - info & tags → `_save_sidecar_from_civarchive()`: the same `find_and_save()` fed with the CivArchive listing (trigger words, description, base model, tags; overwrite rules unchanged). `modelId` / `modelVersionId` / `modelPageURL` are restored afterwards, because CivArchive mirrors other platforms too and its ids are not always CivitAI ids. With "Save an HTML file" on → `_write_recovered_html(create=True)`;
  - previews → `save_preview()` with the CivArchive listing (matched by hash).
- Files outside CivitAI are skipped in the CivitAI pass when the option is on (there they were no-ops anyway). This also drops the `render_civarchive_model_html` branch added earlier in the CivitAI loop, which wrote through `save_model_info()` and had `local_path_in_html` remap the archive images onto the old local `_N.png`.
- A selection where every model is outside CivitAI no longer aborts with "no items" when the option is on. The same goes for an all-404 selection ("No model IDs could be retrieved").
- Summary line in the progress area: "Models outside CivitAI: N updated from CivArchive, M not found on CivArchive[, K failed]".

**Files:** `scripts/civitai_file_manage.py`, `scripts/civitai_gui.py`, `tests/test_civarchive_scan.py` (new, 12 cases, including end-to-end `file_scan` runs). `tests/` 459 passed. Real-data dry run on a copy of the `yesanima_v20` sidecars: description cleaned by the real bs4, CivitAI ids kept as ints.

### 2026-09-25 — Recovered (CivArchive) models render their real page everywhere

**What changed**
- A model recovered via CivArchive only had part of its data shown, and only in the Local panel: the name stayed the filename, the version read "Local file", with no date, mirrors or "Browser Source" block. Every other place ignored the recovery.
- `_build_local_fallback_browser_item()` now overlays the full listing through `_apply_civarchive_recovery()`: name, creator, description, tags, stats, `browserSource*` fields and the **installed** version (picked by SHA256 among the archived versions: name, baseModel, trigger words, images, `createdAt` as publishedAt, file mirrors). Kept from the stub on purpose: the negative id (Local keys local-only on `id < 0`, which keeps update/download off), the folder-detected type, and the on-disk file entry (rename/delete/installed detection).
- New `render_civarchive_model_html(model_file)` — one renderer (the same `update_model_info` the Local panel uses) wired into every place the page is built or shown:
  - native card popup (`model_from_sent`) via `_delisted_model_body()`: cached original `.html` + "removed" banner → CivArchive page → error. A cached page with a broken gallery loses to the recovery. Also fixed two pre-existing gaps there: a CivitAI `200 {"items": []}` (how delisted models actually answer) produced an empty popup, and a by-hash 404 with no cache showed a bare `<p>ERROR</p>`.
  - `send_to_browser`: when CivitAI returns no items, the Browser gets the recovered CivArchive listing (renders exactly like the CivArchive source).
  - bulk "Update info & tags" with HTML: delisted-but-recovered files now get a `.html` built from the recovery.
- Live check with the real CivArchive payload (hash `1cff84ee…`): name `顔踏み / stepping on face`, version V1, Anima, 20 images (URLs return 200), 2 mirrors, CivArchive link.

**Files:** `scripts/civitai_file_manage.py`, `tests/test_civarchive_recovered_html.py` (new, 13 cases). `tests/` 441 passed.
**Follow-up (same day) — the old CivitAI `.html` kept winning**
- Runtime report: `yesanima_v20` (model 2580226) was recovered correctly (`.api_info.json` with `source: civarchive`, v2.0 matched by hash), but its page still showed the old CivitAI data. The file had a `yesanima_v20.html` saved on 2026-07-06, pointing at `civitai.red/models/2580226`, which no longer exists. The popup served it first (straight away with `use_local_html`, and by the "cached original first" rule otherwise).
- Decision (user): a recovered model shows the CivArchive page, not the dead CivitAI one.
- `model_from_sent` renders the recovery first, before the `.html` cache and without asking CivitAI. `_delisted_model_body()` is back to cached page → error, for delisted models without a recovery.
- `_recover_orphan_via_civarchive()` now rebuilds the `.html` sidecar through `_write_recovered_html()`. An existing page is replaced and the old one goes to the recycle bin (`send2trash`), except a page this function wrote earlier, which is just overwritten so re-running Resolve doesn't fill the bin. With no `.html`, a page is written only when `save_html_on_save` is on. It keeps remote CivArchive image URLs: `local_path_in_html` would point at the old CivitAI `_N.png` files (10 of them, vs 18 archived images).
- The `.html` write block in `save_model_info()` was extracted to `_write_html_sidecar()` and is shared.
- Real-file check (read-only against the user's share): YesAnima / zakp / v2.0 / Anima / 18 images / CivArchive link / mirrors on CivitAI and Hugging Face. `tests/` 447 passed.

**Not covered:** the Browser tab's "installed models" listing (`file_scan`, `from_installed`) still drops models whose sidecar id CivitAI no longer returns — a listing gap, separate from the page rendering.

### 2026-09-25 — Resolve issues: route each metadata problem to the right source

**What changed**
- "Resolve via CivArchive" sent both lists from "Verify local metadata" to CivArchive. The `corrupted` list, though, only ever holds models that **are still listed on CivitAI** (`find_metadata_issues` only reaches the `.api_info.json` comparison after the model id was found), so live models were being overwritten with mirror data.
- Button renamed to **🛠️ Resolve issues**; `resolve_civarchive_issues()` → `resolve_metadata_issues()`, which now routes per kind:
  - `orphaned` → `_recover_orphan_via_civarchive()` (CivArchive by SHA256, as before).
  - `corrupted` → `_repair_mismatch_from_civitai()`: fetches `/api/v1/model-versions/{modelVersionId}` using the id cached in the `.json` sidecar. by-hash is deliberately **not** used here — it is the lookup that produced the collision, so it would return the same wrong listing and the existing guard would discard it.
- Both paths now cross-check the returned modelId against the sidecar before writing. The CivArchive path had no such guard: `get_version_by_hash` returns whatever the hash maps to, so a collision mirrored on CivArchive would have re-corrupted the file (marked as `civarchive`).
- The repair path also re-patches the sidecar's `sd version`, which the original by-hash collision could have overwritten. The patch block was extracted from `_fetch_api_info_by_hash()` into `_patch_sidecar_sd_version()` and is shared by both.
- Result report now shows both counts: recovered via CivArchive / still local-only, and repaired from CivitAI / still mismatched.
- `.html` sidecars are intentionally left alone: they are built from the same response as the `.json` sidecar (not from the by-hash call), so they are not affected by the collision.

**Files:** `scripts/civitai_file_manage.py`, `scripts/civitai_gui.py`, `scripts/civitai_api.py` (comment), `scripts/browser_sources/civarchive.py`, `README.md`, `tests/test_resolve_metadata_issues.py` (new, 9 cases), `tests/test_browser_sources.py`.
**Validation:** `tests/` 426 passed.

**Follow-up (same day) — CivArchive SHA256 lookup never matched**
- First runtime test: 33 delisted models, `0 recovered via CivArchive, 33 still local-only`, no request errors. CivitAI confirmed all 404; CivArchive had every one of them by id.
- Cause: `/api/sha256/{hash}` returns an envelope `{"files": [...mirrors], "model": {...}}`, not the model itself like `/api/models/{id}`. `_search_by_sha256()` normalized the envelope, found no `id`, and reported every hit as `sha256_not_found`. This has been broken since the adapter was written — it also affected the Browser's SHA256 search on the CivArchive source.
- Fix: unwrap `data["model"]` before normalizing (`model["version"]` is the version the hash matched).
- `tests/test_browser_sources.py`: 2 cases with the real payload shape (the new one failed before the fix). Live check: hash `1cff84ee…` → model 2646164, version 2971246. `tests/` 428 passed.

### 2026-09-17 — Drop the MCP account badge (user validation)

**What changed:** the Dashboard no longer resolves and displays the CivitAI account
behind the API key. The passive "Connected as <user>" badge, the `Account badge (MCP
connection)` setting and the whole identity path are gone.

**Why:** the badge was decorative and had been rendering nothing since 2026-08-05,
when CivitAI's own tRPC layer started rejecting every zero-argument MCP tool
(`user.getSelfStatus: Invalid input`). Keeping a feature alive that cannot work, whose
failure is not ours to fix and whose only output is a name the user already knows, buys
nothing. The API key is still sent on every authenticated call; the server decides
whether it is valid. Validating it separately was never a prerequisite for anything.

**Removed:**
- `build_account_badge_html()`, the `civitai_account_badge` HTML slot and its
  `civitai_interface.load` hook in `scripts/civitai_gui.py`.
- The `account_features_mcp` option (`scripts/civitai_gui.py`). Existing installs keep a
  stale value in `config.json`; nothing reads it and it is harmless.
- `whoami()`, `_whoami_cache` and `extract_identity()` in `scripts/civitai_mcp.py`, plus
  the six `TestExtractIdentity` cases.
- The now-unused `import scripts.civitai_mcp as _mcp` in `scripts/civitai_gui.py`.

**Kept:** `scripts/civitai_mcp.py` itself — the JSON-RPC transport (`_mcp_post`,
`call_tool`) and the `toggle_follow_user()` / `check_notifications()` wrappers. The
2026-08-05 probe showed the write-side tools (`toggle_favorite_model`, follow) work, so
the client stays available for the detail-panel social actions. **No module imports it
today.**

**Files changed:** `scripts/civitai_gui.py`, `scripts/civitai_mcp.py`,
`tests/test_civitai_mcp.py`.

**Validation:** `py_compile` clean on both scripts; full suite **417 passed** (423 minus
the 6 identity tests). The four envelope tests survive and still use the real captured
whoami payloads as fixtures — they pin `call_tool`, not the removed feature.

**Note for whoever revisits this:** the removal is of the *badge*, not of MCP. If
CivitAI ever fixes the zero-arg procedures, restoring identity means writing it fresh
against a shape that has still never been observed working here.

### 2026-09-15 — Issue #5: survive a `scripts` namespace closed by another extension

**Symptom:** on Forge Neo 2.28 the extension failed to load with five stacked
`Error loading script` blocks, every one of them a `ModuleNotFoundError` for
`scripts.civitai_download`, `scripts.civitai_file_manage`, etc. The files were
present and the install was up to date.

**Cause:** A1111/Forge rely on `scripts` being an implicit *namespace package*, so
Python merges `webui/scripts` with the `scripts/` folder of every installed
extension — that merge is what makes `import scripts.civitai_api` resolve. A single
other extension (or a package in `site-packages`) shipping a `scripts/__init__.py`
turns `scripts` into a regular package bound to that one directory, and every
extension importing `scripts.<module>` breaks at once, regardless of load order.
Nothing in our code or in Forge Neo 2.28 was at fault; the reporter could only fix
it by finding and removing the offending extension.

**Fix:** `scripts/civitai_bootstrap.py` — a dependency-free module that puts our own
`scripts/` directory back onto `scripts.__path__`, creating the module when nothing
provides it. It repairs rather than replaces, so directories the WebUI already
registered keep resolving and other extensions are unaffected. The five entry
modules (`civitai_api`, `civitai_download`, `civitai_file_manage`, `civitai_gui`,
`civitai_mcp`) load it **by absolute path** before their `scripts.*` imports —
importing it as `scripts.civitai_bootstrap` would depend on the very namespace it
repairs. The extension imports that follow now carry `# noqa: E402`.

**Invariant:** the bootstrap must never import anything from `scripts.*`, and must
stay idempotent — all five entry modules call it on every startup.

**Tests:** `tests/test_import_bootstrap.py` (6 tests) reproduces the closed-namespace
failure with a throwaway intruder extension and asserts the repair, path
preservation, synthesis when `scripts` is absent, idempotence, and the default
directory. Full suite: 423 passed. Ruff unchanged at its 96-warning baseline.

**Status:** shipped in `3edd728`. Issue #5 closed as completed on 2026-09-17 after the
reporter's restart log came back clean — no `Error loading script` blocks, with
`forge-neo-local-recon` and `sd-webui-reactor-sfw` (both shipping `scripts/__init__.py`)
still installed.

### 2026-08-29 — Release v1.0.1: reliable Browser batch selection

**Sintoma:** ao marcar vários cards e usar **Download all selected**, apenas parte dos
modelos podia chegar à fila. Também era possível perceber filtros do Browser afetando
visualmente os cards de Local Models.

**Causa:** havia quatro vazamentos do estado do Browser:
- o clique de **Download all selected** consumia o valor do textbox oculto do Gradio;
  após marcar vários cards rapidamente, esse estado podia estar atrasado em relação ao
  array JavaScript e enviar apenas uma seleção parcial ao Python;
- refresh, busca e paginação zeravam os arrays JavaScript, mas não sincronizavam os
  textboxes ocultos `selected_model_list` / `selected_type_list`; o backend ainda podia
  receber IDs de uma seleção antiga;
- `selected_to_queue()` procurava esses IDs no conjunto combinado de `gl.json_data` e
  `gl.local_json_data`; assim, uma seleção obsoleta do Browser podia resolver apenas a
  parcela presente sob os filtros atuais do Local Models;
- `hideInstalled()` e `hideBannedCreators()` usavam seletores DOM globais sobre classes
  compartilhadas pelos dois grids.

**Correção relacionada:** durante a investigação também foi corrigida a precedência do
filtro de base sobre famílias já instaladas. Ela podia suprimir uma variante Pony quando
havia SDXL local, mas **não era a causa do relato original**, pois o usuário confirmou
que os quatro modelos não tinham famílias instaladas.

**Correção:** o clique de lote agora captura `JSON.stringify(selectedModels)` no próprio
evento e envia esse snapshot como input do callback. O Browser resolve lotes
exclusivamente contra `gl.json_data`; ações
locais priorizam `gl.local_json_data` e mantêm o Browser apenas como fallback para o
Update Mode legado. O reset do Browser sincroniza arrays e campos ocultos sem apagar a
seleção Local, e os filtros DOM do Browser excluem `#local_list_html`. O botão **Clear
results** também limpa a seleção oculta. Quando há filtro de base ativo, a versão mais
nova dessa base é resolvida antes das outras famílias instaladas. Itens selecionados que
já estão instalados e atualizados passam a aparecer como aviso informativo na fila, em
vez de serem ignorados silenciosamente.

**Arquivos alterados:** `javascript/civitai-html.js`, `scripts/civitai_download.py`,
`scripts/civitai_gui.py`, `tests/test_browser_local_state_isolation.py`.

**Validação:** `python -m pytest tests -q` → **227 passed, 16 subtests passed**;
`python -m py_compile scripts/civitai_download.py scripts/civitai_gui.py` e
`node --check javascript/civitai-html.js` sem erros. Validação runtime no Forge Neo ainda
necessária: selecionar quatro modelos no Browser, alternar filtros/abas, confirmar quatro
entradas na fila (descontando os explicitamente reportados como já instalados).

**Próximos passos / Next steps:**
- Validar no Forge Neo um lote de quatro modelos não instalados e confirmar no terminal
  `received=4 enqueued=4 already_current=0 skipped=0`.
- Atualizar o Wiki Changelog quando a publicação/tag de v1.0.1 for criada.

### 2026-08-19 — Issue #4 (batch download crash) and PR #3 (Forge Neo directory args)

Both landed on v1.0.0; the version was deliberately NOT bumped, since v1.0.0 shipped the same day.

**Issue #4 — "Download all selected" dead on revamp**
- Root cause: `build_installed_index` walks every `.json` under the model roots and called `.get()` on the payload. `safe_json_load` returns whatever the file holds, and the `if not data` guard only filtered `None` / `[]` / `{}`. A non-empty non-dict JSON — an array, a string, a number — raised `AttributeError` and aborted the whole batch. The model roots include the Wildcards folder, where array-shaped `.json` is normal, so this was routine rather than exotic.
- Regression window: `build_installed_index` arrived with `47d0eea` (batch tree scan), revamp-only — which is why the reporter saw `main` work.
- Two unreported siblings fixed with it: `_sidecar_matches` (SHA256 search) and `find_installed_file_by_model_id` (update retention). Same walk, same assumption, same crash.
- Fix: `_load_sidecar_dict()` returns the payload only when it is a dict; all three walks go through it.
- Second symptom, page reset after download: `_post_download_page_refresh` was wired to `refresh_inputs`, which blanks `page_slider` on purpose so the search/refresh buttons land on page 1. Correct for them, wrong here. Now uses `page_inputs`.
- `tests/test_sidecar_walk_safety.py` — 13 cases over every top-level JSON shape, plus a guard test that reads the shipped source so a future walk cannot go back to calling `safe_json_load` directly.

**PR #3 — Forge Neo append-list directory args (@SillySilk)**
- Verified against Forge Neo's own sources before merging: `modules/cmd_args.py:80-83` declares `--ckpt-dirs`/`--lora-dirs`/`--vae-dirs` with `action="append"`, and `extensions-builtin/sd_forge_lora/preload.py` declares `--lora-dir` with a non-empty default. Neo declares no `--ckpt-dir` or `--vae-dir` at all. Both of the PR's premises hold.
- Merged as-is (retargeted `revamp` → `main`), then a follow-up closed two gaps it left:
  - `--vae-dirs` was still ignored (the VAE entry only looked at the non-existent `vae_dir`).
  - Precedence change made the default folder invisible to scans: with `--lora-dirs` set, `contenttype_folder('LORA')` returns the extra folder, but Forge itself lists `[lora_dir, *lora_dirs]`. Everything in `models/Lora` would have read as uninstalled.
- Added `contenttype_folders()` (plural) for readers, keeping `contenttype_folder()` as the single download destination. `_get_all_model_folders`, `_resolve_browser_local_folders` and `file_scan` now use it — which also collapsed three separately-grown copies of the same collection loop.
- `tests/test_model_dir_args.py` — 16 cases. Negative control run: reverting either fix makes the new tests fail.

### 2026-08-19 — Release v1.0.0: `revamp` promoted to `main`

**What changed**
- README.md rewritten around v1.0.0: the "Revamp Preview" section is gone, its content folded into the released Features/Changelog. New top-level sections: Browser Sources, Local Models & LoraDex, Metadata Maintenance, Native Extra Networks Cards, Known Issues & Limitations.
- Documented five features that had shipped without any README coverage: native Extra Networks card badges, the opt-in `civitai_native_card_theme`, Mark for review (`civitai_local_review.py`), Verify local metadata / Resolve via CivArchive, and user-selectable versions in Update Mode.
- Fixed a stale instruction: "Organize existing models" pointed at the **Update Models** tab, which no longer exists — the action lives in the **Organization** tab.
- `README_REVAMP.md` deleted; it existed only to describe an unmerged branch.
- UI version badge bumped `Beta-Revamp v0.1.0` → `v1.0.0` (`scripts/civitai_gui.py`).
- Roadmap restructured: v1.0.0 marked complete; the remaining revamp backlog (cross-source SHA256 double-check, "Not found on CivitAI" filter, HF curated catalog, Organization by Tag phases 1-2, saved search presets, extra adapters) moved to a new v1.1.0 milestone.

**Wiki split (same day)**
- README slimmed from 725 to 202 lines, mirroring the structure used in `sd-webui-prompt-studio-neo`: badges + Wiki link, What's New, Features (bullets with a "Full details on the Wiki" link each), Installation, a documentation index, and Credits.
- Everything deep moved to a 19-page GitHub Wiki: `Home`, `_Sidebar`, `Installation`, `Changelog` (full history back to v0.1.0), `Roadmap`, `Settings-Reference`, `Supported-Model-Types`, `Known-Issues`, `Credits`, and ten `Feature-*` pages.
- `Settings-Reference` is generated from `scripts/civitai_gui.py` by walking the AST for `shared.opts.add_option` calls — all 50 options with key, default, and the `.info()` text. Regenerate it the same way when settings change rather than editing it by hand.
- Wiki sources are not tracked in this repo; the wiki lives in its own `sd-civitai-browser-neo.wiki.git` repository.

**Branch promotion**
- `revamp` was 212 commits ahead of `main`; `main` carried 2 commits `revamp` did not have, both superseded:
  - `7e01c75` (drop `show_progress='hidden'` from the `download_create_thread` binding) — `revamp` was already in that state.
  - `12f6284` (revert of `fix(js): guard outputType null and fix sendToBrowser tab navigation`) — deliberately **not** carried over. `revamp` keeps the guarded version, which is also the one that recognizes `#tab_civitai_interface_neo`.
- Merge resolved in favour of `revamp` for all four conflicting files (`javascript/civitai-html.js`, `scripts/civitai_download.py`, `scripts/civitai_gui.py`, `style.css`).

### 2026-07-10 — Fix: Local Models outdated-card checkbox selection

**O que mudou (pt-BR):** Corrigido bug na aba Local Models em que os checkboxes dos cards **outdated** (laranja) não respondiam ao clique quando o usuário filtrava "Only models with updates". O problema era que o JavaScript detectava o checkbox como se fosse do Browser, atualizava os textboxes errados (`#selected_model_list`) e disparava um erro do Gradio (`Attempted to select a non-interactive or hidden tab`). A seleção em lote para **"Update selected"** agora funciona corretamente.
**Causa:** A detecção `_isLocalCheckbox(el)` usava apenas `el.closest('#local_list_html')`; no Gradio 4 o conteúdo HTML do Local Models é embrulhado de forma que essa ancestralidade falha.
**Solução:** Os checkboxes renderizados para `target='local'` agora carregam o marcador `data-local="true"`, e `_isLocalCheckbox()` verifica esse marcador antes de recorrer ao `closest()`.
**Arquivos alterados:** `scripts/civitai_api.py`, `javascript/civitai-html.js`.
**Validação:** `py_compile` limpo; suite `tests/` passou com **142 passed**; validação runtime no Forge Neo confirmou que checkboxes de outdated cards agora marcam e o botão "Update selected" enfileira o update.
**Próximos passos / Next steps:**
- Monitorar se a mesma detecção precisa ser aplicada a outros elementos do Local Models que usam `closest('#local_list_html')`.

### 2026-07-11 — Investigação: Update selected não enfileirou modelo da segunda página (não reproduzível)

**O que foi reportado:** Após aplicar o fix do checkbox, o usuário conseguiu atualizar 2 modelos outdated via "Update selected", mas um terceiro modelo localizado na **segunda página** da paginação do Local Models não foi baixado. No terminal apareceu apenas `[CivitAI Browser Neo] - [local refresh] download_finish → model_string=''` e nenhuma ação foi tomada. O bug **não foi reproduzível** em tentativas seguintes.
**Hipóteses levantadas:**
1. Checkbox da página 2 detectado como Browser em vez de Local (rotação errada), fazendo o item ir para `selectedModels` em vez de `selectedModelsLocal`.
2. Seleção Local perdida durante a re-renderização da paginação.
3. Race condition no Gradio 4: `update_selected_trigger` disparou antes do JS atualizar o valor.
4. Cache de JS antigo sem o fix `data-local` (a extensão foi recém-instalada/atualizada via GitHub).
**Ação tomada:** Adicionados **logs defensivos** para capturar a causa sem depender de reprodução manual:
- `javascript/civitai-html.js`: `multi_model_select` agora loga `isLocal`, nome do modelo, estado do checkbox e contadores das listas; também loga um warning se `data-local=true` não for detectado como local.
- `javascript/civitai-html.js`: `updateSelectedLocalModels` loga o array completo antes de disparar o trigger.
- `scripts/civitai_download.py`: `update_selected_models` loga o valor bruto recebido, remove entradas vazias com warning e loga a lista final enfileirada.
**Arquivos alterados:** `javascript/civitai-html.js`, `scripts/civitai_download.py`.
**Validação:** `py_compile` limpo; suite `tests/` passou com **142 passed**.
**Próximos passos / Next steps:**
- Monitorar logs no console do navegador e no terminal do Forge Neo nas próximas atualizações em lote que envolvam múltiplas páginas.
- Se o bug voltar e os logs indicarem rotação errada, reforçar a detecção local (ex.: usar atributo no card em vez de confiar em `closest`).
- Se os logs indicarem race condition no trigger, adicionar delay/sequenciamento entre o JS e o evento Python.

---

### 2026-07-10 — Browser "Paste model URL" search mode + Hugging Face removed from dropdown

**O que mudou (pt-BR):** Adicionado um novo modo de busca **URL** na aba Browser. O usuário pode colar uma URL direta de CivitAI, CivArchive, Hugging Face ou Arc en Ciel; o extension detecta o provider, busca o modelo, renderiza um único card e popula o model panel para download. Como consequência, o **Hugging Face foi removido do dropdown de Browser Source**; o adapter continua registrado, mas só é acessível via URL direta.
**Motivação:** A busca direta no Hugging Face retorna muito ruído (componentes Diffusers, repos sem arquivo baixável, falta de suporte a GGUF). Colar a URL é mais prático e alinhado com o produto até termos uma curadoria melhor.
**Arquitetura:** Criado `scripts/browser_sources/url_parser.py` com parser/dispatcher de URLs; adicionado atributo `visible_in_dropdown` em `BrowserSource` para controlar quais adapters aparecem no dropdown; ramo `use_search_term == 'URL'` em `initial_model_page` reaproveita todo o fluxo existente de cards/detail/download.
**Arquivos alterados:** `scripts/browser_sources/base.py`, `scripts/browser_sources/registry.py`, `scripts/browser_sources/huggingface.py`, `scripts/browser_sources/url_parser.py` (novo), `scripts/browser_sources/__init__.py`, `scripts/civitai_api.py`, `scripts/civitai_gui.py`, `tests/test_browser_sources.py`, `docs/PROJECT_LOG.md`.
**Validação:** `py_compile` dos módulos alterados limpo; testes `tests/test_browser_sources.py` passaram com **49 passed**; suite completa `tests/` passou com **142 passed**. Validação runtime no Forge Neo **concluída** — URL do Hugging Face, CivitAI, CivArchive e Arc en Ciel renderizaram cards, populararam o model panel e permitiram enfileirar download; URL inválida retornou mensagem de erro no grid.
**Próximos passos / Next steps:**
- Monitorar uso real do modo URL e coletar feedback sobre quais providers/padrões de URL ainda faltam.
- Quando o catálogo curado Hugging Face estiver pronto, reavaliar se HF volta ao dropdown.

---

### 2026-07-09 — Arc en Ciel local content/base filters

**O que mudou (pt-BR):** Corrigido o adapter **Arc en Ciel** para respeitar os filtros do Browser por `content_type` e `base_filter`. A API pública aceita parâmetros desconhecidos sem erro, mas testes live mostraram que `type=CHECKPOINT`, `type=LORA`, `modelClassId`, `modelClassIds` e `baseModel` não filtram de forma confiável; por isso o adapter agora busca uma janela maior e filtra localmente.
**Comportamento:** Se o usuário selecionar `Checkpoint`, LoRAs deixam de aparecer. Se selecionar uma base como `Anima`, o adapter mantém apenas modelos/versões compatíveis com essa base e remove versões de outras bases do dropdown. Sem filtro de base ativo, o browse volta a mostrar o default geral da plataforma.
**Arquivos alterados:** `scripts/browser_sources/arcenciel.py`, `tests/test_browser_sources.py`, `docs/PROJECT_LOG.md`.
**Validação:** Teste focado `tests/test_browser_sources.py` passou com **40 passed**; `py_compile scripts/browser_sources/arcenciel.py` e `git diff --check` ficaram limpos. Probes live em 2026-07-09 confirmaram que a API Arc en Ciel ignora os filtros nativos de tipo/base testados. Validação runtime no Forge Neo em 2026-07-10 **concluída** — busca vazia, filtro por content type/base model e paginação funcionaram conforme esperado.
**Próximos passos / Next steps:**
- Monitorar se a API Arc en Ciel publica filtros oficiais de tipo/base para trocar o filtro local por parâmetros nativos.
- Observar comportamento de download e sidecars em uso real com modelos Arc en Ciel.

---

### 2026-07-09 — External file size metadata fallback

**O que mudou (pt-BR):** Corrigido novo crash ao clicar em card do Hugging Face quando o arquivo externo vinha com `sizeKB=None`. O detail panel legado multiplicava `None * 1024`; agora o cálculo de tamanho aceita `None`, string numérica e valores inválidos com fallback seguro para `0`.
**Integração:** Criados helpers internos `_file_size_kb()` e `_file_size_bytes()` em `civitai_api.py`; `update_model_info()` e `update_file_info()` passaram a usar esses helpers nos pontos que exibem o file dropdown e calculam tamanho para detecção de Textual Inversion/PickleTensor.
**Arquivos alterados:** `scripts/civitai_api.py`, `tests/test_civitai_model_ids.py`, `docs/PROJECT_LOG.md`.
**Validação:** Testes focados `tests/test_civitai_model_ids.py tests/test_browser_sources.py` passaram com **43 passed**; `py_compile scripts/civitai_api.py` e `git diff --check` ficaram limpos.
**Próximos passos / Next steps:**
- Atualizar a extensão remota e repetir: Hugging Face → browse/base Anima → clicar em card.
- Se o detail panel abrir, validar file dropdown e iniciar um download pequeno/seguro.
- Observar se algum outro campo externo opcional (`metadata`, `hashes`, `images`) ainda assume o shape CivitAI completo.

---

### 2026-07-09 — External browser source string model IDs

**O que mudou (pt-BR):** Corrigido o crash ao clicar em cards do Hugging Face, causado por `extract_model_info()` converter sempre o ID do dropdown para `int`. Fontes externas como Hugging Face usam IDs string no formato `owner/repo`, então o parser agora mantém IDs CivitAI numéricos como `int` e preserva IDs externos como `str`.
**Integração:** Adicionado helper `model_id_matches()` para comparar IDs sem assumir formato numérico. O Browser detail panel, version dropdown, file list, download queue, early-access check, save-images e delete flow passaram a usar comparação segura nos pontos que podem receber dados de fontes externas.
**Arquivos alterados:** `scripts/civitai_api.py`, `scripts/civitai_download.py`, `scripts/civitai_file_manage.py`, `scripts/civitai_gui.py`, `tests/test_civitai_model_ids.py`, `docs/PROJECT_LOG.md`.
**Validação:** Testes focados `tests/test_browser_sources.py tests/test_civitai_model_ids.py` passaram com **42 passed**; `py_compile` dos módulos alterados e `git diff --check` ficaram limpos.
**Próximos passos / Next steps:**
- Atualizar a extensão remota e repetir: Hugging Face → browse/base Anima → clicar em card.
- Se o detail panel abrir, validar version dropdown, file dropdown e download de um item pequeno/seguro.
- Confirmar se o pós-download externo salva sidecars e preview sem novos casts numéricos.

---

### 2026-07-09 — Arc en Ciel empty browse mode

**O que mudou (pt-BR):** Corrigido o adapter **Arc en Ciel** para tratar busca vazia como modo browse. Antes, `query=''` retornava imediatamente uma lista vazia; agora o adapter chama `https://arcenciel.io/api/models/search?limit=...` sem `q`, preserva paginação e usa `totalCount`/`totalPages` quando a API retorna esses campos.
**Compatibilidade:** O payload real da API mostrou `activationTags` como string em alguns modelos; o adapter agora normaliza strings separadas por vírgula, ponto-e-vírgula ou quebra de linha para evitar trigger words quebradas caractere por caractere.
**Arquivos alterados:** `scripts/browser_sources/arcenciel.py`, `tests/test_browser_sources.py`, `docs/PROJECT_LOG.md`.
**Validação:** Chamada real em 2026-07-09 para `https://arcenciel.io/api/models/search?limit=3` retornou `data`, `totalCount` e `totalPages`. Teste focado `tests/test_browser_sources.py` passou com **38 passed** e `git diff --check` ficou limpo.
**Próximos passos / Next steps:**
- Atualizar a extensão remota e validar Arc en Ciel no Forge Neo: busca vazia, clique em card, Next/Prev e download.
- Se o detail panel abrir corretamente, validar sidecars e preview pós-download.
- Depois disso, decidir se Arc en Ciel sai de “adapter foundation” para “runtime validated” na documentação pública.

---

### 2026-07-08 — Documentação pública do Multi-Source Browser

**O que mudou (pt-BR):** O `README.md` passou a documentar o estado atual da fundação Multi-Source Browser na branch `revamp`: selector de fonte, adapters CivitAI/CivArchive/Hugging Face/Arc en Ciel, proveniência de fontes externas, normalização defensiva de metadata e filtros de compatibilidade do Hugging Face.
**Escopo público:** A documentação foi escrita como **revamp preview**, não como release estável da `main`. CivitAI continua descrita como fonte primária de verdade para metadata, previews, permissões e validação por SHA256.
**Decisões:** `Deleted from CivitAI` permanece documentado como filtro exclusivo do CivArchive e semanticamente separado do futuro `Not found on CivitAI`. GGUF foi documentado como suportado pelo Forge Neo, mas ainda bloqueado no Browser Neo até download, organização, revisão local, sidecars e metadata reconhecerem `.gguf` de forma segura.
**Arquivos alterados:** `README.md`, `docs/PROJECT_LOG.md`, `AGENTS.local.md`.
**Próximos passos / Next steps:**
- Validar runtime no Forge Neo: Hugging Face (`<browse>`, `anima`, `wan`, LoRA), CivArchive `Deleted from CivitAI`, e Arc en Ciel.
- Se a validação runtime fechar, decidir se a documentação de `revamp preview` vira changelog formal de `Revamp v0.1.0`.
- Implementar suporte GGUF somente como fluxo explícito, não como simples liberação de extensão no adapter HF.

---

### 2026-07-08 — Hugging Face live browse e diagnóstico de resultados vazios

**O que mudou (pt-BR):** O adapter **Hugging Face** deixou de retornar lista vazia silenciosa quando a busca vem sem termo. Agora o modo `<browse>` consulta o endpoint público com `sort=downloads`, `direction=-1`, `full=true` e o filtro HF equivalente ao content type quando aplicável (ex.: `Checkpoint` → `stable-diffusion`). A paginação client-side foi ajustada para buscar uma janela maior (`page * page_size`, com cap) antes do slice, evitando página 2 vazia por falta de offset no endpoint HF.
**Diagnóstico:** Adicionados logs `[HuggingFace]` com query efetiva, página, `page_size`, `fetch_limit`, filtro HF, quantidade de repositórios brutos, modelos normalizados, descartes por ausência de arquivo baixável e itens da página. Repositórios sem arquivo de modelo compatível deixam de gerar cards não baixáveis.
**Compatibilidade de arquivos:** A ordenação dos arquivos HF agora prioriza checkpoints/artefatos de modelo reais antes de componentes Diffusers como `text_encoder/`, `safety_checker/`, `scheduler/`, `tokenizer/` e `vae/`. Isso reduz o risco de selecionar um componente auxiliar como arquivo primário em repos com muitos `.safetensors`. O termo exato de busca `anima` também passou a ativar um filtro semântico local por `baseModel=Anima`, evitando resultados textuais genéricos como `AnimateDiff`. O filtro HF para checkpoints comuns mudou de `stable-diffusion` para `text-to-image`; buscas por famílias de vídeo aceitas no Forge Neo (ex.: `Wan`, `HunyuanVideo`, `Stable Video Diffusion`, `LTX`) usam `text-to-video` + `image-to-video`. O Forge Neo já lista/carrega `.gguf` como checkpoint, mas **o adapter HF ainda exclui GGUF nesta etapa** porque o Browser Neo precisa de suporte explícito em download, organização, revisão local e metadata antes de tratar `.gguf` como formato baixável seguro. Por enquanto, um repo com `gguf` no nome só aparece se também tiver um `.safetensors` de modelo real, enquanto `.gguf`, VAE/CLIP/T5 auxiliares e arquivos LoRA são descartados da busca `Checkpoint`.
**Arquivos alterados:** `scripts/browser_sources/huggingface.py`, `tests/test_browser_sources.py`.
**Validação:** Teste focado do adapter Hugging Face passou com **37 passed**. Suíte completa concluída com **126 passed + 2 subtests passed**, `py_compile` e `git diff --check`. Verificação live isolada com busca vazia (`Checkpoint`, `page_size=5`) retornou 5 itens e logs detalhados; `query='anima'` retornou checkpoints Anima/Animagine via `text-to-image`; `query='wan'` retornou checkpoints Wan via `text-to-video` + `image-to-video`.
**Próximos passos / Next steps:**
- Atualizar a extensão remota e validar no Forge Neo: Hugging Face → busca vazia, `flux`, `wan`, `lora`, Next/Prev.
- Se algum termo retornar zero, compartilhar os novos logs `[HuggingFace]` para distinguir resposta bruta vazia de descarte por arquivos incompatíveis.
- Depois iniciar a fundação do catálogo curado HF (`catalog/huggingface/curated.json` + scripts dev-only).

---

### 2026-07-08 — Filtro CivArchive para modelos deletados do CivitAI

**O que mudou (pt-BR):** Adicionado o checkbox **Deleted from CivitAI** aos filtros do Browser. Ele fica habilitado somente quando a fonte selecionada é `CivArchive`; ao trocar para qualquer outra fonte, o valor é desmarcado e o componente é desabilitado. O estado pode ser salvo nos defaults quando o CivArchive é a fonte padrão. Busca inicial, refresh, paginação Next/Prev e refresh pós-download compartilham o novo input.
**Integração:** O adapter CivArchive envia `is_deleted=true` para `/api/search`. A API pública foi validada em 2026-07-08: o parâmetro retornou 50/50 resultados com `is_deleted: true`, enquanto a mesma janela sem o parâmetro misturava itens ativos e deletados. O log de busca agora inclui `deleted_only=True|False`.
**Arquivos alterados:** `scripts/civitai_gui.py`, `scripts/civitai_api.py`, `scripts/browser_sources/civarchive.py`, `tests/test_browser_callback_contract.py`, `tests/test_browser_sources.py`.
**Decisões:** Este filtro significa exclusivamente “existia no CivitAI e foi removido”, conforme `is_deleted`/`deleted_at` do CivArchive. Ele não significa “modelo exclusivo de outra plataforma”. O futuro filtro **Not found on CivitAI** dependerá do double-check por SHA256 da Fase F e ficará separado para não misturar estados semanticamente diferentes.
**Roadmap de fontes:** Novas integrações devem priorizar adapters diretos quando a plataforma oferecer API oficial e download estável. Análise futura: TensorArt, SeaArt, PixAI, Shakker, Tungsten, Civision, TensorHub, Yodayo e Moescape. Também avaliar `LykosAI/StabilityMatrix` para identificar padrões reutilizáveis de autenticação, resolução de arquivos, cache e download de CivitAI/Hugging Face.
**Pontos sensíveis:** O CivArchive continua retornando uma janela fixa e o adapter pagina os IDs únicos client-side. Validação automatizada concluída com **117 passed + 2 subtests passed** e `git diff --check`; smoke test runtime ainda necessário no Forge Neo.
**Próximos passos / Next steps:**
- Atualizar a extensão remota e validar: CivArchive → marcar o checkbox → buscar sem termo e com termo → Next/Prev.
- Trocar para CivitAI, Hugging Face e Arc en Ciel e confirmar que o checkbox é desmarcado/desabilitado.
- Prosseguir com a validação das demais fontes antes da Fase E (ModelScope).

---

### 2026-07-08 — Harden preview matching and diagnostics for external downloads

**O que mudou (pt-BR):** `save_preview()` deixou de depender exclusivamente do SHA256 para localizar a versão baixada. O match continua priorizando hash normalizado e agora usa filename exato case-insensitive como fallback, necessário para fontes sem hash ou para diferenças entre o hash resolvido e o payload original. Todos os retornos antes silenciosos ganharam logs `[Preview]`: início, arquivo/target, match por hash ou nome, quantidade de imagens, status HTTP, falha de request/processamento, ausência de item/URL e caminho salvo. O fetch da imagem agora envia headers padrão e usa timeout. Em falha de uma imagem, o fluxo tenta as seguintes antes de desistir.
**Arquivos alterados:** `scripts/civitai_file_manage.py`, `tests/test_preview_matching.py`.
**Decisões:** Filename só é aceito quando o basename é exatamente igual; prefix matching não é usado para evitar associar previews ao modelo errado. `save_preview()` retorna booleano para tornar o resultado observável sem quebrar callers existentes.
**Pontos sensíveis:** Validação concluída com **115 passed + 2 subtests passed**, `py_compile` e `git diff --check`. O modelo Kiwimix já foi baixado e seus sidecars foram salvos; somente o preview precisa ser reprocessado no teste remoto.
**Próximos passos / Next steps:**
- Atualizar a extensão remota e executar a ação de salvar preview/imagens para o Kiwimix.
- Confirmar o log `[Preview] saved successfully` e a criação de `.preview.png`/`.preview.jpg`.
- Se ainda falhar, compartilhar toda a sequência de logs `[Preview]`, que agora identifica o ponto exato.

---

### 2026-07-08 — Fix canonical image shape for external source previews

**O que mudou (pt-BR):** Corrigido o crash `KeyError: 'type'` no pós-processamento de downloads do CivArchive. O helper compartilhado `canonical_image()` agora entrega o shape legado completo esperado pelo Browser: `type`, `nsfwLevel`, `meta`, `url`, `width`, `height` e `hash`. O tipo de mídia é preservado da origem ou inferido pela extensão; prompts são inseridos em `meta` sem apagar outros campos. `save_preview()` também passou a aceitar imagens antigas sem `type`, ignorar entradas sem URL e evitar substituição de largura quando ela não está disponível. A correção se aplica igualmente a Hugging Face e Arc en Ciel.
**Arquivos alterados:** `scripts/browser_sources/normalizer.py`, `scripts/civitai_file_manage.py`, `tests/test_browser_sources.py`.
**Decisões:** Corrigir o contrato na fronteira canônica e manter defesa no consumidor de filesystem; mídia desconhecida assume `image`, enquanto extensões comuns de vídeo são detectadas explicitamente.
**Pontos sensíveis:** O modelo e os sidecars já eram salvos antes do crash; a falha ocorria somente ao salvar preview/galeria. Validação concluída com **112 passed + 2 subtests passed**, `py_compile` e `git diff --check`.
**Próximos passos / Next steps:**
- Atualizar a extensão remota e validar o salvamento de preview sem baixar novamente um modelo grande, se possível usando a ação de salvar imagens.
- Confirmar refresh do card instalado após o pós-processamento.
- Investigar os resultados CivArchive descartados por ausência de arquivos utilizáveis.

---

### 2026-07-08 — Fix canonical file metadata for external source detail panels

**O que mudou (pt-BR):** Corrigido o crash `KeyError: 'metadata'` ao clicar em cards do CivArchive. O helper compartilhado `canonical_file()` agora sempre produz o objeto legado `metadata`, preserva `size`/`fp` fornecidos pela origem e preenche `format`; quando o formato não vem da API, ele é inferido pela extensão (`.safetensors`, `.ckpt`, `.pt`, `.pth`, `.bin`, `.onnx`). Os dois consumidores legados em `civitai_api.py` também passaram a usar acesso defensivo e fallback para o formato top-level. Como Hugging Face e Arc en Ciel usam o mesmo normalizador, a correção cobre as três fontes externas.
**Arquivos alterados:** `scripts/browser_sources/normalizer.py`, `scripts/civitai_api.py`, `tests/test_browser_sources.py`.
**Decisões:** Corrigir o contrato na fronteira canônica e manter defesa adicional nos consumidores legados; fontes externas desconhecidas exibem `Unknown` para size/fp sem interromper o detail panel.
**Pontos sensíveis:** Validação concluída com **111 passed + 2 subtests passed**, `py_compile` e `git diff --check`. Runtime na WebUI ainda necessário para confirmar detail panel, seleção de arquivo e download.
**Próximos passos / Next steps:**
- Atualizar a extensão remota e clicar novamente em um card do CivArchive.
- Validar troca de versão/arquivo e início do download.
- Depois investigar os modelos descartados por ausência de arquivos utilizáveis.

---

### 2026-07-08 — Fix CivArchive refresh routing and result pagination

**O que mudou (pt-BR):** Corrigido o refresh do Browser quando `from_update_tab=True`: tokens internos `browser_source://...` não são mais enviados ao `requests` como URLs HTTP e agora voltam ao adapter selecionado. O CivArchive ganhou logs com contagem de resultados brutos, IDs únicos e modelos normalizados. Como a API pública atualmente devolve uma janela fixa de 50 resultados e ignora `limit`/`offset`, a paginação passou a preservar a ordem dos IDs e fatiá-los client-side, evitando repetição da primeira página. Valores float vindos do Slider do Gradio são normalizados para inteiros antes do slicing. A busca sem termo agora funciona como modo de navegação padrão: o adapter omite `q` e usa os resultados default oferecidos pela API, mantendo paridade com a experiência do CivitAI.
**Arquivos alterados:** `scripts/civitai_api.py`, `scripts/browser_sources/civarchive.py`, `tests/test_browser_sources.py`.
**Decisões:** Manter `browser_source://` como token opaco restrito à camada de adapters; nunca encaminhá-lo ao cliente HTTP. Paginar apenas a janela retornada pelo CivArchive até existir um endpoint público com paginação real.
**Pontos sensíveis:** A busca do CivArchive ainda faz fetch de detalhe para os IDs da página atual porque o payload de search não contém arquivos completos. Validação estática concluída com **110 passed + 2 subtests passed**, `py_compile` e `git diff --check`; runtime na WebUI pendente.
**Próximos passos / Next steps:**
- Repetir a busca no CivArchive e confirmar os logs `raw_results`, `unique_model_ids`, `page_model_ids` e `normalized_models`.
- Validar cards, Next/Prev e detail panel do CivArchive.
- Prosseguir com a validação do Hugging Face e finalizar o Arc en Ciel.

---

### 2026-07-08 — Fix Browser source callback contract and diagnostics

**O que mudou (pt-BR):** Corrigida uma regressão da Fase A que quebrava todas as buscas da aba Browser, inclusive CivitAI. O dropdown `source` era o 12º input do callback Gradio, mas `initial_model_page` interpretava esse valor como `from_update_tab` e `next_model_page` como `isNext`. Como nomes de fonte são strings truthy, a busca inicial desviava para o fluxo de Update Mode sem chamar nenhum adapter, resultando apenas na mensagem genérica de erro e sem logs `[DEBUG]`. As assinaturas de busca inicial/Next/Prev agora compartilham a mesma ordem posicional, e os flags internos passaram a keyword-only. Também foi adicionado um wrapper de execução dos adapters com diagnóstico de início, tipo de retorno, exceção e traceback quando debug está ativo. A mensagem genérica deixou de citar exclusivamente a API CivitAI.
**Arquivos alterados:** `scripts/civitai_api.py`, `scripts/civitai_file_manage.py`, `tests/test_browser_callback_contract.py`; preservados também os ajustes locais em `scripts/browser_sources/arcenciel.py` e `tests/test_browser_sources.py`.
**Decisões:** Manter os 12 inputs compartilhados do Browser idênticos em `initial_model_page`, `next_model_page` e `prev_model_page`; usar argumentos keyword-only para controles internos que não vêm do Gradio; capturar exceções no limite comum dos adapters para que falhas futuras indiquem a fonte responsável.
**Pontos sensíveis:** Validação estática concluída (`py_compile`, `git diff --check`) e suíte completa com **108 passed + 2 subtests passed**. Validação runtime na WebUI ainda necessária para CivitAI, CivArchive, Hugging Face e Arc en Ciel, incluindo Next/Prev.
**Próximos passos / Next steps:**
- Reiniciar o Forge Neo e executar smoke test de busca + Next/Prev nas quatro fontes.
- Finalizar a validação runtime do Arc en Ciel: cards, detail panel, download, SHA256 e sidecars.
- Só iniciar a Fase E (ModelScope) após fechar a validação do Arc en Ciel.

---

### 2026-07-08 — Plano aprovado: Multi-Browser Neo (browser_sources)

**O que mudou (pt-BR):** Decidido expandir o Browser para suportar múltiplas fontes de modelos. A nomenclatura interna muda de `civitai_source` para `browser_source`, preparando terreno para um futuro rename do app para `sd-multi-browser-neo`. A prioridade mandatória é **não quebrar o módulo existente**: todas as funções atuais (search, download, update, organize, dashboard, LoraDex) continuam funcionando exatamente como hoje, e as novas origens agregam informações por cima.

**Estrutura planejada:**
- `scripts/browser_sources/` — módulo de adapters:
  - `base.py` → classe abstrata `BrowserSource`
  - `registry.py` → `get_browser_source(name)`
  - `normalizer.py` → converte payloads externos para formato canônico
  - `civitai.py`, `civarchive.py`, `huggingface.py`, `arcenciel.py`, `modelscope.py`
- Formato canônico mantém compatibilidade com o formato CivitAI já esperado por `model_list_html`, `selected_to_queue`, `save_model_info`, etc.
- Novos campos no sidecar: `browserSource`, `browserSourceId`, `browserSourceVersionId`, `browserSourceUrl`, `browserSourceDownloadUrl`, `browserSourceSha256`, `browserMirrors`.
- Settings novas usarão prefixo `browser_source_*`; settings antigas (`civitai_api_key`, etc.) permanecem inalteradas.
- UI: dropdown **Source** na aba Browser (`CivitAI`, `CivArchive`, `Hugging Face`, `arcenciel.io`, `ModelScope`).

**Fases de implementação aprovadas:**
1. **Fase A — Fundação:** criar `browser_sources/`, mover CivitAI para adapter, adicionar dropdown Source, garantir que CivitAI continua funcionando.
2. **Fase B — CivArchive:** search por ID/SHA256, download, fallback em Update Models para modelos deletados.
3. **Fase C — Hugging Face:** search por texto, download direto, mapeamento de repo → tipo/base model.
4. **Fase D — arcenciel.io:** metadados públicos, download via `externalDownloadUrl`, Link Key opcional.
5. **Fase E — ModelScope:** search + filtro SD/LoRA, download via `/resolve/`.
6. **Fase F — Cross-source:** comparação SHA-256, mirrors no sidecar, badges "available elsewhere".
7. **Fase G — Rename futuro:** renomear repo/app para `sd-multi-browser-neo` (sem data definida).

**Decisões:** O nome da aba e do repo permanecem "CivitAI Browser Neo" até a Fase G. Sidecars antigos continuam válidos; novos campos são adicionados sem remover os antigos (`modelId`, `modelVersionId`, etc.). A comparação cross-source será baseada em SHA-256.

**Arquivos envolvidos (Fase A):** `scripts/browser_sources/*`, `scripts/civitai_api.py`, `scripts/civitai_gui.py`.

---

### 2026-07-08 — Fase A implementada: adapter CivitAI + dropdown Source

**O que mudou (pt-BR):** Criada a fundação do Multi-Browser Neo. CivitAI foi refatorada para um adapter dentro de `scripts/browser_sources/`, e a aba Browser ganhou um dropdown **Source:** mantendo CivitAI como padrão. Todas as funções existentes continuam intactas; a nova camada apenas encapsula a origem da busca.

**Arquivos criados:**
- `scripts/browser_sources/__init__.py` — registra adapters built-in.
- `scripts/browser_sources/base.py` — classe abstrata `BrowserSource` com contrato de search, fetch, download e normalização.
- `scripts/browser_sources/registry.py` — `register_source`, `get_browser_source`, `source_choices`, `source_name_from_display`, `default_source`.
- `scripts/browser_sources/normalizer.py` — `canonical_model`, `canonical_version`, `canonical_file`, `canonical_image`, `paginated_result`, `get_sha256`.
- `scripts/browser_sources/civitai.py` — adapter `CivitAISource` que encapsula `create_api_url`, busca por SHA256, paginação e proveniência `browserSource*`.
- `tests/test_browser_sources.py` — testes unitários isolados para o adapter CivitAI.

**Arquivos alterados:**
- `scripts/civitai_global.py` — adicionado `current_browser_source` ao estado global.
- `scripts/civitai_api.py` — adicionados `_get_browser_source()` e `_source_display_to_name()`; `initial_model_page`, `next_model_page`, `prev_model_page` agora aceitam `source` e delegam para o adapter; `insert_metadata` é no-op para URLs `browser_source://`; paginação reconstrói URLs quando o cache não bate com a página solicitada.
- `scripts/civitai_gui.py` — adicionado dropdown `source`, parâmetro `src` em `saveSettings`, `source` salvo/restaurado nos defaults, `source` incluído em `page_inputs`, `refresh_inputs`, `load_to_browser_inputs`; `_post_download_page_refresh` reconhece URLs `browser_source://`.
- `scripts/civitai_file_manage.py` — `exit_update_mode` aceita o parâmetro `source` opcional para compatibilidade com `load_to_browser_inputs`.

**Decisões técnicas:**
- O adapter produz itens no formato canônico compatível com `model_list_html`, `update_model_versions`, `update_model_info` e `selected_to_queue`.
- URLs `browser_source://{name}/page/{n}` são tokens opacos; o adapter as ignora e reconstrói a partir dos parâmetros quando necessário.
- URLs reais do CivitAI são cacheadas em `gl.url_list` para saltos diretos de página, mas são validadas contra o número da página solicitada para evitar buscar a página errada.
- O default do dropdown é CivitAI (`_browser_sources.source_choices()[0]`), garantindo comportamento idêntico para usuários existentes.

**Testes:**
- `python -m pytest tests/` → 91 passed (incluindo os 8 novos do adapter).
- `python -m py_compile scripts/browser_sources/*.py scripts/civitai_api.py scripts/civitai_gui.py scripts/civitai_file_manage.py scripts/civitai_global.py` → sem erros de sintaxe.

**Próximo passo:** Fase B — adapter CivArchive para fallback de modelos deletados.

---

### 2026-07-08 — Fase B implementada: adapter CivArchive

**O que mudou (pt-BR):** Adicionado o segundo browser source, **CivArchive**, como fallback para modelos deletados do CivitAI. O dropdown Source agora lista `CivitAI` e `CivArchive`.

**Arquivos criados:**
- `scripts/browser_sources/civarchive.py` — adapter `CivArchiveSource` com:
  - Busca por nome via `/api/search?q=...` (suporta `type`, `base_model`, `limit`, `offset`).
  - Busca por SHA256 via `/api/sha256/{hash}`.
  - Detalhe de modelo via `/api/models/{id}?modelVersionId={vid}`.
  - Resolução de download preferindo mirrors ativos; fallback para `downloadUrl` do CivArchive.
  - Normalização para o formato canônico com campos `browserSource*`, mantendo compatibilidade com `model_list_html`, `update_model_info` e `selected_to_queue`.

**Arquivos alterados:**
- `scripts/browser_sources/__init__.py` — registra `civarchive` após `civitai`.
- `tests/test_browser_sources.py` — testes para `CivArchiveSource` (search types, mirror selection, normalização de payload real).

**Decisões técnicas:**
- CivArchive não expõe paginação numérica; `page`/`page_size` são mapeados para `limit`/`offset`.
- Resultados de search misturam `kind: file` e `kind: version`; o adapter coleta `model_id` únicos e busca o modelo completo para cada um, garantindo cards consistentes.
- Download prefere mirrors não deletados; se todos estiverem deletados, ainda usa o primeiro mirror como último recurso.
- O adapter reutiliza headers/proxies do helper de CivitAI (`_api.get_headers` / `_api.get_proxies`) para manter o mesmo comportamento de rede.

**Testes:**
- `python -m pytest tests/` → 95 passed.
- `python -m py_compile scripts/browser_sources/*.py scripts/civitai_api.py scripts/civitai_gui.py scripts/civitai_file_manage.py scripts/civitai_global.py` → sem erros.

**Próximo passo:** Fase C — adapter Hugging Face (search por texto + download direto de repos públicos).

---

### 2026-07-08 — Fase C implementada: adapter Hugging Face

**O que mudou (pt-BR):** Adicionado o terceiro browser source, **Hugging Face**, ao dropdown Source. O adapter permite buscar repositórios públicos do HF por nome e baixar arquivos de modelo diretamente via URLs `/resolve/main/`.

**Arquivos criados:**
- `scripts/browser_sources/huggingface.py` — adapter `HuggingFaceSource` com:
  - Busca por nome via `https://huggingface.co/api/models?search=...&full=true`.
  - Uso de `siblings` do resultado de busca para construir arquivos e previews sem requisições extras.
  - Detalhe de repositório via `https://huggingface.co/api/models/{repo_id}`.
  - Listagem de arquivos via `https://huggingface.co/api/models/{repo_id}/tree/main`.
  - Heurísticas para inferir **content type** (Checkpoint, LORA, TextualInversion, etc.) a partir de tags HF, `pipeline_tag` e nome do repo.
  - Heurísticas para inferir **base model** a partir de tags `base_model:...`, tags HF e nome do repo (SDXL, SD 1.5, Pony, FLUX, Anima, etc.).
  - Download URL direto: `https://huggingface.co/{repo_id}/resolve/main/{file}`.

**Arquivos alterados:**
- `scripts/browser_sources/__init__.py` — registra `huggingface` após `civarchive`.
- `tests/test_browser_sources.py` — atualiza expectativa de sources registradas e adiciona testes unitários para `HuggingFaceSource`.

**Decisões técnicas:**
- Hugging Face não fornece SHA256 nos endpoints públicos usados; o hash será calculado localmente após o download, como já acontece hoje.
- A paginação é feita client-side (slice sobre resultados da busca) porque o endpoint de search do HF é cursor-based e não expõe `offset` de forma confiável.
- Para **Checkpoint** e **LoRA** (incluindo LoCon/DoRA), apenas arquivos `.safetensors` são listados. Outros tipos mantêm `.ckpt`, `.pt`, `.pth`, `.bin`, `.onnx`.
- Quando as tags HF não trazem base model ou trigger words, o adapter baixa `README.md` do repo e extrai:
  - **Base model** a partir de linhas como `Base model: SDXL`, `Base_model: ...`, etc.
  - **Trigger words** a partir de linhas/seções como `Trigger words: ...`, `Trigger word: ...`, etc.
- Imagens nos siblings viram previews/galeria.
- O dropdown Source agora lista `CivitAI`, `CivArchive`, `Hugging Face` automaticamente via registry.

**Testes:**
- `python -m pytest tests/` → 102 passed.
- `python -m py_compile scripts/browser_sources/*.py scripts/civitai_api.py scripts/civitai_gui.py scripts/civitai_file_manage.py` → sem erros.
- Teste manual de API: search retornou repos, `/tree/main` listou arquivos `.safetensors`, `README.md` retornou texto, e `HEAD` na URL `/resolve/main/` retornou `200` com `Content-Length`.

**Próximo passo:** Fase D — adapter arcenciel.io (metadados públicos + download direto).

---

### 2026-07-08 — Fase D implementada: adapter arcenciel.io

**O que mudou (pt-BR):** Adicionado o quarto browser source, **arcenciel.io**, ao dropdown Source. A plataforma é focada em modelos anime/NoobAI/Anima e já fornece metadados ricos via API pública, incluindo base model, activation tags, SHA256 e imagens.

**Arquivos criados:**
- `scripts/browser_sources/arcenciel.py` — adapter `ArcencielSource` com:
  - Busca por nome via `https://arcenciel.io/api/models/search?q=...`.
  - Detalhe de modelo via `https://arcenciel.io/api/models/{id}`.
  - Detalhe de versão via `https://arcenciel.io/api/models/{id}/versions/{version_id}`.
  - Download direto via `https://uploads.arcenciel.io/api/models/{id}/versions/{version_id}/download` (descoberto inspecionando a UI do site).
  - Previews e galeria via `https://media.arcenciel.io/uploads/{filePath}`, preferindo variants webp (`w1024`, `w512`) quando disponíveis.
  - Normalização para formato canônico com base model, activation tags como `trainedWords`, SHA256 e estatísticas.

**Arquivos alterados:**
- `scripts/browser_sources/__init__.py` — registra `arcenciel` após `huggingface`.
- `tests/test_browser_sources.py` — atualiza expectativa de sources registradas e adiciona testes unitários para `ArcencielSource`.

**Decisões técnicas:**
- arcenciel.io já entrega `baseModel`, `sha256`, `activationTags` e `fileSizeKb` diretamente na API, então a experiência é mais completa que a do Hugging Face sem precisar de heurísticas extras.
- O download não precisa de Link Key para repos públicos; a URL `uploads.arcenciel.io/api/models/{id}/versions/{vid}/download` funciona sem autenticação.
- Imagens usam o CDN `media.arcenciel.io`; o adapter escolhe a variant webp de 1024px (ou 512px) para economizar banda, fallback para o arquivo original.
- A ordenação das versões respeita `versionOrder` retornado pela API.

**Testes:**
- `python -m pytest tests/` → 106 passed.
- `python -m py_compile scripts/browser_sources/*.py ...` → sem erros.
- Teste manual de API: search retornou modelos, `/models/{id}` retornou detalhes, `HEAD` na URL de download retornou `200 application/octet-stream` com `Content-Length`, e `HEAD` na URL de imagem retornou `200 image/webp`.

**Próximo passo:** Fase E — adapter ModelScope (search + filtro SD/LoRA, download via `/resolve/`).

---

### 2026-07-08 — Regra de ouro: CivitAI é a fonte principal; double-check por SHA256

**O que decidiu (pt-BR):** CivitAI continua sendo e sempre será a fonte principal de verdade para metadados, previews e validação. Quando um modelo for encontrado em fontes externas (Hugging Face, arcenciel.io, CivArchive, ModelScope, etc.), o extension deve sempre tentar fazer um **double-check pelo SHA256** contra a CivitAI.

**Comportamento planejado (Fase F — Cross-source):**
1. Para cada arquivo canônico vindo de uma fonte externa, obter seu SHA256 (quando a API da fonte entregar; caso contrário, calcular localmente após o download).
2. Consultar `https://civitai.com/api/v1/model-versions/by-hash/{sha256}` (e/ou `civitai.red`) para verificar se o CivitAI conhece aquele arquivo.
3. Se o CivitAI retornar um match:
   - Usar os metadados ricos do CivitAI (nome, versão, base model, trigger words, tags, previews, permissões) como fonte primária de exibição.
   - Manter a URL de download da fonte original (o usuário escolheu baixar de lá).
   - No **detail panel**, adicionar uma tag/visual indicando: **"Verified on CivitAI"** (ou similar) com link para a página do modelo no CivitAI.
4. Se não houver match:
   - Exibir os metadados da fonte externa mesmo.
   - Adicionar tag/visual: **"Not found on CivitAI"** ou **"CivitAI-independent"**.

**Por quê:**
- Evita duplicatas e confusão quando o mesmo arquivo existe em várias plataformas.
- Garante que o usuário tenha a melhor experiência de metadados possível (CivitAI é mais completo para SD/LoRA).
- Respeita a decisão do usuário de baixar de uma fonte alternativa (por fallback, velocidade, mirror, etc.) sem perder a riqueza da informação.

**Onde entra no código (futuro):**
- Novo helper cross-source em `scripts/browser_sources/cross_source.py`: `lookup_civitai_by_sha256(sha256)`.
- `scripts/civitai_api.py` no detalhe do modelo: após renderizar o bloco `Browser Source`, consultar CivitAI e injetar o badge de verificação.
- Sidecar `.api_info.json` pode armazenar `civitaiVerified`, `civitaiModelId`, `civitaiVersionId` para cache entre sessões.

**Arquivos envolvidos (planejado):** `scripts/browser_sources/cross_source.py`, `scripts/civitai_api.py`, `style.css`.

---

### 2026-07-08 — UI de proveniência: source badge no card e bloco Browser Source no detail panel

**O que mudou (pt-BR):** Adicionada indicação visual de origem do modelo tanto nos cards quanto no painel de detalhes, preparando a UI para o Multi-Browser Neo.

1. **Source badge no card:** modelos cuja origem é diferente de CivitAI (ex.: CivArchive) exibem um badge `CIVARCHIVE` no canto superior do card, com cor roxa distinta. Dados legados do CivitAI não exibem badge, mantendo a aparência atual.
2. **Bloco Browser Source no detail panel:** novo quadro posicionado entre *Version Information* e *Permissions*, visível apenas para modelos de fontes externas. Mostra:
   - **Source** — badge com o nome da origem (`CivArchive`, etc.)
   - **External ID** — ID do modelo na origem externa
   - **Note** — aviso explicativo quando aplicável (ex.: CivArchive é backup espelhado)
   - **Download Mirrors** — lista de mirrors com URL clicável e status **Active** (borda verde) ou **Deleted** (borda vermelha/opacidade reduzida)
3. **Layout de três colunas:** o container `info-permissions-container` agora distribui `Version Information | Browser Source | Permissions` lado a lado em telas grandes; em telas menores (≤1500px) empilha verticalmente.

**Arquivos alterados:** `scripts/civitai_api.py`, `style.css`.
**Decisões:** O bloco `Browser Source` só é renderizado quando `browserSource != 'civitai'`, então modelos do CivitAI continuam com o layout atual de duas colunas. O link de download principal (`model_url`) continua apontando para o melhor mirror ativo via adapter. A lista de mirrors é omitida quando não há dados de espelhamento. O CSS do novo bloco segue a paleta roxa do CivArchive para diferenciar visualmente do bloco verde de Permissions.
**Pontos sensíveis:** Apenas o arquivo primário/selecionado é consultado para mirrors; modelos com múltiplos arquivos mostrarão os mirrors do arquivo principal. O status `deleted` é inferido da presença de `deletedAt` no mirror.

---

### 2026-07-08 — LoraDex: botões de ação em lote agora indicam "página atual"

**O que mudou (pt-BR):** Os botões de ação em lote do LoraDex tiveram os labels alterados para deixar claro que afetam **apenas a página atual**:
- `✅ Apply all pending` → `✅ Apply page changes`
- `↺ Reset all pending` → `↺ Reset page changes`

Os textos de status também foram ajustados para "Applied X change(s) on this page" e "Reset pending changes on this page".

**Motivação:** O comportamento técnico já era esse — o LoraDex só renderiza a página atual no DOM, então `loradexApplyAll()` só encontra linhas pendentes da página visível. Porém, o label antigo podia sugerir que a operação afetaria toda a coleção. A mudança remove essa ambiguidade sem alterar a lógica.

**Arquivos alterados:** `scripts/civitai_gui.py`, `scripts/civitai_file_manage.py`.

---

### 2026-07-08 — Pesquisa de integração com plataformas de modelos gratuitas

**O que mudou (pt-BR):** Levantamento e validação técnica de fontes alternativas de modelos/LoRAs com API/token gratuita para download real de arquivos. Quatro plataformas foram investigadas; duas já têm endpoints confirmados e duas precisam de mais mapeamento.

**Plataformas validadas:**

| Plataforma | API de metadados | Download de arquivo | Autenticação | Observações |
|---|---|---|---|---|
| **CivitAI** | `https://civitai.com/api/v1/...` | Redirect assinado via `downloadUrl` | Token gratuito `?token=` ou `Authorization: Bearer` | Já integrado; rate limits agressivos (HTTP 429). |
| **CivArchive** | `GET https://civarchive.com/api/models/{id}`<br>`GET https://civarchive.com/api/sha256/{sha256}` | `GET https://civarchive.com/api/download/models/{version_id}?type=Model&format=SafeTensor` | Não identificada para leitura | Fallback para modelos deletados do CivitAI. |
| **Hugging Face** | `GET https://huggingface.co/api/models?search=...` | `https://huggingface.co/{repo_id}/resolve/main/{filename}` | Leitura pública sem token; repos gated precisam de aceite + token | Mais estável; ideal como mirror primário. |
| **arcenciel.io** | `GET https://arcenciel.io/api/models/classes`<br>`GET https://arcenciel.io/api/models/search?...`<br>`GET https://arcenciel.io/api/models/{id}`<br>`GET https://arcenciel.io/api/models/{id}/versions/{version_id}` | Via `externalDownloadUrl` (geralmente HuggingFace) ou possivelmente `https://arcenciel.io/models/{filePath}` | Metadados públicos; download/fila precisa de **Link Key** (`lk_...`) ou API key legada no header `x-link-key` / `x-api-key` | Comunidade ativa de anime/NoobAI; extensão ComfyUI oficial. Base do Link: `https://link.arcenciel.io/api/link`. |
| **ModelScope** | `GET https://www.modelscope.cn/openapi/v1/models?search=...`<br>`GET https://www.modelscope.cn/openapi/v1/models/{owner}/{name}`<br>`GET https://www.modelscope.cn/api/v1/models/{owner}/{name}/repo/files?Revision=...` | `https://www.modelscope.cn/models/{owner}/{name}/resolve/{revision}/{file_path}` | Leitura pública sem token; token para repos privados/gated | Chinês, mas CORS aberto; bom para modelos Qwen/Wan/FLUX. |

**Plataformas descartadas:**
- **Liblib.art**: API só no plano Pro (pagamento chinês).
- **Tensor.Art, SeaArt, PixAI**: plataformas de geração online, não repositórios de download de arquivo.

**Decisões:** A próxima fase de integração deve priorizar **Hugging Face** (mais simples e estável) e **CivArchive** (fallback deletados) como primeiros conectores. **arcenciel.io** e **ModelScope** vêm depois, pois exigem UI de configuração de token/Link Key e mapeamento de tipos de modelo. Nenhum código de integração foi escrito nesta etapa — apenas levantamento e requisições de validação.

**Arquivos alterados:** `docs/PROJECT_LOG.md`.
**Pontos sensíveis:** Os endpoints foram testados em 2026-07-08; APIs de terceiros podem mudar. O download do arcenciel.io sem Link Key ainda não foi confirmado; a URL `externalDownloadUrl` aponta para HuggingFace, o que pode ser usado como fallback. ModelScope retorna 404 no endpoint legacy `/api/v1/models/{id}/repo?FilePath=...` sem autenticação, mas o endpoint `/resolve/` funciona publicamente.

---

### 2026-07-08 — Organization modular: base model + categoria de LoRA

**O que mudou (pt-BR):** A aba **Organization** ganhou dois toggles independentes acima dos botões de organização:
- **Organize by base model** (default: valor da setting `civitai_neo_auto_organize`)
- **Organize LoRAs by category** (default: valor da setting `civitai_neo_lora_category_sort`)

O usuário pode agora escolher organizar apenas por base, apenas por categoria, ou ambos. A hierarquia é sempre **Base > Category**. Exemplos para a pasta `Lora/`:
- Só base: `Lora/Anima/`
- Só categoria: `Lora/Character/`
- Ambos: `Lora/Anima/Character/`

A função `analyze_organization_plan()` foi reescrita para computar o `target_suffix` a partir dos flags selecionados, detectando também cenários de reorganização (ex.: mover de `Lora/Character/` para `Lora/Anima/Character/` quando o usuário muda de "só categoria" para "base + categoria"). `validate_organization()` e `fix_misplaced_files()` também passaram a receber os mesmos flags. A categoria é calculada com a heurística completa (tags + descrição + nome do arquivo/nome CivitAI), respeitando categoria manual salva no sidecar.

**Arquivos alterados:** `scripts/civitai_gui.py`, `scripts/civitai_file_manage.py`.
**Decisões:** Os toggles da UI refletem as settings de download automático, mas são inputs independentes da operação manual — o usuário pode organizar manualmente de forma diferente do download automático sem alterar as settings. Non-LoRAs ignoram a categoria. Se ambos os toggles estiverem OFF, a operação mostra um aviso e não move nada.
**Pontos sensíveis:** Reorganizações em larga escala (ex.: de `Lora/<categoria>/` para `Lora/<base>/<categoria>/`) podem mover muitos arquivos; o backup/rollback continua funcionando normalmente. Modelos sem base model detectado e com base ON caem em `Other`; com base OFF e categoria ON, vão diretamente para `Lora/<categoria>/`.
**Commit:** `4b76906` — branch `revamp`.

### 2026-07-08 — LoraDex: nome/versão CivitAI, CSS corrigido, auto-sugestão e categoria Slider

**O que mudou (pt-BR):** Quatro melhorias na aba **LoraDex**:
1. **CSS corrigido:** o HTML da lista agora é envolvido com `_wrap_html_with_css()`, então o grid/table do LoraDex é renderizado corretamente (mini-thumbnail, linhas separadas, colunas alinhadas) em vez de imagens gigantes empilhadas.
2. **Nome e versão corretos:** em vez de exibir o nome do arquivo no disco, o LoraDex agora mostra o nome do modelo da CivitAI (`model.name` do `.api_info.json`) e o nome da versão instalada (`name` do `.api_info.json`). Fallback para nome do arquivo apenas quando o sidecar não existe.
3. **Auto-sugestão de categoria:** a heurística de categorização agora também usa a **descrição** do modelo como fallback quando as tags não batem. No LoraDex, se não houver categoria manual salva (`Auto`) e a heurística encontrar uma categoria, o dropdown já abre pré-selecionado com a sugestão e a linha é sinalizada com borda azul e badge 🤖. O usuário pode aplicar, alterar ou ignorar cada sugestão.
4. **Nova categoria Slider:** adicionada categoria `Slider` para LoRAs que aumentam/diminuem uma característica. A heurística detecta keywords como `slider`, `increase`, `decrease`, `boost`, `reduce`, `more`, `less`, etc. e também padrões semânticos fortes como `"X slider"`, `"slider for X"`, `"increase X"`, `"more X"`, `"X adjuster"`. A semântica Slider tem prioridade sobre o matching genérico de keywords, então um "breast slider" vira Slider em vez de Clothing.
5. **Coluna Filename + colunas base/version reduzidas:** a tabela do LoraDex ganhou uma coluna **Filename** (o nome exibido nos cards do Extra Networks) logo após o thumbnail; as colunas Base model e Version foram estreitadas para economizar espaço.

**Arquivos alterados:** `scripts/civitai_file_manage.py`, `style_html.css`, `style.css`.
**Decisões:** `categorize_lora_by_tags()` ganhou parâmetros `description` e `name_hints`, além de uma pré-verificação de semântica Slider. A sugestão só aparece quando `saved_category == 'Auto'`; categorias manuais nunca são sobrescritas. As sugestões entram no estado "pending" (amarelo) junto com alterações manuais, mas têm classe/CSS distinta `loradex-suggested` para indicar origem automática.
**Pontos sensíveis:** Match por descrição/nome é substring case-insensitive, então pode haver raros falsos positivos; tags ainda têm prioridade (exceto pela semântica Slider, que é pré-verificada). Modelos sem `.api_info.json` continuam com nome de arquivo e versão vazia, mas ainda podem ser categorizados manualmente.
**Commits:** `ca8cd73` (CSS), `b012ea9` (nome/versão), `2161cd6` (auto-sugestão), `cfda816` (Slider), `9f627b5` (filename/model-name hints), `6b04c85` (coluna filename + colunas reduzidas) — branch `revamp`.

### 2026-07-08 — Fallback de `modelTags` no `.json` sidecar

**O que mudou (pt-BR):** O sidecar `.api_info.json` retornado pelo endpoint `/model-versions/by-hash` da CivitAI **não contém tags do nível do modelo**. Para não depender só dele, `find_and_save()` passou a persistir as `modelTags` (tags do nível do modelo) também no `.json` sidecar durante o download e durante **"Update model info & tags"** (tanto com overwrite ON quanto OFF — no OFF só adiciona se a chave ainda não existir). Com isso, três fluxos passam a usar `modelTags` do `.json` como fallback quando não há tags no `.api_info.json`/API:
1. **Organização em lote** (`get_model_info_for_organization` → `analyze_organization_plan`).
2. **LoraDex** (`_lora_dex_tags`).
3. **Download/update de LoRAs** (`selected_to_queue` lê `modelTags` do sidecar do arquivo instalado existente quando `version.tags` vem vazio).

**Arquivos alterados:** `scripts/civitai_file_manage.py`, `scripts/civitai_download.py`.
**Decisões:** Nova helper `_read_model_tags_from_sidecar(file_path)` centraliza a leitura. Tags manuais/categoria manual continuam tendo prioridade sobre a heurística. Se a API/resposta perder tags no futuro, o sidecar preserva o último valor conhecido.
**Pontos sensíveis:** Apenas o `.json` sidecar passa a crescer ligeiramente (uma lista de strings). A heurística de categoria de LoRA continua a mesma; o fallback só aumenta a chance de acerto para modelos já instalados ou atualizados.
**Commit:** `310d720` — `feat(python): fallback modelTags from .json sidecar for LoraDex, org and update` (branch `revamp`).

### 2026-07-07 — LoraDex: gerenciador manual de categorias de LoRA

**O que mudou (pt-BR):** Adicionada a sub-aba **LoraDex** dentro de **Local Models** (ao lado do *Local Models Browser*). É uma lista vertical paginada que permite ao usuário revisar e ajustar manualmente a categoria de cada LoRA instalada. Cada linha exibe mini-thumbnail (com zoom no hover), nome, base model, versão e um dropdown de categoria; alterações ficam pendentes (destaque amarelo) até serem aplicadas individualmente ou em lote. As categorias manuais são persistidas no `.json` sidecar (`loraCategory`) e têm prioridade sobre a heurística de tags tanto no download quanto na organização em lote.
**Arquivos alterados:** `scripts/civitai_global.py`, `scripts/civitai_gui.py`, `scripts/civitai_file_manage.py`, `scripts/civitai_download.py`, `javascript/civitai-html.js`, `style_html.css`.
**Decisões:** A aba *Local Models* foi convertida em `gr.Tabs` com duas sub-abas (`Local Models Browser` e `LoraDex`). O backend escaneia apenas a pasta `Lora`, lê metadados dos sidecars `.api_info.json`/`.json` e renderiza HTML customizado com paginação própria. `categorize_lora_by_tags()` agora aceita `manual_category`; `get_model_info_for_organization()` retorna a categoria manual; `analyze_organization_plan()` e `selected_to_queue()` a usam para decidir a subpasta. Categorias suportadas no dropdown: `Auto`, `Character`, `Style`, `Clothing`, `Concept`, `Pose`, `Background`, `Utility`, `None`. `Auto` remove a chave do sidecar; `None` grava `null`; demais gravam a string.
**Pontos sensíveis:** LoRAs sem `.api_info.json` exibem base model/versão como `Unknown`/vazio, mas ainda podem ser categorizados manualmente. O preview usa `file://` via URL relativa `file/<path>` do Gradio. Aplicação em lote re-renderiza a página atual mantendo filtros.

### 2026-07-07 — Fix `download_finish` crash on empty Update-selected queue

**O que mudou (pt-BR):** Corrigido `TypeError` em `scripts/civitai_download.py:752` quando `gl.last_version` era `None` no callback `download_finish`. O erro ocorria ao usar **Update selected** no painel Local Models sem nenhum card marcado (ou quando o trigger disparava antes de a fila ser populada), enquanto **Update to latest** não apresentava o problema porque sempre carregava `gl.update_items`.
**Arquivos alterados:** `scripts/civitai_download.py`.
**Decisões:** Substituída a concatenação direta `gl.last_version + " [Installed]"` por uma guarda que só marca a versão como instalada quando `last_version` existe. Se for `None`, o fluxo segue normalmente sem marcar o botão Delete.
**Pontos sensíveis:** O fix é puramente defensivo; o comportamento correto do botão **Update selected** continua exigindo que o usuário marque os checkboxes dos cards desatualizados.
**Commit:** `0de650b fix(python): guard last_version None in download_finish` (branch `revamp`).

### 2026-07-07 — Preview JPEG format + Aria2 HTTP 429 retry/backoff

**O que mudou (pt-BR):** Adicionadas duas melhorias de resiliência/economia inspiradas no `SiliconeShojo/models-info`:
1. **Preview JPEG:** novas settings `preview_format` (PNG/JPEG, default PNG) e `preview_jpeg_quality` (50–100, default 90). Quando JPEG está ativo, previews principais (`<model>.preview.jpg`) e imagens da galeria (`<model>_N.jpg`) são salvas em JPEG com qualidade configurável, reduzindo espaço em disco. PNG permanece o default para preservar comportamento atual e transparência.
2. **Retry/backoff no Aria2 para HTTP 429:** `download_file` agora detecta quando o Aria2 reporta `errorCode=29` com mensagem contendo `429`/`Too Many Requests`. Nesse caso, remove o download atual, espera um backoff exponencial (máx 60s) e re-adiciona com um link de download fresco obtido via `get_download_link`. Máximo de 5 retries; outros erros mantêm falha imediata.
**Arquivos alterados:** `scripts/civitai_gui.py`, `scripts/civitai_file_manage.py`, `scripts/civitai_download.py`.
**Decisões:** `_resize_image_bytes` passou a aceitar `fmt` e `quality`, e `target_size=None` para re-encode sem redimensionar. `save_preview` e `save_images` passaram a usar a extensão correta e a converter RGB para JPEG. Ao salvar no novo formato, o preview/galeria antigo na extensão contrária é removido (`send2trash` com fallback `os.remove`) para evitar duplicatas quando a setting é alterada e o usuário roda "Update model info & tags" com overwrite. O delete/move de arquivos associados já procurava pelo stem `.preview`, então `.preview.jpg` continua sendo tratado corretamente.
**Pontos sensíveis:** O formato PNG continua sendo o padrão; usuários precisam alterar explicitamente a setting para JPEG. O retry de 429 depende de `get_download_link` conseguir renovar o link assinado — se a CivitAI mantiver o rate limit no endpoint de redirecionamento, o retry pode falhar.

### 2026-07-07 — LoRA category subfolders by tags

**O que mudou (pt-BR):** Adicionada organização automática de LoRAs em subpastas por categoria de uso baseada nas tags do modelo. Nova setting `civitai_neo_lora_category_sort` (default OFF) nas settings de Model Organization. Quando ativada junto com `civitai_neo_auto_organize`, LoRAs são organizadas em `Lora/<base>/<categoria>/` (ex.: `Lora/SDXL/Style/`, `Lora/Pony/Character/`). Categorias suportadas: Character, Style, Clothing, Concept, Pose, Background, Utility. Funciona tanto no download de novos modelos quanto na operação em lote **Update Models → Organize/Validate**.
**Arquivos alterados:** `scripts/civitai_gui.py`, `scripts/civitai_file_manage.py`, `scripts/civitai_download.py`.
**Decisões:** `get_model_info_for_organization()` passou a retornar também as tags do `.api_info.json`. A heurística de match é por substring case-insensitive nas tags, com a primeira categoria que der match vencendo. Apenas LoRAs são afetados; Checkpoints e outros tipos mantêm o comportamento atual. A validação de organização reutiliza `analyze_organization_plan`, então já reconhece paths `base/category` como corretos.
**Pontos sensíveis:** Modelos sem tags ou sem `.api_info.json` ficam diretamente em `Lora/<base>/`. A precisão depende das tags declaradas no CivitAI, que nem sempre são consistentes.

### 2026-04-17 — Prefer Latest Installed Card Status

**O que mudou (pt-BR):** Ajustada a lógica de borda dos cards para priorizar a versão mais nova já instalada do mesmo modelo, evitando que modelos permaneçam laranja quando a versão atual também está presente localmente.
**Arquivos alterados:** `scripts/civitai_api.py`.
**Decisões:** O status de card agora considera a presença de uma versão instalada atual como dominante; versões antigas no mesmo modelo não forçam mais o card para outdated quando a versão mais nova também está instalada.
**Pontos sensíveis:** A regra continua distinguindo modelos realmente desatualizados, mas não penaliza coleções que mantêm múltiplas versões instaladas do mesmo modelo.

### 2026-04-17 — Restore realtime Browser card updates

**O que mudou (pt-BR):** Corrigido o fluxo de atualização visual em tempo real dos cards no Browser após download/delete, com identificação estável por model_id e reaplicação automática do filtro de esconder instalados.
**Arquivos alterados:** `scripts/civitai_api.py`, `javascript/civitai-html.js`.
**Decisões:** Removido o acoplamento frágil ao texto do `onclick` para localizar cards; o estado do card agora é atualizado preservando outras classes visuais e reaplicando o hide-installed sem exigir novo refresh da busca.
**Pontos sensíveis:** Cards já renderizados antes da mudança continuam com fallback por `onclick`, mas novos renders usam `data-model-id` como fonte principal.

### 2026-03-13 — Trigger Words Group Preservation on Update Models

**O que mudou (pt-BR):** Ajustado o fluxo de "Update model info & tags" para preservar grupos de trigger words no mesmo formato do CivitAI. O sidecar agora salva `activation text groups` (lista por grupo) além do campo legado `activation text` consolidado.
**Arquivos alterados:** `scripts/civitai_api.py`, `scripts/civitai_file_manage.py`.
**Decisões:** O lookup local no painel passou a priorizar apenas o campo agrupado para evitar achatamento por split em vírgulas; fallback legado permanece opcional para cenários de compatibilidade.
**Pontos sensíveis:** Sidecars antigos sem `activation text groups` continuam dependentes da API para renderização em grupos até serem atualizados via "Update model info & tags".

### 2026-03-12 — Trigger Word Consolidation

**O que mudou (pt-BR):** Implementada consolidação de trigger words a partir de três fontes: metadata embutida em `.safetensors`, campo local `'activation text'` do `.json` sidecar e `trainedWords` da API. A exibição no painel usa lista unificada e sem duplicatas, mantendo fallback para API quando não existe cache local.
**Arquivos alterados:** `scripts/civitai_file_manage.py`, `scripts/civitai_api.py`.
**Decisões:** Parsing de metadata `.safetensors` feito via leitura do header (sem carregar tensores em memória); deduplicação case-insensitive preservando ordem de primeira ocorrência; lookup local do `.json` com fallback recursivo para suportar subpastas de organização (ex.: `Wan/I2V`).
**Pontos sensíveis:** Busca recursiva de `.json` pode crescer em custo em coleções muito grandes; cache local pode ficar desatualizado em relação à API até novo save/scan.

### 2026-03-10 — v0.7.4: Wan I2V/T2V Differentiation

**Contexto:** A API do CivitAI já retorna valores distintos de `baseModel` para subtypes Wan (`Wan Video 14B i2v 480p`, `Wan Video 2.2 T2V-A14B`, etc.). Aproveitamos isso para diferenciar visualmente nos cards e opcionalmente nas pastas.

#### Mudanças
- **`scripts/civitai_api.py`:** `BASE_MODEL_SHORT` mapeado para `'T2V'`, `'I2V'`, `'TI2V'` em vez de `'Wan'` genérico. Adicionados também `Flux.2 Klein` e `Flux.2 D` → `'F2'` (antes caía no fallback `'flux'` → `'F1'`, incorreto).
- **`scripts/civitai_file_manage.py`:** `normalize_base_model()` agora suporta opt-in de subpastas Wan por tipo. Check de "já organizado" corrigido para funcionar com caminhos multi-nível (`Wan/I2V`).
- **`scripts/civitai_gui.py`:** Nova setting `civitai_neo_wan_subfolder_by_type` (OFF por padrão) — quando ativa, organiza Wan em `Wan/I2V/`, `Wan/T2V/`, `Wan/TI2V/`.

#### Basemodels Wan confirmados na API
- `Wan Video 1.3B t2v` → T2V
- `Wan Video 14B t2v` → T2V
- `Wan Video 14B i2v 480p` → I2V
- `Wan Video 14B i2v 720p` → I2V
- `Wan Video 2.2 T2V-A14B` → T2V
- `Wan Video 2.2 I2V-A14B` → I2V
- `Wan Video 2.2 TI2V-5B` → TI2V

#### Commits
- `45e1200` feat: differentiate Wan I2V/T2V in base model short badges
- `01c07b9` feat: optional Wan I2V/T2V/TI2V subfolder organization
- `313775f` feat: add Flux.2 Klein / Flux.2 D base model short badges [NEO-ONLY]

**Contexto:** Criação dos arquivos de contexto para orientar agentes AI e humanos no desenvolvimento do projeto.

#### Arquivos Principais Mapeados
- **Backend Python:**
  - `scripts/civitai_gui.py` (2074 linhas) — Interface Gradio, callbacks, settings
  - `scripts/civitai_api.py` (2059 linhas) — Client CivitAI API, geração HTML, validação
  - `scripts/civitai_download.py` (1279 linhas) — Aria2 RPC, queue manager, hash check
  - `scripts/civitai_file_manage.py` (4058 linhas) — File ops, organização, dashboard, creator mgmt
  - `scripts/civitai_global.py` (70 linhas) — Estado global compartilhado (anti-pattern legacy)
  - `scripts/download_log.py` (173 linhas) — Persistência JSONL da queue

- **Frontend:**
  - `javascript/civitai-html.js` (1806 linhas) — Card interaction, tile sizing, UI dynamics
  - `style_html.css` + `style.css` — Estilos customizados

- **Infra:**
  - `install.py` — Hook do Forge para instalar dependencies
  - `aria2/` — Binários Win/Linux do Aria2

#### Features Confirmadas (README ↔ Código)
- ✅ Browse & Search com filtros avançados (base model, content type, period, sort)
- ✅ Download queue com Aria2 (multi-connection, cancel, progress)
- ✅ Queue persistence via `download_log.py` → `neo_download_queue.jsonl`
- ✅ SHA256 hash validation pós-download
- ✅ Auto-organization com backup (últimos 5 em `civitai_organization_backups.json`)
- ✅ Update detection (orange borders) com batch update
- ✅ Dashboard com breakdown por categoria/arquitetura, top 10 files/categories, orphan scan
- ✅ Creator management (favorite/ban) com persistência em `favoriteCreators.txt` / `bannedCreators.txt`
- ✅ Model info overlay com "Send to txt2img", LoRA syntax insertion
- ✅ Forge Neo folder compatibility (embeddings auto-detect, upscaler fallback)
- ✅ Smart version selection (respeita filtro de base model ativo)

#### Decisões Arquiteturais
1. **Estado Global (`gl.init()`):** Variáveis globais compartilhadas entre módulos (legacy design, não thread-safe)
   - `download_queue`, `json_data`, `json_info`, `recent_model`, etc.
   - Threading: `_not_downloading` event para sincronização de downloads
   - **Não refatorar sem planejamento:** usado em toda a codebase

2. **Aria2 RPC Lifecycle:** Start automático no import de `civitai_download.py`
   - Port 24000, secret `R7T5P2Q9K6`
   - Auto-reconnect se crashar durante sessão
   - Tracking file: `aria2/running`

3. **Filesystem Safety:**
   - Delete via `send2trash()` (recycle bin)
   - Sanitização de filename (illegal chars, max length)
   - Associated files (`.json`, `.png`, `.txt`) movem junto com model

4. **Queue Persistence (v0.6.2+):**
   - JSONL format em `config_states/neo_download_queue.jsonl`
   - Estados: `queued → downloading → completed/cancelled/failed/dismissed`
   - Restore banner aparece se houver entradas `queued` órfãs após disconnect

5. **Gradio 4+ Breaking Changes:**
   - APIs diferentes do Gradio 3 (usadas em sd-civitai-browser-ex)
   - Settings persistence via `elem_id` matching no `ui_config_file`
   - `gr.update()` syntax específica do Gradio 4

6. **Forge Neo vs. Classic Folder Differences:**
   - Embeddings: `models/embeddings/` (Neo) vs. `embeddings/` (Classic)
   - Upscalers: `models/ESRGAN/` (Neo unifica tudo) vs. subfolders separados (Classic)
   - Auto-detection implementada em `civitai_file_manage.py`

#### Pontos Sensíveis
- **Update detection sensível:** Comentário em `civitai_api.py:472` — "Sensitive check for updates by `name_match`... It is possible that an outdated version of the model will not be marked as outdated"
  - Comparação por nome pode falhar em edge cases
  - Considerar melhorar lógica de matching no futuro

- **NSFW check impreciso:** Comentário em `civitai_api.py:113` — "This nsfwlevel system is not accurate..."
  - Depende da metadata da CivitAI (não 100% confiável)
  - Fallback: check primeira imagem do model

- **Folder resolver None:** Debug print em `civitai_api.py:254` — "Warning: Folder resolver returned None for content_type"
  - Pode acontecer com content types desconhecidos
  - Fallback: pasta "Other" ou erro

- **Threading não totalmente thread-safe:**
  - `gl.download_queue` modificado por callbacks Gradio sem lock explícito
  - `_not_downloading` event protege apenas cancelamento/cleanup
  - Não observado bugs críticos, mas não ideal para concorrência pesada

---

### 2026-03-05 — Bugfix + Feature: Melhorias de Download de Wildcards

#### Bug Corrigido: IndentationError em `civitai_file_manage.py`
- **Root cause:** `if sha in installed_hashes:` não tinha corpo — `installed_versions.append()` estava no mesmo nível de indentação do `if`, e havia um `continue` solto abaixo
- **Fix:** Corrigida indentação com 4 espaços + substituído `continue` por `break`
- **Commit:** `680de02` — afetava apenas NEO (EX usa `installed_map`/`installed_all`, implementação diferente)

#### Feature: Melhorias no Download de Wildcards (`cfe322b` NEO / `b28f9bd` EX)
Três mudanças implementadas nos dois repositórios:

1. **Skip de imagens para Wildcards** — `save_preview` e `save_images` ignorados quando o `content_type` do item é `'Wildcards'`. Wildcards não têm localização útil para previews.

2. **Pasta própria por wildcard** (padrão: ON) — Cada wildcard é salvo em um subdiretório com o nome do modelo (ex: `wildcards/emotion-pack/emotion-pack.txt`). Compatível com o `__subfolder/name__` syntax do sd-dynamic-prompts.
   - Novo setting: `civitai_neo_wildcard_own_folder` (default=True)

3. **Organização por base model opcional** (padrão: OFF) — A separação por base model (`auto_organize`) que se aplicava a todos os tipos agora é opt-in para wildcards, porque wildcards são geralmente agnósticos à arquitetura.
   - Novo setting: `civitai_neo_wildcard_organize_by_base` (default=False)

#### Arquivos Alterados
- `scripts/civitai_download.py` (NEO + EX): `selected_to_queue()` + bloco pós-download
- `scripts/civitai_gui.py` (NEO + EX): 2 novos settings na seção Model Organization

---

## Backlog

### 🐛 Bugs Conhecidos
- [ ] **Update detection:** Lógica de `name_match` pode não marcar alguns outdated models (ver `civitai_api.py:472`)
- [ ] **NSFW check:** Sistema de `nsfwLevel` não é 100% preciso (depende da metadata inconsistente da CivitAI)

### 🔧 Technical Debt
- [ ] **Estado global:** Refatorar `gl.init()` para classe/contexto thread-safe (breaking change, planejar cuidadosamente)
- [ ] **Threading:** Adicionar locks explícitos em `download_queue` mutations
- [ ] **Error handling:** Padronizar tratamento de exceções (atualmente mix de try/except com prints)
- [ ] **Type hints:** Adicionar type annotations (código legacy sem tipos)

### ✨ Features Planejadas (Roadmap)

#### v0.8.0 — Advanced Curation *(próxima)*
- [ ] Saved search presets (salvar combinações de filtros)
- [ ] Favorites in creator/user search
- [ ] Additional browser QoL improvements

#### v1.0.0 — First Stable Release
- [ ] Resolver todos os bugs conhecidos
- [ ] Full Forge Neo compatibility guarantee
- [ ] Performance optimization (lazy loading de cards?)
- [ ] Automated tests (atualmente zero cobertura)

### 📝 Melhorias Futuras (Não Priorizadas)
- [ ] **Dashboard:** Gráficos interativos (Plotly/Chart.js?)
- [ ] **Search:** Autocomplete nos filtros
- [ ] **Download:** Torrent support como alternativa ao Aria2
- [ ] **Organization por Tag** *(design validado, 2026-03-06)*
  - **Fase 1:** Salvar `tags` e `user_tags` no `.json` sidecar durante `find_and_save` (requer segundo request a `/models/{id}`); tornar tags no painel editáveis para atribuição manual
  - **Fase 2:** Aba Manage: usuário escolhe tags "âncora" → modelos com aquela tag vão para `<tipo>/tag_nome/`; convive com organização por base model
  - Bloqueio: `/model-versions/by-hash` não retorna tags; precisa de request extra ao `modelId`
- [ ] **Organization:** Outras regras customizáveis (além de base model e tag)
- [ ] **API:** Rate limit handling mais sofisticado
- [ ] **UI:** Dark mode toggle (atualmente depende do WebUI theme)
- [ ] **I18n:** Suporte a idiomas (atualmente inglês/português misturados)

### 🧪 Investigações
- [ ] **Performance:** Profile `civitai_api.py` HTML generation (2k+ linhas, pode ser lento?)
- [ ] **Memory:** `gl.json_data` cresce indefinidamente? (leak potencial em sessões longas)
- [ ] **Aria2:** Testar limites de queue size (atualmente sem limite)

---

## Notas de Manutenção

### Ao Adicionar Features
1. Verificar se é compatível com Gradio 4+ (se não, marcar como Neo-only)
2. Se tocar filesystem: adicionar backup/rollback
3. Se tocar download: atualizar `download_log.py` states se necessário
4. Atualizar README.md (Changelog + Features)
5. Adicionar entrada neste PROJECT_LOG.md
6. Se mudar arquitetura/invariantes: atualizar AGENTS.local.md

### Ao Fazer Bugfix
1. Documentar root cause
2. Adicionar entrada datada neste log
3. Se crítico: mencionar no README Changelog
4. Considerar adicionar test case (quando/se framework de testes for implementado)

### Twin Project Sync (NEO ↔ EX)
- **Regra geral:** NEO é upstream, EX recebe features quando compatíveis
- **Projeto EX:** `C:\Users\Eduardo\OneDrive\Documentos\GitHub\sd-civitai-browser-ex`
  - Target: A1111, Forge Classic (Gradio 3.15+)
  - Versão atual: v0.2.0-ex (baseada no Neo v0.7.0)
  - Repo: https://github.com/eduardoabreu81/sd-civitai-browser-ex
- **Gradio 4+ features:** NÃO portar para EX
- **Forge Neo folder logic:** NÃO portar para EX (tem próprio fallback)
- **Bugfixes genéricos:** PORTAR para EX (API logic, file ops, etc.)
- **Comunicação:** Marcar PRs/commits com `[NEO-ONLY]` ou `[SYNC-TO-EX]`
- **Comunicação:** Marcar PRs/commits com `[NEO-ONLY]` ou `[SYNC-TO-EX]`

### Regras de Documentação

> **What's New (apenas a família da minor atual):** A seção "What's New" mantém as entradas da família da minor atual vX.Y.* inteira (ex: se estamos em v0.6.1, ficam v0.6.1 e v0.6.0 no What's New; se estamos em v0.4.0-ex, fica apenas v0.4.0-ex). Versões de famílias anteriores (ex: v0.5.x) pertencem exclusivamente ao Changelog.

---

**Última atualização:** 2026-05-09 (v0.9.0 major update consolidated)

---

### 2026-04-20 a 2026-05-09 — v0.9.0 Major Update: CivitAI Domain Support, Update Mode Isolation & Download Resilience

**O que mudou (pt-BR):** Major update consolidando múltiplas melhorias críticas desenvolvidas entre Abril e Maio de 2026. Como não houve release intermediário no CivitAI, toda a família de mudanças foi unificada em v0.9.0.

**1. CivitAI Domain Support**
- Suporte a domínios `civitai.com` (SFW) e `civitai.red` (completo).
- Setting `civitai_sfw_only` para restringir a `civitai.com`.
- Todas as URLs dinâmicas (API, links HTML, Referer) passaram a usar `get_civitai_domain()`.
- Parser de direct-link atualizado para aceitar ambos os domínios.
- Links smart em previews apontando para domínio correto.

**2. Update Mode Isolation & SHA256 Safety**
- Isolamento de estado do Update Mode — filtros do Browser não interferem mais quando Update Mode está ativo.
- `gl.update_mode` e `gl.update_items` inicializados em `gl.init()` para prevenir `AttributeError`.
- Detecção de SHA256 ambíguo — consulta ambos os domínios (`.com` e `.red`) quando a API retorna múltiplos modelos para um hash.
- Recheck de SHA256 em caso de mismatch — re-consulta a API via `version_id` para detectar silent-updates do autor.
- Busca por SHA256 defensiva: trata respostas em lista, campos ausentes, valida formato do hash.

**3. Exact Search Fix**
- Exact search restrito a "Model name" — CivitAI API não suporta quoted search para Tag ou User name.

**4. Batch Download Resilience**
- Loop interno (`while gl.download_queue:`) eliminando gaps entre itens na fila batch.
- Timeout 30s + retry automático (até 3×) para falhas de rede/timeout.
- Buffer SHA256 aumentado de 1MB para 8MB.
- Banner de restore inclui itens `failed` além de `queued`/`downloading`.

**5. Update List Sort & Re-trigger Fix**
- Lista de outdated ordenada por mtime (mais recente primeiro).
- Guarda contra re-trigger duplo no `queue_trigger`.

**6. Documentação Interna**
- Regras de sincronização Neo↔EX documentadas em `AGENTS.md` e `.github/copilot-instructions.md`.
- AGENTS.md protegido em todos os 7 repos (adicionado ao `.gitignore`).

**Arquivos alterados:** `scripts/civitai_api.py`, `scripts/civitai_download.py`, `scripts/civitai_file_manage.py`, `scripts/civitai_gui.py`, `scripts/civitai_global.py`, `scripts/download_log.py`, `javascript/civitai-html.js`, `README.md`, `.gitignore`

**Decisões:**
- Todas as mudanças da família 0.9.x foram unificadas em v0.9.0 pois não houve release pública intermediária.
- A regra de versionamento interno (bump Z para bugfix) foi usada durante o desenvolvimento, mas para fins de release pública consideramos tudo como v0.9.0.

**Pontos sensíveis:**
- Lógica de ambiguidade consulta ambos os domínios, dobrando requisições em casos raros.
- Silent-update detection depende do `version_id` estar presente no item da fila.
- Mudança de domínio em tempo real requer reload da UI para atualizar todos os links cached.

**Próximos passos / Next steps:**
- Responder e fechar issue #2 no GitHub (EX).
- Verificar se há outras issues abertas no EX para triagem.
- Planejar próxima feature para Neo (possivelmente melhorias no Dashboard ou Organizer).

### 2026-03-13 — API Request Resilience

**O que mudou (pt-BR):** Implementado *exponential backoff* (retentativas com espera progressiva) para erros de servidor do CivitAI (HTTP 500, 502, 503, 504) na função `request_civit_api`.
**Arquivos alterados:** `scripts/civitai_api.py`
**Decisões:** O update/scan não deve falhar no primeiro erro transitório; agora realiza até 3 tentativas com espera progressiva.
**Pontos sensíveis:** Em indisponibilidade prolongada da API, o fluxo ainda pode pular itens após o limite de tentativas.

### 2026-05-09 — Local Model Review (Phase B)

**O que mudou (pt-BR):** Implementado sistema de marcação local "Mark for review" para modelos instalados, permitindo ao usuário sinalizar modelos que precisam de revisão manual sem depender de API ou sidecar writes.

**Arquivos alterados:**
- `scripts/civitai_local_review.py` (novo) — Storage versionado (`config_states/local_review_status.json`), resolver de metadados local puro, interface `mark_file_for_review()`.
- `scripts/civitai_api.py` — `_resolve_local_model_meta()` lê `.json` sidecar e `.api_info.json` sem gerar SHA256 ou chamar API.
- `scripts/civitai_gui.py` — Botão "Mark for review" no Model Detail Panel, visível apenas quando o modelo está instalado localmente; feedback via `review_status_text`.

**Decisões:**
- Integração no **Model Detail Panel** escolhida por ser a superfície per-modelo nativa do app; Local Models é bulk-only e Browser Cards exigiriam JS+hidden-input complexo.
- Não foi modificado o tuple de 13 retornado por `update_model_info`; o estado do botão é controlado via `.then()` nos eventos `list_versions.select` e `model_select.change`.
- `mark_file_for_review` usa lazy import para evitar circularidade e valida existência do arquivo antes de persistir.
- Schema de storage é versionado (v1) com migração automática de formato flat legado.

**Pontos sensíveis:**
- Modelos sem sidecars `.json` ainda podem ser marcados, mas terão metadados mínimos (apenas `fileName`, `filePath`, `contentType` inferido).
- O botão aparece/desaparece dinamicamente com base em `os.path.isfile()`; não é confiável se o arquivo for movido entre a seleção do modelo e o clique no botão (protegido por re-validação no callback).

**Testes:** 34 testes unitários em `tests/test_civitai_local_review.py` — todos passando.

### 2026-03-17 — Checkpoint SHA256 Cache Sync

**O que mudou (pt-BR):** Adicionado sync de SHA256 de checkpoints para o cache oficial do WebUI em dois momentos: (1) automaticamente ao concluir download de checkpoint e (2) manualmente por botão na aba Update Models para reconciliar sidecars locais com o cache existente.
**Arquivos alterados:** `scripts/civitai_file_manage.py`, `scripts/civitai_download.py`, `scripts/civitai_gui.py`, `README.md`
**Decisões:** Sync usa SHA256 já presente no sidecar local (sem recálculo pesado no botão), adiciona apenas entradas faltantes no cache e mantém um registro local em `lib/models/checkpoint_hashes.json` para rastreamento e limpeza de órfãos.
**Pontos sensíveis:** Checkpoints sem `sha256` no sidecar são reportados como não sincronizados até receberem metadata válida; remoções manuais de arquivo são limpas na próxima execução do botão.



---

## Backlog / TODO

### Portabilidade para browser-ex
- [ ] **Validar mudanças recentes no EX** — Verificar se as alterações de 2026-05-08 (sort update list por mtime + fix re-trigger loop no download) fazem sentido na versão sd-civitai-browser-ex (Gradio 3 / A1111 / Forge Classic). Se aplicável, marcar commit com [SYNC-TO-EX].

---

## Linha do Tempo — Branch `revamp` (released as v1.0.0)

> Trabalho em desenvolvimento no branch `revamp` (divergiu de `main` em `a02e944`). UI marcada com o badge **Beta-Revamp v0.1.0** (`civitai_gui.py:322`). Tema central: aba **Local Models** self-contained, com a antiga aba **Update Models** fundida dentro dela. Ainda **não released** no CivitAI. Inclui novos módulos `civitai_html_builder.py` e `civitai_local_review.py` (ambos com testes) e docs de planejamento (`docs/REVAMP_AUDIT.md`, `docs/REVAMP_LAYOUT_PROPOSAL.md`, `docs/HTML_COMPONENT_ANALYSIS.md`, `docs/FUNCTION_MAP.md`).

### 2026-05-13 — HTML builder extraction + revamp layout planning

**O que mudou (pt-BR):** Extraídos os construtores de HTML de `update_model_info` para um módulo dedicado `civitai_html_builder.py`, com cobertura de testes. Adicionada remoção automática do card de modelo atualizado na aba Update Models e corrigida a ordem de binding dos `.then()` (deferido até `refresh_inputs`/`page_outputs` existirem). Criados docs internos de planejamento do revamp.
**Arquivos alterados:** `scripts/civitai_html_builder.py` (novo), `scripts/civitai_gui.py`, `scripts/civitai_api.py`, `tests/test_civitai_html_builder.py` (novo), `docs/REVAMP_LAYOUT_PROPOSAL.md` (novo), `docs/HTML_COMPONENT_ANALYSIS.md` (novo), `docs/FUNCTION_MAP.md`.
**Decisões:** Separar a geração de HTML da lógica de callback para viabilizar o novo layout de overlay sem inchar `update_model_info`.
**Pontos sensíveis:** HTMLs antigos exigem localizar o fechamento do description-block por contagem de profundidade (fallback chain).

### 2026-05-25 — Browser filter defaults em JSON local

**O que mudou (pt-BR):** Defaults dos filtros do Browser passaram a persistir em JSON local da extension (em vez de depender só do settings do Forge). Removido parâmetro morto `olf` do `settings_map`/`saveSettings`.
**Arquivos alterados:** `scripts/civitai_gui.py`, `javascript/civitai-html.js`.
**Decisões:** Persistência local evita perda de filtros entre reloads e desacopla do ciclo de settings do WebUI.
**Pontos sensíveis:** Inputs do `saveSettings` e parâmetros devem ficar alinhados para não reintroduzir args mortos.

### 2026-05-29 — Ocultar progress bars nativas do Gradio 4

**O que mudou (pt-BR):** Barras de progresso nativas do Gradio 4 ocultadas nos callbacks de download/update; reaplicação dos filtros hideInstalled/banned quando o DOM da lista é regenerado.
**Arquivos alterados:** `javascript/civitai-html.js`.
**Pontos sensíveis:** Depende de seletores do DOM gerado pelo Gradio 4.

### 2026-06-01 — Update mode: versões selecionáveis + retention via send2trash

**O que mudou (pt-BR):** No Update Mode o usuário pode escolher a versão alvo; resolução de versão passou a ser híbrida (family/baseModel). Política de retention ('replace' e 'move to _Trash') passou a usar `send2trash` em vez de `os.remove`.
**Arquivos alterados:** `scripts/civitai_download.py`, `scripts/civitai_file_manage.py`, `scripts/civitai_gui.py`.
**Decisões:** Alinhar retention com o invariante de filesystem safety (nunca delete direto).
**Pontos sensíveis:** Resolução híbrida pode escolher versão inesperada se family e baseModel divergirem.

### 2026-06-06 a 2026-06-07 — Aba Local Models self-contained (merge da aba Update Models)

**O que mudou (pt-BR):** A aba **Update Models** foi fundida dentro de **Local Models**, que virou um browser autossuficiente (rename / delete / update) com grid próprio e filtro de base model independente. Adicionados: multi-select update, spinner de loading, refresh do detail panel ao trocar de versão, trained tags + "Add to prompt" no detail panel (B3), marcação de card como instalado pós-download e remoção da versão antiga conforme retention. Removidos os handoffs "load to browser". Badge **Beta-Revamp v0.1.0** adicionado à UI.
**Arquivos alterados:** `scripts/civitai_gui.py`, `scripts/civitai_file_manage.py`, `javascript/civitai-html.js`, `style.css`.
**Decisões:** Consolidar a gestão de modelos locais num só lugar; Local Models deixa de depender do Browser para operar.
**Pontos sensíveis:** Restaurado o refresh pós-download do Browser e adicionada guarda contra worker null; houve reverts de tentativas de dedup do worker de progresso que quebravam a barra.

### 2026-06-08 — Reorg de Maintenance & Updates + filtro "only updates"

**O que mudou (pt-BR):** UI de Maintenance & Updates de-cluttered (controle único de content-type), accordion movido para acima do grid e depois para a aba **Organization**. Filtro "only updates" virou view puramente client-side; "Update to latest" passou a funcionar sem scan prévio e a mostrar progresso; adicionado modo replace/keep no update. Guarda contra `sidecar sha256: null` no version_match/sha lookup. Corrigido flash do "Add to prompt" ao clicar no card.
**Arquivos alterados:** `scripts/civitai_gui.py`, `scripts/civitai_file_manage.py`, `javascript/civitai-html.js`.
**Pontos sensíveis:** `sha256: null` em sidecars antigos precisa de guarda explícita para não poluir o match.

### 2026-06-10 — Resiliência de fetch do Local + isolamento Browser/Local

**O que mudou (pt-BR):** Corrigido HTTP 500 no load do Local browser. Fetch passou a ser híbrido: uma chamada batched-first com fallback per-id; query single-id `?ids=` (corrige 500 da civitai.red); tentativa em civitai.com primeiro com fallback para .red; chunked fetch + recovery via version-endpoint para coleções grandes. Estado das abas Browser e Local isolado, com barras de download independentes por aba, origem de download registrada por item de fila e botões Clear próprios. Corrigidos: guarda de update parcial de card, "scan poisoning" e full clear.
**Arquivos alterados:** `scripts/civitai_api.py`, `scripts/civitai_download.py`, `scripts/civitai_file_manage.py`, `scripts/civitai_gui.py`, `javascript/civitai-html.js`.
**Decisões:** Batched-first minimiza requisições (1 chamada) mas faz fallback per-id quando a API retorna 500; consultar civitai.com antes de .red reduz exposição a NSFW quando possível.
**Pontos sensíveis:** Fallback per-id multiplica requisições em coleções grandes; recovery via version-endpoint depende de `version_id` presente.

### 2026-06-12 — Botão "Download selected version" no detail panel do Local

**O que mudou (pt-BR):** Adicionado botão "Download selected version" no Model Detail Panel da aba Local, permitindo baixar a versão selecionada diretamente do painel.
**Arquivos alterados:** `scripts/civitai_gui.py`, `javascript/civitai-html.js`.
**Pontos sensíveis:** Depende de a versão escolhida no dropdown estar sincronizada com o estado do painel.

### 2026-06-16 — Fix de delete (3 caminhos) + invalidação de `gl.update_items` no fluxo Local

**O que mudou (pt-BR):** Corrigidas falhas intermitentes ao apagar modelos nos 3 caminhos (botão do card, seleção única no detail, multisseleção) via cadeia de fallback SHA256 → modelId → filename, respeitando `civitai_neo_delete_to_trash`; `delete_model` nunca mais retorna `None` (busca em todas as pastas). Auditoria de segregação Browser↔Local: único vazamento real era `gl.update_items` — agora `download_single_update` o ignora e `reset_update_items()` dispara no Load/search do Local. Front-end: `deleteInstalledModel` troca `setTimeout(100)` por duplo `requestAnimationFrame` (evita race do SHA256 vazio).
**Arquivos alterados:** `scripts/civitai_file_manage.py`, `scripts/civitai_gui.py`, `scripts/civitai_download.py`, `javascript/civitai-html.js`.
**Pontos sensíveis:** `reset_update_items()` deliberadamente NÃO roda dentro de `render_local_browser` (senão apagaria os itens recém-coletados por um scan). Validação: estática (`py_compile`/`node -c`); runtime pendente.

### 2026-06-17 — Detecção de status de versão robusta (baseModel+índice) + ordenação na aba Local

**O que mudou (pt-BR):** (1) Reescrito o `installstatus` do `get_model_card` (Browser) para usar o campo `baseModel` + ordem do array (índice 0 = mais novo) em vez de parsear o nome da versão — comparação semântica de nome só como desempate quando ambos têm número limpo. Corrige molduras erradas com nomes livres (ex.: "Rose Quartz"/"Pearl" → outdated correto; "Ani-il_v9.0"/"Last" última versão → verde). Cross-family (azul) refinado: só dispara quando outro baseModel tem versão **mais recente** que a instalada (ignora linhagens antigas). Unifica a lógica do Browser com a do `version_match` (aba Local). (2) Nova ordenação na aba Local Models: dropdown "Sort by:" (Name A-Z/Z-A, Recently/Oldest downloaded) com re-sort leve sem rescan (`resort_local_browser` sobre o cache `gl.local_json_data`, carimbando `_local_mtime`). (3) `model_list_html` ignora `gl.sortNewest` quando `target='local'` — fecha mais um vazamento cross-tab (toggle de data do Browser não afeta o Local).
**Arquivos alterados:** `scripts/civitai_api.py`, `scripts/civitai_file_manage.py`, `scripts/civitai_gui.py`.
**Pontos sensíveis:** Cross-family agora depende da ordem por data do array da API (índice 0 = mais recente globalmente). Ordenação por data usa mtime do arquivo no disco. Validação: estática (`py_compile`) + verificação isolada da lógica de molduras contra 3 modelos reais (3/3 PASS); validado na WebUI ✅ (sort + molduras + isolamento OK).

### 2026-06-17 — Safeguard: "Update to latest" preserva a família (baseModel)

**O que mudou (pt-BR):** O botão "Update to latest" do Local podia pular de família (ex.: baixar Pony quando a instalada é Illustrious) no fallback `versions_list[0]` (mais nova global), que dispara quando a versão instalada não é identificada (sidecar sem `sha256`). Fix **A** (`trigger_local_update`): em vez de `model_id||[]`, ancora no SHA256 do arquivo instalado → acha o `baseModel` dele → força a versão mais nova **do mesmo baseModel** (`model_id||[id]`), ignorando a auto-resolução. Fix **B** (`_resolve_versions_to_download`): detecção do instalado agora casa por `sha256` **ou** `modelVersionId` cacheado (alinha com `version_match`), tornando o fallback global-newest inalcançável nos fluxos de update.
**Arquivos alterados:** `scripts/civitai_gui.py`, `scripts/civitai_download.py`.
**Pontos sensíveis:** Fix B mantém o `versions_list[0]` para download fresco (correto). Validação: `py_compile` OK + verificação sintética da resolução de família (4/4 PASS); runtime na WebUI pendente.
**Pendência relacionada:** features de conta via MCP (favoritar/seguir/notificações) planejadas — ver memória `mcp-account-features-plan`.

### 2026-06-17 — Local detail-panel instantâneo + galeria no update do Local + badge de conta (MCP passos 1-2)

**O que mudou (pt-BR):** (1) **Clique de card na aba Local sem rede:** `update_model_info(..., prefer_cached_images=True)` usa as imagens já cacheadas em `gl.local_json_data` (o `/models` já traz `modelVersions[].images`); o `meta` por-imagem é deliberadamente pulado (só importa no card do botão CivitAI do txt2img). Antes ia na civitai.red + 3× backoff (~6s por clique). (2) **Galeria no update pela aba Local:** o fetch lazy de `preview_html` em `download_create_thread` passou a resolver contra o `item['model_json']` próprio (origin-independent) em vez do `gl.json_data` do Browser — sem isso, `preview_html` vinha vazio e `save_images` abortava em silêncio (só o `preview.png` saía). (3) **Features de conta via MCP (passos 1-2):** novo `scripts/civitai_mcp.py` — cliente JSON-RPC do `mcp.civitai.com` (stateless, JSON puro, UA obrigatório, `whoami` cacheado) + badge passivo "Connected as <user>" no topo do Dashboard, auto-conectado em background; switch `account_features_mcp` default ON (opt-out silencioso). Sem botão de teste (decisão do usuário: conexão automática quando há API key).
**Arquivos alterados:** `scripts/civitai_api.py`, `scripts/civitai_gui.py`, `scripts/civitai_download.py`, `scripts/civitai_mcp.py` (novo).
**Decisões:** Local detail = das imagens em memória (exato/instantâneo, sem meta); arquitetura MCP = cliente próprio (favoritar/seguir/notificações não existem na REST v1, só via MCP/tRPC).
**Pontos sensíveis:** Badge precisa de API key no pod para validar (whoami autenticado). Validação: `py_compile` OK; runtime na WebUI pendente.
**Commits:** `8747105`, `039342e`, `8ce5c77`.

### 2026-06-18 — Performance de scan (card Local + bulk download), filtro de base no bulk, e suíte "Send to txt2img"

**O que mudou (pt-BR):**
**Performance — fim dos tree-walks repetidos:**
- *Clique de card Local:* `update_model_versions` ganhou `installed_file_paths` — detecta a versão instalada lendo só os 1-3 arquivos conhecidos (carimbados como `_local_paths` por `render_local_browser`) em vez de `os.walk`+`json.load` na árvore inteira do tipo a cada clique. Fallback ao walk quando o item não tem o carimbo (exige re-rodar "Load local models").
- *Bulk download (Browser):* `selected_to_queue` monta um índice **uma vez** por batch (`build_installed_index()` → `{hashes, ver_ids, by_model_id}`); `_resolve_versions_to_download` e `find_installed_file_by_model_id` reusam — de **2×N walks** para **1**. Era a "etapa BEM demorada de validação/roteamento".

**Filtro de base respeitado no bulk download:** o `base_filter` da busca agora chega ao `selected_to_queue`; em download novo, `_pick_filtered_or_first` escolhe a versão mais nova **cujo baseModel está no filtro** (não a global mais nova) — corrige modelos vindo como Anima/Chroma quando o filtro era Illustrious/NoobAI.

**"Send to txt2img" (card do botão CivitAI):**
- *Defer do `#paste`* (dois `requestAnimationFrame`) — corrige o campo sendo limpo (race: `#paste` lia o prompt antes do Gradio comprometer o valor).
- *`sendToTxt2img`* monta o infotext a partir do **meta já renderizado no card** (linhas `data-key`) em vez de re-baixar a imagem e ler o PNG embutido — exato e instantâneo. Fallback ao embutido (`sendImgUrl`) só quando a imagem não tem meta no card.
- *Botão "Try reading params from image file"* no empty state (imagens) — torna o fallback embutido alcançável quando a API não traz meta.
- *Conversão SwarmUI→A1111:* `fetch_and_process_image` detecta JSON `sui_image_params` (embutido de imagens geradas no SwarmUI) e converte pra infotext A1111 (prompt/negative/steps/sampler/cfg/seed/size/model + LoRAs inline `<lora:nome:peso>`) — era o "texto gigantesco" que o `#paste` não conseguia parsear.

**Outros:** `BeautifulSoup(html)` em `convert_local_images` agora especifica `'html.parser'` (silencia `GuessedAtParserWarning`; comportamento consistente entre ambientes).
**Arquivos alterados:** `scripts/civitai_api.py`, `scripts/civitai_download.py`, `scripts/civitai_file_manage.py`, `scripts/civitai_gui.py`, `javascript/civitai-html.js`, `style.css`.
**Decisões:** Índice único por batch (corrige O(N²)→O(N)); filtro = "uma versão por modelo, a mais nova que casa"; "Send to txt2img" prioriza o meta do card (o que o usuário vê), embutido como fallback, e converte SwarmUI.
**Pontos sensíveis:** O ganho de velocidade do card Local exige re-rodar "Load local models" (itens precisam de `_local_paths`). Conversão SwarmUI passa o nome do sampler como está (pode não mapear 1:1 no WebUI). Validação: `py_compile`/`node -c` OK + testes isolados (filtro 4/4, match instalado 3/3, conversão SwarmUI com o JSON real do usuário); runtime na WebUI pendente.
**Commits:** `cb00367`, `47d0eea`, `4af4d21`, `c57089f`, `b066066`, `3c5511c`, `a282646`.
**Status:** `revamp` aproximando-se do **Release Candidate**. Pendente: MCP passo 3 (⭐ favorite / 🔔 follow no detail panel), depois passo 4 (feed de notificações no Dashboard) — ver memória `mcp-account-features-plan`.

### 2026-06-18 — Features de conta via MCP: favorite/notify no detail panel + feed de notificações (passos 3-4)

**O que mudou (pt-BR):**
**Passo 3 — toggles no detail panel do Browser:** botões **⭐ Favorite** (`set_model_favorite`, `setTo` explícito → seguro/idempotente) e **🔔 Notify new versions** (`toggle_notify_model`, toggle server-side) no painel de detalhe, gated por `account_features_mcp` + API key (`_account_ready`). Estado por toggle em `gr.State` (`fav_state`/`notify_state`); `seed_account_buttons` roda via `.then` no `model_select.change` (lê o `model_id` já atualizado) e mostra/esconde os botões conforme account ready.
**Seed do Favorite (resolve a limitação):** o MCP `get_model` **não** expõe `isFavorite`/`isNotified` (structuredContent só tem `id`/`name`/`air`). Mas o estado de favorito **existe** via REST `/models?favorites=true` — o mesmo endpoint do filtro "only liked" do Browser. Novo `get_favorited_model_ids()` (cacheado por sessão, paginado) + `set_favorited_cache()` (sync após toggle) em `civitai_api.py`; o detail panel abre já como **⭐ Favorited** quando o modelo está nos favoritos. **Notify continua sem seed** (não há endpoint de leitura de "modelos que sigo", nem REST nem MCP) — começa off e reflete após o 1º clique.
**Passo 4 — feed no Dashboard:** accordion colapsável **"🔔 Following — new versions"** + botão "Check notifications" → `_mcp.list_notifications(limit=50)`, renderizando o **texto humano** do MCP (robusto à estrutura do item). Gated por account ready.
**Arquivos alterados:** `scripts/civitai_gui.py`, `scripts/civitai_api.py`.
**Decisões:** Favorite com `setTo` explícito (sem risco) + seed via REST favorites; Notify como toggle honesto (sem seed possível); feed renderiza texto cru até validarmos o payload real.
**Pontos sensíveis:** Notify pode inverter no 1º clique se já seguido (sem seed). Filtro de categoria do feed e parsing em linhas clicáveis ficam pendentes até ver o retorno real de `list_notifications`. Validação: `py_compile` OK; **runtime na WebUI pendente** (todas as features de conta precisam da API key do usuário no pod). Probe do transporte MCP feito sem auth (stateless, JSON puro, 53 tools).
**Commits:** `a7e9b8d`, `c2f45be`, `efa5f78`.
**Próximos passos / Next steps:**
- Validar passos 1-4 na WebUI (badge, ⭐/🔔, feed) com a API key — **colar o texto do feed** pra filtrar categoria "nova versão" e formatar em linhas.
- MCP fase 2 (opcional): reviews 1-5★ no detail panel (`upsert_resource_review`).
- Fechar o **Release Candidate** do `revamp` após a validação runtime do lote 06-17/06-18.

### 2026-06-23 — Resolução exata de arquivo nos cards + feed "Following" acionável + Send-to-txt2img só-prompt

**O que mudou (pt-BR):**
**[Fix] Match exato de arquivo nos botões de card:** `model_from_sent` (botão CivitAI) e `send_to_browser` resolviam o arquivo com `file.startswith(model_name)` guardando o **último** match → modelos com prefixo comum (ex.: "Char" vs "Char - Outfit" vs "Char v2") abriam o arquivo errado. Agora preferem **match exato de stem** (`os.path.splitext(file)[0] == model_name`); prefixo só como fallback.
**[Feat/Fix] Feed "Following — new versions" (Dashboard/MCP):** accordion passou a abrir expandido; o `list_notifications` retorna texto minimal (`#id tipo data`, sem nome/link) e ruidoso, então o feed agora **filtra só `new-model-version`** e monta **linhas com link** a partir do structuredContent (`details.modelId`/`modelVersionId`/nome → link pro modelo+versão), com fallback pras linhas filtradas e um diagnóstico no terminal (`[Following feed] sample notification: …`).
**[Fix] "Send to txt2img" com card só-prompt:** `sendToTxt2img` só emitia a linha `Negative prompt:` quando havia negativo; um card só com prompt positivo virava uma linha solta que o `#paste` ignorava. Agora **sempre** emite `Negative prompt:` (vazia quando ausente), igual ao `metaToTxt2Img`.
**Arquivos alterados:** `scripts/civitai_file_manage.py`, `scripts/civitai_gui.py`, `javascript/civitai-html.js`.
**Pontos sensíveis:** O mapeamento das chaves do structuredContent do `list_notifications` ainda não foi confirmado em runtime (codado defensivo + diagnóstico); decisão pendente da ação do clique no feed (link CivitAI / abrir no Browser / download).
**Commits:** `38fcaa3`, `aadf560`, `fa1ea5d`, `eeb39c1`.
**Próximos passos / Next steps:**
- Validar o feed com a key e colar o `sample notification` do terminal pra finalizar o mapeamento + decidir a ação do clique.

### 2026-06-24 — Borda verde por modelVersionId + paginação da aba Local Models

**O que mudou (pt-BR):**
**[Fix] Card instalado sem borda verde:** na detecção de instalado do `get_model_card`, `collect_existing_files` só casava por `sha256` do sidecar ou nome de arquivo. Se o `.json` não tivesse `sha256` (ou o arquivo fosse renomeado), o `installstatus` ficava vazio (sem borda) mesmo o modelo estando instalado. Agora `collect_existing_files` também coleta o **`modelVersionId`** cacheado e o `get_model_card` casa as versões por ele (alinhado com `version_match`). Ex.: Animosity (model 2596298, versão 2916492, Illustrious V1.1 = idx 0) volta a ficar verde.
**[Feat] Paginação da aba Local Models:** o grid renderizava **todos** os cards de uma vez, sobrecarregando o DOM em bibliotecas grandes. Agora `_render_local_slice` **fatia em memória** a lista já ordenada de `gl.local_json_data` e renderiza só uma página (padrão 50), com dropdown **"Per page" (25/50/100)** ao lado do Sort e uma **barra Prev/"Page X/Y"/Next** embutida no HTML do grid (`localGoToPage` → `#local_page_trigger` → `render_local_page`). A ordenação é aplicada na lista **inteira antes** de fatiar, então a ordem se mantém entre páginas; Load/Sort/Per-page voltam pra página 1.
**Arquivos alterados:** `scripts/civitai_api.py`, `scripts/civitai_file_manage.py`, `scripts/civitai_gui.py`, `javascript/civitai-html.js`, `style.css`.
**Decisões:** Paginação por **slice server-side** (não client-side) porque o gargalo real é o DOM com milhares de cards; barra embutida no HTML do grid pra não tocar os 7 call sites de `render_local_browser`.
**Pontos sensíveis:** Cada troca de página re-roda `collect_existing_files` (1 `os.walk` por render) pra detecção de borda — cachear se ficar lento em bibliotecas enormes. `render_local_page` recebe `page.<rand>` (sufixo aleatório força o change event) → pega o inteiro antes do ponto.
**Commits:** `93bbb51`, `3082dc6`.
**Próximos passos / Next steps:**
- Validar runtime: paginação (Per page/Prev/Next/sort entre páginas) e borda verde do Animosity.
- Considerar cache do `collect_existing_files` se a troca de página ficar lenta.
- Fechar o **Release Candidate** do `revamp` após validar o acumulado 06-17→06-24.

### 2026-07-11 — Fase E: Browser source adapter para ModelScope

**O que mudou (pt-BR):**
**[Feat] Adapter ModelScope no multi-browser:** novo source `ModelScope` registrado no dropdown do Browser, permitindo buscar modelos diretamente em `www.modelscope.cn`.
**API utilizada:** busca por `PUT /api/v1/dolphin/models` com payload JSON (`Name`, `PageSize`, `PageNumber`); detalhe por `GET /api/v1/models/{owner}/{repo}`; downloads via endpoint HF-compatible `https://www.modelscope.cn/models/{owner}/{repo}/resolve/master/{path}`.
**Normalização:** modelos são convertidos para o formato canônico da extensão. Content type e base model são inferidos de `MuseInfo.model.modelType`/`stableDiffusionVersion` quando disponível; caso contrário usa heurística por tags, libraries e nome do repo (mesma família de hints do HF). Arquivos reais vêm de `MuseInfo.versions[].stats.fileList` na busca ou de `ModelInfos.safetensor.files` no detalhe, com fallback para card renderizável quando ainda não há file list.
**URL paste:** URLs de modelos do ModelScope (`modelscope.cn/models/{owner}/{repo}`) são parseadas e redirecionadas para o novo adapter, populando o model panel para download.
**Arquivos alterados:** `scripts/browser_sources/modelscope.py` (novo), `scripts/browser_sources/__init__.py`, `scripts/browser_sources/url_parser.py`, `tests/test_browser_sources.py`.
**Decisões:** ModelScope aparece no dropdown (ao contrário do HF, que ficou URL-only). GGUF e catálogo curado Hugging Face foram postergados por complexidade; a entrega imediata é navegação/download direto no ModelScope.
**Pontos sensíveis:** `MuseInfo` só está presente para modelos de geração de imagem cadastrados no Muse; repos sem MuseInfo retornam arquivo sintético no search, mas o detalhe (`get_model`) carrega a file list real. Tamanhos de `MuseInfo.stats.fileSizes` usam heurística bytes/KB; `ModelInfos.safetensor.files[].size` é tratado como bytes.
**Testes:** `pytest tests/test_browser_sources.py` passando (58/58), incluindo busca Muse, detalhe com ModelInfos, filtros de content type/base model, build de download URL e parsing de URL.
**Próximos passos / Next steps:**
- Validar runtime no Forge Neo: dropdown ModelScope, busca, paginação, clique em card e download de arquivo.
- Após validação, atualizar README.md (What's New) e fechar/release da branch `revamp`.

---

## Backlog / Próxima Sessão

### 2026-07-08 — Proposta: Dynamic Base Model Filtering no Extra Networks

**Inspiração:** recurso do `SiliconeShojo/models-info` — dropdown de filtro por arquitetura injetado diretamente no header toolbar do Extra Networks do WebUI, filtrando os cards nativos sem reload e agrupando não reconhecidos em **Unknown**.

**Objetivo no Browser Neo:** oferecer o mesmo filtro dinâmico para os cards do **Extra Networks nativo do Forge Neo**, permitindo ao usuário ver apenas modelos de uma arquitetura (SD 1.5, SDXL, Flux, Pony, SD 3.5, Wan, etc.) e limpar a biblioteca via categoria Unknown.

**Desafios técnicos identificados:**
1. O Browser Neo hoje só injeta um botão nos cards nativos (`javascript/civitai-html.js:596-643`); não controla o toolbar/header do Extra Networks.
2. Os cards nativos do Forge Neo **não expõem base model** no DOM (nenhum `data-base-model` ou atributo equivalente).
3. É preciso mapear cada card nativo para o base model correspondente. As fontes possíveis são:
   - **Sidecars `.json`/`.api_info.json` já salvos pelo Browser Neo** (mais confiável, mas só cobre modelos que passaram pelo extension).
   - **Metadados que o Forge Neo já carrega internamente** (se houver API/DOM acessível — a investigar).
   - **Re-escanear os arquivos no disco** para construir um índice `nome/stem → base_model` (lento em coleções grandes; precisa de cache).
4. Lazy loading/paginação do Extra Networks exige re-aplicação contínua do filtro (MutationObserver ou hooks nos eventos de refresh/aba).
5. Seletores do DOM podem variar entre versões do Forge Neo; precisaremos de fallback defensivo.

**Caminhos possíveis (a decidir na próxima sessão):**
- **Opção A — Documentar/planejar:** escrever especificação completa, seletores, funções e sequência de implementação sem codar ainda.
- **Opção B — MVP com sidecars:** dropdown injetado no toolbar; filtro baseado apenas nos modelos que já têm sidecar `.json`/`.api_info.json` salvo pelo Browser Neo; Unknown para o resto.
- **Opção C — Investigar DOM primeiro:** abrir o Forge Neo (local ou via Playwright) para confirmar seletores exatos do toolbar e dos cards nativos antes de planejar.

**Arquivos prováveis de envolvimento:** `javascript/civitai-html.js`, `scripts/civitai_file_manage.py` (índice/lookup), `style.css`, possivelmente `scripts/civitai_api.py`.
**Status:** proposta registrada; aguardando decisão do usuário para iniciar.

---

## Resumo para README (consumido — released as v1.0.0)

### What's New — Revamp v0.1.0

- **LoraDex — curadoria visual de LoRAs**  
  Nova sub-aba dentro de *Local Models* para revisar e ajustar a categoria de cada LoRA instalada. Lista compacta com mini-thumbnail (zoom no hover), nome do modelo CivitAI, base model, versão instalada e dropdown de categoria. Alterações pendentes são destacadas em amarelo e podem ser aplicadas individualmente ou em lote.

- **Auto-sugestão de categoria de LoRA**  
  O LoraDex sugere automaticamente uma categoria (`Character`, `Style`, `Clothing`, `Concept`, `Pose`, `Background`, `Utility`) com base nas tags do modelo; se as tags não forem suficientes, usa a descrição como fallback. Sugestões aparecem pré-selecionadas no dropdown e são sinalizadas com borda azul + badge 🤖. Categorias manuais salvas pelo usuário têm sempre prioridade.

- **Subpastas de LoRA por categoria**  
  Quando `civitai_neo_lora_category_sort` está ativa junto com `civitai_neo_auto_organize`, LoRAs são organizadas em `Lora/<base>/<categoria>/` tanto no download quanto em organização em lote.

- **Preview em JPEG**  
  Nova opção para salvar previews e imagens da galeria em JPEG com qualidade configurável, reduzindo espaço em disco.

- **Retry Aria2 em HTTP 429**  
  Downloads que levam rate limit da CivitAI são automaticamente re-tentados com backoff e link fresco.

- **Melhorias no Local Models**  
  Paginação, detecção de versão instalada por `modelVersionId`, isolamento Browser↔Local e filtros de base model respeitados em updates em lote.

- **Estabilidade**  
  Fix de crash em `download_finish` com fila vazia, resolução exata de arquivo por stem e fallback de `modelTags` no sidecar para organização/LoraDex/download.

### 2026-07-11 — Multi-Source Browser Phase E: ModelScope adapter + Base model sync

**What changed:**
Implemented the **ModelScope browser adapter** (Multi-Browser Phase E), synced newly added base models against the live CivitAI API, and fixed a version-filter crash. Automated tests still pass (155/155).

**Features:**
- New `scripts/browser_sources/modelscope.py` with search, card normalization, detail panel, and content-type/base-model detection from ModelScope tags and metadata.
- Registered the adapter in `scripts/browser_sources/__init__.py` and added ModelScope URL parsing to `scripts/browser_sources/url_parser.py`.
- Unit tests in `tests/test_browser_sources.py` covering parsing and normalization.
- Added `Krea 2` and `LTXV` base models to the dropdown, badges (`Krea2`, `LTX`), and organization categories.
- Added `Ernie` base model (the exact CivitAI value) to the dropdown, badge, and category.

**Fixes:**
- Fixed `LTXV 2.3` → `LTXV` (CivitAI's exact `baseModel` value is `LTXV`).
- Fixed `Krea 2` badge to `Krea2` and `Z-Image` badge to `ZIB` (`ZImageTurbo`/`ZImageBase` remain `ZIT`).
- Removed `Mugen` from the base-model dropdown — it is not an official CivitAI `baseModel` ("Mugen" models are tagged as Pony/Illustrious/SD 1.5/NoobAI).
- Guarded against `AttributeError` when `version_obj.get('baseModel')` returns `None` during version filtering.
- Removed the `page` parameter from CivitAI text searches to avoid `400 Bad Request`.
- ModelScope: tolerate `None` in `Libraries`/`Tags`, improve content-type/base-model detection, and derive search query from filters when the query is empty.
- Local Models: checkbox detection via `data-local` and defensive logging for multi-page selection debugging.

**Files changed:**
- `scripts/browser_sources/modelscope.py` — new ModelScope adapter.
- `scripts/browser_sources/__init__.py` — adapter registration.
- `scripts/browser_sources/url_parser.py` — ModelScope URL parsing.
- `scripts/civitai_api.py` — badge mappings, `baseModel` null guard, omit `page` on query search.
- `scripts/civitai_gui.py` — base-model dropdown.
- `scripts/civitai_file_manage.py` — organization categories.
- `tests/test_browser_sources.py` — ModelScope tests.
- `javascript/civitai-html.js` — checkbox detection + defensive logs.

**Decisions:**
- **Hugging Face stays URL-only:** the Browser Source dropdown only shows CivitAI, CivArchive, and Arc en Ciel; Hugging Face and ModelScope are reachable through "Paste model URL".
- **Base models must mirror exact CivitAPI values:** friendly dropdown labels must match what the API returns in `baseModel`/`baseModels`, otherwise search returns `400`.
- **Krea 2 turbo fp8 on Forge Neo** requires `qwen_image_vae.safetensors` and `qwen3vl_4b_fp8_scaled.safetensors` (Qwen3VL text encoder), not FLUX text encoders.

**Sensitive points:**
- The ModelScope adapter has not been validated in heavy production use; the ModelScope API may paginate or truncate metadata in unexpected ways.
- ModelScope content-type/base-model detection is heuristic (tags + repo_id + libraries) and may misclassify unusual models.
- The `baseModel: null` crash may resurface in other code paths that call `.lower()` directly on API fields; a future sweep is recommended.

**Next steps:**
- Validate the ModelScope adapter in production with real searches and downloads.
- Update README.md with Phase E and the current supported base-model list.
- Document the VAE/text-encoder combination for Krea 2 in the README or a troubleshooting section.
- Decide whether to move to Phase F (cross-source SHA256 double-check + "Not found on CivitAI" filter) or prioritize GGUF/comfy-catalog work.

### 2026-07-12 — GGUF Local Model Detection Fix

**What changed:**
Fixed two gaps in **GGUF support** that prevented `.gguf` checkpoints from being fully visible and actionable in the Local Models browser. The files were already supported for download, organization, and sidecar generation, but the *scan* and *installed-file detection* code paths still treated `.gguf` as a non-model extension. This caused GGUF files to disappear from the Local Models grid and broke installed-status resolution in the Browser/detail panel. Also clarified an unrelated user confusion where two similarly-named files were actually two distinct CivitAI model pages.

**Fixes:**
- Added `.gguf` to the extension list in `list_files()` (`scripts/civitai_file_manage.py`) so Local Models scans include GGUF checkpoints.
- Updated `collect_existing_files()` (`scripts/civitai_api.py`) to:
  - Treat `.gguf` as a model file.
  - Resolve the on-disk `.gguf` path from its `.json` sidecar by stem, enabling installed-status badges, delete actions, and detail-panel lookups.
- Confirmed the reported "two files from the same page" case (`winnougans10ToesKrea2_v13.gguf` vs `winnougan10ToesINT8_v13.safetensors`) are from **different CivitAI model pages** (`2766027` and `2760322`), so the Browser correctly shows them as separate models.

**Files changed:**
- `scripts/civitai_file_manage.py` — `list_files()` now includes `.gguf`.
- `scripts/civitai_api.py` — `collect_existing_files()` now recognizes `.gguf` and resolves its sidecar path.
- `README.md` — documented the GGUF detection fix under the Revamp v0.1.0 preview section and roadmap.

**Decisions:**
- **Keep `.gguf` as a first-class checkpoint format** alongside `.safetensors`/`.ckpt`; no special UI treatment is needed beyond scanning and sidecar resolution.
- **Do not auto-merge distinct CivitAI pages** even when filenames look similar; the `modelId` in the sidecar is the source of truth.

**Sensitive points:**
- `collect_existing_files()` still relies on stem matching for sidecar→model-file resolution; renaming a `.gguf` away from its sidecar stem will break installed-status detection until SHA256-based recovery kicks in.
- The Local Models detail panel uses the cached `_local_paths` stamp; if a `.gguf` is moved manually after the grid is rendered, the panel may need a re-scan to find the new path.

**Next steps:**
- Continue validating the multi-source Browser (ModelScope, Arc en Ciel, URL-paste) in production.
- Evaluate whether Phase F (cross-source SHA256 double-check + "Not found on CivitAI" filter) should proceed before additional format work.
- Monitor for any remaining `.gguf` edge cases in Update Models, organization, or LoraDex flows.

### 2026-07-12 — Remove MCP favorite/notify actions and Following feed

**What changed:**
Removed the **Favorite (⭐)** and **Notify (🔔)** buttons from the Browser detail panel, the **Following — new versions** feed from the Dashboard, and all supporting code. These CivitAI account actions were not adding enough value to justify their UI surface and maintenance. The existing **creator favorite/ban** system (⭐/🚫 on cards) is unchanged and remains the primary curation mechanism. The passive **account badge** on the Dashboard is kept.

**Removed:**
- `fav_btn`, `notify_btn`, `fav_state`, `notify_state` from `scripts/civitai_gui.py`.
- `_account_ready()`, `seed_account_buttons()`, `toggle_favorite_click()`, `toggle_notify_click()` from `scripts/civitai_gui.py`.
- Following feed accordion, `following_refresh_btn`, `following_feed_html`, and `refresh_following_feed()` from `scripts/civitai_gui.py`.
- `get_favorited_model_ids()` and `set_favorited_cache()` from `scripts/civitai_api.py`.
- `set_model_favorite()`, `toggle_notify_model()`, and `list_notifications()` from `scripts/civitai_mcp.py`.

**Kept:**
- Creator favorite/ban buttons on model cards.
- Passive Dashboard account badge via `_mcp.whoami()`.
- `toggle_follow_user()` and `check_notifications()` in `scripts/civitai_mcp.py` (unused but harmless; retained for potential future use).

**Files changed:**
- `scripts/civitai_gui.py` — removed UI components, handlers, and Following feed.
- `scripts/civitai_api.py` — removed favorite-cache helpers.
- `scripts/civitai_mcp.py` — removed favorite/notify/list_notifications wrappers.
- `README_REVAMP.md` — updated Account section and roadmap.

**Decisions:**
- **Account actions in the detail panel are out of scope** for the revamp; creator-level curation is sufficient.
- **Following feed is redundant** with the local Update Models scan and adds API surface we do not want to maintain.

**Next steps:**
- Run the full test suite to ensure no dangling references remain.
- Commit and push the removal as a single cleanup change.
- Continue revamp work on the remaining multi-source and organization features.

### 2026-07-12 — Fix auto-organize landing in content-type root

**What changed:**
Fixed a bug where downloads with **Auto-organize downloads** enabled could still land in the content-type root folder (e.g. `Stable-diffusion/`) instead of the correct base-model subfolder (e.g. `Stable-diffusion/Krea/`). The root cause was twofold: the `.json` sidecar only stored the legacy `sd version` field and left `baseModel` as `null`, and the detail panel could pass a stale root `install_path` if the user clicked Download before it refreshed.

**Fixes:**
- `find_and_save()` in `scripts/civitai_file_manage.py` now persists the raw `baseModel` value in the `.json` sidecar (alongside the existing `sd version` field).
- Added `_resolve_auto_organize_path()` in `scripts/civitai_download.py`: when auto-organize is on and the resolved install path equals a content-type root, the extension fetches the model's `baseModel` from cached API data or a fresh `/models/{id}` call and redirects the download to the proper subfolder.

**Files changed:**
- `scripts/civitai_file_manage.py` — sidecar now stores `baseModel`.
- `scripts/civitai_download.py` — defensive recalculation of install path for auto-organize.
- `README_REVAMP.md` — documented the sidecar and auto-organize improvements.

**Validation:**
- Confirmed the affected model (`moodyKrea2Mix_v40`) has `baseModel: "Krea 2"` in its `.api_info.json` and that the CivitAI API returns the same value.
- Full test suite passes (`155 passed`).

**Decisions:**
- Keep the legacy `sd version` field for backward compatibility, but treat `baseModel` as the authoritative field going forward.
- Do not auto-move already-downloaded files; users can organize them via the Organization tab once the sidecar/baseModel fix is live.

**Next steps:**
- Monitor the next Krea 2 / new-base-model download to confirm it lands in the correct subfolder.
- Consider whether the sidecar/baseModel fix also resolves similar misclassification issues in Update Models and LoraDex.

### 2026-07-12 — Fix Hugging Face direct file URLs with subfolders

**What changed:**
Fixed pasted Hugging Face URLs that point to a specific file inside a subfolder (e.g. `https://huggingface.co/owner/repo/blob/main/sub/folder/model.safetensors`). Previously the parser only extracted the repo id and discarded the file path, so the Browser fell back to listing all repo files and often selected the wrong artifact (or a synthetic `model.safetensors` with 0 bytes).

**Fixes:**
- `scripts/browser_sources/url_parser.py` now extracts both `repo_id` and `file_path` from `/blob/main/...`, `/tree/main/...`, and `/resolve/main/...` URLs.
- `scripts/browser_sources/huggingface.py` accepts a `file_path` argument in `get_model()` and `_normalize_repo_detail()`. When provided, the adapter exposes only that file as the primary downloadable artifact, fetches its real byte size via a HEAD request to the resolve URL, and preserves the full subfolder path in `browserSourceFileRaw`.
- Added `_fetch_file_size()` and `_refine_content_type_by_filename()` helpers to support single-file mode.

**Files changed:**
- `scripts/browser_sources/url_parser.py` — extract and forward `file_path` for HF URLs.
- `scripts/browser_sources/huggingface.py` — single-file normalization, size fetch, and content-type refinement.
- `tests/test_browser_sources.py` — updated existing HF URL tests and added coverage for subfolder file URLs.
- `README_REVAMP.md` — documented direct HF file links in the Paste model URL section.

**Validation:**
- Full test suite passes (`157 passed`).
- New tests verify repo-root URLs still work and direct file URLs correctly select the subfolder artifact.

**Decisions:**
- Keep Hugging Face hidden from the source dropdown (URL-only curation), but make pasted file links first-class citizens.
- HEAD request to the resolve URL is the primary size source; if it fails, the file simply shows no size rather than blocking the card.

**Next steps:**
- Smoke-test a real HF subfolder file URL in Forge Neo to confirm the file dropdown shows the correct name and size.
- Monitor whether other providers (ModelScope, CivArchive) need similar direct-file URL support.

### 2026-07-17 — Native Extra Networks card badges + opt-in CivitAI-style card theme

**O que mudou (pt-BR):**
O botão único que a extensão já injetava nos cards nativos do Extra Networks (txt2img/img2img)
ganhou companhia: um mapa de badges construído 100% a partir dos sidecars locais
(`build_native_card_badge_map()`), sem chamadas de API extra, entregando base model, base
model curto, categoria LoRA (só quando confirmada manualmente, não heurística), trigger
words e nome "bonito" do Civitai (em vez do nome do arquivo) pra cada card. Um botão 🏷️ novo
injeta as trigger words direto no prompt reaproveitando `sendTagsToPrompt()` já existente.

Além disso, foi adicionada uma configuração opt-in **"CivitAI-style card theme"**
(`civitai_native_card_theme`, desligada por padrão) que reestiliza os cards nativos pra
parecer com o site do Civitai: pill "TIPO | BASEMODEL" em maiúsculo no topo + badge de
categoria LoRA, e embaixo uma barra de ações (movida, não clonada, de dentro do
`.button-row` nativo) acima de um pill único de nome+versão. A barra de ações só aparece no
hover, igual ao comportamento nativo.

Um `MutationObserver` (`initNativeCardObserver`) foi adicionado pra detectar cards
renderizados depois do carregamento inicial (troca de aba, troca de checkpoint, scroll) —
antes disso, os badges só apareciam depois de um clique manual em "reload models".

**Arquivos alterados:**
- `scripts/civitai_file_manage.py` — `build_native_card_badge_map()`,
  `get_native_card_badge_json()`, `_lora_dex_trigger_words()`; parâmetro `quiet` em
  `_extract_base_model_from_api_data()`/`_lora_dex_base_model()` pra não inundar o
  Debug Organization Logs num scan de biblioteca inteira.
- `scripts/civitai_gui.py` — textboxes ocultos `native_badge_trigger`/`native_badge_data`,
  nova opção `civitai_native_card_theme`, LoraDex dispara refresh do badge após aplicar
  categoria.
- `javascript/civitai-html.js` — `applyNativeCardBadges` (modo compacto),
  `applyNativeCardTheme` (tema Civitai-style), `lookupBadgeInfo`,
  `syncNativeCardThemeSetting`, `initNativeCardObserver`.
- `style.css` — `.civitai-native-*` (modo compacto) e `.civitai-neo-*` (tema), tudo
  escopado sob `body.civitai-neo-card-theme` pra não vazar quando desligado.

**Decisões:**
- **Status de atualização (outdated/installed) ficou fora do escopo** dos badges nativos —
  esse dado só existe em memória depois que a aba Local Models Browser roda contra a API do
  Civitai (`gl.local_json_data`); fingir isso nos cards nativos seria errado ou forçaria
  scans de API extras. Fica como ideia futura separada.
- **Categoria LoRA só mostra se foi confirmada manualmente** (não 'Auto'/heurística) — espelha
  exatamente o comportamento já existente em `civitai_api.py`'s `get_model_card`.
- Novo repo separado **`forge-neo-theme`** (`https://github.com/eduardoabreu81/forge-neo-theme`)
  foi criado no mesmo dia: fork estrutural do `anxety-theme` (MIT) com um módulo
  `Extra-Network-Pane.css` escopado sob `body:not(.civitai-neo-card-theme)` — fica inerte
  automaticamente quando o tema opt-in acima está ligado, sem coordenação manual entre as
  duas extensões.

**Pontos sensíveis:**
- **Bug sutil resolvido:** o badge de topo (tipo/base model) só era construído uma vez
  (`if (!cardDiv.querySelector(...))`) e nunca revisitado, enquanto o bloco de nome/versão
  embaixo já se reconstruía a cada scan. Como os dados chegam de forma assíncrona e
  bibliotecas costumam ter muito mais LoRAs que Checkpoints, cards de LoRA tinham
  estatisticamente mais chance de "nascer" antes do fetch terminar, ficando travados com
  badge vazio pra sempre. Corrigido fazendo o topo também se reconstruir a cada scan — vale
  lembrar esse padrão (asymmetric self-healing entre elementos irmãos) se badges "sumirem"
  de novo no futuro.
- LoRAs auto-organizadas em subpastas (Character/Style/etc.) aparecem no card nativo como
  `"Subpasta/arquivo"`, não só `"arquivo"` — o mapa de badges indexa os dois formatos, e o
  JS tem um fallback pro último segmento do path.
- Botão de copy-path foi fisicamente realocado (não clonado) pro tema novo; o código que lê
  `data-clipboard-text` já busca em todo o `.card` (não só `.button-row`), então deveria
  sobreviver, mas não foi testado ao vivo explicitamente.

**Próximos passos / Next steps:**
- Testar `forge-neo-theme` instalado ao vivo no Forge (repo criado e enviado, ainda não
  instalado pelo usuário até o fim da sessão).
- Confirmar em produção (biblioteca real de 400+ arquivos) que o fix do flood de debug log
  (`quiet=True`) realmente reduziu o log a uma linha de resumo.
- Considerar trazer status de atualização (outdated/installed) pros cards nativos numa
  sessão futura, com uma estratégia de cache que não force scans de API extras.

### 2026-07-19 — Fix: `.api_info.json` corruption + recovery of CivitAI-delisted models via CivArchive

**What was reported:** User downloaded a LoRA (`Cute_gym_girl_v4_epoch_10-Anima`, modelId
2472713) that was later removed from CivitAI but remains available on CivArchive/HuggingFace.
Inspecting the local sidecars, the `.json` still correctly referenced modelId 2472713, but
`.api_info.json` contained the data of a **completely different model** (id 2598448, "Curvy
Femboy..."). Investigating the "check for updates" flow also showed that a model removed from
CivitAI was silently dropped from the bulk scan, with no warning to the user.

**Root cause of the corruption:** `save_model_info()` and `_fetch_api_info_by_hash()`
(`scripts/civitai_file_manage.py`) resolve metadata via `GET /api/v1/model-versions/by-hash/
{sha256}`, which indexes by file hash **site-wide**, not by modelId. If two different listings
share the same file (re-upload, duplicate, or a hash collision left behind by a takedown), the
by-hash response can describe an entirely different model — and the code wrote it to
`.api_info.json` without checking it against the modelId already cached in the `.json` sidecar.

**What changed:**
1. **Integrity guard (Part 1)** — `save_model_info`/`_fetch_api_info_by_hash` now compare the
   `modelId` returned by the by-hash call (or the `gl.json_info` fallback) against the modelId
   already cached in the sidecar before overwriting `.api_info.json`. On mismatch, the write is
   discarded and logged — it will never again write the wrong model's data over an existing file.
2. **New "Verify local metadata" section in the Organization tab** — two new buttons, following
   the same UX pattern as "Validate organization" → "Fix misplaced files":
   - `find_metadata_issues()` scans local models with a cached `modelId`, queries CivitAI in
     bulk, and classifies them as **orphaned** (removed from CivitAI) or **corrupted**
     (`.api_info.json` doesn't match the sidecar — exactly the reported case).
   - `resolve_civarchive_issues()` looks up each flagged item on CivArchive by SHA256 (reusing
     the existing `CivArchiveSource` adapter in `scripts/browser_sources/civarchive.py` — no new
     HTTP call was written), and rewrites `.api_info.json` with the real data
     (`"source": "civarchive"`), preserving the original `.json`. With no CivArchive match, the
     file is left untouched and keeps falling back to the plain local-only card as before —
     **`_build_local_fallback_browser_item` was neither removed nor changed in its default
     behavior**, it was only extended to enrich the card when a `.api_info.json` marked
     `source: civarchive` exists.
   - The detail panel (`civitai_api.py`) now shows real images/description and a
     "(recovered via CivArchive)" link in that specific case, instead of the empty "(Local file
     only)" text.

**Two bugs caught during the user's remote validation (not during initial dev):**
3. **False positive on request failure** — `_bulk_fetch_models_by_ids` silently treated any
   timeout/connection error/non-200 HTTP status as "model not found". A single network failure
   in the bulk query made **every** model appear "removed from CivitAI" (repro: 7/7 models
   flagged in one scan, including one confirmed live on the site — "TURBO for ANIMA", modelId
   2619830). Fixed: the function now returns `(found, unresolved)` — ids that failed to check
   are excluded from the orphaned list instead of being reported as removed, with a banner
   noting how many were skipped. Also now sends `_api.get_headers()` on the bulk request
   (previously missing).
4. **`modelId` type inconsistency** — the `.json` sidecar stores `modelId` as either an `int` or
   a `string` (`"modelId": "1456174"`) depending on which extension version wrote the file;
   CivitAI's API always returns an `int`. Dict-key comparisons (`model_id not in found`) silently
   failed for string-typed sidecars, flagging live models as orphaned (real case:
   `skindentation_epoch_10`, modelId 1456174). Added `_normalize_model_id()` and applied it
   everywhere a sidecar modelId is read for comparison/lookup — including the Part 1 guard,
   which had the same risk.

**Unrelated bug found during the same test pass:** clicking a native Extra Networks card's
CivitAI button was inserting the LoRA straight into the prompt, bypassing both the popup and
the "Send model from the card's CivitAI button to the browser" setting. Not a regression from
this session — it came from the pre-existing "CivitAI-style card theme" feature
(`civitai_native_card_theme`, commits `a06ba46`…`ebdae46`, prior days). `applyNativeCardTheme()`
**moves** (doesn't clone) every button-row child into a new container
(`.civitai-neo-bottom-actions`), but the click-propagation guard (`stopPropagation`, added once
in `createCivitAICardButtons`) stayed behind on the now-empty original `.button-row` — clicking
any relocated button (CivitAI, 🏷️, or the native edit/copy/refresh buttons) bubbled up to the
card's native click handler, which inserts the LoRA/embedding into the prompt. Fixed by adding
the same `stopPropagation` listener to the new container. Confirmed the user's separate
`forge-neo-theme` extension is **not** the cause — its CSS already guards with
`body:not(.civitai-neo-card-theme)` to never conflict with this feature.

**Files changed:**
- `scripts/civitai_file_manage.py` — `_normalize_model_id()`, id guard in
  `save_model_info`/`_fetch_api_info_by_hash`, `_bulk_fetch_models_by_ids()` (now returning
  `found`/`unresolved`), `find_metadata_issues()`, `resolve_civarchive_issues()`, enriched
  `_build_local_fallback_browser_item()`; new import `scripts.browser_sources as
  _browser_sources`.
- `scripts/civitai_gui.py` — new "Verify local metadata" / "Resolve via CivArchive" section in
  the Organization tab (`gr.Button`, `gr.HTML`, `gr.State`), `.click()` wiring.
- `scripts/civitai_api.py` — the `is_local_only` branch (detail panel) now renders real images
  and a CivArchive link when applicable.
- `javascript/civitai-html.js` — `stopPropagation` on `.civitai-neo-bottom-actions`.

**Decisions:**
- **`file_scan()` was left untouched** — instead of extracting the bulk-query block out of that
  function (large, generator-based, already documented as regression-sensitive for Local tab
  performance), `_bulk_fetch_models_by_ids()` was written as a new, parallel implementation with
  the same chunking/retry logic, used only by the new scan.
- **The local fallback is never removed** — explicit user requirement: real CivitAI/CivArchive
  data formatting beats anything synthesized locally, so the empty local-only card stays intact
  as the last resort; CivArchive only becomes the source when it actually has data to offer.

**Validation:** clean `py_compile` on the three touched Python files; clean `node --check` on
the JS. Handed off for the user's remote validation (branch `revamp`, commits `93ed71f`,
`b0e8a72`, `340af52`, `0720ad1`) — items 3 and 4 above were only caught **after** running
against the user's real library, not in local testing.

**Next steps:**
- Confirm the "Verify local metadata" scan comes back clean (no false positives) against the
  user's full library, now with the `unresolved` and type-normalization fixes.
- Visually validate a CivArchive-resolved card in the detail panel (images, link, description) —
  not yet confirmed live.
- Confirm the `stopPropagation` fix actually resolves the CivitAI-button-inserts-into-prompt
  issue with "CivitAI-style card theme" enabled.

### 2026-07-23 — Fix: missing preview-image gallery and stale metadata on model updates

**What was reported:** Two freshly-downloaded checkpoints (`bluesyndromeND_type2`,
`galenaCATGalenaCitronAnime_animaV1`) had their `.html` sidecar created, but the sample-image
gallery inside it showed an "Unable to load preview images" empty state instead of the model's
actual preview images. Separately, the user reported a longer-standing issue: updating an
already-installed model from the Local Models tab with "Replace installed" regenerates the
`.html`/`.json` sidecar, but it keeps showing the **previous** version's data — requiring a
manual "Update info & tags" run from the Organization tab to actually refresh it. This never
happens with "Keep installed", since that path creates a brand-new file/sidecar instead of
overwriting one.

**Root cause 1 (missing gallery):** `update_model_info()` (`scripts/civitai_api.py`) builds the
sample-image gallery from a **separate**, redundant API call to
`/api/v1/model-versions/{id}`, even though the model dict already fetched for the rest of the
HTML (`selected_version`) already carries that version's `images` array — the same data that
renders the model's thumbnail in the Browser grid before the user even clicks download. For a
version published the same day, that dedicated endpoint 404'd (index not caught up yet on
CivitAI's side), so the gallery fell back to the generic error state even though the images were
already on hand. Confirmed by inspecting the already-downloaded `.api_info.json` for both
models: it contained a full 10-image array with generation metadata.

**Root cause 2 (stale update metadata):** `download_create_thread()`
(`scripts/civitai_download.py`) resolves the version to render into `preview_html` via
`update_model_versions(...).get('value')` — and that function (`scripts/civitai_api.py`) always
defaults to whichever version is currently marked `[Installed]` on disk. During a "Replace
installed" update, the OLD file is still on disk at the moment this lazy fetch runs (the new one
hasn't replaced it yet), so the resolved "default" version was the **old** one — silently
regenerating the sidecar with the previous version's data every time, even though the item being
downloaded already carried the correct target version (`item['version_name']`).

**What changed:**
1. `scripts/civitai_api.py` — in the non-cached image-fetch branch, if the dedicated
   model-versions call fails or returns no usable `images`, fall back to
   `selected_version.get('images')` instead of unconditionally showing the empty state. Only
   keeps the error state when there's truly nothing to fall back to.
2. `scripts/civitai_download.py` — the lazy preview-html fetch now resolves against
   `item['version_name']` (the version actually queued for download) instead of
   `update_model_versions()`'s installed-prioritizing default.
3. `scripts/civitai_file_manage.py` — added a defensive fallback in `model_from_sent` (Local tab
   detail panel): if a cached `.html` still contains the "Unable to load preview images" marker,
   treat it as a cache miss, refetch fresh data, and rewrite the sidecar via `save_model_info()`
   so the next click doesn't hit the same stale cache. Scoped strictly to the file being viewed —
   it never touches another file's sidecar, so a "Keep installed" old file (whose cache was never
   broken to begin with) is unaffected.

**Files changed:** `scripts/civitai_api.py`, `scripts/civitai_download.py`,
`scripts/civitai_file_manage.py`.

**Validation:** clean `py_compile` on all three files. Root cause 1 confirmed against the user's
real `.api_info.json` files (images present in the already-fetched data). Root cause 2 confirmed
by reading `update_model_versions()`'s default-selection logic (`scripts/civitai_api.py`,
`[Installed]`-priority branch) against `download_create_thread()`'s lazy-fetch call site. Not yet
re-validated live against a real "Replace installed" update on the user's Forge Neo instance.

**Also investigated (no code change):** the user hit a recurring
`user.getSelfStatus: Invalid input` error from the CivitAI MCP client
(`scripts/civitai_mcp.py`, used today only for the account badge's `whoami()` call). Compared the
client against the current `https://mcp.civitai.com/llms.txt` docs and the connector setup page —
request shape, headers, and response envelope all match. Reproduced the MCP endpoint directly
with no key and with a garbage key: both returned different, generic errors ("No API key
available" / "Please use the public API instead"), while the user's real key (confirmed
"FULL ACCESS", no limit, in active use) produces a distinct "Invalid input" error — proving the
key reaches CivitAI's auth layer fine and the failure is inside their own `user.getSelfStatus`
procedure. This is an upstream CivitAI MCP issue (still beta), not something fixable from this
extension's client; flagged for the user to report to CivitAI directly.

**Follow-up (same day) — fallback images had no per-image metadata:** live validation showed the
gallery now rendered, but every image fell back to the "No metadata available" state instead of
showing real prompt/sampler/steps/etc., unlike a normally-downloaded model (compared directly
against a known-good reference, `pastelkaAnima_v3.html`). Cause: the fallback introduced above,
`selected_version.get('images')`, comes from the `/models` **listing** endpoint, which does not
include per-image generation `meta` — only the dedicated by-id/by-hash endpoints do. Fixed by
retrying via `/api/v1/model-versions/by-hash/{sha256}` (the same endpoint already proven to work
for `.api_info.json`, confirmed live to return full `meta` for the affected model) before falling
back to the meta-less listing images, which is now strictly the last resort. Same file
(`scripts/civitai_api.py`), same function.

**Next steps:**
- Confirm live that a freshly-published model's HTML now shows its sample images **with** full
  generation metadata (prompt/sampler/steps/...), not just the thumbnails.
- Confirm live that a "Replace installed" update from Local Models now regenerates the sidecar
  with the new version's data, without needing a manual "Update info & tags" run.
- The two models downloaded during this session before the by-hash retry fix
  (`bluesyndromeND_type2`, `galenaCATGalenaCitronAnime_animaV1`) still have the meta-less cached
  `.html` on disk — user needs to run "Update info & tags" in Organization once to rebuild them
  through the fixed path (the stale-cache auto-rebuild in `model_from_sent` only triggers on the
  "Unable to load preview images" marker, not on this "no metadata" state).
- No action pending on the MCP `getSelfStatus` issue from this extension's side — it depends on
  a CivitAI-side fix.

### 2026-07-24 — Fix: Local-tab update showed its progress bar in the Browser tab

**What was reported:** Right after finishing a Browser download, the user clicked "Update to
latest" on a model in Local Models — the new download's progress bar appeared in the Browser tab
instead of Local.

**Root cause:** the per-tab progress bar is gated by a `civ-dl-origin-local`/`civ-dl-origin-browser`
body class (`setCivDownloadOrigin()`, `javascript/civitai-html.js`), which CSS uses to show/hide
`#DownloadProgress` vs `#local_download_progress`. Every Local-tab update trigger (`local_update_btn`,
`local_download_version_btn`, `updateSelectedLocalModels()`, `updateAllModels()`,
`updateOrSelectedModels()`) only tagged the queue item's `dl_origin` **server-side**; the origin
class itself was only set afterward by `setDownloadProgressBar()` reading the re-rendered
`#civitai_dl_list` DOM. Right after a Browser download finishes, `body.civ-dl-origin-browser` is
still set — if the Local update's own DOM re-render hadn't caught up yet by the time that read
happened, the bar stayed on the Browser side.

**What changed:** each Local-tab trigger now calls `setCivDownloadOrigin('local')` eagerly, at
click time, client-side — closing the race instead of depending solely on the later DOM read. The
existing DOM-based check in `setDownloadProgressBar()` still runs afterward and remains
authoritative for the legitimate case of a Local item queued behind an still-active Browser
download.

**Files changed:** `scripts/civitai_gui.py` (`local_update_btn.click`, `local_download_version_btn.click`
gained a `_js` preprocessor), `javascript/civitai-html.js` (`updateSelectedLocalModels`,
`updateAllModels`, `updateOrSelectedModels`).

**Validation:** clean `py_compile` and `node --check`. Not yet re-validated live against the exact
reported sequence (finish a Browser download, immediately update from Local).

**Next steps:**
- Confirm live that updating from Local right after a Browser download now shows progress in the
  Local tab.
- Confirm the existing behavior is unchanged when a Local update is queued while a Browser
  download is still actively running (should still show the Browser bar until that item
  finishes).

### 2026-07-24 — Fix: Update Mode card checkboxes intermittently didn't register clicks

**What was reported:** Selecting multiple cards works reliably in the Browser tab, but in the
"aba Local" it sometimes accepts a checkbox click and sometimes doesn't — worse on page 2+ of the
outdated-models view and with "Only models with updates" active.

**Investigation:** first suspected a detection bug (`_isLocalCheckbox`/`data-local` marker, the
same family as the 07-10 fix). Captured browser console output with the user during a live
reproduction: `multi_model_select: isLocal=false ... browserCount=2` — the array WAS being
populated correctly (0→1→2) and `isLocal=false` was actually correct, since these particular cards
come from `update_mode_page_html` (the Update Mode / outdated-models grid, which never stamps
`data-local` and renders outside `#local_list_html`), not the plain paginated Local grid. So the
selection-tracking JS was not the problem. Follow-up question narrowed it to a purely visual
symptom: the checkbox square itself doesn't visibly check when clicked — a click hit-testing
issue, not a state-tracking one.

**Root cause:** every other checkbox in the app (regular Browser/Local grid cards) wraps its
`<input>`/`<label>` pair in a dedicated `<div class="checkbox-container">` (`position: relative;
pointer-events: auto;` in `style.css`), which supplies the positioning context and explicit
click-through override that the absolutely-positioned checkbox/label CSS depends on.
`update_mode_page_html` (`scripts/civitai_api.py`) rendered its checkbox as a **bare** direct
child of the card `<figure>` instead — a `display:flex; flex-direction:column; overflow:hidden`
container (`.update-mode-card` in `style.css`) — without that wrapper. This structural mismatch
made clicks land inconsistently depending on exact pixel/render conditions.

**What changed:** wrapped the Update Mode card's checkbox/label pair in the same
`.checkbox-container` div used everywhere else, matching the proven-working markup.

**Files changed:** `scripts/civitai_api.py` (`update_mode_page_html`).

**Validation:** clean `py_compile`. Not yet re-validated live against the exact reported sequence
(page 2+, "Only models with updates" active, multiple checkbox clicks).

**CORRECTION (same day, still 2026-07-24) — the diagnosis above was wrong.** A screenshot from
the user showed the failing checkboxes live on the regular "Local Models Browser" grid
(`model_list_html`, `target='local'`), not `update_mode_page_html` — there is no separate
"Update Mode" surface the user interacts with; that name only exists internally for a code path
reached through Browser-tab plumbing (`gl.update_mode` / `initial_model_page`), and it isn't what
was being clicked. The `bb01602` fix above is harmless (aligns `update_mode_page_html` with the
same wrapper pattern used elsewhere) but did **not** fix the reported bug — wrong function.

**New evidence, still unresolved:** direct DOM inspection
(`document.querySelector('#local_list_html .civmodelcardoutdated input.model-checkbox')?.outerHTML`)
confirmed `data-local="true"` genuinely IS present on the real checkbox — ruling out the
`_isLocalCheckbox` detection theory entirely. Console capture of a live failure showed the
`onchange` handler firing (so the click reaches JS), but the checkbox never visually shows as
checked. Most tellingly, one capture showed the **same** `modelName=Anima (2458426)` logged 6
times in a row from what the user described as ~2 clicks, alternating
`isChecked=true/false/true/false...`, and a second model (`RDBT | Anima (2356447)`) logged with
`isLocal=false` in one capture despite its DOM element having `data-local="true"` confirmed
moments later by direct inspection.

**Leading hypothesis for next session:** duplicate DOM `id` collision. The checkbox `id`/label
`for` pair is built purely from `model_string = "{model_name} ({model_id})"`
(`scripts/civitai_api.py` line ~822) — if the same CivitAI model has two installed files rendered
as separate cards (e.g. two kept-alongside versions from "Keep installed (download alongside)"),
both cards get the **identical** `id="checkbox-{model_string}"`. Per HTML semantics, clicking
ANY `<label for="...">` that shares that id always toggles the **first** matching `<input>` in
DOM order — never necessarily the one under the label the user actually clicked. That would
explain both the toggle-flapping (multiple visually-distinct cards all driving the one same
underlying input back and forth) and "click registers in JS but the clicked checkbox never
visually checks" (the visually-clicked card's own input never actually receives the change — a
different, first-in-DOM duplicate does). Not yet confirmed with a live count check
(`document.querySelectorAll('#local_list_html input.model-checkbox:checked').length` after
clicking N boxes, to see if it matches N) or a duplicate-id check
(`document.querySelectorAll('[id="checkbox-<name> (<id>)>"]').length`).

Also flagged during this investigation: pervasive Gradio console errors
(`Attempted to select a non-interactive or hidden tab`, `Too many arguments provided for the
endpoint`) fire on *every* Gradio event in this session (checkbox clicks, page nav, card clicks,
dropdown changes) — not proven related, but worth ruling out via a hard-refresh test before
digging further, since a desynced Gradio frontend bundle could itself cause erratic re-renders.

**Next steps:**
- Get the user to confirm/deny the duplicate-id hypothesis: check whether the failing model has
  multiple installed files/versions kept side-by-side, and run the two diagnostic queries above.
- If confirmed, fix by making the checkbox `id`/`for` unique per rendered card (e.g. append the
  file's sha256 or an index) while leaving `model_string` (used for the `multi_model_select`
  array + Python-side matching) unchanged.
- Rule out the Gradio console errors as a contributing factor via a hard refresh before assuming
  they're unrelated noise.

---

### 2026-08-01 — Fix: relative CivitAI redirect handed to Aria2 ("Unrecognized URI or unsupported protocol")

**What was reported:** downloading `mangaVisionANIIL_animaV1.safetensors`
(modelId=1272111, versionId=3188880) failed with:

```
[ERROR] Unrecognized URI or unsupported protocol: /model-versions/3188880
Failed to start download: {'error': {'code': 1, 'message': 'No URI to download.'}}
```

**Root cause:** `get_download_link()` (`scripts/civitai_download.py`) returned
`response.headers['Location']` verbatim. CivitAI answers
`/api/download/models/{id}` with a 3xx whose `Location` is either the real CDN
file URL **or** an HTML page explaining why the file cannot be downloaded
(login wall, purchase page, or the model-version page itself) — and those page
redirects are **relative** (`/model-versions/3188880`). The raw relative path
was passed straight to `aria2.addUri`, which rejected it. The existing auth
guard only inspected `response.text` for `login?returnUrl` + `reason=download-auth`,
so it never caught a 3xx with an empty body or a non-`/login` page target.

Confirmed against the live API: the version is `status=Published`,
`availability=None`, `primary=True`, and both civitai.com and civitai.red return
absolute `downloadUrl`s — so the bad URI came from the redirect resolution, not
from stored/queued metadata.

**What changed** (`scripts/civitai_download.py`):
- `Location` is now resolved with `urllib.parse.urljoin(url, location)` before
  anything downstream sees it, so a relative redirect can never reach Aria2.
- New `_classify_download_redirect()` labels the resolved target as
  `file` / `no_api` / `page` / `invalid`. Only civitai.com / civitai.red hosts on
  page routes (`/login`, `/models/`, `/model-versions/`, `/purchase`, `/checkout`,
  `/buzz`, `/user/`) count as pages; every other host (R2/B2 CDN, mirrors) stays a
  file URL, and `/api/download/...` chained redirects still pass through.
- A `page` redirect now fails with an explanatory console message ("CivitAI
  redirected the download to a web page … requires a purchase, an API key, or is
  no longer downloadable") instead of a bogus Aria2 URI error.
- HTTP `401` is now mapped to `NO_API` (it previously fell through to the generic
  "not found on CivitAI servers" message).
- A missing `Location` header is logged via `debug_print` instead of raising `KeyError`.
- Cosmetic: the SHA candidate probe no longer logs "Ambiguous SHA detected" when it
  found 0 or 1 candidates — that misleading line appeared in the bug report and is
  unrelated to the failure.

**Files changed:** `scripts/civitai_download.py`.

**Validation:** clean `py_compile`; `_classify_download_redirect()` unit-checked
against 8 cases (relative page redirect, `/login?returnUrl`, model page, R2 CDN,
civitai.red signed URL, b2.civitai.com, `magnet:`, `/purchase/buzz`) — all pass.
Not yet re-validated live in Forge Neo against the reported model.

**Next steps:**
- Retry the failing download in the WebUI and report which message now appears —
  that tells us *why* CivitAI is refusing (purchase/API key/removed) instead of
  hiding it behind an Aria2 URI error.
- `docs/FUNCTION_MAP.md` still documents a `_get_download_link_with_retry()`
  wrapper that no longer exists in `civitai_download.py`; the doc entry needs
  updating (both download paths call `get_download_link` directly).

**Follow-up (same day): the actual reason CivitAI refused — paid access, not a broken URL.**

Querying `/api/v1/model-versions/3188880` directly showed the version is
`status=Published`, `availability=null`, `earlyAccessEndsAt=null` — but carries
the *current* gating field:

```
"usageControl": "Download",
"paidAccess": { "permanent": false, "endsAt": "2026-08-16T19:15:04.727Z" }
```

So the model is behind CivitAI's paid access until 2026-08-16. Server responses:

| Request | Response |
|---|---|
| No API key | `401 {"error":"Unauthorized","message":"The creator of this asset requires you to be logged in to download it"}` |
| With the user's API key | `3xx` → `Location: /model-versions/3188880`, empty body, **no message** — CivitAI silently redirects to the purchase page |

That silent redirect is what reached Aria2. The URL fix above stops the bogus
`Unrecognized URI` error, but the download still cannot succeed until the access
is purchased or the paid window ends.

**Second bug found and fixed — the early-access pre-flight guard never fired:**
- `is_early_access()` (`scripts/civitai_api.py`) only tested
  `availability == 'EarlyAccess'`. It now also recognizes `paidAccess.permanent`,
  a future `paidAccess.endsAt`, and a future legacy `earlyAccessEndsAt`, via a new
  `_is_future_timestamp()` helper (expired windows correctly read as free).
- `download_file()` (`scripts/civitai_download.py`) evaluated
  `items[0]['modelVersions'][0]` — always the model's *first* version, never the
  queued one. It now matches on `item['version_id']`, falling back to `[0]`. A model
  can mix free and paid versions, so the first entry says nothing about the one
  being downloaded.

Together these turn the failure into the intended up-front message ("is marked as
Early Access on CivitAI. You need to purchase this model to download it") before a
single byte is requested.

**Files changed:** `scripts/civitai_api.py`, `scripts/civitai_download.py`.

**Validation:** clean `py_compile`; `is_early_access()` unit-checked against 8 cases
(current paid window, permanent paid, expired paid, legacy `availability`, legacy
`earlyAccessEndsAt`, free model, malformed timestamp, non-dict) — all pass; full
suite **158 passed**. Not yet re-validated live in Forge Neo.

**Third part: the Early Access badge was broken by the same detection gap.**

`is_early_access()` is the single gate for *four* consumers, so the legacy
`availability`-only check silently disabled all of them for paid models:

| Consumer | Location | Effect of the fix |
|---|---|---|
| Gold "Early Access" badge + lightning icon | `civitai_api.py:867` | paid models now get the badge |
| `.early-access` card class (gold border) | `civitai_api.py:931`, `style.css:271` | card is visually marked |
| Version dropdown label | `civitai_api.py:1631` | version reads as Early Access |
| "Hide early access models" filter | `civitai_api.py:584` | the setting now actually catches paid models |

Verified the data survives the pipeline: `/api/v1/models/1272111` (the payload that
feeds the Browser grid) carries `paidAccess` per version, and the CivitAI adapter
(`browser_sources/civitai.py::_normalize_model`) passes raw API dicts through —
it only stamps provenance keys — so nothing strips the field before the card
renderer sees it. The real payload also proves why matching the queued version
matters: model 1272111 mixes a **paid** version (3188880, `paidAccess.endsAt`
2026-08-16) with a **free** one (1435042, `paidAccess: null`), and both report
`availability: 'Public'`.

Note: other browser sources (CivArchive/HF/ArcEnCiel) go through
`normalizer.canonical_version()`, which does not carry `availability`/`paidAccess`
(they survive only inside `browserSourceVersionRaw`). Not an issue today — those
platforms have no paid gate — but the badge is CivitAI-only by construction.

**Tests added:** `tests/test_early_access.py` — 8 cases pinned to the real payloads
(open paid window, the free sibling version of the same model, permanent paid,
expired window, both legacy fields, plain free version, malformed input).

**Files changed:** `scripts/civitai_api.py`, `scripts/civitai_download.py`,
`tests/test_early_access.py`.

**Validation:** clean `py_compile`; full suite **166 passed** (was 158). Not yet
re-validated live in Forge Neo.

**Known inconsistency (not changed):** `civitai_api.py:1006` reads
`getattr(opts, 'hide_early_access', True)` while the option is registered with
`default=False` (`civitai_gui.py:2320`). The registered default wins in practice,
so paid models are shown-and-badged rather than hidden; the `True` fallback only
applies if the option is missing from `opts` entirely.

**Fourth part: audit of every other consumer of the legacy CivitAI fields.**

Swept `availability` / `earlyAccess*` / `usageControl` / `licensingFee` / `paidAccess`
across the whole codebase. One more real gap found and fixed, the rest verified clean:

| Site | Verdict |
|---|---|
| `civitai_api.py:1894` detail-panel "Availability" row | **BUG — fixed.** Echoed `selected_version['availability']` verbatim, i.e. **"Public"** for a version that cannot be downloaded. Now goes through the new `get_availability_label()`. |
| `civitai_api.py:1631` version dropdown `(Early Access)` suffix | OK — already routes through `is_early_access()`, fixed by part 3. |
| `civitai_api.py:584` `filter_versions` hide filter | OK — same gate. |
| `civitai_api.py:867/931` card badge + `.early-access` class | OK — same gate. |
| `civitai_file_manage.py:1356` local-only stub version | OK — synthetic dict for files with no CivitAI record; no `paidAccess`, so it correctly reads as free. |
| `civitai_html_builder.py:76/99` `build_version_info_html` | OK — pure renderer, takes the label as an argument. |
| Other browser sources (CivArchive/HF/ArcEnCiel) | OK by construction — `canonical_version()` carries no availability fields; those platforms have no paid gate. |

**New helper** `get_availability_label(version_data)` (`scripts/civitai_api.py`) renders:
`Early Access (paid until YYYY-MM-DD)` for an open window, `Early Access (paid)` when
permanent or dateless, `Early Access (until YYYY-MM-DD)` / `Early Access` for the legacy
fields, and the raw `availability` otherwise — so free and expired-window versions are
unaffected. Backed by `_format_timestamp_date()`, which validates the timestamp before
slicing it.

**Files changed:** `scripts/civitai_api.py`, `tests/test_early_access.py`.

**Validation:** clean `py_compile`; full suite **173 passed** (158 → 166 → 173).
Still not validated live in Forge Neo — that is the remaining open step for this whole
investigation.

### 2026-08-01 — UI: Early Access becomes a labelled badge instead of a card border

**What was requested:** with paid models finally being detected (see the entry above),
the user pointed out the signalling itself was too subtle and asked for a proper
"Early Access" badge instead of the card border — referencing CivitAI's own card
layout, where the state sits as its own pill next to the type badge.

**Previous behaviour:** early access recoloured the *type* badge (`Checkpoint` turned
light grey and grew a lightning glyph) and tinted the card's border/shadow via
`.civmodelcard.early-access`. On a dense grid neither read as "this costs money" —
the type badge still said "Checkpoint", and the border was a low-contrast grey.

**What changed:**
- `scripts/civitai_api.py::get_model_card` — the type badge is back to its normal
  rendering in every case; a standalone `.early-access-badge` pill (lightning glyph +
  the words "Early Access") is emitted right after it inside `.badges-container`.
- `style.css` — new filled amber pill (`rgba(245, 158, 11, 0.9)`), built on the same
  geometry as `.nsfw-badge` / `.status-badge` so it lines up with its neighbours.
  Amber deliberately avoids the green of New/Updated (which reads as a *good* status)
  and the purple of the source badge. The icon rule moved from
  `.civmodelcard.early-access .early-access-icon` to `.early-access-badge .early-access-icon`
  and now inherits `currentColor`.
- `style.css` — the `.civmodelcard.early-access` border/shadow rule is gone, and the
  badge joins the existing hover rule that fades badges out on card hover, so it
  behaves like every other badge.
- `scripts/civitai_gui.py` — dropped the "Early Access (paid)" entry from the card
  legend. That legend documents *border colours*; with the border gone the entry
  described something that no longer exists, and a labelled badge needs no legend.
  Its now-unused `.card-legend .legend-dot.early-access` rule was removed too.

The `early-access` class is still stamped on the `<figure>` as a state marker (no
styling attached) so custom CSS and JS can still target paid cards.

**Files changed:** `scripts/civitai_api.py`, `scripts/civitai_gui.py`, `style.css`.

**Validation:** clean `py_compile`; suite **173 passed**. **Not visually verified** —
this is a pure CSS/markup change with no test coverage, so the rendered result still
needs a look in Forge Neo (badge alignment next to the type badge, wrapping behaviour
on narrow cards, and the hover fade).

### 2026-08-01 — Fix: duplicate checkbox ids across the Browser and Local grids (RESOLVES the 2026-07-24 open bug)

**What was reported:** after the Early Access badge change the user asked whether the new
badge could overlap the selection checkbox, noted that the Browser and Local checkboxes
*look different*, and said certain Local checkboxes still refuse to check.

**Root cause of the check failure — found, and it is not the 2026-07-24 duplicate-version
hypothesis.** `list_html` (Browser grid, `civitai_gui.py:421`) and `local_list_html`
(Local grid, `civitai_gui.py:512`) are two separate `gr.HTML` components that are **both
mounted at the same time** — a Gradio tab only hides its content, it never unmounts it.
Both grids render through the same `get_model_card`, which stamped
`id="checkbox-{model_name} ({model_id})"`. So any model present in *both* grids produced
two elements sharing one id, and per HTML semantics `<label for>` always activates the
**first** match in document order. Clicking a Local card's label therefore toggled the
**Browser** card's hidden input.

This explains every piece of evidence captured on 2026-07-24 that the duplicate-version
theory could not: the console showing `isLocal=false ... browserCount=2` while Local cards
were being clicked (the toggled input really was a Browser one), `data-local="true"`
verifiably present on the Local checkbox (correct — but that element was never toggled),
the same model logged repeatedly with alternating `isChecked` (one Browser input flapping),
and the failure hitting only *certain* models (only those loaded in both grids at once).

**Fixes:**
1. `scripts/civitai_api.py::get_model_card` — checkbox ids are now scoped per grid:
   `checkbox-{target or 'browser'}-{model_string}`. `multi_model_select` still receives the
   unscoped `model_string`, so Python-side matching is unchanged.
2. `style.css` — `.checkbox-container` had **no dimensions**. Both its children are
   absolutely positioned, so it collapsed to 0x0. In `.card-header` that still looked right
   by accident (flex `space-between` pins the collapsed box to the right edge, and the
   checkbox's `right: 0` resolves to the same pixel either way), but inside
   `.outdated-card-actions` a 0x0 flex item reserves no space, so the checkbox drew on top
   of its neighbours instead of stacking under the delete button — **that is why Local
   cards looked different from Browser ones**, since Local shows mostly installed/outdated
   cards. Now sized 22x22 (and `.delete-button-container` 28x28), both `flex-shrink: 0`,
   which also gives clicks a real hit area. Browser card positioning is unchanged.
3. `style.css` — `.badges-container` got `min-width: 0; overflow: hidden` so a long badge
   row can never push the action controls out of the card. **Answering the overlap
   question: no.** The header is `display: flex; justify-content: space-between` with the
   badges as the left item and the checkbox/delete controls as the right item, and
   `.badges-container` is a *column* — extra badges grow downward over the artwork, never
   sideways into the checkbox. The `min-width`/`flex-shrink` pair makes that structural
   rather than incidental.

**Files changed:** `scripts/civitai_api.py`, `style.css`.

**Validation:** clean `py_compile`; suite **173 passed**; CSS braces balanced.
**No automated coverage for any of this** — `get_model_card` is nested inside
`model_list_html` and is not directly callable, so the id-collision fix rests on the HTML
spec plus the 07-24 console captures, not on a test. Needs live confirmation in Forge Neo:
load a model into the Browser grid, switch to Local, and check that same model's card —
it should now tick. A duplicate-id check that must now return 1, not 2:
`document.querySelectorAll('[id^="checkbox-"]').length` vs
`new Set([...document.querySelectorAll('[id^="checkbox-"]')].map(e => e.id)).size`.

**Follow-up: Early Access badge recoloured amber → aqua.** The user confirmed the
checkbox and badge fixes work live, but found amber clashed with the card design and
asked for the aqua of CivitAI's own badge. Now `rgba(13, 190, 172, 0.92)` with a
`rgba(94, 234, 212, 0.65)` border. Deliberately teal/cyan rather than emerald so it
stays distinguishable from the green New/Updated status badges that share the same
corner — the earlier objection to green was about that adjacency, not the hue itself.
`style.css` only; no markup or logic touched.

### 2026-08-05 — Split the paid gate in two: "Early Access" vs "Paid"

**Problem:** everything gated on CivitAI was reported as *Early Access*, but CivitAI
actually runs two gates with opposite consequences for the user:

| Gate | API shape | Meaning |
|---|---|---|
| Early Access | `paidAccess: {permanent: false, endsAt: <future>}` | Buzz unlocks it now; the file becomes **free by itself** once the window closes |
| Paid | `paidAccess: {permanent: true, endsAt: null}` | Permanent yellow-Buzz purchase; it **never** becomes free |

Confirmed against live API (2026-08-05, `/api/v1/models?limit=100&sort=Newest`,
336 versions: 329 free / 6 early access / 1 paid). Two things worth noting about the
current payload: `/api/v1/model-versions/{id}` no longer returns `availability` at all
(it is `null`), and the list endpoint returns `"Public"` for **both** gated kinds — so
`availability` is now useless as a gate signal and `paidAccess` is the only truth.

**What changed:**
- `is_early_access()` → replaced by `get_access_kind()` returning `ACCESS_FREE` /
  `ACCESS_EARLY` / `ACCESS_PAID`, plus `is_access_gated()` for the consumers that must
  treat both alike. `permanent` is checked **before** `endsAt` so a stale end date on a
  permanent purchase cannot downgrade it to the free-eventually kind.
- Card badge: aqua "Early Access" pill kept; new gold `.paid-badge` (Buzz yellow
  `rgba(253, 216, 53, 0.94)`, dark `#3b2f00` text for contrast) with a coin glyph.
  Both carry a `title` explaining the difference on hover.
- Card classes: `access-gated` (either kind) + `early-access` / `paid-access`. The old
  single `.early-access` hook no longer means "gated" on its own.
- Version dropdown: `(Early Access)` vs `(Paid)` suffix.
- Detail panel `get_availability_label()`: `Early Access (free after YYYY-MM-DD)` vs
  `Paid (Buzz purchase)` — the old wording said "Early Access (paid)" for both.
- Download pre-flight guard: distinct messages. Waiting is a real option for early
  access and never for a paid version, so the message must not suggest it.
- New setting `hide_paid_models` alongside `hide_early_access`; `filter_versions()`
  now hides the two kinds **independently**. Behaviour change: `hide_early_access` no
  longer hides permanently-paid versions — enable the new setting for that.
- New `strip_version_suffixes()` centralizes stripping the dropdown decorations.
  This also fixes a latent bug: `update_model_info()` and `update_file_info()`
  (`civitai_api.py`) only ever stripped `[Installed]`, so an early-access version
  selected in the dropdown never matched its API entry.

**Files changed:** `scripts/civitai_api.py`, `scripts/civitai_download.py`,
`scripts/civitai_gui.py`, `style.css`, `tests/test_early_access.py`,
`docs/FUNCTION_MAP.md`.

**Validation:** suite **179 passed**; `pyflakes` clean (no undefined names after the
rename); classifier cross-checked against the live API page above, including the two
real gated samples (version 3188880 = early access until 2026-08-10, version 3200276 =
permanently paid). **Card rendering not covered by a test** — `get_model_card` is nested
inside `model_list_html` and needs `_file.FavoriteCreators` plus `gl` state, so the badge
markup rests on the classifier tests plus reading. Needs live confirmation in Forge Neo:
a grid page should now show gold "Paid" pills distinct from the aqua ones.

**Follow-up (same day): a third `paidAccess` shape, and the badge text was illegible.**

Live validation in Forge Neo found two defects in the commit above.

**1. `paidAccess: {permanent: false, endsAt: null}` was classified as free.** The user
reported model 2830035 / version 3193296 — paid on the site, no badge in the grid. The
original classifier only accepted `permanent: true` or a *future* `endsAt`, so a gated
version with no published end date fell through to the legacy checks and read as free.

Shape census over 1660 live versions (8 pages of `/api/v1/models?sort=Newest`):

| `paidAccess` | Count | Kind |
|---|---|---|
| absent / `null` | 1595 | free |
| `{permanent: false, endsAt: <future>}` | 49 | early access |
| `{permanent: true, endsAt: null}` | 15 | paid |
| `{permanent: false, endsAt: null}` | 1 | **paid** — was misread as free |

Corrected rule: **a populated `paidAccess` object is itself the gate**; its fields only
say *which* gate. A dateless gate is reported as PAID rather than EARLY on purpose —
with no date there is nothing to wait for, so "becomes free later" would be a lie. An
`endsAt` in the past still means the window closed and the file is genuinely free.
An empty `{}` carries no information and is deliberately not treated as a gate.

**2. The Paid badge's label washed out.** Every other badge in `.badges-container` paints
its text white, which coincidentally matches the WebUI theme's own light body text — so
when a theme rule outranks a single-class selector, those badges still look correct *by
accident*. The gold Paid badge was the only one with dark text, making it the only place
the lost declaration was visible. Fixed by scoping both access badges under
`.badges-container` and marking `color` (and the icon `fill`) `!important`. The Early
Access badge got the same hardening even though it looks fine today: its white text only
survives by that same coincidence, and a **light** WebUI theme would repaint it
dark-on-aqua. Paid also moved to a slightly deeper gold (`rgba(250, 204, 21, 0.96)`) with
near-black `#241c00` text and an amber border.

**Files changed:** `scripts/civitai_api.py`, `style.css`, `tests/test_early_access.py`,
`README_REVAMP.md`.

**Validation:** suite **181 passed** (two new cases: the dateless gate pinned to the real
3193296 payload, and the empty-object guard); classifier re-checked live against all five
reference versions — 3193296, 3186683 and 3200276 → paid, 3188880 → early access,
1435042 → free. The CSS fix is **not covered by a test** and the specificity diagnosis is
inferred, not observed (the overriding rule lives in Gradio's own stylesheet, not this
repo) — it needs a second look in Forge Neo.

### 2026-08-05 — MCP account badge: CivitAI-side breakage, degrade instead of alarm

**Symptom:** the Dashboard showed a permanent
`⚠️ CivitAI account not connected (Error: user.getSelfStatus: Invalid input)`.

**Not our bug.** Probed live with a real API key. The MCP server is healthy
(`tools/list` → 200, 53 tools, `whoami` still published) and **authentication works**.
The failure is a server-side input-validation regression, and it follows an exact
pattern — every tool whose underlying tRPC procedure takes **no arguments** fails:

| Tool | Result |
|---|---|
| `whoami` | ❌ `user.getSelfStatus: Invalid input` |
| `check_notifications` | ❌ `user.checkNotifications: Invalid input` |
| `list_chats` | ❌ `chat.getAllByUser: Invalid input` |
| `list_notifications` | ✅ 30 items |
| `get_my_resource_review` | ✅ `{reviewed: true}` |
| `toggle_favorite_model` | ✅ real write, verified |
| `search_models`, `list_enums` | ✅ (unauthed) |

Those three tools declare an empty `inputSchema` (`properties: {}`, nothing required),
so **no client-side change can influence the result** — CivitAI's MCP bridge forwards
nothing to a tRPC procedure that now demands an input object.

**Conclusion: the integration is NOT dead, so it is not being removed.** Only the
identity/status surface is down; the part with actual planned value (favorite/follow
from the detail panel) demonstrably works. Removing ~190 lines over three broken
zero-arg endpoints would discard a working integration for a cosmetic badge.

**What changed:**
- `_error()` / `call_tool()` now carry `structuredContent` on the error envelope
  (`data`), so a tool that resolves part of its work and fails later does not lose it.
  Every error envelope exposes `data`, so callers never `KeyError`.
- New `extract_identity()` in `civitai_mcp.py` (moved out of `civitai_gui.py`, where it
  was untestable) returns `(username, avatar)` or `(None, None)`.
- `build_account_badge_html()` renders **nothing** when the identity cannot be resolved,
  instead of a warning the user cannot act on. The reason goes to the debug log. The
  badge returns on its own if the identity ever resolves again — including from a
  partially-failed response.

**Files changed:** `scripts/civitai_mcp.py`, `scripts/civitai_gui.py`,
`tests/test_civitai_mcp.py` (new).

**Validation:** suite **191 passed** (10 new). Tests pin the *real* captured payloads:
the broken whoami envelope must yield no identity, and the error envelope must retain
`structuredContent`. Salvage-from-partial-failure is **speculative** — today's whoami
returns a bare `{ok: false, error}` with no account data, so that path is currently
unreachable; it is kept because a successful whoami shape has never been observed here.

**Note for whoever revisits this:** re-probe `whoami` before building anything on it. If
CivitAI fixes the zero-arg procedures the badge starts working again with no code change.
