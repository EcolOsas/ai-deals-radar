<div align="center">

# 📡 ai-deals-radar

**Zero-dependency Python aggregator for AI tools, open-source releases, robotics & free-tier deals — with a single-file offline interactive HTML dashboard.**

[![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![Dependencies: Zero](https://img.shields.io/badge/dependencies-0%20external-22c55e)](pyproject.toml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
[![CI](https://github.com/EcolOsas/ai-deals-radar/actions/workflows/ci.yml/badge.svg)](https://github.com/EcolOsas/ai-deals-radar/actions/workflows/ci.yml)

[繁體中文文件 (Traditional Chinese)](README.zh-TW.md) · [Quick Start](#-quick-start) · [Dashboard Preview](#-dashboard-preview) · [Optional AI Summary](#-optional-llm-summarization) · [Contributing](CONTRIBUTING.md)

</div>

---

## Why ai-deals-radar?

Keeping up with new AI models, open-source inference engines, robotics papers, and developer freebies usually means checking 20+ tabs every morning — or paying for another SaaS newsletter.

**ai-deals-radar** runs 100% locally using **only the Python 3.9+ standard library** (no `pip install`, no paid APIs, no cloud lock-in). One command concurrently fetches **24 curated public feeds**, deduplicates stories across sources with SQLite, scores them by signal & recency, and outputs:

1. A clean **Markdown daily digest** (`output/digest-YYYY-MM-DD.md`).
2. A **zero-CDN, single-file interactive HTML dashboard** (`output/digest-YYYY-MM-DD.html`) with instant search, category filters, dark/light theme toggle, `localStorage` bookmarks & read-hiding, and one-click Markdown export.

---

## 📸 Dashboard Preview

### Dark Mode
![ai-deals-radar Dark Mode Dashboard](docs/demo-dark.png)

### Light Mode
![ai-deals-radar Light Mode Dashboard](docs/demo-light.png)

---

## ✨ Key Features

- **Zero External Dependencies** — pure Python standard library (`urllib`, `sqlite3`, `xml.etree.ElementTree`, `concurrent.futures`). Works out of the box on Windows, macOS, and Linux.
- **24 Verified Public Sources across 4 Tracks**:
  - **🎁 Deals & Freebies**: V2EX Deals & Freebies, GitHub `free-for-dev`, Hacker News Free/Deals, DealNews Tech, Slickdeals Hot Deals
  - **🤖 AI Tools & Models**: Hugging Face Daily Papers & Blog, Simon Willison, OpenAI News, Google DeepMind Blog, Google AI Blog, HN LLM, Product Hunt
  - **🛠️ Open Source & Dev Tools**: Show HN, Lobsters AI/ML, Ollama / `llama.cpp` / vLLM releases, GitHub Changelog
  - **🦾 Embodied AI & Robotics**: arXiv `cs.RO`, Hugging Face LeRobot Releases, IEEE Spectrum Robotics, HN Robotics
- **SQLite Deduplication & Cross-Source Boosting** — tracks seen URLs and hashes in `data/seen.db`, merges duplicate links across feeds, and boosts stories trending on multiple sources simultaneously.
- **Customizable Keyword Scoring & Mute Filters** — boost high-value signals (`free tier`, `student`, `VLA`, `lerobot`, `限免`, `羊毛`) and mute spam in `config.json`.
- **Dual-Mode Summarization** — works **100% offline at $0** by default; optionally pass `--summarize` with a free **Google Gemini** or any **OpenAI-compatible** API key for a 3-minute executive brief + per-item verdicts (automatically falls back to offline mode on network or key errors).
- **Proxy-Friendly** — supports `--proxy`, `config.json`, or standard `HTTP_PROXY` / `HTTPS_PROXY` environment variables (great for local proxies like Veee, Clash, or corporate networks).

---

## 🚀 Quick Start

### 1. Clone the repository
```bash
git clone https://github.com/EcolOsas/ai-deals-radar.git
cd ai-deals-radar
```

### 2. Run it (no `pip install` required!)

**macOS / Linux:**
```bash
python3 -m radar --open
# or
./run.sh
```

**Windows:**
- Double-click `run.bat` (fetches the latest digest and opens the HTML dashboard in your default browser), or run:
```powershell
python -m radar --open
```
- Want an automatic 9:00 AM daily run on Windows? Run `setup_windows_task.ps1` in PowerShell.

**Optional CLI install (editable):**
```bash
pip install -e . --no-build-isolation
ai-deals-radar --open
```

### 3. Docker (optional)
```bash
docker build -t ai-deals-radar .
docker run --rm \
  -v "$(pwd)/data:/app/data" \
  -v "$(pwd)/output:/app/output" \
  ai-deals-radar --since-hours 48
```

---

## ⚙️ CLI Options

```text
python3 -m radar [options]

  --config PATH        Config file path (default: config.json)
  --since-hours N      Keep items published within the last N hours (default: 48)
  --top N              Max items per category (default: 15)
  --all                Ignore seen database and show all items in the time window
  --summarize          Enable optional LLM summary (Gemini / OpenAI-compatible)
  --open               Automatically open the generated HTML dashboard in browser
  --proxy URL          HTTP/HTTPS proxy URL (e.g. http://127.0.0.1:7890)
  --db PATH            SQLite dedup database path (default: data/seen.db)
  --out-dir PATH       Output directory (default: output)
```

---

## 🌐 Proxy Setup

Proxy resolution follows this precedence: `--proxy` CLI flag > `"proxy"` in `config.json` > `HTTPS_PROXY` / `HTTP_PROXY` environment variables.

```bash
# One-off via CLI
python3 -m radar --proxy http://127.0.0.1:7890 --open
```

Or set `"proxy": "http://127.0.0.1:7890"` once in `config.json`.

---

## 🧠 Optional LLM Summarization

By default, **ai-deals-radar** runs completely offline with zero API keys. To add a 3-minute AI overview and per-item verdicts:

```bash
# Option A: Google Gemini (free tier supported)
export GEMINI_API_KEY="your-key"
python3 -m radar --summarize --open

# Option B: Any OpenAI-compatible endpoint (OpenAI, DeepSeek, Groq, Ollama, etc.)
export OPENAI_API_KEY="your-key"
# Optional custom base URL / model can be configured in config.json under "llm"
python3 -m radar --summarize --open
```

---

## 🏗️ Architecture

```text
config.json (24 feeds + scoring rules)
       │
       ▼
radar/fetcher.py     ── Concurrent HTTP/RSS/Atom/JSON fetching + proxy support
       │
       ▼
radar/scorer.py      ── URL normalization, cross-source dedup, keyword & recency scoring
       │
       ▼
radar/storage.py     ── SQLite seen-item tracking (data/seen.db)
       │
       ▼
radar/summarizer.py  ── Offline Top-5 highlights OR optional Gemini/OpenAI summary
       │
       ▼
radar/renderer.py    ── Markdown digest (.md) + single-file interactive dashboard (.html)
```

---

## 🧪 Running Tests

```bash
python3 -m unittest discover -s tests -v
```

---

## 🤝 Contributing

Contributions are welcome! Want to add a great AI/robotics/deals feed or improve scoring rules? See [CONTRIBUTING.md](CONTRIBUTING.md).

## 📄 License

Released under the [MIT License](LICENSE). Copyright © 2026 Osas Zero (`EcolOsas`).
