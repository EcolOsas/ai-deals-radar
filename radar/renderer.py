"""Render Markdown daily digest and interactive standalone HTML dashboard."""

from __future__ import annotations

import html
import json
import re
from typing import Dict, List

from .models import Item, RunStats, SourceHealth


def render_markdown(
    grouped_items: Dict[str, List[Item]],
    categories: Dict[str, Dict[str, str]],
    stats: RunStats,
    health_list: List[SourceHealth],
    tz_offset_hours: int = 8,
) -> str:
    """Render a clean, copy-friendly Traditional Chinese Markdown digest."""
    gen_str = stats.generated_at.strftime("%Y-%m-%d %H:%M")
    bt = chr(96)
    lines: List[str] = [
        f"# 📡 AI 工具與薅羊毛情報日報（{stats.generated_at.strftime('%Y-%m-%d')}）",
        "",
        f"> 產生時間：{gen_str}（{stats.timezone_label}）｜"
        f"來源健康度：**{stats.succeeded_sources}/{stats.total_sources}**｜"
        f"總抓取：{stats.total_fetched} 筆｜"
        f"去重後：{stats.after_dedup} 筆｜"
        f"本次新情報：**{stats.new_items}** 筆｜"
        f"收錄顯示：**{stats.displayed_items}** 筆",
        "",
    ]

    if stats.llm_used:
        lines.append(f"## ✨ 今日 3 分鐘重點速覽（{stats.llm_provider}）")
    else:
        lines.append("## ⚡ 今日亮點速覽（離線模式）")
    lines.append("")
    lines.append(stats.overview_markdown)
    lines.append("")

    for cat_key, cat_meta in categories.items():
        label = cat_meta.get("label", cat_key)
        desc = cat_meta.get("description", "")
        cat_items = grouped_items.get(cat_key, [])
        lines.append(f"## {label}（{len(cat_items)} 筆）")
        if desc:
            lines.append(f"*{desc}*")
        lines.append("")
        if not cat_items:
            lines.append("_本分類在目前時間視窗內無新增項目。_")
            lines.append("")
            continue
        for idx, it in enumerate(cat_items, 1):
            ts = it.published_utc8_str(tz_offset_hours)
            new_badge = " 🆕" if it.is_new else ""
            tags_str = " ".join(f"{bt}{t}{bt}" for t in it.tags)
            sources_str = " / ".join(it.cross_sources) if it.cross_sources else it.source_name
            lines.append(f"### {idx}. [{it.title}]({it.url}){new_badge}")
            meta = f"- **分數**：{bt}{it.score}{bt} ｜ **來源**：{sources_str} ｜ **時間**：{ts}（{stats.timezone_label}）"
            if tags_str:
                meta += f" ｜ **標籤**：{tags_str}"
            lines.append(meta)
            if it.llm_verdict:
                lines.append(f"- **值不值得衝**：{it.llm_verdict}")
            if it.summary:
                lines.append(f"- **摘要**：{it.summary}")
            lines.append("")

    lines.append("## 🩺 來源連線健康度")
    lines.append("")
    lines.append("| 狀態 | 來源 | 分類 | 抓取筆數 | 耗時 (ms) | 備註 |")
    lines.append("| :--- | :--- | :--- | ---: | ---: | :--- |")
    for h in health_list:
        icon = "✅" if h.ok else "❌"
        cat_label = categories.get(h.category, {}).get("label", h.category)
        note = h.error if h.error else "正常"
        lines.append(f"| {icon} | {h.source_name} | {cat_label} | {h.item_count} | {h.elapsed_ms} | {note} |")
    lines.append("")
    return "\n".join(lines)


def _safe_json_for_script(obj: object) -> str:
    return json.dumps(obj, ensure_ascii=False).replace("</", "<\\/")


def render_html(
    grouped_items: Dict[str, List[Item]],
    categories: Dict[str, Dict[str, str]],
    stats: RunStats,
    health_list: List[SourceHealth],
    tz_offset_hours: int = 8,
) -> str:
    """Render an interactive single-file HTML dashboard with zero external CDNs."""
    date_str = stats.generated_at.strftime("%Y-%m-%d")
    gen_str = stats.generated_at.strftime("%Y-%m-%d %H:%M")

    flat_items = []
    for cat_key, cat_items in grouped_items.items():
        cat_label = categories.get(cat_key, {}).get("label", cat_key)
        for it in cat_items:
            flat_items.append(
                {
                    "id": it.item_hash,
                    "title": it.title,
                    "url": it.url,
                    "category": cat_key,
                    "categoryLabel": cat_label,
                    "source": " / ".join(it.cross_sources) if it.cross_sources else it.source_name,
                    "published": it.published_utc8_str(tz_offset_hours),
                    "timestamp": int(it.published_at.timestamp()),
                    "score": it.score,
                    "tags": it.tags,
                    "summary": it.summary,
                    "verdict": it.llm_verdict,
                    "isNew": it.is_new,
                }
            )

    cat_meta_list = [
        {
            "key": k,
            "label": v.get("label", k),
            "count": len(grouped_items.get(k, [])),
        }
        for k, v in categories.items()
    ]

    health_rows_html = []
    for h in health_list:
        status_cls = "ok" if h.ok else "fail"
        status_txt = "正常" if h.ok else "失敗"
        cat_label = categories.get(h.category, {}).get("label", h.category)
        err_txt = html.escape(h.error) if h.error else "—"
        health_rows_html.append(
            "<tr>"
            + f"<td><span class='pill-{status_cls}'>{status_txt}</span></td>"
            + f"<td>{html.escape(h.source_name)}</td>"
            + f"<td>{html.escape(cat_label)}</td>"
            + f"<td class='num'>{h.item_count}</td>"
            + f"<td class='num'>{h.elapsed_ms} ms</td>"
            + f"<td class='muted'>{err_txt}</td>"
            + "</tr>"
        )

    def _format_overview_line(text: str) -> str:
        cleaned = re.sub(r"^[-*•]\s+", "", text.strip())
        escaped = html.escape(cleaned)
        escaped = re.sub(
            r"\[([^\]]+)\]\((https?://[^)\s]+)\)",
            r'<a href="\2" target="_blank" rel="noopener noreferrer">\1</a>',
            escaped,
        )
        escaped = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", escaped)
        return escaped

    overview_lines = []
    for raw_line in stats.overview_markdown.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        overview_lines.append(f"<li>{_format_overview_line(line)}</li>")
    overview_html = "".join(overview_lines)
    overview_title = (
        f"✨ 今日 3 分鐘重點速覽（{html.escape(stats.llm_provider)}）"
        if stats.llm_used
        else "⚡ 今日亮點速覽（離線零成本模式）"
    )

    items_json = _safe_json_for_script(flat_items)
    cats_json = _safe_json_for_script(cat_meta_list)

    template = """<!DOCTYPE html>
<html lang="zh-Hant" data-theme="dark">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>📡 AI 工具與薅羊毛情報雷達 — __DATE_STR__</title>
<style>
  :root {
    --bg: #0b0f17;
    --bg-card: #121826;
    --bg-soft: #1a2234;
    --border: #253047;
    --text: #e6edf7;
    --muted: #93a4c3;
    --accent: #38bdf8;
    --accent-soft: rgba(56, 189, 248, 0.14);
    --green: #34d399;
    --amber: #fbbf24;
    --red: #f87171;
    --shadow: 0 8px 24px rgba(0, 0, 0, 0.35);
  }
  [data-theme="light"] {
    --bg: #f4f7fb;
    --bg-card: #ffffff;
    --bg-soft: #eef2f8;
    --border: #d8e1ef;
    --text: #0f172a;
    --muted: #52627a;
    --accent: #0284c7;
    --accent-soft: rgba(2, 132, 199, 0.12);
    --green: #059669;
    --amber: #d97706;
    --red: #dc2626;
    --shadow: 0 6px 18px rgba(15, 23, 42, 0.08);
  }
  * { box-sizing: border-box; }
  body {
    margin: 0;
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", "Microsoft JhengHei", "PingFang TC", sans-serif;
    background: var(--bg);
    color: var(--text);
    line-height: 1.55;
  }
  .wrap { max-width: 1180px; margin: 0 auto; padding: 24px 18px 64px; }
  header {
    display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center;
    gap: 14px; margin-bottom: 20px;
  }
  h1 { margin: 0; font-size: 1.55rem; letter-spacing: -0.01em; }
  .subtitle { color: var(--muted); font-size: 0.9rem; margin-top: 4px; }
  .header-actions { display: flex; gap: 10px; flex-wrap: wrap; }
  button, select, input {
    font: inherit; color: var(--text); background: var(--bg-card);
    border: 1px solid var(--border); border-radius: 10px;
  }
  .btn {
    padding: 8px 14px; cursor: pointer; font-size: 0.88rem; font-weight: 600;
    transition: background 0.15s, border-color 0.15s, transform 0.1s;
  }
  .btn:hover { border-color: var(--accent); background: var(--bg-soft); }
  .btn-primary { background: var(--accent); color: #06131f; border-color: var(--accent); }
  .btn-primary:hover { opacity: 0.92; background: var(--accent); }
  .stats-grid {
    display: grid; grid-template-columns: repeat(auto-fit, minmax(175px, 1fr));
    gap: 12px; margin-bottom: 18px;
  }
  .stat-card {
    background: var(--bg-card); border: 1px solid var(--border); border-radius: 14px;
    padding: 14px 16px; box-shadow: var(--shadow);
  }
  .stat-label { color: var(--muted); font-size: 0.8rem; }
  .stat-value { font-size: 1.55rem; font-weight: 700; margin-top: 4px; }
  .overview {
    background: var(--bg-card); border: 1px solid var(--border); border-left: 4px solid var(--accent);
    border-radius: 14px; padding: 16px 18px; margin-bottom: 20px; box-shadow: var(--shadow);
  }
  .overview h2 { margin: 0 0 10px; font-size: 1.05rem; }
  .overview ul { margin: 0; padding-left: 18px; color: var(--text); font-size: 0.92rem; }
  .overview li { margin-bottom: 5px; }
  .overview a { color: var(--accent); text-decoration: none; }
  .overview a:hover { text-decoration: underline; }
  .toolbar {
    display: flex; flex-wrap: wrap; gap: 10px; align-items: center;
    margin-bottom: 14px;
  }
  .search-box { flex: 1 1 240px; padding: 9px 13px; }
  .select-box { padding: 9px 12px; cursor: pointer; }
  .pills { display: flex; flex-wrap: wrap; gap: 8px; margin-bottom: 18px; }
  .pill {
    padding: 7px 13px; border-radius: 999px; cursor: pointer; font-size: 0.86rem;
    background: var(--bg-card); border: 1px solid var(--border); color: var(--muted);
    font-weight: 600;
  }
  .pill.active { background: var(--accent-soft); border-color: var(--accent); color: var(--accent); }
  .grid {
    display: grid; grid-template-columns: repeat(auto-fill, minmax(340px, 1fr));
    gap: 14px;
  }
  .card {
    background: var(--bg-card); border: 1px solid var(--border); border-radius: 14px;
    padding: 16px; display: flex; flex-direction: column; gap: 10px;
    box-shadow: var(--shadow); transition: border-color 0.15s, transform 0.15s;
  }
  .card:hover { border-color: var(--accent); transform: translateY(-2px); }
  .card.is-read { opacity: 0.55; }
  .card-top { display: flex; justify-content: space-between; align-items: center; gap: 8px; font-size: 0.78rem; }
  .cat-badge { background: var(--bg-soft); padding: 3px 9px; border-radius: 999px; color: var(--text); font-weight: 600; }
  .score-badge { background: var(--accent-soft); color: var(--accent); padding: 3px 9px; border-radius: 999px; font-weight: 700; }
  .new-dot { color: var(--green); font-weight: 700; margin-left: 6px; }
  .card-title { margin: 0; font-size: 1.02rem; line-height: 1.4; }
  .card-title a { color: var(--text); text-decoration: none; }
  .card-title a:hover { color: var(--accent); text-decoration: underline; }
  .verdict {
    background: rgba(52, 211, 153, 0.12); border: 1px solid rgba(52, 211, 153, 0.3);
    color: var(--green); padding: 6px 10px; border-radius: 8px; font-size: 0.85rem; font-weight: 600;
  }
  .summary { margin: 0; color: var(--muted); font-size: 0.88rem; flex: 1; }
  .tags { display: flex; flex-wrap: wrap; gap: 6px; }
  .tag { font-size: 0.75rem; padding: 2px 8px; border-radius: 6px; background: var(--bg-soft); color: var(--muted); }
  .card-foot {
    display: flex; justify-content: space-between; align-items: center; gap: 8px;
    border-top: 1px solid var(--border); padding-top: 10px; font-size: 0.78rem; color: var(--muted);
  }
  .card-actions { display: flex; gap: 6px; flex-shrink: 0; }
  .mini-btn { padding: 4px 9px; border-radius: 8px; font-size: 0.78rem; cursor: pointer; white-space: nowrap; flex-shrink: 0; }
  .mini-btn.saved { border-color: var(--amber); color: var(--amber); background: rgba(251, 191, 36, 0.12); }
  .mini-btn.read-on { border-color: var(--green); color: var(--green); }
  details.health {
    margin-top: 28px; background: var(--bg-card); border: 1px solid var(--border);
    border-radius: 14px; padding: 14px 16px;
  }
  details.health summary { cursor: pointer; font-weight: 700; font-size: 0.96rem; }
  table { width: 100%; border-collapse: collapse; margin-top: 12px; font-size: 0.84rem; }
  th, td { text-align: left; padding: 8px 10px; border-bottom: 1px solid var(--border); }
  td.num, th.num { text-align: right; }
  .pill-ok { color: var(--green); font-weight: 700; }
  .pill-fail { color: var(--red); font-weight: 700; }
  .muted { color: var(--muted); }
  .empty { text-align: center; padding: 40px 16px; color: var(--muted); }
  #toast {
    position: fixed; right: 20px; bottom: 20px; background: var(--accent); color: #06131f;
    padding: 10px 16px; border-radius: 10px; font-weight: 700; opacity: 0; pointer-events: none;
    transition: opacity 0.2s; box-shadow: var(--shadow);
  }
  #toast.show { opacity: 1; }
</style>
</head>
<body>
<div class="wrap">
  <header>
    <div>
      <h1>📡 AI 工具與薅羊毛情報雷達</h1>
      <div class="subtitle">產生時間：__GEN_STR__（__TZ_LABEL__）｜離線單檔儀表板</div>
    </div>
    <div class="header-actions">
      <button class="btn btn-primary" id="copyBookmarksBtn">📋 複製全部收藏為 Markdown</button>
      <button class="btn" id="themeBtn">🌗 切換明暗主題</button>
    </div>
  </header>

  <section class="stats-grid">
    <div class="stat-card"><div class="stat-label">來源健康度</div><div class="stat-value" style="color:var(--green)">__SRC_OK__/__SRC_TOTAL__</div></div>
    <div class="stat-card"><div class="stat-label">總抓取筆數</div><div class="stat-value">__TOTAL_FETCHED__</div></div>
    <div class="stat-card"><div class="stat-label">本次新增情報</div><div class="stat-value" style="color:var(--accent)">__NEW_ITEMS__</div></div>
    <div class="stat-card"><div class="stat-label">收錄顯示</div><div class="stat-value">__DISPLAYED__</div></div>
    <div class="stat-card"><div class="stat-label">我的收藏</div><div class="stat-value" id="savedCountStat" style="color:var(--amber)">0</div></div>
  </section>

  <section class="overview">
    <h2>__OVERVIEW_TITLE__</h2>
    <ul>__OVERVIEW_HTML__</ul>
  </section>

  <div class="toolbar">
    <input class="search-box" id="searchInput" type="search" placeholder="🔎 即時搜尋標題、摘要、來源或標籤（例如：free、VLA、Gemini、免費）…" />
    <select class="select-box" id="sortSelect">
      <option value="score">排序：熱度分數高→低</option>
      <option value="time">排序：發布時間新→舊</option>
    </select>
    <button class="btn" id="onlySavedBtn">⭐ 只看收藏</button>
    <button class="btn" id="hideReadBtn">👁️ 隱藏已讀</button>
  </div>

  <div class="pills" id="categoryPills"></div>
  <main class="grid" id="cardsGrid"></main>

  <details class="health">
    <summary>🩺 來源連線健康度明細（__SRC_OK__/__SRC_TOTAL__ 成功）</summary>
    <table>
      <thead><tr><th>狀態</th><th>來源名稱</th><th>分類</th><th class="num">筆數</th><th class="num">耗時</th><th>備註</th></tr></thead>
      <tbody>__HEALTH_ROWS__</tbody>
    </table>
  </details>
</div>
<div id="toast">已複製到剪貼簿！</div>

<script>
const ITEMS = __ITEMS_JSON__;
const CATEGORIES = __CATS_JSON__;
const DATE_STR = "__DATE_STR__";
const LS_SAVED = "ai_deals_radar_saved_v1";
const LS_READ = "ai_deals_radar_read_v1";
const LS_THEME = "ai_deals_radar_theme_v1";

function safeGet(key, fallback) {
  try {
    var v = window.localStorage.getItem(key);
    return v !== null ? v : fallback;
  } catch (e) {
    return fallback;
  }
}

function safeSet(key, val) {
  try {
    window.localStorage.setItem(key, val);
  } catch (e) {}
}

var state = {
  category: "all",
  query: "",
  sort: "score",
  onlySaved: false,
  hideRead: false,
  saved: new Set(JSON.parse(safeGet(LS_SAVED, "[]"))),
  read: new Set(JSON.parse(safeGet(LS_READ, "[]")))
};

function saveState() {
  safeSet(LS_SAVED, JSON.stringify(Array.from(state.saved)));
  safeSet(LS_READ, JSON.stringify(Array.from(state.read)));
}

function showToast(msg) {
  var el = document.getElementById("toast");
  el.textContent = msg;
  el.classList.add("show");
  setTimeout(function() { el.classList.remove("show"); }, 2000);
}

function applyTheme(t) {
  document.documentElement.setAttribute("data-theme", t);
  safeSet(LS_THEME, t);
}
applyTheme(safeGet(LS_THEME, document.documentElement.getAttribute("data-theme") || "dark"));

document.getElementById("themeBtn").addEventListener("click", function() {
  var cur = document.documentElement.getAttribute("data-theme");
  applyTheme(cur === "dark" ? "light" : "dark");
});

function renderPills() {
  var host = document.getElementById("categoryPills");
  host.innerHTML = "";
  var allBtn = document.createElement("button");
  allBtn.className = "pill" + (state.category === "all" ? " active" : "");
  allBtn.textContent = "全部（" + ITEMS.length + "）";
  allBtn.onclick = function() { state.category = "all"; render(); };
  host.appendChild(allBtn);

  CATEGORIES.forEach(function(c) {
    var b = document.createElement("button");
    b.className = "pill" + (state.category === c.key ? " active" : "");
    b.textContent = c.label + "（" + c.count + "）";
    b.onclick = function() { state.category = c.key; render(); };
    host.appendChild(b);
  });
}

function render() {
  renderPills();
  var savedInView = ITEMS.filter(function(x) { return state.saved.has(x.id); }).length;
  document.getElementById("savedCountStat").textContent = String(savedInView);

  var q = state.query.trim().toLowerCase();
  var list = ITEMS.filter(function(it) {
    if (state.category !== "all" && it.category !== state.category) return false;
    if (state.onlySaved && !state.saved.has(it.id)) return false;
    if (state.hideRead && state.read.has(it.id)) return false;
    if (q) {
      var hay = (it.title + " " + it.summary + " " + it.source + " " + it.tags.join(" ")).toLowerCase();
      if (hay.indexOf(q) === -1) return false;
    }
    return true;
  });

  if (state.sort === "time") {
    list.sort(function(a, b) { return (b.timestamp - a.timestamp) || (b.score - a.score); });
  } else {
    list.sort(function(a, b) { return (b.score - a.score) || (b.timestamp - a.timestamp); });
  }

  var grid = document.getElementById("cardsGrid");
  grid.innerHTML = "";
  if (!list.length) {
    var empty = document.createElement("div");
    empty.className = "empty";
    empty.textContent = "沒有符合篩選條件的情報項目。";
    grid.appendChild(empty);
    return;
  }

  list.forEach(function(it) {
    var isSaved = state.saved.has(it.id);
    var isRead = state.read.has(it.id);

    var card = document.createElement("article");
    card.className = "card" + (isRead ? " is-read" : "");

    var top = document.createElement("div");
    top.className = "card-top";
    var left = document.createElement("div");
    var catSpan = document.createElement("span");
    catSpan.className = "cat-badge";
    catSpan.textContent = it.categoryLabel;
    left.appendChild(catSpan);
    if (it.isNew) {
      var nd = document.createElement("span");
      nd.className = "new-dot";
      nd.textContent = "NEW";
      left.appendChild(nd);
    }
    var scoreSpan = document.createElement("span");
    scoreSpan.className = "score-badge";
    scoreSpan.textContent = "分數 " + it.score;
    top.appendChild(left);
    top.appendChild(scoreSpan);
    card.appendChild(top);

    var h3 = document.createElement("h3");
    h3.className = "card-title";
    var a = document.createElement("a");
    a.href = it.url;
    a.target = "_blank";
    a.rel = "noopener noreferrer";
    a.textContent = it.title;
    h3.appendChild(a);
    card.appendChild(h3);

    if (it.verdict) {
      var v = document.createElement("div");
      v.className = "verdict";
      v.textContent = "💡 " + it.verdict;
      card.appendChild(v);
    }

    if (it.summary) {
      var p = document.createElement("p");
      p.className = "summary";
      p.textContent = it.summary;
      card.appendChild(p);
    }

    if (it.tags && it.tags.length) {
      var tagsDiv = document.createElement("div");
      tagsDiv.className = "tags";
      it.tags.forEach(function(t) {
        var ts = document.createElement("span");
        ts.className = "tag";
        ts.textContent = "#" + t;
        tagsDiv.appendChild(ts);
      });
      card.appendChild(tagsDiv);
    }

    var foot = document.createElement("div");
    foot.className = "card-foot";
    var meta = document.createElement("div");
    meta.textContent = it.source + " · " + it.published;
    var acts = document.createElement("div");
    acts.className = "card-actions";

    var saveBtn = document.createElement("button");
    saveBtn.className = "mini-btn" + (isSaved ? " saved" : "");
    saveBtn.textContent = isSaved ? "★ 已收藏" : "☆ 收藏";
    saveBtn.onclick = function() {
      if (state.saved.has(it.id)) state.saved.delete(it.id);
      else state.saved.add(it.id);
      saveState();
      render();
    };

    var readBtn = document.createElement("button");
    readBtn.className = "mini-btn" + (isRead ? " read-on" : "");
    readBtn.textContent = isRead ? "✓ 已讀" : "標記已讀";
    readBtn.onclick = function() {
      if (state.read.has(it.id)) state.read.delete(it.id);
      else state.read.add(it.id);
      saveState();
      render();
    };

    acts.appendChild(saveBtn);
    acts.appendChild(readBtn);
    foot.appendChild(meta);
    foot.appendChild(acts);
    card.appendChild(foot);
    grid.appendChild(card);
  });
}

document.getElementById("searchInput").addEventListener("input", function(e) {
  state.query = e.target.value;
  render();
});
document.getElementById("sortSelect").addEventListener("change", function(e) {
  state.sort = e.target.value;
  render();
});
document.getElementById("onlySavedBtn").addEventListener("click", function(e) {
  state.onlySaved = !state.onlySaved;
  e.target.classList.toggle("btn-primary", state.onlySaved);
  render();
});
document.getElementById("hideReadBtn").addEventListener("click", function(e) {
  state.hideRead = !state.hideRead;
  e.target.classList.toggle("btn-primary", state.hideRead);
  render();
});
document.getElementById("copyBookmarksBtn").addEventListener("click", function() {
  var savedItems = ITEMS.filter(function(x) { return state.saved.has(x.id); });
  if (!savedItems.length) {
    showToast("目前還沒有收藏任何項目喔！");
    return;
  }
  var lines = ["# ⭐ AI 工具與薅羊毛收藏清單（" + DATE_STR + "）", ""];
  savedItems.forEach(function(x, i) {
    lines.push((i + 1) + ". **" + x.categoryLabel + "**｜[" + x.title + "](" + x.url + ")（來源：" + x.source + "，分數：" + x.score + "）");
  });
  var md = lines.join("\\n");
  if (navigator.clipboard && navigator.clipboard.writeText) {
    navigator.clipboard.writeText(md).then(function() {
      showToast("已複製 " + savedItems.length + " 筆收藏為 Markdown！");
    }).catch(function() {
      fallbackCopy(md, savedItems.length);
    });
  } else {
    fallbackCopy(md, savedItems.length);
  }
});

function fallbackCopy(text, count) {
  var ta = document.createElement("textarea");
  ta.value = text;
  document.body.appendChild(ta);
  ta.select();
  document.execCommand("copy");
  document.body.removeChild(ta);
  showToast("已複製 " + count + " 筆收藏為 Markdown！");
}

render();
</script>
</body>
</html>
"""

    replacements = {
        "__DATE_STR__": html.escape(date_str),
        "__GEN_STR__": html.escape(gen_str),
        "__TZ_LABEL__": html.escape(stats.timezone_label),
        "__SRC_OK__": str(stats.succeeded_sources),
        "__SRC_TOTAL__": str(stats.total_sources),
        "__TOTAL_FETCHED__": str(stats.total_fetched),
        "__NEW_ITEMS__": str(stats.new_items),
        "__DISPLAYED__": str(stats.displayed_items),
        "__OVERVIEW_TITLE__": overview_title,
        "__OVERVIEW_HTML__": overview_html,
        "__HEALTH_ROWS__": "".join(health_rows_html),
        "__ITEMS_JSON__": items_json,
        "__CATS_JSON__": cats_json,
    }
    out = template
    for key, val in replacements.items():
        out = out.replace(key, val)
    return out
