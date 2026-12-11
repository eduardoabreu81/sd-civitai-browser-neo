<div align="center">
  <img src=".github/logo.png?v=2" alt="CivitAI Browser Neo"/>
</div>

# 🎨 CivitAI Browser Neo

<div align="center">

[![Forge Neo](https://img.shields.io/badge/Forge-Neo-blue)](https://github.com/Haoming02/sd-webui-forge-classic/tree/neo)
[![Gradio](https://img.shields.io/badge/Gradio-4.40.0-orange)](https://gradio.app/)
[![Version](https://img.shields.io/badge/Version-1.2.0-brightgreen)](https://github.com/eduardoabreu81/sd-civitai-browser-neo/wiki/Changelog)
[![License](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)
[![Wiki](https://img.shields.io/badge/📖-Wiki-blueviolet)](https://github.com/eduardoabreu81/sd-civitai-browser-neo/wiki)

> **Extension for [Stable Diffusion WebUI Forge - Neo](https://github.com/Haoming02/sd-webui-forge-classic/tree/neo)** · **[📖 Full documentation on the Wiki](https://github.com/eduardoabreu81/sd-civitai-browser-neo/wiki)**

</div>

Browse, download, and manage your model library directly inside Forge Neo — multi-source discovery, a self-contained Local Models tab, LoRA categorization, auto-organization, disk usage dashboard, creator management, and support for all modern architectures (FLUX, Wan, Qwen, Krea 2, Pony, Illustrious, and more).

> [!Important]
> This extension requires **Forge Neo** (Gradio 4). For Forge Classic or Automatic1111, use the [anxety-solo fork](https://github.com/anxety-solo/sd-civitai-browser-plus) instead.

---

## 📋 Table of Contents

- [What's New](#-whats-new)
- [Features](#-features)
- [Installation](#-installation)
- [Documentation](#-documentation)
- [Credits](#-credits)

---

## 🆕 What's New

### v1.2.0 — Organization Reads the File

- **Validate Organization checks the file itself** — it used to trust CivitAI's base-model label alone, so it proposed moving Anima LoRAs listed as Krea 2 or Illustrious, renaming your `Fibo2/` and `Flux3/` folders to `Fibo/` and `Flux.3/`, and sending a FIBO 2 file listed as "Other" to `Other/`. It now reads the safetensors header: when the file and the label disagree, the file wins, files without metadata are organized by their header, an existing folder of the same family is reused instead of a new one, and "Other" never pulls a file out of its family folder. Text encoders are left out of base-model organization
- **Which files CivArchive does not know** — the Organization scan summary lists the files not found on CivArchive (and the ones that failed), relative to your models folder, instead of only counting them
- **Readable content types** — the content-type pickers in the Browser, Local Models, Organization and Dashboard show *Embedding*, *Text Encoder*, *CLIP Vision*... instead of CivitAI's type ids; saved defaults keep working
- **Update selected stays in the filter** — in the Local tab filtered to one base model, **Update selected** only updates that family; before, it queued the newest version of every family the model was installed for, re-downloading current ones
- **An update for one family is no longer hidden by another** — a model installed for two families (Anima and MOSS Image, for example) turned green as soon as one was current; each family is now checked, and an active base-model filter limits the check to the families you selected
- **Fixed re-uploads show as updates** — a creator's fixed version uploaded under the same file name was taken for the installed one; the card now matches versions by their ID or hash, and the file name only for old installs without that information
- **Send to txt2img switches tabs again** — from the Browser tab it filled the prompt but stayed on the Browser; it now opens txt2img's Generation tab and scrolls to the prompt. Pictures made in ComfyUI no longer paste their whole workflow into the parameters, which took up to 5 seconds

### v1.1.2 — Content Types in Sync

- **New content types for the newer architectures** — the **Content type** filter now offers **UNet**, **TextEncoder**, **CLIP**, **LLM**, **VisionLanguage** and **CLIPVision**, as CivitAI does. Diffusion-only UNets (MiniMax H3, Krea 2, MOSS Image) go to the checkpoint folder. Text encoders, including CLIP, LLM and VisionLanguage uploads such as the Qwen3 encoders for Z-Image, go to `models/text_encoder` (or your `--text-encoder-dirs`), where Forge Neo's VAE / Text Encoder menu finds them. CLIP Vision models go to the IP-Adapter's `clip_vision` folder. See [Supported Model Types](https://github.com/eduardoabreu81/sd-civitai-browser-neo/wiki/Supported-Model-Types).
- **Types Forge Neo cannot use are gone** — **Workflows**, **ComfyWorkflows** (ComfyUI workflows) and **Hypernetwork** no longer appear in the filter or in search results, even when no content type is selected.

### v1.1.1 — Base-Model Filters in Sync

- **The base-model filter matches what Forge Neo runs today** — the list was checked again against CivitAI and the Forge Neo extensions. New: **MiniMax H3 Image**, **Fibo 2.0** and **Fibo 2.0 Turbo**, **Ming Image Design 0.1** and **Ming Image Design Layer 0.1**, with their own card badges and organization folders (`Fibo/`, `Ming Image/`; H3 Image goes to `MiniMax H3/`). See [Supported Model Types](https://github.com/eduardoabreu81/sd-civitai-browser-neo/wiki/Supported-Model-Types).
- **Labels that find nothing or do not run are gone** — **SDXL Turbo** (CivitAI returns no models for it), **MOSS Image Base** (CivitAI merged it into **MOSS Image**, and Hugging Face and ModelScope results are now labeled the same way), **Flux.2 D** and **Wan Video 2.2 TI2V-5B** (Forge Neo runs Flux.2 Klein and Wan 2.2 14B only). Files you already have keep their badge and folder.

### v1.1.0 — Multi-Version Pages

- **See when a page holds more than one version** — creators often publish several models or variants on one page (poses, faces, outfits, or one LoRA per base model). Cards now show an **N versions** badge when the page has more than one downloadable version inside your base-model filter (turn it off with **Show a "N versions" badge**).
- **Pick exactly which versions to download** — the model panel lists every version of the page under **Versions to download**, with `[Installed]`, `(Early Access)` and `(Paid)` marked. **Download model** queues what you tick: the version shown in the panel as before, the others as additions that never replace anything you have. Ticking another version also brings the Download button back when the shown one is already installed.
- **Bulk downloads follow your picks** — versions ticked in the panel are remembered per model, and **Download all selected** queues them instead of the automatic choice. When a batch leaves free versions behind, a summary lists those models.
- **Same-named versions never overwrite each other** — when two versions of a model share a filename, the extra one is saved with the version name appended instead of replacing the first.

The v1.0.x releases (early-access check per version, video previews, safer updates and more) are in the full changelog.

📖 **[Full changelog](https://github.com/eduardoabreu81/sd-civitai-browser-neo/wiki/Changelog)** — every release back to v0.1.0 · **[Roadmap](https://github.com/eduardoabreu81/sd-civitai-browser-neo/wiki/Roadmap)** — what's planned for v1.2.0

---

## 🎯 Features

> ⭐ = exclusive to Neo

### 🔍 Browse & Search
*[Full details on the Wiki →](https://github.com/eduardoabreu81/sd-civitai-browser-neo/wiki/Feature-Browser-Sources)*

- Browse CivitAI directly inside the WebUI — no tab switching
- Select a source adapter: CivitAI, CivArchive, ModelScope, or Arc en Ciel ⭐
- Search by model name, tag, username, or **paste a direct model URL** ⭐
- Direct model URLs ignore listing filters (including NSFW, base model, installed, creator and access filters) without changing your saved preferences. The global **SFW only** setting still selects the CivitAI API domain.
- Filter by content type, base model, time period, and sort order — the base-model list is curated for the architectures Forge Neo runs ⭐
- The **LORA** filter includes **LoCon/LyCORIS and DoRA** across Browser sources. Local Models and LoraDex include all three types from your configured LoRA folders.
- NSFW toggle, liked-only filter, hide installed models, hide banned creators
- Independent **Hide early access** and **Hide paid** filters ⭐
- Search settings persist across restarts ⭐
- Search outcomes and CivitAI HTTP status codes appear in the terminal even with debug disabled; empty results and rate limits also display a message in the Browser.

### 🏠 Local Models ⭐
*[Full details on the Wiki →](https://github.com/eduardoabreu81/sd-civitai-browser-neo/wiki/Feature-Local-Models)*

- Self-contained tab for the models installed on your machine — browse, rename, update, and delete
- Update Models merged in: outdated models get an orange border and can be updated in batch
- Pagination (25 / 50 / 100 per page), sorting, and content-type + base-model filters
- Retention policy on update: keep alongside, move to trash, or replace
- Detail panel with version dropdown, **File dropdown** for multi-file versions, trained tags with "Add to prompt", and "Download selected version"
- Resilient metadata fetch — models the API can't resolve still show as local-only cards instead of vanishing

### 🏷️ LoRA Categorization & LoraDex ⭐
*[Full details on the Wiki →](https://github.com/eduardoabreu81/sd-civitai-browser-neo/wiki/Feature-LoraDex)*

- Paginated LoRA list with mini-thumbnails and zoom
- Categories auto-suggested from official CivitAI tags, description, filename, and model name — tags are captured automatically on download, and **Fetch official tags** backfills them for models you already have
- Custom categories — type any name instead of only picking from the built-in list; suggestions also pull from your own folders, sidecars, and each model's tags
- Manual assignment per LoRA, individually or in batch, saved to the `.json` sidecar
- **Bulk review** — apply changes across every page at once, sort by "least confident first," or select multiple rows and set them together
- Category badge on model cards
- Organize LoRAs into `Lora/<base>/<category>/` subfolders — on download and in bulk

### 📥 Download
*[Full details on the Wiki →](https://github.com/eduardoabreu81/sd-civitai-browser-neo/wiki/Feature-Downloads)*

- Download any model, version, and file variant (`.safetensors`, `.ckpt`, `.gguf`, …)
- Pages with several versions are flagged on the card, and you tick which ones to download ⭐
- High-speed multi-connection downloads via Aria2, with 429 backoff and auto-reconnect — or turn Aria2 off to use the built-in downloader, and its server is not started at all
- Queue that survives session disconnects, with one-click restore ⭐
- Independent progress bars for the Browser and Local Models tabs ⭐
- File integrity check with silent-update detection — a hash mismatch re-queries the API before failing ⭐
- Previews savable as PNG or JPEG ⭐
- API key support for early access, paid, and private models · proxy support for restricted regions

### 🗂️ Auto-Organization ⭐
*[Full details on the Wiki →](https://github.com/eduardoabreu81/sd-civitai-browser-neo/wiki/Feature-Auto-Organization)*

- New downloads automatically sorted into subfolders by base model (SDXL/, Pony/, Flux.1/, Flux.2/, Flux.3/, …)
- Modular: organize by base model, by LoRA category, or both
- Validate organization, fix misplaced files, and one-click rollback (keeps last 5 backups)
- Custom folder mapping in Settings
- Associated files (`.json`, `.png`, `.txt`) always move with the model

### 🗄️ Metadata Maintenance ⭐
*[Full details on the Wiki →](https://github.com/eduardoabreu81/sd-civitai-browser-neo/wiki/Feature-Metadata-Maintenance)*

- **Verify local metadata** — check that cached CivitAI IDs still resolve and that `.api_info.json` matches its file
- **Resolve issues** — recover models delisted from CivitAI from CivArchive, and fix mismatched info from CivitAI itself
- **Mark for review** — flag a local model for later attention; status stored by SHA256
- Bulk metadata, tag, and preview refresh from CivitAI, with an option to also fill in models that are no longer on CivitAI from CivArchive

### 🖼️ Model Info & Send to txt2img
*[Full details on the Wiki →](https://github.com/eduardoabreu81/sd-civitai-browser-neo/wiki/Feature-Model-Info)*

- Model info panel with name, version, base model, type, tags, permissions, and description
- Sample images with "Send to txt2img" — including SwarmUI → A1111 infotext conversion ⭐
- Individual meta field buttons — click to replace, Shift+click to append ⭐
- "➕ Add to prompt" appends trigger words and auto-inserts LoRA syntax ⭐
- SHA256 shown in version info · video preview on hover ⭐

### 🎴 Native Extra Networks Cards ⭐
*[Full details on the Wiki →](https://github.com/eduardoabreu81/sd-civitai-browser-neo/wiki/Feature-Native-Cards)*

- Base-model badge, LoRA category, trigger words, and the real CivitAI name on WebUI's own txt2img/img2img cards
- Read from local sidecars — no extra API calls, no folder walk
- Opt-in **CivitAI-style card theme** restyles them to look like the CivitAI website

### 📊 Dashboard ⭐
*[Full details on the Wiki →](https://github.com/eduardoabreu81/sd-civitai-browser-neo/wiki/Feature-Dashboard)*

- Disk usage by category and architecture, with a pie chart breakdown
- Top 10 largest files and categories · orphan file detection
- Export to CSV or JSON

### 🃏 Model Cards & Safety

- Color-coded borders: aquamarine = installed, orange = outdated, gold = favorite creator
- NSFW, access, type, base-model, and LoRA-category badges ⭐
- Multi-select checkboxes for batch download · quick delete · configurable tile size
- Favorite (⭐) and ban (🚫) creator directly from the card ⭐
- Deleted models go to the OS recycle bin by default · filename sanitization and length cap
- Automatic backup before organize/fix operations

---

## 📦 Installation

1. Open Forge Neo WebUI
2. Go to **Extensions** → **Install from URL**
3. Paste: `https://github.com/eduardoabreu81/sd-civitai-browser-neo`
4. Click **Install** and reload the WebUI

Requires [Forge Neo](https://github.com/Haoming02/sd-webui-forge-classic/tree/neo) (Gradio 4.40.0) and Python 3.10+.

📖 **[Installation guide on the Wiki →](https://github.com/eduardoabreu81/sd-civitai-browser-neo/wiki/Installation)** — first-run setup, API key, and Aria2 notes

---

## 📚 Documentation

Everything lives on the **[Wiki](https://github.com/eduardoabreu81/sd-civitai-browser-neo/wiki)**:

| | |
|---|---|
| **Getting started** | [Installation](https://github.com/eduardoabreu81/sd-civitai-browser-neo/wiki/Installation) · [Settings Reference](https://github.com/eduardoabreu81/sd-civitai-browser-neo/wiki/Settings-Reference) · [Supported Model Types](https://github.com/eduardoabreu81/sd-civitai-browser-neo/wiki/Supported-Model-Types) |
| **Features** | [Browser Sources](https://github.com/eduardoabreu81/sd-civitai-browser-neo/wiki/Feature-Browser-Sources) · [Local Models](https://github.com/eduardoabreu81/sd-civitai-browser-neo/wiki/Feature-Local-Models) · [LoraDex](https://github.com/eduardoabreu81/sd-civitai-browser-neo/wiki/Feature-LoraDex) · [Downloads & Previews](https://github.com/eduardoabreu81/sd-civitai-browser-neo/wiki/Feature-Downloads) · [Auto-Organization](https://github.com/eduardoabreu81/sd-civitai-browser-neo/wiki/Feature-Auto-Organization) |
| | [Metadata Maintenance](https://github.com/eduardoabreu81/sd-civitai-browser-neo/wiki/Feature-Metadata-Maintenance) · [Paid vs. Early Access](https://github.com/eduardoabreu81/sd-civitai-browser-neo/wiki/Feature-Paid-vs-Early-Access) · [Native Extra Networks Cards](https://github.com/eduardoabreu81/sd-civitai-browser-neo/wiki/Feature-Native-Cards) · [Model Info & txt2img](https://github.com/eduardoabreu81/sd-civitai-browser-neo/wiki/Feature-Model-Info) · [Dashboard](https://github.com/eduardoabreu81/sd-civitai-browser-neo/wiki/Feature-Dashboard) |
| **Release** | [Changelog](https://github.com/eduardoabreu81/sd-civitai-browser-neo/wiki/Changelog) · [Roadmap](https://github.com/eduardoabreu81/sd-civitai-browser-neo/wiki/Roadmap) · [Known Issues](https://github.com/eduardoabreu81/sd-civitai-browser-neo/wiki/Known-Issues) |

---

## 📄 Credits

- **[sd-civitai-browser](https://github.com/Vetchems/sd-civitai-browser)** by Vetchems — original project
- **[sd-civitai-browser-plus](https://github.com/BlafKing/sd-civitai-browser-plus)** by BlafKing — foundation for this fork
- **[sd-civitai-browser-plus](https://github.com/anxety-solo/sd-civitai-browser-plus)** by anxety-solo — UI redesign and quality improvements
- **[sd-webui-civbrowser](https://github.com/SignalFlagZ/sd-webui-civbrowser)** by SignalFlagZ — creator management inspiration
- **[CivArchive](https://civarchive.com)** — mirror used to recover metadata for delisted models
- **[Forge Neo](https://github.com/Haoming02/sd-webui-forge-classic/tree/neo)** by Haoming02
- **Contributors** — [LastStardaughter](https://github.com/LastStardaughter) (Aria2 off when disabled), [kumapo0313](https://github.com/kumapo0313) (LoCon/DoRA subfolders, filename and install-path fixes)

---

## 📜 License

MIT — see [LICENSE](LICENSE)

---

<div align="center">

Made with ❤️ for the Stable Diffusion community

**[📖 Wiki](https://github.com/eduardoabreu81/sd-civitai-browser-neo/wiki)** • **[Report Bug](https://github.com/eduardoabreu81/sd-civitai-browser-neo/issues)** • **[Request Feature](https://github.com/eduardoabreu81/sd-civitai-browser-neo/issues)** • **[Discussions](https://github.com/eduardoabreu81/sd-civitai-browser-neo/discussions)** • **[☕ Ko-fi](https://ko-fi.com/eduardoabreu81)**

<sub>More Forge Neo extensions at <a href="https://eduardoabreu81.github.io/">eduardoabreu81.github.io</a></sub>

</div>
