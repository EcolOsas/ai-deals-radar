<div align="center">

# 📡 ai-deals-radar｜AI 工具與薅羊毛情報自動聚合器

**專為 AI 工具玩家、薅羊毛達人與具身智慧／機器人開發者打造的本機情報雷達。純 Python 3.9+ 標準函式庫撰寫（零 `pip install`、零外部依賴、零強制付費 API），一鍵產出單檔離線互動 HTML 儀表板。**

[![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![零外部依賴](https://img.shields.io/badge/dependencies-0%20external-22c55e)](pyproject.toml)
[![MIT License](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
[![CI](https://github.com/EcolOsas/ai-deals-radar/actions/workflows/ci.yml/badge.svg)](https://github.com/EcolOsas/ai-deals-radar/actions/workflows/ci.yml)

[English Documentation](README.md) · [Windows 快速開始](#-windows-快速開始3-步驟) · [儀表板預覽](#-儀表板實機截圖) · [選配 AI 摘要](#-選配-llm-智慧摘要) · [貢獻指南](CONTRIBUTING.md)

</div>

---

## 📸 儀表板實機截圖

### 深色模式（Dark Mode）
![ai-deals-radar 深色模式儀表板](docs/demo-dark.png)

### 淺色模式（Light Mode）
![ai-deals-radar 淺色模式儀表板](docs/demo-light.png)

---

## ✨ 核心功能

- **24 個實測可用公開情報源**，涵蓋四大分類：
  - `🎁 薅羊毛與限免`：V2EX 優惠與羊毛、V2EX 限免與贈送、GitHub `free-for-dev`、HN Free/Deals、DealNews 科技優惠、Slickdeals 熱門優惠
  - `🤖 AI 新工具與模型`：Hugging Face Daily Papers、Hugging Face Blog、Simon Willison、OpenAI News、Google DeepMind Blog、Google AI Blog、HN LLM 討論、Product Hunt 新品
  - `🛠️ 開源與開發者資源`：Show HN 新品、Lobsters AI/ML、Ollama / `llama.cpp` / vLLM 版本發布、GitHub Changelog
  - `🦾 具身智慧與機器人`：arXiv `cs.RO` 機器人論文、Hugging Face LeRobot Releases、IEEE Spectrum Robotics、HN 機器人討論
- **SQLite 智慧去重（`data/seen.db`）**：自動記錄看過的網址與雜湊，跨來源重複報導自動合併並加分，每天只看最新未讀情報。
- **中英文關鍵字評分與噪音過濾**：支援 `free tier`、`student`、`VLA`、`lerobot`、`限免`、`羊毛` 等正向加權關鍵字與黑名單過濾。
- **雙模式摘要**：
  - **預設離線模式（零成本）**：免 API Key，自動產出 Top 5 亮點速覽與精簡摘要。
  - **選配 LLM 模式（`--summarize`）**：支援免費 Google Gemini API Key 或任一 OpenAI 相容端點，生成「今日 3 分鐘重點速覽」與「值不值得衝」一句短評；若無 Key 或網路失敗會無痛退回離線模式。
- **雙輸出格式**：
  - `output/digest-YYYY-MM-DD.md`：乾淨好複製的 Markdown 日報。
  - `output/digest-YYYY-MM-DD.html`：**零外部 CDN 的單檔離線互動儀表板**（明暗主題切換、即時搜尋、分類篩選、熱度／時間排序、`localStorage` 收藏與已讀隱藏、一鍵「複製全部收藏為 Markdown」）。

---

## 🚀 Windows 快速開始（3 步驟）

### 步驟 1：下載專案並確認 Python
```bash
git clone https://github.com/EcolOsas/ai-deals-radar.git
cd ai-deals-radar
python --version   # 需 Python 3.9 以上，免 pip install
```

### 步驟 2：設定 Veee（或其他本機代理）
若你在中國大陸環境透過 **Veee**、Clash 等本機代理存取海外來源，任選以下一種方式：

1. **寫進 `config.json`（推薦，一勞永逸）**：打開 `config.json`，將 `"proxy"` 改成你的代理位址，例如：
   ```json
   "proxy": "http://127.0.0.1:7890"
   ```
2. **沿用系統環境變數**：若已設定 `HTTP_PROXY` / `HTTPS_PROXY`，程式會自動讀取。
3. **單次指令指定**：`python -m radar --proxy http://127.0.0.1:7890 --open`

### 步驟 3：一鍵執行
- 直接雙擊 **`run.bat`**，程式會自動抓取最新情報並用瀏覽器開啟今日互動儀表板。
- 想每天早上 **09:00** 自動在背景執行，在 PowerShell 執行：
  ```powershell
  .\setup_windows_task.ps1
  ```

---

## 🐧 macOS / Linux 與 Docker

```bash
# macOS / Linux 直接執行
python3 -m radar --open
# 或
./run.sh

# 也可透過 pip 安裝 CLI 指令（零外部依賴）
pip install -e . --no-build-isolation
ai-deals-radar --open

# Docker 執行
docker build -t ai-deals-radar .
docker run --rm -v "$(pwd)/data:/app/data" -v "$(pwd)/output:/app/output" ai-deals-radar
```

---

## 🧠 選配 LLM 智慧摘要

```powershell
# Windows PowerShell（使用免費 Google Gemini API）
$env:GEMINI_API_KEY="你的_GEMINI_API_KEY"
python -m radar --summarize --open
```

```bash
# macOS / Linux（亦支援 OPENAI_API_KEY 或自訂 OpenAI 相容端點）
export GEMINI_API_KEY="你的_GEMINI_API_KEY"
python3 -m radar --summarize --open
```

---

## 🧪 執行單元測試

```bash
python3 -m unittest discover -s tests -v
```

## 📄 授權條款

採用 [MIT License](LICENSE) 開源授權，歡迎自由修改、二次開發與分享！
