<div align="center">
  <img src=".github/logo.png?v=2" alt="CivitAI Browser Neo"/>
</div>

# 🎨 CivitAI Browser Neo

<div align="center">

[![Forge Neo](https://img.shields.io/badge/Forge-Neo-blue)](https://github.com/Haoming02/sd-webui-forge-classic/tree/neo)
[![reForge](https://img.shields.io/badge/reForge-Gradio_6-blue)](https://github.com/Panchovix/stable-diffusion-webui-reForge)
[![Gradio](https://img.shields.io/badge/Gradio-4.40_%7C_6-orange)](https://gradio.app/)
[![Version](https://img.shields.io/badge/Version-1.3.1-brightgreen)](https://github.com/eduardoabreu81/sd-civitai-browser-neo/wiki/Changelog)
[![License](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)
[![Wiki](https://img.shields.io/badge/📖-Wiki-blueviolet)](https://github.com/eduardoabreu81/sd-civitai-browser-neo/wiki)

> **Extension for [Stable Diffusion WebUI Forge - Neo](https://github.com/Haoming02/sd-webui-forge-classic/tree/neo) and [reForge](https://github.com/Panchovix/stable-diffusion-webui-reForge)** · **[📖 Full documentation on the Wiki](https://github.com/eduardoabreu81/sd-civitai-browser-neo/wiki)**

</div>

Browse, download, and manage your model library directly inside Forge Neo — multi-source discovery, a self-contained Local Models tab, LoRA categorization, auto-organization, disk usage dashboard, creator management, and support for all modern architectures (FLUX, Wan, Qwen, Krea 2, Pony, Illustrious, and more).

> [!Important]
> This extension runs on **[Forge Neo](https://github.com/Haoming02/sd-webui-forge-classic/tree/neo)** (Gradio 4) and **[reForge](https://github.com/Panchovix/stable-diffusion-webui-reForge)** (Gradio 6). For Forge Classic or Automatic1111, use [sd-civitai-browser-ex](https://github.com/eduardoabreu81/sd-civitai-browser-ex) instead.

---

## 📋 Table of Contents

- [What's New](#-whats-new)
- [Features](#-features)
- [Installation](#-installation)
- [Documentation](#-documentation)
- [Credits](#-credits)

---

## 🆕 What's New

### v1.3.1 - Prompts From The WeiLin Editor

- **More ComfyUI images show their prompt** - sample images made with the WeiLin prompt editor node showed only the negative prompt. Their cards now show the positive prompt too, with the "Send to txt2img" button.
- **Cleaner text to send** - the editor's own LoRA tags (`<wlr:...>`), which Forge Neo can't read, are left out of the recovered prompt.
- **Still no guessing** - when the editor picks its prompt at random from a template, the prompt stays blank, because the image data doesn't say which one was used.

### v1.3.0 - One Folder Per Model Generation

- **Krea 2 has its own folder** - Krea 2 models now go to `Krea 2/` instead of `Krea/`, so they stay apart from Krea 3. Fibo 2.0 goes to `Fibo 2/`, and Ideogram 4, Qwen 2, Qwen 3, PAN 2, SenseNova U1, P-JiT 21K and Iris-Z get folders of their own instead of landing in `Other/` or with another family.
- **Your old folders are safe** - files already in `Krea/` or `Fibo/` stay there until you click **Organize into subfolders**, which moves them and can be undone. A preset that points to a checkpoint you moved needs that checkpoint selected again. Custom categories set in Settings still win over the new defaults.
- **More base models in the filters** - Ideogram 4.0, 4.5 and 4.6, Anima Turbo, Ernie Turbo, Qwen 2.1 Turbo, PAN 2, SenseNova U1.6, P-JiT 21K and Iris-Z. The last four have no label on CivitAI, so they match ModelScope, Hugging Face links and your local files.
- **Downloads use the folder you already have** - if you keep a family in a folder with your own spelling, like `Fibo2/` or `Flux3/`, new downloads go there instead of creating a second one. Only the organizer did this before.
- **ModelScope and Hugging Face models are recognized** - Krea 2, Z-Image, Ernie, Chroma, Lumina, Ideogram and the first LTX-Video now show their base model and go to the right folder.
- **The folder follows the version you pick** - on a page with versions for several base models, a download could go to the folder of the newest version instead of the one you chose.
- **The filter panel works on reForge (Gradio 6)** - it opened stuck inside its own button, so no filter could be used. It now opens in full, with readable checkboxes, and closes when you click outside it.

The v1.0.x releases (early-access check per version, video previews, safer updates and more) are in the full changelog.

📖 **[Full changelog](https://github.com/eduardoabreu81/sd-civitai-browser-neo/wiki/Changelog)** — every release back to v0.1.0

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

- New downloads automatically sorted into subfolders by base model, one per model generation (SDXL/, Pony/, Flux.2/, Flux.3/, Krea 2/, …), reusing the folder you already keep a family in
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

1. Open Forge Neo or reForge
2. Go to **Extensions** → **Install from URL**
3. Paste: `https://github.com/eduardoabreu81/sd-civitai-browser-neo`
4. Click **Install** and reload the WebUI

Requires [Forge Neo](https://github.com/Haoming02/sd-webui-forge-classic/tree/neo) (Gradio 4.40) or [reForge](https://github.com/Panchovix/stable-diffusion-webui-reForge) (Gradio 6), and Python 3.10+.

📖 **[Installation guide on the Wiki →](https://github.com/eduardoabreu81/sd-civitai-browser-neo/wiki/Installation)** — first-run setup, API key, and Aria2 notes

---

## 📚 Documentation

Everything lives on the **[Wiki](https://github.com/eduardoabreu81/sd-civitai-browser-neo/wiki)**:

| | |
|---|---|
| **Getting started** | [Installation](https://github.com/eduardoabreu81/sd-civitai-browser-neo/wiki/Installation) · [Settings Reference](https://github.com/eduardoabreu81/sd-civitai-browser-neo/wiki/Settings-Reference) · [Supported Model Types](https://github.com/eduardoabreu81/sd-civitai-browser-neo/wiki/Supported-Model-Types) |
| **Features** | [Browser Sources](https://github.com/eduardoabreu81/sd-civitai-browser-neo/wiki/Feature-Browser-Sources) · [Local Models](https://github.com/eduardoabreu81/sd-civitai-browser-neo/wiki/Feature-Local-Models) · [LoraDex](https://github.com/eduardoabreu81/sd-civitai-browser-neo/wiki/Feature-LoraDex) · [Downloads & Previews](https://github.com/eduardoabreu81/sd-civitai-browser-neo/wiki/Feature-Downloads) · [Auto-Organization](https://github.com/eduardoabreu81/sd-civitai-browser-neo/wiki/Feature-Auto-Organization) |
| | [Metadata Maintenance](https://github.com/eduardoabreu81/sd-civitai-browser-neo/wiki/Feature-Metadata-Maintenance) · [Paid vs. Early Access](https://github.com/eduardoabreu81/sd-civitai-browser-neo/wiki/Feature-Paid-vs-Early-Access) · [Native Extra Networks Cards](https://github.com/eduardoabreu81/sd-civitai-browser-neo/wiki/Feature-Native-Cards) · [Model Info & txt2img](https://github.com/eduardoabreu81/sd-civitai-browser-neo/wiki/Feature-Model-Info) · [Dashboard](https://github.com/eduardoabreu81/sd-civitai-browser-neo/wiki/Feature-Dashboard) |
| **Release** | [Changelog](https://github.com/eduardoabreu81/sd-civitai-browser-neo/wiki/Changelog) · [Known Issues](https://github.com/eduardoabreu81/sd-civitai-browser-neo/wiki/Known-Issues) |

---

## 📄 Credits

- **[sd-civitai-browser](https://github.com/Vetchems/sd-civitai-browser)** by Vetchems — original project
- **[sd-civitai-browser-plus](https://github.com/BlafKing/sd-civitai-browser-plus)** by BlafKing — foundation for this fork
- **sd-civitai-browser-plus** by anxety-solo (no longer on GitHub) — UI redesign and quality improvements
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
