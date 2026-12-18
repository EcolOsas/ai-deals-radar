# Launch Posts for ai-deals-radar

Repository URL: https://github.com/EcolOsas/ai-deals-radar

---

## 1. X (Twitter) — Traditional Chinese (Under 280 chars, ready to post)

```text
寫了一個零依賴的本地開源工具 ai-deals-radar 📡
純 Python 標準庫（免 pip install、免付費 API），一鍵抓 24 個 AI 工具／開源發布／機器人論文／薅羊毛情報源，自動 SQLite 去重＋產出單檔離線互動儀表板（支援深淺色、搜尋、收藏匯出）。

完全開源免費，歡迎來玩順手給顆 Star ⭐
https://github.com/EcolOsas/ai-deals-radar
```

---

## 2. X (Twitter) — English (Under 280 chars)

```text
Just open-sourced ai-deals-radar 📡

A zero-dependency Python aggregator for AI tools, OSS releases, robotics papers & free-tier deals.

• 24 public feeds, 0 pip installs, $0/mo
• SQLite cross-source dedup
• Single-file offline HTML dashboard (dark/light + search)

Try it & drop a ⭐:
https://github.com/EcolOsas/ai-deals-radar
```

---

## 3. Show HN

**Title:**
`Show HN: ai-deals-radar – Zero-dependency Python aggregator for AI tools, robotics & dev deals`

**Body:**
```text
Hi HN,

I built ai-deals-radar because I was tired of checking 20+ feeds every morning for new AI releases, robotics papers (arXiv cs.RO / LeRobot), open-source launches (Ollama, llama.cpp, vLLM, Show HN), and developer freebies/deals.

The whole tool is written strictly with the Python 3.9+ standard library — zero external dependencies, no pip install, and no paid APIs required.

What it does:
- Concurrently fetches 24 public RSS/Atom/JSON feeds (with HTTP/HTTPS proxy support).
- Normalizes URLs, deduplicates across sources using SQLite, and boosts stories appearing on multiple feeds.
- Scores items with customizable keyword weights and mute filters in config.json.
- Outputs a Markdown digest plus a zero-CDN, single-file interactive HTML dashboard (dark/light mode, instant search, category filters, localStorage bookmarks & read-hiding, and one-click Markdown export).
- Optionally supports --summarize with a free Gemini or OpenAI-compatible API key, gracefully falling back to offline mode if unavailable.

Repo (MIT): https://github.com/EcolOsas/ai-deals-radar

Would love feedback on the architecture, additional high-signal feeds to include, or scoring heuristics!
```

---

## 4. V2EX (分享創造)

**標題：**
`[開源] ai-deals-radar：零依賴 Python 本地情報聚合器，一鍵抓 24 個 AI 工具／開源發布／薅羊毛／機器人情報源，產出離線互動儀表板`

**內文：**
```text
每天刷 V2EX 羊毛/限免、HN、Hugging Face、arXiv 和各種開源專案 release 太花時間，於是順手寫了一個純本地運行的情報聚合器並開源了：

GitHub：https://github.com/EcolOsas/ai-deals-radar

特點：
1. 純 Python 3.9+ 標準庫，零第三方依賴（免 pip install、免付費 API）。
2. 內建 24 個實測可用的公開源，分為 4 大類：薅羊毛與限免（含 V2EX 優惠/限免、free-for-dev、DealNews、Slickdeals）、AI 新工具與模型、開源開發者資源（Ollama/llama.cpp/vLLM 等）、具身智慧與機器人（arXiv cs.RO / LeRobot）。
3. 內建 SQLite 去重 + 跨來源重複加權 + 中英文關鍵字評分與噪音過濾。
4. 輸出 Markdown 日報 + 零 CDN 單檔離線互動 HTML 儀表板（明暗主題、即時搜尋、分類篩選、收藏與已讀隱藏、一鍵複製收藏為 Markdown）。
5. 支援本地代理（config.json / --proxy / 環境變數）與 Windows 雙擊 run.bat / 定時任務，也支援選配免費 Gemini 或 OpenAI 相容 API 生成每日重點摘要。

MIT 授權開源，歡迎試用、PR 新增情報源，覺得好用順手點個 Star 支持一下！
```
