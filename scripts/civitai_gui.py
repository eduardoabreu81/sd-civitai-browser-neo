import fnmatch
import json
import os
import re
import gradio as gr

# === WebUI imports ===
from modules import script_callbacks, shared
from modules.shared import opts, cmd_opts
from modules.paths import extensions_dir
from modules.options import categories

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
import scripts.civitai_api as _api  # noqa: E402
import scripts.browser_sources as _browser_sources  # noqa: E402
from scripts.civitai_global import print, debug_print  # noqa: E402


gl.init()


# Path to extension-local defaults (tile size/count and future browser settings)
_BROWSER_DEFAULTS_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    'config_states',
    'civitai_browser_defaults.json'
)


def _load_browser_defaults():
    """Load browser defaults from extension-local JSON."""
    try:
        with open(_BROWSER_DEFAULTS_PATH, 'r', encoding='utf-8') as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return {}


def _save_browser_defaults(data):
    """Save browser defaults to extension-local JSON."""
    os.makedirs(os.path.dirname(_BROWSER_DEFAULTS_PATH), exist_ok=True)
    with open(_BROWSER_DEFAULTS_PATH, 'w', encoding='utf-8') as f:
        json.dump(data, f, indent=4)


def saveSettings(ust, ct, pt, st, bf, cj, ol, hi, sn, es, ss, ts, src, deleted):
    config = cmd_opts.ui_config_file

    # Create a dictionary to map the settings to their respective variables
    # NOTE: prefix must match the elem_id returned in on_ui_tabs() → 'civitai_interface_neo'
    settings_map = {
        'civitai_interface_neo/Search type:/value': ust,
        'civitai_interface_neo/Content type:/value': ct,
        'civitai_interface_neo/Time period:/value': pt,
        'civitai_interface_neo/Sort by:/value': st,
        'civitai_interface_neo/Base model:/value': bf,
        'civitai_interface_neo/Source:/value': src,
        'civitai_interface_neo/Deleted from CivitAI/value': deleted,
        'civitai_interface_neo/Save info after download/value': cj,
        'civitai_interface_neo/Divide cards by date/value': False,  # This is a toggle, so its state does not matter here
        'civitai_interface_neo/Liked models only/value': ol,
        'civitai_interface_neo/Hide installed models/value': hi,
        'civitai_interface_neo/NSFW content/value': sn,
        'civitai_interface_neo/Exact search/value': es,
        'civitai_interface_neo/Tile size:/value': ss,
        'civitai_interface_neo/Tile count:/value': ts
    }

    # Load the current contents of the config file into a dictionary
    data = _api.safe_json_load(config)
    if not data:
        print(f"Cannot save settings, failed to open '{config}'")
        print('Please try to manually repair the file or remove it to reset settings.')
        return

    # Remove any keys containing the text `civitai_interface`
    keys_to_remove = [key for key in data if 'civitai_interface' in key]
    for key in keys_to_remove:
        del data[key]

    # Update the dictionary with the new settings
    data.update(settings_map)

    # Save the modified content back to the file
    if _api.safe_json_save(config, data):
        print(f"Updated settings to: {config}")

    # Persist all browser filter defaults to extension-local file
    print(f"[CivitAI Browser] Saving filter defaults: tile_size={ss}, tile_count={ts}, search_type={ust}, content_type={ct}, base_model={bf}, source={src}, deleted_from_civitai={deleted}, period={pt}, sort={st}, liked={ol}, hide={hi}, nsfw={sn}, exact={es}, save_json={cj}")
    _save_browser_defaults({
        'search_type': ust,
        'content_type': ct,
        'time_period': pt,
        'sort_by': st,
        'base_model': bf,
        'browser_source': src,
        'deleted_from_civitai': deleted,
        'save_info_after_download': cj,
        'liked_models_only': ol,
        'hide_installed_models': hi,
        'nsfw_content': sn,
        'exact_search': es,
        'tile_size': ss,
        'tile_count': ts,
    })


def update_deleted_from_civitai_filter(source):
    """Enable the deleted-model filter only for the CivArchive source."""
    if source == 'CivArchive':
        return gr.update(interactive=True)
    return gr.update(value=False, interactive=False)

# === ANXETY EDITs ===
def all_visible(html_check):
    # Count the number of model-checkbox occurrences in the HTML
    checkbox_count = html_check.count('model-checkbox')
    # Show the button only if there are 2 or more checkboxes (more than 1 model to select)
    return gr.update(visible=checkbox_count >= 2)

def HTMLChange(input):
    return gr.update(value=input)

def show_multi_buttons(model_list, type_list, version_value):
    model_list = json.loads(model_list)
    type_list = json.loads(type_list)
    otherButtons = True
    multi_file_subfolder = False
    default_subfolder = 'Only available if the selected files are of the same model type'
    sub_folders = ['None']
    # version_value (selected version) can be None — e.g. when selection is driven from
    # the Local Models grid checkboxes while the Browser version dropdown is empty.
    installed_suffix = bool(version_value) and version_value.endswith('[Installed]')
    BtnDwn = bool(version_value) and not installed_suffix and not model_list
    BtnDel = installed_suffix

    dot_subfolders = getattr(opts, 'dot_subfolders', True)

    multi = bool(model_list) and not len(gl.download_queue) > 0
    if model_list:
        otherButtons = False
    if type_list and all(x == type_list[0] for x in type_list):
        multi_file_subfolder = True
        model_folder = os.path.join(_api.contenttype_folder(type_list[0]))
        default_subfolder = 'None'
        try:
            for root, dirs, _ in os.walk(model_folder, followlinks=True):
                if dot_subfolders:
                    dirs = [d for d in dirs if not d.startswith('.')]
                    dirs = [d for d in dirs if not any(part.startswith('.') for part in os.path.join(root, d).split(os.sep))]
                for d in dirs:
                    sub_folder = os.path.relpath(os.path.join(root, d), model_folder)
                    if sub_folder:
                        sub_folders.append(f'{os.sep}{sub_folder}')
            sub_folders.remove('None')
            sub_folders = sorted(sub_folders, key=lambda x: (x.lower(), x))
            sub_folders.insert(0, 'None')

            list = set()
            sub_folders = [x for x in sub_folders if not (x in list or list.add(x))]
        except Exception:
            sub_folders = ['None']

    return (gr.update(visible=multi, interactive=multi), # Download Multi Button
            gr.update(visible=BtnDwn if multi else (not installed_suffix)), # Download Button
            gr.update(visible=BtnDel if not model_list else False), # Delete Button
            gr.update(visible=otherButtons), # Save model info Button
            gr.update(visible=otherButtons), # Save images Button
            gr.update(visible=multi, interactive=multi_file_subfolder, choices=sub_folders, value=default_subfolder) # Selected type sub folder
            )

def txt2img_output(image_url):
    clean_url = image_url[4:]
    geninfo = _api.fetch_and_process_image(clean_url)
    if geninfo:
        nr = _download.random_number()
        geninfo = nr + geninfo
        return gr.update(value=geninfo)

## === ANXETY EDITs ===
def get_base_models():
    # Curated on purpose: CivitAI lists base models Forge Neo cannot run, so
    # only models supported natively or through a Forge Neo extension belong
    # here. Labels verified with CivitAI's /api/v1/enums on 2026-12-28. Some
    # labels (Fibo 2.0, SDXL 0.9/LCM/Distilled, Wan Video) are retired
    # from CivitAI's own filter but the API still accepts them and returns
    # models. Iris 3B, Iris-Z, PAN 2, P-JiT and SenseNova have no CivitAI label
    # and are matched through Hugging Face, ModelScope and local files.
    # Keep this list in sync with get_model_categories() and BASE_MODEL_SHORT.
    return [
        'Anima',
        'Anima Turbo',
        'Chroma',
        'Ernie',
        'Ernie Turbo',
        'Fibo 2.0',
        'Fibo 2.0 Turbo',
        'Flux.1 D',
        'Flux.1 Krea',
        'Flux.1 Kontext',
        'Flux.1 S',
        'Flux.2 Klein 4B',
        'Flux.2 Klein 4B-base',
        'Flux.2 Klein 9B',
        'Flux.2 Klein 9B-base',
        'Flux.3 Klein',
        'Flux.3 Klein-base',
        'Ideogram 4.0',
        'Ideogram 4.5',
        'Ideogram 4.6',
        'Illustrious',
        'Iris 3B',
        'Iris-Z',
        'Krea 2',
        'Krea 2 Turbo',
        'LTXV',
        'LTXV2',
        'LTXV 2.3',
        'LTXV 2.5',
        'Lumina',
        'Ming Image Design 0.1',
        'Ming Image Design Layer 0.1',
        'MiniMax H3',
        'MiniMax H3 Image',
        'MOSS Image',
        'NoobAI',
        'Other',
        'P-JiT 21K',
        'PAN 2',
        'Pony',
        'Pony V7',
        'Qwen',
        'Qwen 2.1',
        'Qwen 2.1 Turbo',
        'SD 1.4',
        'SD 1.5',
        'SD 1.5 Hyper',
        'SD 1.5 LCM',
        'SDXL 0.9',
        'SDXL 1.0',
        'SDXL 1.0 LCM',
        'SDXL Distilled',
        'SDXL Hyper',
        'SDXL Lightning',
        'SenseNova U1.6',
        'Wan Video',
        'Wan Video 1.3B t2v',
        'Wan Video 14B i2v 480p',
        'Wan Video 14B i2v 720p',
        'Wan Video 14B t2v',
        'Wan Video 2.2 I2V-A14B',
        'Wan Video 2.2 T2V-A14B',
        'Wan Video 2.5 I2V',
        'Wan Video 2.5 T2V',
        'ZImageBase',
        'ZImageTurbo',
    ]

## === ANXETY EDITs ===
def on_ui_tabs():
    page_header = getattr(opts, 'page_header', False)
    lobe_directory = None

    for root, dirs, files in os.walk(extensions_dir, followlinks=True):
        for dir_name in fnmatch.filter(dirs, '*lobe*'):
            lobe_directory = os.path.join(root, dir_name)
            break

    # Different ID's for Lobe Theme
    component_id = 'togglesL' if lobe_directory else 'toggles'
    toggle1 = 'toggle1L' if lobe_directory else 'toggle1'
    toggle2 = 'toggle2L' if lobe_directory else 'toggle2'
    toggle3 = 'toggle3L' if lobe_directory else 'toggle3'
    toggle5 = 'toggle5L' if lobe_directory else 'toggle5'
    toggle6 = 'toggle6L' if lobe_directory else 'toggle6'
    refreshbtn = 'refreshBtnL' if lobe_directory else 'refreshBtn'
    filterBox = 'filterBoxL' if lobe_directory else 'filterBox'

    if page_header:
        header = 'headerL' if lobe_directory else 'header'
    else:
        header = 'header_off'

    api_key = getattr(opts, 'custom_api_key', '')
    if api_key:
        toggle4 = 'toggle4L_api' if lobe_directory else 'toggle4_api'
        show_only_liked = True
    else:
        toggle4 = 'toggle4L' if lobe_directory else 'toggle4'
        show_only_liked = False

    sync_card_delete_enabled = bool(getattr(opts, 'civitai_neo_sync_card_delete', True))

    content_choices = _file.get_content_choices()
    scan_choices = _file.get_content_choices(scan_choices=True)
    local_content_choices = _file.get_content_choices(folders_only=True)
    
    # Local Models tab should only scan Checkpoint and LORA folders
    local_scan_choices = ['Checkpoint', 'LORA']
    
    # Dashboard can scan all model types
    # UNet / CLIP / LLM / VisionLanguage share the Checkpoint and TextEncoder folders,
    # so listing them here would count the same files twice.
    dashboard_scan_choices = ['Checkpoint', 'LORA', 'TextualInversion', 'VAE', 'TextEncoder',
                              'CLIPVision', 'Controlnet',
                              'Upscaler', 'MotionModule', 'AestheticGradient', 'Poses', 
                              'Detection', 'Wildcards', 'Other']
    dashboard_scan_choices_with_all = ['All'] + dashboard_scan_choices

    # Content-type pickers show the display names ("Text Encoder", "Embedding", ...)
    # while their values stay the CivitAI type ids every callback expects.
    def _type_choices(types):
        return [(_api.get_display_type(t), t) for t in types]

    with gr.Blocks() as civitai_interface:
        gr.HTML(
            '<div style="text-align:right;opacity:0.6;font-size:12px;padding:2px 8px;letter-spacing:0.3px;">'
            'v1.3.0</div>',
            elem_id='civitai_neo_version_badge'
        )
        ## Browser Tab
        with gr.Tab(label='Browser', elem_id='browserTab'):
            gr.Markdown('## 🔍 Browse CivitAI Models', elem_id='browser_header')
            gr.Markdown('Search, discover, and download models directly from CivitAI.')
            restore_banner_html = gr.HTML(value='', elem_id='restore_banner')
            update_mode_banner = gr.HTML(value='', elem_id='update_mode_banner')
            
            _browser_defaults = _load_browser_defaults()
            _default_source = _browser_defaults.get(
                'browser_source', _browser_sources.source_choices()[0]
            )
            with gr.Row(elem_id='searchRow'):
                with gr.Accordion(label='', open=False, elem_id=filterBox):
                    with gr.Row():
                        source = gr.Dropdown(
                            label='Source:',
                            choices=_browser_sources.source_choices(),
                            value=_default_source,
                            type='value',
                            elem_id='browserSource'
                        )
                    with gr.Row():
                        use_search_term = gr.Radio(label='Search type:', choices=['Model name', 'User name', 'Tag', 'SHA256', 'URL'], value=_browser_defaults.get('search_type', 'Model name'), elem_id='searchType')
                    with gr.Row():
                        # A saved default may hold a type no longer offered (e.g. 'Workflows').
                        _saved_types = _browser_defaults.get('content_type') or []
                        if isinstance(_saved_types, str):
                            _saved_types = [_saved_types]
                        _saved_types = [t for t in _saved_types if t in content_choices] or None
                        content_type = gr.Dropdown(label='Content type:', choices=_type_choices(content_choices), value=_saved_types, type='value', multiselect=True, elem_id='centerText')
                    with gr.Row():
                        base_filter = gr.Dropdown(label='Base model:', multiselect=True, choices=get_base_models(), value=_browser_defaults.get('base_model', None), type='value', elem_id='centerText')
                    with gr.Row():
                        period_type = gr.Dropdown(label='Time period:', choices=['All Time', 'Year', 'Month', 'Week', 'Day'], value=_browser_defaults.get('time_period', 'Month'), type='value', elem_id='centerText')
                        sort_type = gr.Dropdown(label='Sort by:', choices=['Newest','Oldest','Most Downloaded','Highest Rated','Most Liked','Most Buzz','Most Discussed','Most Collected','Most Images'], value=_browser_defaults.get('sort_by', 'Highest Rated'), type='value', elem_id='centerText')
                    with gr.Row(elem_id=component_id):
                        create_json = gr.Checkbox(label=f"Save info after download", value=_browser_defaults.get('save_info_after_download', True), elem_id=toggle1)
                        show_nsfw = gr.Checkbox(label='NSFW content', value=_browser_defaults.get('nsfw_content', False), elem_id=toggle2)
                        toggle_date = gr.Checkbox(label='Divide cards by date', value=False, elem_id=toggle3)
                        exact_search = gr.Checkbox(label='Exact search', value=_browser_defaults.get('exact_search', True), elem_id=toggle6)
                        only_liked = gr.Checkbox(label='Liked models only', value=_browser_defaults.get('liked_models_only', False), interactive=show_only_liked, elem_id=toggle4)
                        hide_installed = gr.Checkbox(label='Hide installed models', value=_browser_defaults.get('hide_installed_models', False), elem_id=toggle5)
                        hide_banned_creators = gr.Checkbox(label='Hide banned creators', value=False, elem_id='hideBannedCreators')
                        deleted_from_civitai = gr.Checkbox(
                            label='Deleted from CivitAI',
                            info='CivArchive only',
                            value=(
                                _browser_defaults.get('deleted_from_civitai', False)
                                if _default_source == 'CivArchive'
                                else False
                            ),
                            interactive=_default_source == 'CivArchive',
                            elem_id='deletedFromCivitai',
                        )
                    with gr.Row():
                        size_slider = gr.Slider(label='Tile size:', minimum=8, maximum=20, value=_browser_defaults.get('tile_size', 12), step=0.25)
                        tile_count_slider = gr.Slider(label='Tile count:', minimum=1, maximum=100, value=_browser_defaults.get('tile_count', 27), step=1)
                    with gr.Row(elem_id='save_set_box'):
                        save_settings = gr.Button(value='Save settings as default', elem_id='save_set_btn')
                search_term = gr.Textbox(label='', placeholder='Enter model name, or paste a model URL (CivitAI, CivArchive, Hugging Face, Arc en Ciel)', elem_id='searchBox')
                refresh = gr.Button(value='', elem_id=refreshbtn, icon='placeholder')
            with gr.Row(elem_id=header):
                with gr.Row(elem_id='pageBox'):
                    get_prev_page = gr.Button(value='Prev page', interactive=False, elem_id='pageBtn1')
                    # Gradio 6 refuses a slider whose minimum is not below its maximum: one page still gets 1..2
                    page_slider = gr.Slider(label='Current page:', step=1, minimum=1, maximum=2, min_width=80, elem_id='pageSlider')
                    get_next_page = gr.Button(value='Next page', interactive=False, elem_id='pageBtn2')
                with gr.Row(elem_id='pageBoxMobile'):
                    pass # Row used for button placement on mobile
            with gr.Row(elem_id='select_all_models_container'):
                select_all = gr.Button(value='Select All', elem_id='select_all_models', visible=False)
                clear_results = gr.Button(value='🧹 Clear results', elem_id='clear_results_btn', scale=0, min_width=130)
            with gr.Row():
                gr.HTML(value=(
                    '<div class="card-legend">'
                    '<span class="legend-title">Legend:</span>'
                    '<span class="legend-item"><span class="legend-dot not-installed"></span>Not installed</span>'
                    '<span class="legend-separator"></span>'
                    '<span class="legend-item"><span class="legend-dot installed"></span>Installed &amp; up to date</span>'
                    '<span class="legend-separator"></span>'
                    '<span class="legend-item"><span class="legend-dot outdated"></span>Update available (same family)</span>'
                    '<span class="legend-separator"></span>'
                    '<span class="legend-item"><span class="legend-dot cross-family"></span>New family variant available</span>'
                    # Early Access / Paid are no longer card borders — each renders as
                    # its own labelled badge on the card, which needs no legend entry.
                    '</div>'
                ))
            with gr.Accordion(label='\U0001f464 Creator Management', open=False, elem_id='creatorMgmtBox'):
                with gr.Row():
                    creator_name_txt = gr.Textbox(label='Creator:', interactive=False, max_lines=1, scale=3, elem_id='creator_name_display')
                    btn_fav = gr.Button(value='\u2b50 Favorite', interactive=False, scale=1, min_width=110)
                    btn_ban = gr.Button(value='\U0001f6ab Ban', interactive=False, scale=1, min_width=90)
                    btn_clear = gr.Button(value='\u21ba Reset', interactive=False, scale=1, min_width=90)
            with gr.Row():
                list_html = gr.HTML(value='<div style="font-size: 24px; text-align: center; margin: 50px;">Click the search icon to load models.<br>Use the filter icon to filter results.</div>')
            with gr.Row():
                download_progress = gr.HTML(value='<div style="min-height: 0px;"></div>', elem_id='DownloadProgress')
            with gr.Row():
                list_models = gr.Dropdown(label='Model:', choices=[], interactive=False, elem_id='quicksettings1', value=None)
                list_versions = gr.Dropdown(label='Version:', choices=[], interactive=False, elem_id='quicksettings0', value=None)
                file_list = gr.Dropdown(label='File:', choices=[], interactive=False, elem_id='file_list', value=None)
            with gr.Row():
                # The page's versions (inside the base filter); ticked ones are what
                # Download queues. The dropdown keeps driving the rest of the panel.
                version_checklist = gr.CheckboxGroup(label='Versions to download:', choices=[], value=[], visible=False, interactive=True, elem_id='civitai_version_checklist')
                version_choices_state = gr.State([])
            with gr.Row():
                with gr.Column(scale=4):
                    install_path = gr.Textbox(label='Download folder:', interactive=False, max_lines=1)
                with gr.Column(scale=2):
                    sub_folder = gr.Dropdown(label='Sub folder:', choices=[], interactive=False, value=None)
            with gr.Row():
                with gr.Column(scale=4):
                    with gr.Row():
                        trained_tags = gr.Textbox(label='Trained tags (if any):', value=None, interactive=False, lines=1, scale=6)
                        send_tags_btn = gr.Button(value='➕ Add to prompt', scale=1, min_width=120, interactive=False, visible=False)
                with gr.Column(scale=2, elem_id='spanWidth'):
                    base_model = gr.Textbox(label='Base model: ', value=None, interactive=False, lines=1, elem_id='baseMdl')
                    model_filename = gr.Textbox(label='Model filename:', interactive=False, value=None)
            with gr.Row():
                save_info = gr.Button(value='Save model info', interactive=False)
                save_images = gr.Button(value='Save images', interactive=False)
                delete_model = gr.Button(value='Delete model', interactive=False, visible=False)
                download_model = gr.Button(value='Download model', interactive=False)
                subfolder_selected = gr.Dropdown(label='Sub folder for selected files:', choices=[], interactive=False, visible=False, value=None, allow_custom_value=True)
                download_selected = gr.Button(value='Download all selected', interactive=False, visible=False, elem_id='download_all_button')
            with gr.Row():
                cancel_all_model = gr.Button(value='Cancel all downloads', interactive=False, visible=False)
                cancel_model = gr.Button(value='Cancel current download', interactive=False, visible=False)
            with gr.Row():
                preview_html = gr.HTML(elem_id='civitai_preview_html')

        ## Queue Tab
        with gr.Tab(label='Download Queue', elem_id='queueTab'):
            gr.Markdown('## 📥 Download Queue Manager', elem_id='queue_header')
            gr.Markdown('Monitor and manage your active downloads. Drag items to reorder the queue.')
            
            def get_style(size, left_border):
                return f"flex-grow: {size};" + ('border-left: 1px solid var(--border-color-primary);' if left_border else '') + 'border-bottom: 1px solid var(--border-color-primary);padding: 5px 10px 5px 10px;width: 0;'

            download_manager_html = gr.HTML(elem_id='civitai_dl_list', value=f'''
                <div style="display: flex;font-size: var(--section-header-text-size);border: 1px solid transparent;">
                <div style="{get_style(1, False)}"><span>Model:</span></div>
                <div style="{get_style(0.75, True)}"><span>Version:</span></div>
                <div style="{get_style(1.5, True)}"><span>Path:</span></div>
                <div style="{get_style(1.5, True)}"><span>Status:</span></div>
                <div style="{get_style(0.3, True)}"><span>Action:</span></div>
                </div>
                <div class="civitai_nonqueue_list">
                </div>
                <span style="padding: 10px 0px 5px 5px;font-size: larger;border-bottom: 1px solid var(--border-color-primary);">In queue: (drag items to rearrange queue order)</span>
                <div class="list" id="queue_list">
                </div>
                ''')

        ## Local Models Tab
        with gr.Tab(label='Local Models', elem_id='localTab'):
            with gr.Tabs(elem_id='localSubTabs'):
                with gr.Tab(label='Local Models Browser', elem_id='localBrowserTab'):
                    gr.Markdown('## 📂 Local Models Browser', elem_id='local_models_header')
                    gr.Markdown('Browse, rename, update and delete the models installed on your machine.')

                    # Hidden state/triggers for the local browser
                    local_use_search = gr.State(value='Model name')
                    local_tile_count = gr.State(value=100)
                    local_nsfw = gr.State(value=True)
                    local_model_select = gr.Textbox(elem_id='local_model_select', visible=False)
                    local_list_html_input = gr.Textbox(elem_id='local_list_html_input', visible=False)
                    local_page_trigger = gr.Textbox(elem_id='local_page_trigger', visible=False)
                    local_sha256 = gr.Textbox(visible=False)
                    local_model_id = gr.Textbox(visible=False)
                    local_model_string = gr.Textbox(visible=False)
                    local_rename_finish = gr.Textbox(visible=False)
                    local_delete_finish = gr.Textbox(visible=False)

                    # ── Filters + load (mirrors the Browser tab; filters what we touch) ──
                    with gr.Row(elem_id='localSearchRow'):
                        local_content_type = gr.Dropdown(label='Content type:', choices=_type_choices(local_content_choices), value=['Checkpoint', 'LORA'], type='value', multiselect=True, elem_id='localContentType')
                        local_base_filter = gr.Dropdown(label='Base model:', choices=get_base_models(), value=None, type='value', multiselect=True, elem_id='localBaseFilter')
                        local_sort = gr.Dropdown(label='Sort by:', choices=['Name (A-Z)', 'Name (Z-A)', 'Recently downloaded', 'Oldest downloaded'], value='Name (A-Z)', type='value', elem_id='localSortBy')
                        local_page_size = gr.Dropdown(label='Per page:', choices=['25', '50', '100'], value='50', type='value', min_width=90, elem_id='localPerPage')
                        local_search = gr.Textbox(label='', placeholder='Filter local models by name', elem_id='localSearchBox')
                        local_load_btn = gr.Button(value='📋 Load local models', elem_id='localLoadBtn', variant='primary')
                        local_clear_btn = gr.Button(value='🧹 Clear', elem_id='localClearBtn', scale=0, min_width=90)
                    with gr.Row():
                        local_size_slider = gr.Slider(label='Tile size:', minimum=8, maximum=20, value=12, step=0.25, elem_id='localSizeSlider', scale=4)
                        local_only_updates = gr.Checkbox(label='⬆️ Only models with updates', value=False, elem_id='localOnlyUpdates', scale=1, min_width=220)

                    # ── Card grid ──
                    with gr.Row():
                        local_list_html = gr.HTML(value='<div style="font-size: 24px; text-align: center; margin: 50px;">Click "Load local models" to list your installed models.</div>', elem_id='local_list_html')

                    # Batch action: update the models checked on outdated cards (reuses update_selected pipeline)
                    with gr.Row():
                        local_update_mode = gr.Radio(choices=['Replace installed', 'Keep installed (download alongside)'], value='Replace installed', label='When updating:', elem_id='localUpdateMode', scale=2)
                        local_update_selected_btn = gr.Button(value='⬆️ Update selected', elem_id='localUpdateSelectedBtn', scale=1)
                    # Live download progress mirrored from #DownloadProgress (so updates started here
                    # are visible without leaving the tab). Pure JS target — no Python binding.
                    with gr.Row():
                        local_download_progress = gr.HTML(value='<div style="min-height: 0px;"></div>', elem_id='local_download_progress')

                    # ── Detail panel for the selected card ──
                    with gr.Row():
                        local_base_model = gr.Textbox(label='Base model:', interactive=False, lines=1)
                        local_version = gr.Dropdown(label='Version:', choices=[], interactive=False, value=None)
                        local_filename = gr.Textbox(label='Model filename:', interactive=False, scale=2)
                        local_file_list = gr.Dropdown(label='File:', choices=[], interactive=False, value=None, scale=2, elem_id='localFileList')
                    with gr.Row():
                        local_trained_tags = gr.Textbox(label='Trained tags (if any):', value=None, interactive=False, lines=1, scale=6)
                        local_send_tags_btn = gr.Button(value='➕ Add to prompt', scale=1, min_width=120, interactive=False, visible=False)
                    with gr.Row():
                        local_new_name = gr.Textbox(label='New name (rename):', interactive=False, max_lines=1, scale=4)
                        local_rename_btn = gr.Button(value='✏️ Rename', interactive=False, scale=1)
                        local_download_version_btn = gr.Button(value='⬇️ Download selected version', interactive=False, scale=1)
                        local_update_btn = gr.Button(value='⬆️ Update to latest', interactive=False, scale=1)
                        local_delete_btn = gr.Button(value='🗑️ Delete', interactive=False, variant='stop', scale=1)
                    with gr.Row():
                        local_preview_html = gr.HTML(elem_id='local_preview_html')

                with gr.Tab(label='LoraDex', elem_id='loraDexTab'):
                    gr.Markdown('## 🏷️ LoraDex — LoRA Category Manager')
                    gr.Markdown('Manage LoRA categories. Each row has its own Apply/Reset. Use the bar below to apply or reset all pending changes at once.')

                    # Hidden states
                    loradex_page_trigger = gr.Textbox(visible=False, elem_id='loradex_page_trigger')
                    loradex_command_state = gr.Textbox(visible=False, elem_id='loradex_command_state')

                    # ── Filters + load ──
                    with gr.Row(elem_id='loradexFilterRow'):
                        loradex_base_filter = gr.Dropdown(label='Base model:', choices=get_base_models(), value=None, type='value', multiselect=True)
                        loradex_cat_filter = gr.Dropdown(label='Category:', choices=['All'] + _file.LORA_DEX_CATEGORIES, value='All')
                        loradex_sort = gr.Dropdown(label='Sort:', choices=_file.LORA_DEX_SORT_MODES, value='Name', type='value', min_width=150)
                        loradex_suggested_only = gr.Checkbox(label='Suggested only', value=False)
                        loradex_pending_only = gr.Checkbox(label='Pending only', value=False)
                        loradex_search = gr.Textbox(label='Search:', placeholder='Filter by LoRA or file name')
                        loradex_page_size = gr.Dropdown(label='Per page:', choices=['10', '25', '50', '100'], value='25', type='value', min_width=90)
                        loradex_load_btn = gr.Button(value='🔄 Load', variant='primary')

                    # ── List ──
                    with gr.Row():
                        loradex_html = gr.HTML(value='<div style="font-size: 20px; text-align: center; margin: 50px;">Click "🔄 Load" to list your LoRAs.</div>', elem_id='loradex_list')

                    # ── Pagination + bulk actions ──
                    with gr.Row():
                        loradex_apply_all_btn = gr.Button(value='✅ Apply page changes', variant='primary')
                        loradex_apply_everywhere_btn = gr.Button(value='✅✅ Apply changes on ALL pages')
                        loradex_confirm_everywhere_btn = gr.Button(value='✅ Confirm', variant='stop', visible=False)
                        loradex_reset_all_btn = gr.Button(value='↺ Reset page changes')
                    with gr.Row():
                        # Shortcut for the same fetch that lives in Organization:
                        # tags are the strongest signal behind these suggestions,
                        # and this is where a user notices they are missing.
                        loradex_fetch_tags_btn = gr.Button(value='🏷️ Fetch official tags from CivitAI')
                        loradex_cancel_fetch_tags = gr.Button(value='✖ Cancel', interactive=False, visible=False, variant='stop')
                    # Fixed arguments for the shortcut above: LoRAs only, never
                    # overwrite tags that already exist, CivArchive fallback on.
                    # The Organization tab is where those choices are exposed.
                    loradex_tag_scope = gr.CheckboxGroup(choices=['LORA'], value=['LORA'], visible=False)
                    loradex_tag_refresh = gr.Checkbox(value=False, visible=False)
                    loradex_tag_civarchive = gr.Checkbox(value=True, visible=False)
                    with gr.Row():
                        loradex_status = gr.HTML()

        ## Organization Tab
        with gr.Tab(label='Organization', elem_id='organizationTab'):
            gr.Markdown('## 🗂️ Organization & Maintenance', elem_id='organization_header')
            gr.Markdown('Bulk metadata, previews and folder organization for your installed models. Per-model updates live in the **Local Models** tab.')

            # Explicit content-type filter for everything scanned in this tab
            selected_tags = gr.CheckboxGroup(elem_id='selected_tags', label='Content types to scan:', choices=_type_choices(scan_choices), value=['All'])

            # Scan options (always visible)
            gr.Markdown('**⚙️ Scan options**')
            with gr.Row(elem_id='civitai_update_toggles'):
                overwrite_toggle = gr.Checkbox(elem_id='overwrite_toggle', label='Overwrite existing files (previews, HTMLs, tags, descriptions)', value=True, min_width=300)
                skip_hash_toggle = gr.Checkbox(elem_id='skip_hash_toggle', label='One-time hash generation for externally downloaded models', value=True, min_width=300)
                do_html_gen = gr.Checkbox(elem_id='do_html_gen', label='Save an HTML file per model when updating info & tags', value=False, min_width=300)
                civarchive_scan_toggle = gr.Checkbox(elem_id='civarchive_scan_toggle', label='Also update models missing from CivitAI using CivArchive', value=False, min_width=300)

            gr.Markdown('**🔄 Update from CivitAI** — fetch metadata, tags and previews for the selected content types.')
            with gr.Row():
                save_all_tags = gr.Button(value='📝 Update info & tags', interactive=True, variant='primary')
                cancel_all_tags = gr.Button(value='✖ Cancel', interactive=False, visible=False, variant='stop')
                update_preview = gr.Button(value='🖼️ Update previews', interactive=True, variant='primary')
                cancel_update_preview = gr.Button(value='✖ Cancel', interactive=False, visible=False, variant='stop')
                sync_sha256_cache = gr.Button(value='🔄 Sync SHA256 cache', interactive=True)
            with gr.Row():
                tag_progress = gr.HTML(value='<div style="min-height: 0px;"></div>')
                preview_progress = gr.HTML(value='<div style="min-height: 0px;"></div>')
                sync_sha256_progress = gr.HTML(value='<div style="min-height: 0px;"></div>')

            gr.Markdown(
                '**🏷️ Official tags** — fetch only the model-level tags CivitAI publishes, using the '
                'model ID already cached in each sidecar. Much faster than a full "Update info & tags" '
                'scan, and it is what LoraDex trusts most when suggesting categories.'
            )
            with gr.Row():
                fetch_tags_btn = gr.Button(value='🏷️ Fetch official tags', interactive=True, variant='primary')
                cancel_fetch_tags = gr.Button(value='✖ Cancel', interactive=False, visible=False, variant='stop')
                fetch_tags_refresh = gr.Checkbox(label='Refresh tags that already exist', value=False, min_width=240)
                fetch_tags_civarchive = gr.Checkbox(label='Fall back to CivArchive for delisted models', value=True, min_width=280)
            with gr.Row():
                fetch_tags_progress = gr.HTML(value='<div style="min-height: 0px;"></div>')

            gr.Markdown('**⚙️ Organization mode** — choose how models are sorted into subfolders.')
            with gr.Row():
                org_by_base = gr.Checkbox(
                    label='Organize by base model',
                    value=lambda: getattr(opts, 'civitai_neo_auto_organize', False),
                    elem_id='civitai_org_by_base'
                )
                org_by_category = gr.Checkbox(
                    label='Organize LoRAs by category',
                    value=lambda: getattr(opts, 'civitai_neo_lora_category_sort', False),
                    elem_id='civitai_org_by_category'
                )

            gr.Markdown('**📁 Organize & validate** — sort models into subfolders and check placement.')
            with gr.Row():
                organize_models = gr.Button(value='📁 Organize into subfolders', interactive=True, variant='primary')
                cancel_organize = gr.Button(value='✖ Cancel', interactive=False, visible=False, variant='stop')
                validate_org_btn = gr.Button(value='🔍 Validate organization', interactive=True)
            with gr.Row():
                undo_organization = gr.Button(value='↶ Undo last organization', interactive=True, variant='secondary')
                fix_misplaced_btn = gr.Button(value='✅ Fix misplaced files', interactive=True, visible=False, variant='secondary')
                undo_fix_btn = gr.Button(value='↶ Undo fix', interactive=True, visible=False, variant='secondary')
            with gr.Row():
                organize_progress = gr.HTML(value='<div style="min-height: 0px;"></div>')
                validate_org_progress = gr.HTML(value='<div style="min-height: 0px;"></div>')
                undo_progress = gr.HTML(value='<div style="min-height: 0px;"></div>')
                fix_misplaced_progress = gr.HTML(value='<div style="min-height: 0px;"></div>')
                undo_fix_progress = gr.HTML(value='<div style="min-height: 0px;"></div>')

            gr.Markdown('**🗄️ Verify local metadata** — check that cached CivitAI IDs still exist and that `.api_info.json` matches; recover delisted models from CivArchive and re-fetch mismatched ones from CivitAI.')
            with gr.Row():
                verify_metadata_btn = gr.Button(value='🔍 Verify local metadata', interactive=True)
                resolve_metadata_btn = gr.Button(value='🛠️ Resolve issues', interactive=True, visible=False, variant='secondary')
            with gr.Row():
                verify_metadata_progress = gr.HTML(value='<div style="min-height: 0px;"></div>')
                resolve_metadata_progress = gr.HTML(value='<div style="min-height: 0px;"></div>')

            metadata_issues_state = gr.State(value='{}')

            # Hidden, kept so existing bindings keep their inputs/outputs intact:
            #  - selected_tags_local: organize/validate scope (Checkpoint/LORA), synced from selected_tags
            #  - *_local toggles: consumed by file_scan_inputs_local
            #  - ver_search/version_progress: "Scan for updates" now flows through Local Models
            #  - load_installed/installed_progress: legacy full scan (superseded by "Load local models")
            selected_tags_local = gr.CheckboxGroup(elem_id='selected_tags_local', choices=local_scan_choices, value=['Checkpoint', 'LORA'], visible=False)
            with gr.Row(elem_id='civitai_local_toggles', visible=False):
                overwrite_toggle_local = gr.Checkbox(elem_id='overwrite_toggle_local', value=True)
                skip_hash_toggle_local = gr.Checkbox(elem_id='skip_hash_toggle_local', value=True)
                do_html_gen_local = gr.Checkbox(elem_id='do_html_gen_local', value=False)
            with gr.Row(visible=False):
                ver_search = gr.Button(value='🔍 Scan for updates', interactive=True)
                cancel_ver_search = gr.Button(value='Cancel updates scan', interactive=False)
                version_progress = gr.HTML(value='<div style="min-height: 0px;"></div>')
            with gr.Row(visible=False):
                load_installed = gr.Button(value='📋 Load all installed models', interactive=True)
                cancel_installed = gr.Button(value='Cancel loading models', interactive=False)
                installed_progress = gr.HTML(value='<div style="min-height: 0px;"></div>')

            validate_plan_state = gr.State(value='{}')

        ## Dashboard Tab
        with gr.Tab(label='Dashboard', elem_id='dashboardTab'):
            gr.Markdown('## 📊 Model Collection Statistics', elem_id='dashboard_header')
            gr.Markdown('View disk usage statistics for your model collection organized by type.')

            with gr.Row():
                dashboard_content_types = gr.CheckboxGroup(
                    elem_id='dashboard_content_types', 
                    label='Content types to analyze:', 
                    choices=_type_choices(dashboard_scan_choices_with_all)
                )

            with gr.Row():
                dashboard_hide_empty = gr.Checkbox(
                    elem_id='dashboard_hide_empty',
                    label='Hide empty categories (0 files)',
                    value=True
                )
                dashboard_detect_orphans = gr.Checkbox(
                    elem_id='dashboard_detect_orphans',
                    label='Detect orphan files (no CivitAI metadata)',
                    value=False
                )
            
            with gr.Row():
                generate_dashboard = gr.Button(
                    value='📊 Generate Dashboard', 
                    interactive=True, 
                    visible=True, 
                    variant='primary'
                )
                refresh_dashboard = gr.Button(
                    value='🔄 Refresh', 
                    interactive=True, 
                    visible=True
                )
                export_csv_btn = gr.Button(
                    value='📥 Export CSV',
                    interactive=True,
                    visible=True
                )
                export_json_btn = gr.Button(
                    value='📥 Export JSON',
                    interactive=True,
                    visible=True
                )
            
            with gr.Row():
                dashboard_html = gr.HTML(value='''
                    <div style="padding: 60px 20px; text-align: center; background: var(--block-background-fill); border-radius: 8px; margin: 20px 0;">
                        <div style="font-size: 64px; margin-bottom: 20px; opacity: 0.6;">📊</div>
                        <h3 style="margin: 0 0 15px 0; color: var(--body-text-color); font-size: 20px;">Ready to analyze your collection</h3>
                        <p style="margin: 0 0 10px 0; color: var(--body-text-color-subdued); font-size: 15px;">
                            Select the content types you want to analyze and click <strong>Generate Dashboard</strong>.
                        </p>
                        <p style="margin: 0; color: var(--body-text-color-subdued); font-size: 14px;">
                            This will scan your model directories and show detailed disk usage statistics.
                        </p>
                    </div>
                ''')

        def format_custom_subfolders():
            separator = '␞␞'
            data = _api.safe_json_load(gl.subfolder_json) or {}
            # Filter out timestamp and non-string values
            filtered_data = {key: value for key, value in data.items()
                           if key != "created_at" and isinstance(value, str)}
            result = separator.join([f"{key}{separator}{value}" for key, value in filtered_data.items()])
            return result

        #Invisible triggers/variables
        #Yes, there is probably a much better way of passing variables/triggering functions between javascript and python

        gr.Textbox(elem_id='custom_subfolders_list', visible=False, value=format_custom_subfolders())
        model_id = gr.Textbox(visible=False)
        queue_trigger = gr.Textbox(visible=False)
        dl_url = gr.Textbox(visible=False)
        civitai_text2img_output = gr.Textbox(visible=False)
        civitai_text2img_input = gr.Textbox(elem_id='civitai_text2img_input', visible=False)
        page_slider_trigger = gr.Textbox(elem_id='page_slider_trigger', visible=False)
        selected_model_list = gr.Textbox(elem_id='selected_model_list', visible=False)
        selected_type_list = gr.Textbox(elem_id='selected_type_list', visible=False)
        html_cancel_input = gr.Textbox(elem_id='html_cancel_input', visible=False)
        queue_html_input = gr.Textbox(elem_id='queue_html_input', visible=False)
        list_html_input = gr.Textbox(elem_id='list_html_input', visible=False)
        preview_html_input = gr.Textbox(elem_id='preview_html_input', visible=False)
        create_subfolder = gr.Textbox(elem_id='create_subfolder', visible=False)
        send_to_browser = gr.Textbox(elem_id='send_to_browser', visible=False)
        arrange_dl_id = gr.Textbox(elem_id='arrange_dl_id', visible=False)
        remove_dl_id = gr.Textbox(elem_id='remove_dl_id', visible=False)
        model_select = gr.Textbox(elem_id='model_select', visible=False)
        model_sent = gr.Textbox(elem_id='model_sent', visible=False)
        type_sent = gr.Textbox(elem_id='type_sent', visible=False)
        native_badge_trigger = gr.Textbox(elem_id='native_badge_trigger', visible=False)
        native_badge_data = gr.Textbox(elem_id='native_badge_data', visible=False)
        click_first_item = gr.Textbox(visible=False)
        empty = gr.Textbox(value='', visible=False)
        download_start = gr.Textbox(visible=False)
        download_finish = gr.Textbox(visible=False)
        tag_start = gr.Textbox(visible=False)
        tag_finish = gr.Textbox(visible=False)
        preview_start = gr.Textbox(visible=False)
        preview_finish = gr.Textbox(visible=False)
        ver_start = gr.Textbox(visible=False)
        ver_finish = gr.Textbox(visible=False)
        installed_start = gr.Textbox(visible=False)
        installed_finish = gr.Textbox(visible=False)
        organize_start = gr.Textbox(visible=False)
        organize_finish = gr.Textbox(visible=False)
        delete_finish = gr.Textbox(elem_id='delete_finish', visible=False)
        export_csv_output  = gr.Textbox(elem_id='export_csv_output',  visible=False)
        export_json_output = gr.Textbox(elem_id='export_json_output', visible=False)
        current_model = gr.Textbox(visible=False)
        current_sha256 = gr.Textbox(visible=False)
        # Ambiguity chooser: receives HTML for choices and a hidden textarea to send selected index
        ambiguity_html = gr.HTML(value='', visible=False, elem_id='ambiguity_html')
        ambiguity_choice = gr.Textbox(visible=False, elem_id='ambiguity_choice')
        ambiguity_confirm = gr.Button('Confirm Ambiguity', visible=False, elem_id='ambiguity_confirm')
        # Bind confirm button to resolver
        ambiguity_confirm.click(fn=_download.resolve_ambiguity, inputs=[ambiguity_choice], outputs=[download_progress, current_model, download_finish, queue_trigger], show_progress='hidden')
        model_preview_html_input = gr.Textbox(visible=False)
        banned_creators_list_txt = gr.Textbox(elem_id='banned_creators_list', visible=False, value=_file.get_banned_creators_text())
        # Hidden: queue restore triggers (survive RunPod/browser disconnects)
        restore_queue_input     = gr.Textbox(elem_id='restore_queue_input',     visible=False)
        restore_action_trigger  = gr.Textbox(elem_id='restore_action_trigger',  visible=False)
        dismiss_restore_trigger = gr.Textbox(elem_id='dismiss_restore_trigger', visible=False)
        # Hidden: update mode triggers
        update_all_trigger        = gr.Textbox(elem_id='update_all_trigger',        visible=False)
        update_single_trigger     = gr.Textbox(elem_id='update_single_trigger',     visible=False)
        update_selected_trigger   = gr.Textbox(elem_id='update_selected_trigger',   visible=False)
        exit_update_mode_trigger  = gr.Textbox(elem_id='exit_update_mode_trigger',  visible=False)
        
        # Hidden elements for quick delete by SHA256 (from model cards)
        delete_trigger_sha256 = gr.Textbox(elem_id='sha256', visible=False)
        delete_trigger_btn = gr.Button(elem_id='delete_trigger_btn', visible=False)
        delete_trigger_finish = gr.Textbox(visible=False)
        # Hidden: controls whether card delete btn syncs with selected version
        sync_card_delete_cb = gr.Checkbox(value=sync_card_delete_enabled, visible=False)

        def ToggleDate(toggle_date):
            gl.sortNewest = toggle_date

        def select_subfolder(sub_folder):
            if sub_folder == 'None' or sub_folder == 'Only available if the selected files are of the same model type':
                newpath = gl.main_folder
            else:
                newpath = str(gl.main_folder) + sub_folder
            return gr.update(value=newpath)

        # Javascript Functions #

        list_html_input.change(fn=None, inputs=hide_installed, _js='(toggleValue) => hideInstalled(toggleValue)')
        hide_installed.input(fn=None, inputs=hide_installed, _js='(toggleValue) => hideInstalled(toggleValue)')

        # === Creator Management bindings ===
        list_html_input.change(fn=None, inputs=[banned_creators_list_txt, hide_banned_creators], _js='(bList, checked) => initBannedCreators(bList, checked)')
        hide_banned_creators.change(fn=None, inputs=[banned_creators_list_txt, hide_banned_creators], _js='(bList, checked) => refreshBannedCreators(bList, checked)')

        def get_creator_for_model(mid):
            if not mid or not gl.json_data:
                return gr.update(value='')
            try:
                mid_int = int(mid)
                for it in gl.json_data.get('items', []):
                    if int(it['id']) == mid_int:
                        cr = it.get('creator', {}) or {}
                        return gr.update(value=cr.get('username', '') or '')
            except Exception:
                pass
            return gr.update(value='')

        model_id.change(fn=get_creator_for_model, inputs=[model_id], outputs=[creator_name_txt])
        creator_name_txt.change(fn=_file._creator_button_updates, inputs=[creator_name_txt], outputs=[btn_fav, btn_ban, btn_clear, banned_creators_list_txt])
        btn_fav.click(fn=_file.add_favorite_creator, inputs=[creator_name_txt], outputs=[btn_fav, btn_ban, btn_clear, banned_creators_list_txt])
        btn_ban.click(fn=_file.ban_creator, inputs=[creator_name_txt], outputs=[btn_fav, btn_ban, btn_clear, banned_creators_list_txt])
        btn_clear.click(fn=_file.clear_creator, inputs=[creator_name_txt], outputs=[btn_fav, btn_ban, btn_clear, banned_creators_list_txt])
        banned_creators_list_txt.change(fn=None, inputs=[banned_creators_list_txt, hide_banned_creators], _js='(bList, checked) => refreshBannedCreators(bList, checked)')

        civitai_text2img_output.change(fn=None, inputs=civitai_text2img_output, _js='(genInfo) => genInfo_to_txt2img(genInfo)')

        select_all.click(fn=None, _js='() => selectAllModels()')

        list_models.select(fn=None, inputs=list_models, _js='(list_models) => select_model(list_models)')

        preview_html_input.change(fn=None, _js='() => adjustFilterBoxAndButtons()')
        preview_html_input.change(fn=None, _js='() => initDescriptionToggle()')

        page_slider.release(fn=None, _js='() => pressRefresh()')

        # Post-download card updates: skip pressRefresh() fallback to avoid
        # expensive full-page API re-fetch (e.g. 100 items) when a single card
        # is missing from the DOM after download/delete/queue events.
        card_updates = [queue_trigger, download_finish, delete_finish]
        for func in card_updates:
            func.change(fn=None, inputs=current_model, _js='(modelName) => updateCard(modelName, false)')

        # Ensure realtime card status updates also fire when current_model itself changes.
        # Skip pressRefresh() fallback — current_model changes after download/delete/ambiguity
        # resolution, and we must not trigger expensive full-page API re-fetches.
        current_model.change(fn=None, inputs=current_model, _js='(modelName) => updateCard(modelName, false)')

        list_html_input.change(fn=None, inputs=size_slider, _js='(size) => updateCardSize(size, size * 1.5)')
        size_slider.change(fn=None, inputs=size_slider, _js='(size) => updateCardSize(size, size * 1.5)')

        model_preview_html_input.change(fn=None, inputs=model_preview_html_input, _js='(html_input) => inputHTMLPreviewContent(html_input)')

        queue_html_input.change(fn=None, _js='() => setSortable()')

        click_first_item.change(fn=None, _js='() => clickFirstFigureInColumn()')

        # Filter button Functions #

        queue_html_input.change(fn=HTMLChange, inputs=[queue_html_input], outputs=download_manager_html)
        list_html_input.change(fn=HTMLChange, inputs=[list_html_input], outputs=list_html)
        preview_html_input.change(fn=HTMLChange, inputs=[preview_html_input], outputs=preview_html)

        remove_dl_id.change(
            fn=_download.remove_from_queue,
            inputs=[remove_dl_id]
        )

        arrange_dl_id.change(
            fn=_download.arrange_queue,
            inputs=[arrange_dl_id]
        )

        html_cancel_input.change(
            fn=_download.download_cancel
        )

        html_cancel_input.change(fn=None, _js='() => cancelCurrentDl()')

        save_settings.click(
            fn=saveSettings,
            inputs=[
                use_search_term,
                content_type,
                period_type,
                sort_type,
                base_filter,
                create_json,
                only_liked,
                hide_installed,
                show_nsfw,
                exact_search,
                size_slider,
                tile_count_slider,
                source,
                deleted_from_civitai
            ]
        )

        source.change(
            fn=update_deleted_from_civitai_filter,
            inputs=[source],
            outputs=[deleted_from_civitai],
        )

        toggle_date.input(
            fn=ToggleDate,
            inputs=[toggle_date]
        )

        # Model Button Functions #

        civitai_text2img_input.change(fn=txt2img_output,inputs=civitai_text2img_input,outputs=civitai_text2img_output)

        list_html_input.change(fn=all_visible, inputs=list_html_input, outputs=select_all)

        def _version_checklist_update(model_string, displayed, choices, base_filter=None):
            """Build the version checklist for the model shown in the panel."""
            hidden = gr.update(choices=[], value=[], visible=False)
            if not model_string or not choices or not isinstance(gl.json_data, dict):
                return hidden
            _, mid = _api.extract_model_info(re.sub(r'\.\d{3}$', '', str(model_string)))
            item = next((it for it in gl.json_data.get('items', [])
                         if _api.model_id_matches(it.get('id'), mid)), None)
            if not item:
                return hidden
            versions = item.get('modelVersions', [])
            labels, default, label = _api.build_version_checklist(versions, choices, displayed, base_filter)
            if len(labels) < 2:
                return hidden
            remembered = gl.panel_extra_selections.get(str(mid))
            if remembered:
                wanted = {str(v) for v in remembered}
                value = [lbl for lbl in labels
                         if str(next(iter(_api.version_ids_for_display_names(versions, [lbl])), '')) in wanted]
            else:
                value = default
            return gr.update(choices=labels, value=value, label=label, visible=True)

        def _remember_version_extras(model_string, labels):
            """Keep the ticked versions per model so Download all selected honors them."""
            if not model_string or not isinstance(gl.json_data, dict):
                return gr.update()
            _, mid = _api.extract_model_info(re.sub(r'\.\d{3}$', '', str(model_string)))
            item = next((it for it in gl.json_data.get('items', [])
                         if _api.model_id_matches(it.get('id'), mid)), None)
            ids = _api.downloadable_version_ids((item or {}).get('modelVersions', []), labels)
            if ids:
                gl.panel_extra_selections[str(mid)] = ids
                # The panel hides Download while the shown version is installed; a
                # tick on another version must still be downloadable from here.
                return gr.update(visible=True, interactive=True)
            gl.panel_extra_selections.pop(str(mid), None)
            return gr.update()

        def update_models_dropdown(input, base_filter=None):
            # If there is no loaded model data, reset all UI elements and show a message
            if not gl.json_data:
                return (
                    gr.update(value=None, choices=[], interactive=False),  # Model list dropdown
                    gr.update(value=None, choices=[], interactive=False),  # Version list dropdown
                    gr.update(value=None),                                  # Preview HTML
                    gr.update(value=None, interactive=False),               # Trained tags textbox
                    gr.update(value=None, interactive=False),               # Base model textbox
                    gr.update(value=None, interactive=False),               # Model filename textbox
                    gr.update(value=None, interactive=False),               # Install path textbox
                    gr.update(value=None, choices=[], interactive=False),  # Subfolder dropdown
                    gr.update(interactive=False),                            # Download model button
                    gr.update(interactive=False),                            # Save image button
                    gr.update(interactive=False, visible=False),             # Delete model button
                    gr.update(value=None, choices=[], interactive=False),  # File list dropdown
                    gr.update(value=None),                                  # Download URL textbox
                    gr.update(value=None),                                  # Model ID textbox
                    gr.update(value=None),                                  # Current SHA256 textbox
                    gr.update(interactive=False),                            # Save model info button
                    gr.update(
                        value='<div style="font-size: 24px; text-align: center; margin: 50px;">Click the search icon to load models.<br>Use the filter icon to filter results.</div>'
                    ),  # Model list HTML message
                    gr.update(choices=[], value=[], visible=False),          # Also-download checklist
                    [],                                                       # Version choices state
                )

            model_string = re.sub(r'\.\d{3}$', '', input)
            model_name, model_id = _api.extract_model_info(model_string)
            model_versions = _api.update_model_versions(model_id, base_filter=base_filter)

            # Get detailed model info for the selected version
            (
                html,
                tags,
                base_model,
                download_button,
                save_images_button,
                delete_button,
                file_list,
                model_filename,
                download_url,
                model_id_value,
                current_sha256,
                install_path,
                sub_folder
            ) = _api.update_model_info(model_string, model_versions.get('value'))

            # Return all UI updates in the expected order
            return (
                gr.update(value=model_string, interactive=True), # Model dropdown
                model_versions,                                           # Version dropdown
                html,                                                     # Preview HTML
                tags,                                                     # Trained tags
                base_model,                                               # Base model
                model_filename,                                           # Model filename
                install_path,                                             # Install path
                sub_folder,                                               # Sub folder
                download_button,                                          # Download button
                save_images_button,                                       # Save images button
                delete_button,                                            # Delete button
                file_list,                                                # File list
                download_url,                                             # Download URL
                model_id_value,                                           # Model ID
                current_sha256,                                           # Current SHA256
                gr.update(interactive=True),                       # Save model info button
                gr.update(),                                      # Model list HTML
                _version_checklist_update(model_string, model_versions.get('value'),
                                          model_versions.get('choices'), base_filter),
                list(model_versions.get('choices') or []),        # Version choices state
            )

        model_select.change(
            fn=update_models_dropdown,
            inputs=[model_select, base_filter],
            outputs=[
                list_models,
                list_versions,
                preview_html,
                trained_tags,
                base_model,
                model_filename,
                install_path,
                sub_folder,
                download_model,
                save_images,
                delete_model,
                file_list,
                dl_url,
                model_id,
                current_sha256,
                save_info,
                list_html_input,
                version_checklist,
                version_choices_state
            ]
        )

        # ── Local Models Browser bindings ──
        _local_empty = (
            gr.update(value=None),                                   # local_preview_html
            gr.update(value=None, choices=[], interactive=False),  # local_version
            gr.update(value=''),                                    # local_base_model
            gr.update(value=''),                                    # local_filename
            gr.update(value=None, choices=[], interactive=False),  # local_file_list
            gr.update(value=''),                                    # local_sha256
            gr.update(value=''),                                    # local_model_id
            gr.update(value='', interactive=False),                 # local_new_name
            gr.update(interactive=False),                           # local_rename_btn
            gr.update(interactive=False),                           # local_delete_btn
            gr.update(interactive=False),                           # local_update_btn
            gr.update(value=None, interactive=False),               # local_trained_tags
            gr.update(interactive=False, visible=False),            # local_send_tags_btn
            gr.update(value=''),                                    # local_model_string
            gr.update(interactive=False),                           # local_download_version_btn
        )

        def _build_local_panel(model_string, model_version=None, set_version=True, force_disk_scan=False):
            """Build the Local detail-panel updates for a model/version.
            Reuses _api.update_model_info and routes its outputs to local_* components.
            Resolves against gl.local_json_data (json_input) so the panel keeps working
            no matter what the Browser tab loaded meanwhile.
            set_version=False keeps the version dropdown as-is (used on version switch).
            force_disk_scan=True ignores the cached _local_paths stamp and walks the
            content-type tree fresh — used after an update download so the panel reflects
            the version actually on disk now (the stamp points at the pre-update file)."""
            if not model_string or not gl.local_json_data:
                return _local_empty

            model_name, model_id = _api.extract_model_info(model_string)
            # Installed file path(s) for this model, stamped by render_local_browser.
            # Lets update_model_versions detect the installed version from these 1-3
            # files instead of walking the whole content-type tree on every click.
            # Falls back to the full walk (None) when an item predates the stamp.
            _panel_items = gl.local_json_data.get('items', []) if isinstance(gl.local_json_data, dict) else []
            _panel_item = next((it for it in _panel_items if str(it.get('id')) == str(model_id)), None)
            _installed_paths = (_panel_item.get('_local_paths') or []) if _panel_item else []
            if force_disk_scan:
                _installed_paths = []  # force the full walk below (stamp is stale post-update)
            model_versions = _api.update_model_versions(
                model_id, json_input=gl.local_json_data,
                installed_file_paths=_installed_paths or None)
            chosen = model_version or (model_versions.get('value') if model_versions else None)
            info = _api.update_model_info(model_string, chosen, json_input=gl.local_json_data, prefer_cached_images=True)
            (html, tags_u, base_model_u, _dl, _img, _del, _flist,
             model_filename_u, _url, model_id_u, current_sha256_u, _ip, _sf) = info

            # "Download selected version" only makes sense for a version that is NOT the
            # one installed (the dropdown marks installed versions with '[Installed]'),
            # or for a file of that version that is not on disk yet: one version can ship
            # several files (two training epochs, fp16 and fp8...).
            is_installed_ver = '[Installed]' in str(chosen or '')
            selected_file_on_disk = is_installed_ver
            _stamp_paths = (_panel_item.get('_local_paths') or []) if _panel_item else []
            _ver_name = _api.strip_version_suffixes(chosen) if chosen else None
            _ver = next((v for v in (_panel_item or {}).get('modelVersions', [])
                         if v.get('name') == _ver_name), None)
            _choices = _flist.get('choices') if isinstance(_flist, dict) else None
            if is_installed_ver and _ver and _stamp_paths and _choices:
                _files = _ver.get('files') or []
                _on_disk = _api.installed_version_files(_files, _stamp_paths)
                if _on_disk:
                    _shown = _api.find_file_by_label(_files, _flist.get('value'))
                    if not any(_shown is f for f in _on_disk):
                        # Start the File dropdown on the installed file, not the primary one.
                        _inst = _on_disk[0]
                        _labels = _api.file_choice_labels(_files)
                        _idx = next(i for i, f in enumerate(_files) if f is _inst)
                        _flist = gr.update(choices=_choices, value=_labels[_idx], interactive=True)
                        model_filename_u = gr.update(value=_api.cleaned_name(_inst.get('name')), interactive=True)
                        current_sha256_u = gr.update(
                            value=_api.normalize_sha256((_inst.get('hashes') or {}).get('SHA256')))

            fname = model_filename_u.get('value') if isinstance(model_filename_u, dict) else None
            base_name = os.path.splitext(fname)[0] if fname else (model_name or '')

            tags_val = tags_u.get('value') if isinstance(tags_u, dict) else None
            has_tags = bool(tags_val and str(tags_val).strip())

            try:
                is_local_only = int(model_id) < 0
            except (TypeError, ValueError):
                is_local_only = False

            # Partial items (recovered via /model-versions/by-hash because the /models
            # endpoint 500s on them) only carry the installed version — "Update to latest"
            # would re-download that same version (and delete the file first in Replace
            # mode), so updating must stay disabled for them.
            _items = gl.local_json_data.get('items', []) if isinstance(gl.local_json_data, dict) else []
            _item = next((it for it in _items if str(it.get('id')) == str(model_id)), None)
            is_partial = bool(_item and _item.get('partial'))

            version_out = (model_versions if model_versions else gr.update()) if set_version else gr.update()

            return (
                html,                                                   # local_preview_html
                version_out,                                            # local_version
                base_model_u,                                           # local_base_model
                model_filename_u,                                       # local_filename
                _flist,                                                 # local_file_list
                current_sha256_u,                                       # local_sha256
                model_id_u,                                             # local_model_id
                gr.update(value=base_name, interactive=True),           # local_new_name
                gr.update(interactive=True),                            # local_rename_btn
                gr.update(interactive=True),                            # local_delete_btn
                gr.update(interactive=not is_local_only and not is_partial),  # local_update_btn (CivitAI, full data only)
                tags_u,                                                 # local_trained_tags
                gr.update(interactive=has_tags, visible=has_tags),      # local_send_tags_btn
                gr.update(value=model_string),                          # local_model_string
                gr.update(interactive=not is_local_only and not is_partial and not selected_file_on_disk),  # local_download_version_btn
            )

        def update_local_model_info(input):
            """Card click → populate the detail panel (and set the version dropdown)."""
            if not input:
                return _local_empty
            model_string = re.sub(r'\.\d{3}$', '', input)
            return _build_local_panel(model_string, None, set_version=True)

        def update_local_version(model_string, model_version):
            """Version dropdown change → refresh the panel for the chosen version
            (keeps the dropdown selection intact)."""
            return _build_local_panel(model_string, model_version, set_version=False)

        def update_local_file_info(model_string, model_version, file_label):
            """File dropdown change → update filename/SHA256/model_id for the selected file,
            and offer "Download selected version" when that file is not on disk (another
            file of the installed version, e.g. a second training epoch)."""
            if not model_string or not model_version or not file_label:
                return (
                    gr.update(value=None),
                    gr.update(value=None),
                    gr.update(value=None),
                    gr.update(),
                )
            info = _api.update_file_info(
                model_string,
                model_version,
                file_label,
                json_input=gl.local_json_data
            )
            filename_update, _, model_id_update, sha256_update = info[:4]
            delete_update = info[5] if len(info) > 5 else {}
            file_on_disk = bool(isinstance(delete_update, dict) and delete_update.get('interactive'))
            _, model_id = _api.extract_model_info(model_string)
            items = gl.local_json_data.get('items', []) if isinstance(gl.local_json_data, dict) else []
            item = next((it for it in items if str(it.get('id')) == str(model_id)), None)
            try:
                is_local_only = int(model_id) < 0
            except (TypeError, ValueError):
                is_local_only = False
            can_download = (item is not None and not is_local_only and not item.get('partial')
                            and not file_on_disk)
            return (
                filename_update,  # local_filename
                sha256_update,    # local_sha256
                model_id_update,  # local_model_id
                gr.update(interactive=can_download),  # local_download_version_btn
            )

        def trigger_local_update(model_id_value, installed_sha=''):
            """Funnel a local model into the existing single-update pipeline.

            "Update to latest" must KEEP the installed baseModel family (e.g. a model
            page hosting both Illustrious and Pony versions). We anchor on the installed
            file's SHA256 to find its baseModel, then force the newest version sharing
            that baseModel (versions are ordered newest-first). This bypasses the looser
            auto-resolution so the update can never jump to a different family.
            Falls back to '||[]' (auto-resolve, which is family-safe in update flows)
            only if the installed version/baseModel can't be resolved here."""
            if not model_id_value:
                return gr.update()
            target_id = None
            items = gl.local_json_data.get('items', []) if isinstance(gl.local_json_data, dict) else []
            item = next((it for it in items if str(it.get('id')) == str(model_id_value)), None)
            versions = item.get('modelVersions', []) if item else []
            sha = (installed_sha or '').upper().strip()
            if versions and sha:
                inst_base = None
                for ver in versions:
                    if any((f.get('hashes', {}).get('SHA256') or '').upper() == sha
                           for f in ver.get('files', [])):
                        inst_base = (ver.get('baseModel') or '').strip()
                        break
                if inst_base:
                    # versions[0] = newest overall → first match = newest of this baseModel
                    for ver in versions:
                        if (ver.get('baseModel') or '').strip() == inst_base and ver.get('id') is not None:
                            target_id = ver['id']
                            break
            if target_id is not None:
                return gr.update(value=f"{model_id_value}||[{target_id}]")
            return gr.update(value=f"{model_id_value}||[]")

        def trigger_local_version_download(model_id_value, version_display, file_label, file_name=''):
            """Funnel 'download the version chosen in the dropdown' into the single-update
            pipeline as model_id||[version_id]||file_label[|file_name]. The 'When updating:'
            radio decides whether the installed version is replaced or kept alongside (same
            as Update to latest). file_name is the editable Model filename box, so versions
            that share one filename can be saved side by side under different names."""
            if not model_id_value or not version_display:
                return gr.update()
            vname = _api.strip_version_suffixes(version_display)
            items = gl.local_json_data.get('items', []) if isinstance(gl.local_json_data, dict) else []
            item = next((it for it in items if str(it.get('id')) == str(model_id_value)), None)
            ver = next((v for v in (item.get('modelVersions', []) if item else [])
                        if (v.get('name') or '').strip() == vname), None)
            if not ver or ver.get('id') is None:
                debug_print(f"Download selected version: could not resolve '{version_display}' for model {model_id_value}")
                return gr.update()
            file_label = (file_label or '').strip()
            file_name = (file_name or '').strip().replace('|', '')
            if file_name:
                return gr.update(value=f"{model_id_value}||[{ver['id']}]|{file_label}|{file_name}")
            if file_label:
                return gr.update(value=f"{model_id_value}||[{ver['id']}]||{file_label}")
            return gr.update(value=f"{model_id_value}||[{ver['id']}]")

        def refresh_local_after_download(model_string):
            """After a download finishes, re-render the open Local detail panel so the
            version dropdown's [Installed] marker, the Update button and the
            Download-version button reflect the version now on disk (mirrors how the
            Browser refreshes list_versions on download_finish). force_disk_scan=True
            because the cached _local_paths stamp still points at the pre-update file.
            No-op when no Local model is open (e.g. a Browser-tab download)."""
            print(f"[local refresh] download_finish → model_string={model_string!r}")
            if not model_string:
                return tuple(gr.update() for _ in local_detail_outputs)
            return _build_local_panel(model_string, None, set_version=True, force_disk_scan=True)

        local_detail_outputs = [
            local_preview_html, local_version, local_base_model, local_filename, local_file_list,
            local_sha256, local_model_id, local_new_name,
            local_rename_btn, local_delete_btn, local_update_btn,
            local_trained_tags, local_send_tags_btn, local_model_string,
            local_download_version_btn
        ]
        local_render_inputs = [
            local_content_type, local_base_filter, local_use_search,
            local_search, local_tile_count, local_nsfw, local_sort
        ]

        # The Organization tab's "Content types to scan" (selected_tags) is the single visible
        # scan filter; mirror it into the hidden selected_tags_local (organize/validate only act
        # on Checkpoint/LORA folders) so both halves respect the same selection.
        def _sync_scan_scope(types):
            types = types or []
            if 'All' in types:
                local = ['Checkpoint', 'LORA']
            else:
                local = [t for t in types if t in ('Checkpoint', 'LORA')] or ['Checkpoint', 'LORA']
            return gr.update(value=local)

        selected_tags.change(
            fn=_sync_scan_scope,
            inputs=[selected_tags],
            outputs=[selected_tags_local]
        )

        # User-initiated loads render straight into the VISIBLE grid so Gradio shows
        # its loading spinner over it; .then re-applies the tile size.
        # Invalidate any stale scan-derived update set before a fresh Local load/filter,
        # so Local updates/retention resolve from current local_json_data / on-disk state.
        local_load_btn.click(
            fn=_file.reset_update_items
        ).then(
            fn=_file.render_local_browser,
            inputs=local_render_inputs,
            outputs=[local_list_html],
            show_progress='full'
        ).then(fn=None, inputs=local_size_slider, _js='(size) => updateCardSize(size, size * 1.5)'
        ).then(fn=None, _js='() => filterLocalOutdated()')
        local_search.submit(
            fn=_file.reset_update_items
        ).then(
            fn=_file.render_local_browser,
            inputs=local_render_inputs,
            outputs=[local_list_html],
            show_progress='full'
        ).then(fn=None, inputs=local_size_slider, _js='(size) => updateCardSize(size, size * 1.5)'
        ).then(fn=None, _js='() => filterLocalOutdated()')
        # "Only models with updates" is a pure client-side view filter over the already-loaded
        # cards (no re-scan): show only cards the grid already marked civmodelcardoutdated.
        local_only_updates.change(fn=None, _js='() => filterLocalOutdated()')

        # "Sort by:" re-orders the already-loaded grid in place (no folder re-scan / API
        # call) by reusing the cached gl.local_json_data; then re-applies tile size + the
        # outdated view filter. If nothing is loaded yet it's a no-op.
        local_sort.change(
            fn=_file.resort_local_browser,
            inputs=[local_sort],
            outputs=[local_list_html],
            show_progress='hidden'
        ).then(fn=None, inputs=local_size_slider, _js='(size) => updateCardSize(size, size * 1.5)'
        ).then(fn=None, _js='() => filterLocalOutdated()')

        # Pagination: "Per page" dropdown resets to page 1; the Prev/Next buttons in the
        # grid's pagination bar write #local_page_trigger via localGoToPage(n).
        local_page_size.change(
            fn=_file.change_local_page_size,
            inputs=[local_page_size],
            outputs=[local_list_html],
            show_progress='hidden'
        ).then(fn=None, inputs=local_size_slider, _js='(size) => updateCardSize(size, size * 1.5)'
        ).then(fn=None, _js='() => filterLocalOutdated()')

        local_page_trigger.change(
            fn=_file.render_local_page,
            inputs=[local_page_trigger],
            outputs=[local_list_html],
            show_progress='hidden'
        ).then(fn=None, inputs=local_size_slider, _js='(size) => updateCardSize(size, size * 1.5)'
        ).then(fn=None, _js='() => filterLocalOutdated()')

        # Action-triggered refreshes still flow through the hidden input → visible grid,
        # then size the tiles (mirrors the Browser list_html_input pattern).
        local_list_html_input.change(fn=HTMLChange, inputs=[local_list_html_input], outputs=local_list_html)
        local_list_html_input.change(fn=None, inputs=local_size_slider, _js='(size) => updateCardSize(size, size * 1.5)')
        local_list_html_input.change(fn=None, _js='() => filterLocalOutdated()')
        local_size_slider.change(fn=None, inputs=local_size_slider, _js='(size) => updateCardSize(size, size * 1.5)')

        # Card click → detail panel. show_progress='hidden' so Gradio doesn't briefly reveal
        # the visible=False outputs (e.g. "Add to prompt") just to show a loading spinner.
        local_model_select.change(
            fn=update_local_model_info,
            inputs=[local_model_select],
            outputs=local_detail_outputs,
            show_progress='hidden'
        )

        # Version dropdown change → refresh panel for the chosen version
        local_version.select(
            fn=update_local_version,
            inputs=[local_model_string, local_version],
            outputs=local_detail_outputs,
            show_progress='hidden'
        )

        # File dropdown change → update filename/SHA256 for the selected file
        local_file_list.input(
            fn=update_local_file_info,
            inputs=[local_model_string, local_version, local_file_list],
            outputs=[local_filename, local_sha256, local_model_id, local_download_version_btn],
            show_progress='hidden'
        )

        # Rename → refresh grid (spinner over the grid during the re-scan)
        local_rename_btn.click(
            fn=_file.rename_installed_model,
            inputs=[local_sha256, local_new_name, local_rename_finish],
            outputs=[local_rename_finish]
        ).then(
            fn=_file.render_local_browser,
            inputs=local_render_inputs,
            outputs=[local_list_html],
            show_progress='full'
        ).then(fn=None, inputs=local_size_slider, _js='(size) => updateCardSize(size, size * 1.5)')

        # Delete (with confirm) → refresh grid (spinner over the grid during the re-scan)
        local_delete_btn.click(
            fn=_file.delete_installed_by_sha256,
            inputs=[local_sha256, local_delete_finish, local_model_id, local_filename],
            outputs=[local_delete_finish],
            _js="(s, f, mid, fn) => { if (!confirm('Delete this model and all its files?')) throw new Error('cancelled'); return [s, f, mid, fn]; }"
        ).then(
            fn=_file.render_local_browser,
            inputs=local_render_inputs,
            outputs=[local_list_html],
            show_progress='full'
        ).then(fn=None, inputs=local_size_slider, _js='(size) => updateCardSize(size, size * 1.5)')

        # Update → reuse the existing single-update pipeline via update_single_trigger
        # (per-item dl_origin still drives the bar once the queue renders; the _js below
        # only sets the ORIGIN CLASS eagerly on click, closing the race where a just-finished
        # Browser download leaves body.civ-dl-origin-browser set and the Local bar would
        # otherwise flash in the Browser tab until the queue HTML re-renders)
        local_update_btn.click(
            fn=trigger_local_update,
            inputs=[local_model_id, local_sha256],
            outputs=[update_single_trigger],
            _js="(mid, sha) => { setCivDownloadOrigin('local'); return [mid, sha]; }"
        )

        # Download the version chosen in the dropdown → same pipeline, with the version id
        # forced (model_id||[version_id]||file_label); honors the 'When updating:' replace/keep radio.
        local_download_version_btn.click(
            fn=trigger_local_version_download,
            inputs=[local_model_id, local_version, local_file_list, local_filename],
            outputs=[update_single_trigger],
            _js="(mid, ver, files, fname) => { setCivDownloadOrigin('local'); return [mid, ver, files, fname]; }"
        )

        # Batch update of checked (outdated) cards → reuses the update_selected pipeline
        local_update_selected_btn.click(fn=None, _js='() => updateSelectedLocalModels()')

        # Clear results (keep the filter inputs) → reset the grid + the whole detail panel
        _local_grid_placeholder = '<div style="font-size: 24px; text-align: center; margin: 50px;">Click "Load local models" to list your installed models.</div>'
        local_clear_btn.click(
            fn=lambda: (gr.update(value=_local_grid_placeholder),) + _local_empty,
            inputs=[],
            outputs=[local_list_html] + local_detail_outputs,
            show_progress='hidden'
        )

        # Trained tags → txt2img prompt (reuses the Browser's sendTagsToPrompt)
        local_send_tags_btn.click(fn=None, inputs=[local_trained_tags], _js='(tags) => sendTagsToPrompt(tags)')

        # ── LoraDex bindings ──
        loradex_filter_inputs = [
            loradex_base_filter, loradex_cat_filter, loradex_pending_only,
            loradex_search, loradex_page_size, loradex_suggested_only, loradex_sort,
        ]
        loradex_load_btn.click(
            fn=_file.render_lora_dex_page,
            inputs=loradex_filter_inputs,
            outputs=[loradex_html, loradex_cat_filter],
            show_progress='full'
        )
        loradex_search.submit(
            fn=_file.render_lora_dex_page,
            inputs=loradex_filter_inputs,
            outputs=[loradex_html, loradex_cat_filter],
            show_progress='full'
        )
        loradex_page_size.change(
            fn=_file.change_lora_dex_page_size,
            inputs=[loradex_page_size],
            outputs=[loradex_html],
            show_progress='hidden'
        )
        loradex_page_trigger.change(
            fn=_file.render_lora_dex_page_trigger,
            inputs=[loradex_page_trigger],
            outputs=[loradex_html],
            show_progress='hidden'
        )
        loradex_command_state.change(
            fn=_file.handle_lora_dex_command,
            inputs=[loradex_command_state],
            outputs=[loradex_status, loradex_html],
            show_progress='hidden'
        ).then(
            fn=None,
            _js='() => { requestNativeBadgeData(); }'
        )
        loradex_apply_all_btn.click(fn=None, _js='() => loradexApplyAll()')
        loradex_reset_all_btn.click(fn=None, _js='() => loradexResetAll()')

        # Same fetch as the Organization tab, scoped to LoRAs and leaving
        # existing tags alone. Reloading afterwards is what makes the freshly
        # fetched tags actually change the suggestions on screen.
        loradex_fetch_tags_btn.click(
            fn=_file.fetch_official_tags,
            inputs=[loradex_tag_scope, loradex_tag_refresh, loradex_tag_civarchive],
            outputs=[loradex_status, loradex_cancel_fetch_tags],
            show_progress='full'
        ).then(
            fn=_file.render_lora_dex_page,
            inputs=loradex_filter_inputs,
            outputs=[loradex_html, loradex_cat_filter],
            show_progress='full'
        ).then(
            fn=None,
            _js='() => { requestNativeBadgeData(); }'
        )
        loradex_cancel_fetch_tags.click(fn=_file.cancel_tag_fetch)

        # "Apply on ALL pages" is two-stage: the first click only reports how
        # many files it would write to and reveals the confirm button, matching
        # the Organization tab's verify → fix flow.
        loradex_apply_everywhere_btn.click(
            fn=_file.preview_all_lora_dex_suggestions,
            outputs=[loradex_status, loradex_confirm_everywhere_btn],
            show_progress='hidden'
        )
        loradex_confirm_everywhere_btn.click(
            fn=_file.apply_all_lora_dex_suggestions,
            outputs=[loradex_status, loradex_html, loradex_confirm_everywhere_btn],
            show_progress='full'
        ).then(
            fn=None,
            _js='() => { requestNativeBadgeData(); }'
        )

        model_sent.change(
            fn=_file.model_from_sent,
            inputs=[model_sent, type_sent],
            outputs=[model_preview_html_input]
        )

        native_badge_trigger.change(
            fn=_file.get_native_card_badge_json,
            inputs=[native_badge_trigger],
            outputs=[native_badge_data],
            show_progress='hidden'
        )

        send_to_browser.change(
            fn=_file.send_to_browser,
            inputs=[send_to_browser, type_sent, click_first_item],
            outputs=[list_html_input, get_prev_page, get_next_page, page_slider, click_first_item]
        )

        sub_folder.select(
            fn=select_subfolder,
            inputs=[sub_folder],
            outputs=[install_path]
        )

        subfolder_selected.select(
            fn=select_subfolder,
            inputs=[subfolder_selected],
            outputs=[install_path]
        )

        list_versions.select(
            fn=_api.update_model_info,
            inputs=[
                list_models,
                list_versions
            ],
            outputs=[
                preview_html_input,
                trained_tags,
                base_model,
                download_model,
                save_images,
                delete_model,
                file_list,
                model_filename,
                dl_url,
                model_id,
                current_sha256,
                install_path,
                sub_folder
            ]
        )

        list_versions.select(
            fn=_version_checklist_update,
            inputs=[list_models, list_versions, version_choices_state, base_filter],
            outputs=[version_checklist],
            show_progress='hidden'
        )

        version_checklist.input(
            fn=_remember_version_extras,
            inputs=[list_models, version_checklist],
            outputs=[download_model],
            show_progress='hidden'
        )

        trained_tags.change(
            fn=lambda v: gr.update(interactive=bool(v and v.strip())),
            inputs=[trained_tags],
            outputs=[send_tags_btn]
        )

        send_tags_btn.click(
            fn=None,
            inputs=[trained_tags],
            _js='(tags) => sendTagsToPrompt(tags)'
        )

        # Sync card delete button visibility with selected version (if setting enabled)
        list_versions.select(
            fn=None,
            inputs=[list_versions, sync_card_delete_cb],
            _js='(ver, enabled) => syncCardDeleteBtnOnCard(ver, enabled)'
        )

        file_list.input(
            fn=_api.update_file_info,
            inputs=[
                list_models,
                list_versions,
                file_list
            ],
            outputs=[
                model_filename,
                dl_url,
                model_id,
                current_sha256,
                download_model,
                delete_model,
                install_path,
                sub_folder
            ]
        )

        # Download/Save Model Button Functions #

        selected_model_list.change(
            fn=show_multi_buttons,
            inputs=[selected_model_list, selected_type_list, list_versions],
            outputs=[
                download_selected,
                download_model,
                delete_model,
                save_info,
                save_images,
                subfolder_selected
            ]
        )

        download_model.click(
            fn=_download.download_with_extras,
            inputs=[
                download_start,
                dl_url,
                model_filename,
                install_path,
                list_models,
                list_versions,
                current_sha256,
                model_id,
                create_json,
                download_manager_html,
                version_checklist,
                base_filter
            ],
            outputs=[
                download_model,
                cancel_model,
                cancel_all_model,
                download_start,
                download_progress,
                download_manager_html
            ],
            show_progress='hidden'
        )

        def _selected_to_queue_filtered(model_list, subfolder, dl_start, create_json_v, html, base_filter_v):
            # Pass the active Browser base-model filter so a bulk download picks the
            # newest version MATCHING the filter (not the global-newest, which may be
            # a base the user didn't select, e.g. Anima/Chroma).
            # Version-checklist ticks made in the panel travel with the batch; queued
            # models drop out of the memory.
            extras = dict(gl.panel_extra_selections)
            result = _download.selected_to_queue(
                model_list, subfolder, dl_start, create_json_v, html, base_filter=base_filter_v,
                extra_version_ids=extras)
            try:
                for entry in json.loads(model_list or '[]'):
                    _, mid = _api.extract_model_info(entry)
                    gl.panel_extra_selections.pop(str(mid), None)
            except Exception:
                pass
            return result

        download_selected.click(
            fn=_selected_to_queue_filtered,
            inputs=[
                selected_model_list,
                subfolder_selected,
                download_start,
                create_json,
                download_manager_html,
                base_filter
            ],
            outputs=[
                download_model,
                cancel_model,
                cancel_all_model,
                download_start,
                download_progress,
                download_manager_html
            ],
            _js=(
                '(models, folder, start, saveJson, html, bases) => '
                'prepareSelectedBrowserDownload(models, folder, start, saveJson, html, bases)'
            ),
            show_progress='hidden'
        )

        # Clear results (keep the filter inputs) → reset grid, preview and the model/version/file
        # dropdowns so no stale selection survives the clear.
        _browser_grid_placeholder = '<div style="font-size: 24px; text-align: center; margin: 50px;">Click the search icon to load models.<br>Use the filter icon to filter results.</div>'
        clear_results.click(
            fn=lambda: (
                gr.update(value=_browser_grid_placeholder),
                gr.update(value=''),
                gr.update(choices=[], value=None, interactive=False),
                gr.update(choices=[], value=None, interactive=False),
                gr.update(choices=[], value=None, interactive=False),
            ),
            inputs=[],
            outputs=[list_html, preview_html, list_models, list_versions, file_list],
            show_progress='hidden'
        ).then(fn=None, _js='() => clearModelSelection("browser")')

        for component in [download_start, queue_trigger]:
            component.change(fn=None, _js='() => setDownloadProgressBar()')
            component.change(fn=None, _js='() => setLocalDownloadProgressBar()')
            component.change(
                fn=_download.download_create_thread,
                inputs=[download_finish, queue_trigger],
                outputs=[
                    download_progress,
                    current_model,
                    download_finish,
                    queue_trigger
                ]
            )

        _download_finish_event = download_finish.change(
            fn=_download.download_finish,
            inputs=[
                model_filename,
                list_versions,
                model_id
            ],
            outputs=[
                download_model,
                cancel_model,
                cancel_all_model,
                delete_model,
                download_progress,
                list_versions,
                version_choices_state
            ],
            show_progress='hidden'
        )
        _download_finish_event.then(
            fn=_version_checklist_update,
            inputs=[list_models, list_versions, version_choices_state, base_filter],
            outputs=[version_checklist],
            show_progress='hidden'
        )

        cancel_model.click(_download.download_cancel)
        cancel_all_model.click(_download.download_cancel_all)

        cancel_model.click(fn=None, _js='() => cancelCurrentDl()')
        cancel_all_model.click(fn=None, _js='() => cancelAllDl()')

        # === Queue Restore bindings ===
        restore_queue_input.change(
            fn=None, inputs=[restore_queue_input],
            _js='(json) => initRestoreBanner(json)'
        )
        restore_action_trigger.change(
            fn=_download.restore_interrupted_to_queue,
            inputs=[download_manager_html],
            outputs=[download_model, cancel_model, cancel_all_model,
                     download_start, download_progress, download_manager_html],
            show_progress='hidden'
        )
        dismiss_restore_trigger.change(fn=_download.dismiss_interrupted_downloads)

        delete_model.click(
            fn=_file.delete_model,
            inputs=[
                delete_finish,
                model_filename,
                list_models,
                list_versions,
                current_sha256,
                selected_model_list
            ],
            outputs=[
                download_model,
                cancel_model,
                delete_model,
                delete_finish,
                current_model,
                list_versions
            ]
        )
        
        # Quick delete button for installed models (triggered from model cards)
        delete_trigger_btn.click(
            fn=_file.delete_installed_by_sha256,
            inputs=[delete_trigger_sha256, delete_trigger_finish],
            outputs=[delete_trigger_finish]
        )

        save_info.click(
            fn=_file.save_model_info,
            inputs=[
                install_path,
                model_filename,
                sub_folder,
                current_sha256,
                preview_html_input
            ],
            outputs=[]
        )

        def save_images_wrapper(preview_html, model_filename, install_path, sub_folder, model_id):
            """Wrapper function to save images with API response data"""
            # print(f"Save Images Debug: model_id={model_id}, preview_html_length={len(preview_html) if preview_html else 0}")

            # Generate proper HTML with images if preview_html is empty or doesn't contain images
            if not preview_html or 'data-sampleimg="true"' not in preview_html:
                debug_print(f"Generating HTML with images for model {model_id}")
                if model_id:
                    try:
                        # Get model versions for the current model
                        model_versions = _api.update_model_versions(model_id)
                        if model_versions and model_versions.get('value'):
                            # Generate HTML with images using the same function as automatic version
                            result = _api.update_model_info(None, model_versions.get('value'), False, model_id)
                            if isinstance(result, tuple) and len(result) >= 1:
                                preview_html = result[0]  # First element is the HTML
                            else:
                                preview_html = str(result) if result else ""
                            debug_print(f"Generated HTML length: {len(preview_html) if preview_html else 0}")
                    except Exception as e:
                        debug_print(f"Error generating HTML: {e}")

            if model_id and gl.json_data:
                # Find the current model in the API data
                for item in gl.json_data.get('items', []):
                    if _api.model_id_matches(item.get('id'), model_id):
                        debug_print(f"Using existing API data for model {model_id}")
                        # Ensure preview_html is a string
                        if not isinstance(preview_html, str):
                            preview_html = str(preview_html) if preview_html else ""
                        _file.save_images(preview_html, model_filename, install_path, sub_folder, api_response=gl.json_data)
                        return
                # If model not found in current data, try to fetch it
                try:
                    debug_print(f"Fetching API data for model {model_id}")
                    api_response = _api.request_civit_api(f"https://{_api.get_civitai_domain()}/api/v1/models/{model_id}")
                    if not isinstance(preview_html, str):
                        preview_html = str(preview_html) if preview_html else ""
                    _file.save_images(preview_html, model_filename, install_path, sub_folder, api_response=api_response)
                    return
                except Exception as e:
                    debug_print(f"Error fetching API data: {e}")
            # Fallback to save without API response
            debug_print(f"Using fallback save method")
            if not isinstance(preview_html, str):
                preview_html = str(preview_html) if preview_html else ""
            _file.save_images(preview_html, model_filename, install_path, sub_folder)

        save_images.click(
            fn=save_images_wrapper,
            inputs=[
                preview_html_input,
                model_filename,
                install_path,
                sub_folder,
                model_id
            ],
            outputs=[]
        )

        # Common input&output lists #

        page_inputs = [
            content_type,
            sort_type,
            period_type,
            use_search_term,
            search_term,
            page_slider,
            base_filter,
            only_liked,
            show_nsfw,
            exact_search,
            tile_count_slider,
            source,
            deleted_from_civitai
        ]

        refresh_inputs = [empty if item == page_slider else item for item in page_inputs]

        page_outputs = [
            list_models,
            list_versions,
            list_html_input,
            get_prev_page,
            get_next_page,
            page_slider,
            save_info,
            save_images,
            download_model,
            delete_model,
            install_path,
            sub_folder,
            file_list,
            preview_html_input,
            trained_tags,
            base_model,
            model_filename
        ]

        # Post-download Browser refresh (restored from main): re-render the current
        # Browser page so the just-downloaded model shows as installed. Deferred to
        # here because it needs refresh_inputs/page_outputs. Guarded so it only runs
        # in a Browser-search context — after a Local update gl.url_list is a local
        # sentinel (not http), so we skip it to avoid clobbering the Browser grid.
        def _post_download_page_refresh(*args):
            url1 = gl.url_list.get(1) if isinstance(gl.url_list, dict) else None
            is_browser_source = isinstance(url1, str) and (
                url1.startswith('http') or url1.startswith('browser_source://')
            )
            if not is_browser_source:
                return tuple(gr.update() for _ in page_outputs)
            return _api.initial_model_page(*args, from_update_tab=True)

        # page_inputs, not refresh_inputs: refresh_inputs blanks out page_slider so the
        # search/refresh buttons always land on page 1, which is right for THEM. Reusing
        # it here made every finished download throw the user back to page 1 (issue #4).
        # initial_model_page's from_update_tab branch re-fetches gl.url_list[current_page],
        # so passing the real page re-renders the page the user is actually on.
        _download_finish_event.then(
            fn=_post_download_page_refresh,
            inputs=page_inputs,
            outputs=page_outputs
        )

        # After any download completes, refresh the open Local detail panel so its
        # [Installed] version marker / Update button match what is now on disk
        # (the Browser panel already refreshes via download_finish → list_versions).
        _download_finish_event.then(
            fn=refresh_local_after_download,
            inputs=[local_model_string],
            outputs=local_detail_outputs,
            show_progress='hidden'
        )

        file_scan_inputs = [
            selected_tags,
            tag_finish,
            ver_finish,
            installed_finish,
            preview_finish,
            organize_finish,
            overwrite_toggle,
            tile_count_slider,
            skip_hash_toggle,
            do_html_gen,
            civarchive_scan_toggle
        ]

        file_scan_inputs_local = [
            selected_tags_local,
            tag_finish,
            ver_finish,
            installed_finish,
            preview_finish,
            organize_finish,
            overwrite_toggle_local,
            tile_count_slider,
            skip_hash_toggle_local,
            do_html_gen_local,
            civarchive_scan_toggle,  # positional slot only; Local scans don't run the CivArchive pass
            org_by_base,
            org_by_category
        ]

        load_to_browser_inputs = [
            content_type,
            sort_type,
            period_type,
            use_search_term,
            search_term,
            tile_count_slider,
            base_filter,
            show_nsfw,
            exact_search,
            source
        ]

        cancel_btn_list = [cancel_all_tags, cancel_ver_search, cancel_installed, cancel_update_preview, cancel_organize]

        # Page Button Functions #

        page_btn_list = {
            refresh.click: (_api.initial_model_page, True),
            search_term.submit: (_api.initial_model_page, True),
            page_slider_trigger.change: (_api.initial_model_page, False),
            get_next_page.click: (_api.next_model_page, False),
            get_prev_page.click: (_api.prev_model_page, False)
        }

        for trigger, (function, use_refresh_inputs) in page_btn_list.items():
            inputs_to_use = refresh_inputs if use_refresh_inputs else page_inputs
            trigger(fn=function, inputs=inputs_to_use, outputs=page_outputs)
            trigger(fn=None, _js='() => multi_model_select()')

        for button in cancel_btn_list:
            button.click(fn=_file.cancel_scan)

        # Update model Functions #

        ver_search.click(
            fn=_file.ver_search_start,
            inputs=[ver_start],
            outputs=[
                ver_start,
                ver_search,
                cancel_ver_search,
                load_installed,
                save_all_tags,
                update_preview,
                organize_models,
                version_progress
            ]
        )

        ver_start.change(
            fn=_file.file_scan,
            inputs=file_scan_inputs,
            outputs=[
                version_progress,
                ver_finish
            ]
        )

        ver_finish.change(
            fn=_file.scan_finish,
            outputs=[
                ver_search,
                save_all_tags,
                load_installed,
                update_preview,
                organize_models,
                cancel_ver_search
            ]
        ).then(
            fn=_file.render_local_browser,
            inputs=local_render_inputs,
            outputs=[local_list_html_input]
        )

        load_installed.click(
            fn=_file.installed_models_start,
            inputs=[installed_start],
            outputs=[
                installed_start,
                load_installed,
                cancel_installed,
                ver_search,
                save_all_tags,
                update_preview,
                organize_models,
                installed_progress
            ]
        )

        installed_start.change(
            fn=_file.file_scan,
            inputs=file_scan_inputs_local,
            outputs=[
                installed_progress,
                installed_finish
            ]
        )

        installed_finish.change(
            fn=_file.scan_finish,
            outputs=[
                ver_search,
                save_all_tags,
                load_installed,
                update_preview,
                organize_models,
                cancel_installed
            ]
        ).then(
            fn=_file.render_local_browser,
            inputs=local_render_inputs,
            outputs=[local_list_html_input]
        )

        save_all_tags.click(
            fn=_file.save_tag_start,
            inputs=[tag_start],
            outputs=[
                tag_start,
                save_all_tags,
                cancel_all_tags,
                load_installed,
                ver_search,
                update_preview,
                organize_models,
                tag_progress
            ]
        )

        sync_sha256_cache.click(
            fn=_file.sync_checkpoint_sha256_cache,
            outputs=[sync_sha256_progress]
        )

        tag_start.change(
            fn=_file.file_scan,
            inputs=file_scan_inputs,
            outputs=[
                tag_progress,
                tag_finish
            ]
        )

        tag_finish.change(
            fn=_file.save_tag_finish,
            outputs=[
                ver_search,
                save_all_tags,
                load_installed,
                update_preview,
                organize_models,
                cancel_all_tags
            ]
        )

        update_preview.click(
            fn=_file.save_preview_start,
            inputs=[preview_start],
            outputs=[
                preview_start,
                update_preview,
                cancel_update_preview,
                load_installed,
                ver_search,
                save_all_tags,
                organize_models,
                preview_progress
            ]
        )

        preview_start.change(
            fn=_file.file_scan,
            inputs=file_scan_inputs,
            outputs=[
                preview_progress,
                preview_finish
            ]
        )

        preview_finish.change(
            fn=_file.save_preview_finish,
            outputs=[
                ver_search,
                save_all_tags,
                load_installed,
                update_preview,
                organize_models,
                cancel_update_preview
            ]
        )

        organize_models.click(
            fn=_file.organize_start,
            inputs=[organize_start],
            outputs=[
                organize_start,
                organize_models,
                cancel_organize,
                load_installed,
                ver_search,
                save_all_tags,
                update_preview,
                organize_progress
            ]
        )

        organize_start.change(
            fn=_file.file_scan,
            inputs=file_scan_inputs_local,
            outputs=[
                organize_progress,
                organize_finish
            ]
        )

        organize_finish.change(
            fn=_file.scan_finish,
            outputs=[
                ver_search,
                save_all_tags,
                load_installed,
                update_preview,
                organize_models,
                cancel_organize
            ]
        ).then(
            fn=_file.render_local_browser,
            inputs=local_render_inputs,
            outputs=[local_list_html_input]
        )

        undo_organization.click(
            fn=_file.rollback_organization,
            outputs=[
                undo_progress
            ]
        )

        validate_org_btn.click(
            fn=_file.validate_organization,
            inputs=[selected_tags_local, org_by_base, org_by_category],
            outputs=[
                validate_org_progress,
                fix_misplaced_btn,
                validate_plan_state
            ],
            show_progress="full"
        )

        fix_misplaced_btn.click(
            fn=_file.fix_misplaced_files,
            inputs=[validate_plan_state, org_by_base, org_by_category],
            outputs=[
                fix_misplaced_progress,
                fix_misplaced_btn,
                undo_fix_btn,
                validate_plan_state
            ],
            show_progress="full"
        )

        undo_fix_btn.click(
            fn=_file.rollback_organization,
            outputs=[
                undo_fix_progress
            ]
        )

        verify_metadata_btn.click(
            fn=_file.find_metadata_issues,
            inputs=[selected_tags_local],
            outputs=[
                verify_metadata_progress,
                resolve_metadata_btn,
                metadata_issues_state
            ],
            show_progress="full"
        )

        # Official tags: light path — one request per unique cached model id,
        # no hashing and no full file_scan. Refreshes the native card badges
        # afterwards so newly-tagged LoRAs pick up their category right away.
        fetch_tags_btn.click(
            fn=_file.fetch_official_tags,
            inputs=[selected_tags, fetch_tags_refresh, fetch_tags_civarchive],
            outputs=[fetch_tags_progress, cancel_fetch_tags],
            show_progress='full'
        ).then(
            fn=None,
            _js='() => { requestNativeBadgeData(); }'
        )
        cancel_fetch_tags.click(fn=_file.cancel_tag_fetch)

        resolve_metadata_btn.click(
            fn=_file.resolve_metadata_issues,
            inputs=[metadata_issues_state],
            outputs=[
                resolve_metadata_progress,
                resolve_metadata_btn,
                metadata_issues_state
            ],
            show_progress="full"
        )

        def handle_dashboard_selection(selected):
            """Handle 'All' checkbox logic"""
            if 'All' in selected:
                # If 'All' is selected, select everything except 'All' itself
                return gr.update(value=dashboard_scan_choices)
            else:
                # Return current selection
                return gr.update(value=selected)
        
        dashboard_content_types.change(
            fn=handle_dashboard_selection,
            inputs=[dashboard_content_types],
            outputs=[dashboard_content_types]
        )

        generate_dashboard.click(
            fn=_file.generate_dashboard_statistics,
            inputs=[dashboard_content_types, dashboard_hide_empty, dashboard_detect_orphans],
            outputs=[dashboard_html]
        )

        refresh_dashboard.click(
            fn=_file.generate_dashboard_statistics,
            inputs=[dashboard_content_types, dashboard_hide_empty, dashboard_detect_orphans],
            outputs=[dashboard_html]
        )

        export_csv_btn.click(
            fn=_file.export_dashboard_csv,
            inputs=[],
            outputs=[export_csv_output]
        )
        export_csv_output.change(
            fn=None,
            inputs=[export_csv_output],
            _js='(csv) => downloadBlobFile(csv, "dashboard_stats.csv", "text/csv")'
        )

        export_json_btn.click(
            fn=_file.export_dashboard_json,
            inputs=[],
            outputs=[export_json_output]
        )
        export_json_output.change(
            fn=None,
            inputs=[export_json_output],
            _js='(json) => downloadBlobFile(json, "dashboard_stats.json", "application/json")'
        )

        update_all_trigger.change(
            fn=_download.update_all_models,
            inputs=[download_start, create_json, download_manager_html],
            outputs=[
                download_model,
                cancel_model,
                cancel_all_model,
                download_start,
                download_progress,
                download_manager_html
            ],
            show_progress='hidden'
        )

        update_single_trigger.change(
            fn=_download.download_single_update,
            inputs=[update_single_trigger, download_start, create_json, download_manager_html, local_update_mode],
            outputs=[
                download_model,
                cancel_model,
                cancel_all_model,
                download_start,
                download_progress,
                download_manager_html
            ],
            show_progress='hidden'
        )

        update_selected_trigger.change(
            fn=_download.update_selected_models,
            inputs=[update_selected_trigger, download_start, create_json, download_manager_html, local_update_mode],
            outputs=[
                download_model,
                cancel_model,
                cancel_all_model,
                download_start,
                download_progress,
                download_manager_html
            ],
            show_progress='hidden'
        )

        exit_update_mode_trigger.change(
            fn=_file.exit_update_mode,
            inputs=load_to_browser_inputs,
            outputs=[update_mode_banner, list_html_input, get_prev_page, get_next_page, page_slider]
        )

        # Settings function
        create_subfolder.change(
            fn=_file.updateSubfolder,
            inputs=create_subfolder,
            outputs=[]
        )

        # On page load, check for interrupted downloads and populate the restore banner
        civitai_interface.load(
            fn=_download.get_interrupted_downloads_json,
            outputs=[restore_queue_input]
        )

    tab_name = 'CivitAI Browser Neo'
    return (civitai_interface, tab_name, 'civitai_interface_neo'),

def subfolder_list(folder, desc=None):
    if folder == None:
        return
    model_folder = _api.contenttype_folder(folder, desc)
    sub_folders = _file.getSubfolders(model_folder)
    return sub_folders

def make_lambda(folder, desc):
    return lambda: {'choices': subfolder_list(folder, desc)}

## === ANXETY EDITs ===
def on_ui_settings():
    browser = ('civitai_browser', 'Browser')
    download = ('civitai_browser_download', 'Downloads')

    categories.register_category('civitai_browser_neo', 'CivitAI Browser Neo')
    cat_id = 'civitai_browser_neo'   # Settings category for Neo version

    if not (hasattr(shared.OptionInfo, 'info') and callable(getattr(shared.OptionInfo, 'info'))):
        def info(self, info):
            self.label += f" ({info})"
            return self
        shared.OptionInfo.info = info

    ## Browser Options
    shared.opts.add_option(
        'custom_api_key',
        shared.OptionInfo(
            default=r'',
            label='Personal CivitAI API key',
            section=browser,
            category_id=cat_id
        ).info('You can create your own API key in your CivitAI account settings, this required for some downloads. Requires UI reload')
    )

    shared.opts.add_option(
        'civitai_sfw_only',
        shared.OptionInfo(
            default=False,
            label='SFW only (use civitai.com)',
            section=browser,
            category_id=cat_id
        ).info('When enabled, all CivitAI links and API calls use civitai.com. Disable for full access via civitai.red. Requires UI reload')
    )

    shared.opts.add_option(
        'hide_early_access',
        shared.OptionInfo(
            default=False,
            label='Hide early access models',
            section=browser,
            category_id=cat_id
        ).info('Versions inside a timed early-access window: they cost Buzz now and become free once the window ends')
    )

    shared.opts.add_option(
        'hide_paid_models',
        shared.OptionInfo(
            default=False,
            label='Hide paid models',
            section=browser,
            category_id=cat_id
        ).info('Versions behind a permanent Buzz purchase. Unlike early access, these never become free')
    )

    shared.opts.add_option(
        'civitai_neo_show_versions_badge',
        shared.OptionInfo(
            default=True,
            label='Show a "N versions" badge on cards with several versions',
            section=browser,
            category_id=cat_id
        ).info('Counts the downloadable versions inside the active base-model filter. Download only takes the selected one; tick the ones you want under "Versions to download" in the model panel')
    )

    shared.opts.add_option(
        'dot_subfolders',
        shared.OptionInfo(
            default=True,
            label='Hide sub-folders that start with a `.`',
            section=browser,
            category_id=cat_id
        )
    )

    shared.opts.add_option(
        'use_local_html',
        shared.OptionInfo(
            default=False,
            label='Use local HTML file for model info',
            section=browser,
            category_id=cat_id
        ).info('Uses the matching local HTML file when pressing CivitAI button on model cards in txt2img and img2img')
    )

    shared.opts.add_option(
        'local_path_in_html',
        shared.OptionInfo(
            default=False,
            label='Use local images in the HTML',
            section=browser,
            category_id=cat_id
        ).info('Only works if all images of the corresponding model are downloaded')
    )

    shared.opts.add_option(
        'page_header',
        shared.OptionInfo(
            default=False,
            label='Page navigation as header',
            section=browser,
            category_id=cat_id
        ).info('Keeps the page navigation always visible at the top. Requires UI reload')
    )

    shared.opts.add_option(
        'video_playback',
        shared.OptionInfo(
            default=True,
            label='Gif/video playback in the browser',
            section=browser,
            category_id=cat_id
        ).info("Disable this option if you're experiencing high CPU usage during video/gif playback")
    )

    shared.opts.add_option(
        'individual_meta_btn',
        shared.OptionInfo(
            default=True,
            label='Individual prompt buttons',
            section=browser,
            category_id=cat_id
        ).info('Turns individual prompts from an example image into a button to send it to txt2img')
    )

    shared.opts.add_option(
        'resize_preview_cards',
        shared.OptionInfo(
            default=True,
            label='Resize preview images/videos in model cards',
            section=browser,
            category_id=cat_id
        ).info('Resize preview images/videos in model cards to improve loading speeds')
    )

    shared.opts.add_option(
        'resize_preview_size',
        shared.OptionInfo(
            default=512,
            label='Resize preview size',
            component=gr.Slider,
            component_args=lambda: {'maximum': 1024, 'minimum': 128, 'step': 32},
            section=browser,
            category_id=cat_id
        ).info('Size in pixels the width of preview images/videos. Images retain the aspect ratio')
    )

    shared.opts.add_option(
        'resize_preview_on_save',
        shared.OptionInfo(
            default=True,
            label='Resize saved preview images',
            section=browser,
            category_id=cat_id
        ).info('Apply resizing to preview images when saving them locally?')
    )

    shared.opts.add_option(
        'preview_format',
        shared.OptionInfo(
            default='PNG',
            label='Saved preview image format',
            component=gr.Dropdown,
            component_args=lambda: {'choices': ['PNG', 'JPEG']},
            section=browser,
            category_id=cat_id
        ).info('PNG preserves transparency; JPEG is smaller and faster to load')
    )

    shared.opts.add_option(
        'preview_jpeg_quality',
        shared.OptionInfo(
            default=90,
            label='JPEG preview quality',
            component=gr.Slider,
            component_args=lambda: {'minimum': 50, 'maximum': 100, 'step': 5},
            section=browser,
            category_id=cat_id
        ).info('Only used when Saved preview image format is JPEG')
    )

    shared.opts.add_option(
        'model_desc_to_json',
        shared.OptionInfo(
            default=False,
            label='Save model description to json',
            section=browser,
            category_id=cat_id
        ).info('This saves the models description to the description field on model cards')
    )

    shared.opts.add_option(
        'civitai_send_to_browser',
        shared.OptionInfo(
            default=False,
            label='Send model from the cards CivitAI button to the browser, instead of showing a popup',
            section=browser,
            category_id=cat_id
        )
    )

    shared.opts.add_option(
        'image_location',
        shared.OptionInfo(
            default=r'',
            label='Custom save images location',
            section=browser,
            category_id=cat_id
        ).info('Overrides the download folder location when saving images.')
    )

    shared.opts.add_option(
        'sub_image_location',
        shared.OptionInfo(
            default=True,
            label='Use sub folders inside custom images location',
            section=browser,
            category_id=cat_id
        ).info('Will append any content type and sub folders to the custom path.')
    )

    shared.opts.add_option(
        'save_to_custom',
        shared.OptionInfo(
            default=False,
            label='Store the HTML and api_info in the custom images location',
            section=browser,
            category_id=cat_id
        )
    )

    shared.opts.add_option(
        'show_nsfw_badge',
        shared.OptionInfo(
            default=True,
            label='Show NSFW badge on model cards',
            section=browser,
            category_id=cat_id
        ).info('Display NSFW badge on model cards that are marked as NSFW content')
    )

    shared.opts.add_option(
        'show_civitai_status_badges',
        shared.OptionInfo(
            default=True,
            label='Show status badges on model cards (New / Updated + base model)',
            section=browser,
            category_id=cat_id
        ).info('Displays green "New" or "Updated" badge and base model abbreviation (e.g. IL, Pony, FLUX) on the type badge — similar to the CivitAI website. Disable if you prefer a cleaner / smaller card layout.')
    )

    shared.opts.add_option(
        'precise_version_check',
        shared.OptionInfo(
            default=True,
            label='Precise model family version comparison',
            section=browser,
            category_id=cat_id
        ).info('Check for updates using family and version (if disabled, compares only num version patterns)')
    )

    shared.opts.add_option(
        'civitai_native_card_theme',
        shared.OptionInfo(
            default=False,
            label='CivitAI-style card theme (native Extra Networks cards)',
            section=browser,
            category_id=cat_id
        ).info('Restyles the txt2img/img2img checkpoint & LoRA cards to look like the CivitAI website: type/base-model badges on top, name + our action buttons on the bottom. Purely visual (CSS), safe alongside other UI themes.')
    )

    shared.opts.add_option(
        'custom_civitai_proxy',
        shared.OptionInfo(
            default=r'',
            label='Proxy address',
            component=gr.Textbox,
            component_args={'placeholder': 'socks4://0.0.0.0:00000 | socks5://0.0.0.0:00000'},
            section=browser,
            category_id=cat_id
        ).info('Only works with proxies that support HTTPS, turn Aria2 off for proxy downloads')
    )

    shared.opts.add_option(
        'cabundle_path_proxy',
        shared.OptionInfo(
            default=r'',
            label='Path to custom CA Bundle',
            component=gr.Textbox,
            component_args={'placeholder': '/path/to/custom/cabundle.pem'},
            section=browser,
            category_id=cat_id
        ).info('Specify custom CA bundle for SSL certificate checks if required')
    )

    shared.opts.add_option(
        'disable_sll_proxy',
        shared.OptionInfo(
            default=False,
            label='Disable SSL certificate checks',
            section=browser,
            category_id=cat_id
        ).info('Not recommended for security, may be required if you do not have the correct CA Bundle available')
    )

    shared.opts.add_option(
        'civitai_debug_prints',
        shared.OptionInfo(
            default=False,
            label='Enable debug prints',
            section=browser,
            category_id=cat_id
        ).info('Shows debug information in console for API calls and file operations. Requires UI reload')
    )

    shared.opts.add_option(
        'civitai_neo_delete_to_trash',
        shared.OptionInfo(
            default=True,
            label='Move deleted models to system Trash instead of permanently deleting',
            section=browser,
            category_id=cat_id
        ).info('When enabled, deleted models are sent to the OS recycle bin/trash. Disable for permanent deletion.')
    )

    ## Download Options
    shared.opts.add_option(
        'use_aria2',
        shared.OptionInfo(
            default=True,
            label='Download models using Aria2',
            section=download,
            category_id=cat_id
        ).info("Disable this option if you're experiencing any issues with downloads or if you want to use a proxy.")
    )

    shared.opts.add_option(
        'disable_dns',
        shared.OptionInfo(
            default=False,
            label='Disable Async DNS for Aria2',
            section=download,
            category_id=cat_id
        ).info('Useful for users who use PortMaster or other software that controls the DNS')
    )

    shared.opts.add_option(
        'show_log',
        shared.OptionInfo(
            default=False,
            label='Show Aria2 logs in console',
            section=download,
            category_id=cat_id
        ).info('Requires UI reload')
    )

    shared.opts.add_option(
        'split_aria2',
        shared.OptionInfo(
            default=64,
            label='Number of connections to use for downloading a model',
            component=gr.Slider,
            component_args=lambda: {'maximum': 64, 'minimum': 1, 'step': 1},
            section=download,
            category_id=cat_id
        ).info('Only applies to Aria2')
    )

    shared.opts.add_option(
        'aria2_flags',
        shared.OptionInfo(
            default=r'',
            label='Custom Aria2 command line flags',
            section=download,
            category_id=cat_id
        ).info('Requires UI reload')
    )

    shared.opts.add_option(
        'unpack_zip',
        shared.OptionInfo(
            default=True,
            label='Automatically unpack .zip files after downloading',
            section=download,
            category_id=cat_id
        )
    )

    shared.opts.add_option(
        'save_api_info',
        shared.OptionInfo(
            default=False,
            label='Save API info of model when saving model info',
            section=download,
            category_id=cat_id
        ).info('creates an api_info.json file when saving any model info with all the API data of the model')
    )

    shared.opts.add_option(
        'auto_save_all_img',
        shared.OptionInfo(
            default=False,
            label='Automatically save all images',
            section=download,
            category_id=cat_id
        ).info('Automatically saves all the images of a model after downloading')
    )

    shared.opts.add_option(
        'save_img_count',
        shared.OptionInfo(
            default=16,
            label='Number of images to save',
            component=gr.Slider,
            component_args=lambda: {'maximum': 64, 'minimum': 4, 'step': 2},
            section=download,
            category_id=cat_id
        ).info('Number of images to save when using the Save Images button or when Automatically save all images is enabled')
    )

    shared.opts.add_option(
        'save_html_on_save',
        shared.OptionInfo(
            default=False,
            label='Save HTML file when saving model',
            section=download,
            category_id=cat_id
        ).info('If enabled, saves the HTML file locally when saving a model')
    )

    # Default sub folders
    folders = [
        'Checkpoint',
        'LORA',
        'TextualInversion',
        'Poses',
        'Controlnet',
        'Detection',
        'MotionModule',
        ('Upscaler', 'SWINIR'),
        ('Upscaler', 'REALESRGAN'),
        ('Upscaler', 'GFPGAN'),
        ('Upscaler', 'BSRGAN'),
        ('Upscaler', 'ESRGAN'),
        'VAE',
        'TextEncoder',
        'CLIPVision',
        'AestheticGradient',
        'Wildcards',
        'Other'
    ]

    for folder in folders:
        if folder is None:
            continue

        # Handle tuple folders (e.g., ('Upscaler', 'SWINIR'))
        if isinstance(folder, tuple):
            folder_name = f"{folder[0]} - {folder[1]}"
            setting_name = f"{folder[1]}_upscale"
            folder_key = folder[0]
            desc = folder[1]
        else:
            folder_name = folder
            setting_name = folder
            folder_key = folder
            desc = None


        shared.opts.add_option(
            f"{setting_name}_default_subfolder",
            shared.OptionInfo(
                default='None',
                label=folder_name,
                component=gr.Dropdown,
                component_args=make_lambda(folder_key, desc),
                section=download,
                category_id=cat_id
            )
        )

    ## Organization Options
    organization = ('civitai_browser_organization', 'Model Organization')
    
    shared.opts.add_option(
        'civitai_neo_auto_organize',
        shared.OptionInfo(
            default=False,
            label='Auto-organize downloads into subfolders by model type',
            section=organization,
            category_id=cat_id
        ).info('When enabled, new downloads will automatically go into subfolders based on baseModel (e.g., SDXL/, Pony/, FLUX/)')
    )

    shared.opts.add_option(
        'civitai_neo_lora_category_sort',
        shared.OptionInfo(
            default=False,
            label='Sort LoRAs into category subfolders (Character, Style, etc.)',
            section=organization,
            category_id=cat_id
        ).info('When enabled, LoRAs are further sorted into subfolders by usage category based on model tags. Requires Auto-organize and tags in .api_info.json.')
    )
    
    shared.opts.add_option(
        'civitai_neo_create_other_folder',
        shared.OptionInfo(
            default=True,
            label='Create "Other" folder for unrecognized models',
            section=organization,
            category_id=cat_id
        ).info('When disabled, unrecognized models will be placed in the root folder')
    )

    shared.opts.add_option(
        'civitai_neo_wildcard_own_folder',
        shared.OptionInfo(
            default=True,
            label='Create a subfolder per wildcard download',
            section=organization,
            category_id=cat_id
        ).info('Places each downloaded wildcard in its own subfolder (e.g. wildcards/emotion-pack/emotion-pack.txt). Compatible with sd-dynamic-prompts __subfolder/name__ syntax.')
    )

    shared.opts.add_option(
        'civitai_neo_wildcard_organize_by_base',
        shared.OptionInfo(
            default=False,
            label='Organize wildcards by base model (SDXL/, Pony/, etc.)',
            section=organization,
            category_id=cat_id
        ).info('When enabled, wildcards are also sorted into base model subfolders like Checkpoints and LORAs. Most wildcards are architecture-agnostic, so this is OFF by default.')
    )
    
    shared.opts.add_option(
        'civitai_neo_wan_subfolder_by_type',
        shared.OptionInfo(
            default=False,
            label='Organize Wan models into subfolders by type (I2V / T2V / TI2V)',
            section=organization,
            category_id=cat_id
        ).info('When enabled, Wan models are split into Wan/I2V/, Wan/T2V/, Wan/TI2V/ subfolders instead of a single Wan/ folder. Useful because I2V and T2V use different resources.')
    )

    shared.opts.add_option(
        'civitai_neo_debug_organize',
        shared.OptionInfo(
            default=False,
            label='Enable debug logs for organization system',
            section=organization,
            category_id=cat_id
        ).info('Show detailed debug logs when organizing models. Useful for troubleshooting baseModel detection issues.')
    )

    shared.opts.add_option(
        'civitai_neo_update_retention',
        shared.OptionInfo(
            default='replace',
            label='Old version retention policy after model update',
            component=gr.Radio,
            component_args=lambda: {'choices': ['keep', 'move to _Trash', 'replace']},
            section=organization,
            category_id=cat_id
        ).info("'keep' both files, 'move to _Trash' (subfolder next to old file), or 'replace' (delete old before downloading new)")
    )

    shared.opts.add_option(
        'civitai_neo_sync_card_delete',
        shared.OptionInfo(
            default=True,
            label='Sync card delete button visibility with selected version',
            section=organization,
            category_id=cat_id
        ).info('When enabled, the delete shortcut on outdated cards hides automatically if the selected version in the panel is not the installed one. Requires UI reload.')
    )

    shared.opts.add_option(
        'civitai_neo_model_categories',
        shared.OptionInfo(
            default='',
            label='Custom model categories (JSON format)',
            component=gr.Textbox,
            component_args=lambda: {'lines': 8, 'placeholder': 'Leave empty to use default categories\n\nExample:\n{\n  "SD": ["SD 1", "SD1", "SD 2", "SD2"],\n  "SDXL": ["SDXL"],\n  "Pony": ["PONY"],\n  "FLUX": ["FLUX"]\n}'},
            section=organization,
            category_id=cat_id
        ).info('Advanced: Customize folder names and detection patterns. Leave empty for defaults (SD, SDXL, Pony, Illustrious, NoobAI, Flux.1, Flux.2, Flux.3, Krea 2, Krea 3, Wan, LTX, LTX 2, Qwen, Qwen 2, Qwen 2.1, Qwen 3, MiniMax H3, Ming Image, MOSS Image, Ideogram 4, PAN 2, SenseNova U1, P-JiT 21K, Iris 3B, Iris-Z, Z-Image, Ernie, Fibo 2, Lumina, Anima, Chroma)')
    )

script_callbacks.on_ui_tabs(on_ui_tabs)
script_callbacks.on_ui_settings(on_ui_settings)
