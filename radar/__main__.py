"""CLI entry point for ai-deals-radar (python3 -m radar)."""

from __future__ import annotations

import argparse
import json
import sys
import webbrowser
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Dict, List, Optional

from .fetcher import fetch_all_sources, resolve_proxy
from .models import Item, RunStats, SourceConfig
from .renderer import render_html, render_markdown
from .scorer import process_items
from .storage import SeenStore
from .summarizer import summarize_items


def load_config(config_path: Path) -> Dict[str, object]:
    with config_path.open("r", encoding="utf-8") as fh:
        return json.load(fh)


def parse_args(argv: Optional[List[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="python -m radar",
        description="📡 AI 工具與薅羊毛情報自動聚合器（零付費 API 即可離線運作）",
    )
    parser.add_argument(
        "--config",
        default="config.json",
        help="設定檔路徑（預設：config.json）",
    )
    parser.add_argument(
        "--since-hours",
        type=int,
        default=None,
        help="只保留最近 N 小時內的情報（預設讀取 config.json，通常為 48）",
    )
    parser.add_argument(
        "--top",
        type=int,
        default=None,
        help="每個分類最多收錄筆數（預設讀取 config.json，通常為 15）",
    )
    parser.add_argument(
        "--all",
        action="store_true",
        help="忽略已讀去重資料庫，顯示時間視窗內所有情報",
    )
    parser.add_argument(
        "--summarize",
        action="store_true",
        help="啟用 LLM 智慧摘要（需設定 GEMINI_API_KEY 或 OPENAI_API_KEY，否則自動退回離線模式）",
    )
    parser.add_argument(
        "--open",
        action="store_true",
        help="執行完畢後自動用預設瀏覽器開啟今日 HTML 儀表板",
    )
    parser.add_argument(
        "--proxy",
        default=None,
        help="手動指定 HTTP/HTTPS 代理（例如 http://127.0.0.1:7890），優先於 config.json 與環境變數",
    )
    parser.add_argument(
        "--db",
        default="data/seen.db",
        help="SQLite 去重資料庫路徑（預設：data/seen.db）",
    )
    parser.add_argument(
        "--out-dir",
        default="output",
        help="輸出資料夾（預設：output）",
    )
    return parser.parse_args(argv)


def run(argv: Optional[List[str]] = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8")
        except Exception:
            pass

    args = parse_args(argv)
    config_path = Path(args.config)
    if not config_path.exists():
        print(f"❌ 找不到設定檔：{config_path}", file=sys.stderr)
        return 1

    cfg = load_config(config_path)
    tz_offset = int(cfg.get("timezone_offset_hours", 8))
    tz_label = str(cfg.get("timezone_label", "UTC+8"))
    tz_local = timezone(timedelta(hours=tz_offset))
    now_local = datetime.now(tz_local)
    now_utc = now_local.astimezone(timezone.utc)

    since_hours = (
        args.since_hours
        if args.since_hours is not None
        else int(cfg.get("default_since_hours", 48))
    )
    top_n = (
        args.top
        if args.top is not None
        else int(cfg.get("default_top_per_category", 15))
    )
    timeout = int(cfg.get("request_timeout_seconds", 15))
    max_workers = int(cfg.get("max_workers", 10))
    proxy_url = resolve_proxy(args.proxy, str(cfg.get("proxy") or ""))

    categories: Dict[str, Dict[str, str]] = cfg.get("categories", {})  # type: ignore[assignment]
    category_labels = {k: v.get("label", k) for k, v in categories.items()}

    raw_sources = cfg.get("sources", [])
    sources = [SourceConfig(**s) for s in raw_sources]  # type: ignore[arg-type]
    enabled_sources = [s for s in sources if s.enabled]

    print(f"📡 AI 工具與薅羊毛情報雷達啟動（{now_local.strftime('%Y-%m-%d %H:%M')} {tz_label}）")
    if proxy_url:
        print(f"🌐 使用代理伺服器：{proxy_url}")
    print(f"⏳ 正在並發抓取 {len(enabled_sources)} 個情報來源（時間視窗：最近 {since_hours} 小時）...")

    raw_items, health_list = fetch_all_sources(
        enabled_sources,
        timeout=timeout,
        max_workers=max_workers,
        proxy_url=proxy_url,
    )

    ok_count = sum(1 for h in health_list if h.ok)
    fail_count = len(health_list) - ok_count
    print(f"✅ 抓取完成：來源健康度 {ok_count}/{len(health_list)}，原始項目 {len(raw_items)} 筆")
    for h in health_list:
        if not h.ok:
            print(f"   ⚠️  失敗來源：{h.source_name} ({h.error})")

    scoring_cfg: Dict[str, object] = cfg.get("scoring", {})  # type: ignore[assignment]
    processed, after_time = process_items(
        raw_items,
        enabled_sources,
        scoring_cfg,
        since_hours=since_hours,
        now=now_utc,
    )

    with SeenStore(args.db) as store:
        seen_hashes, seen_urls = store.get_seen_keys()
        new_items: List[Item] = []
        for it in processed:
            already = (it.item_hash in seen_hashes) or (it.normalized_url in seen_urls)
            it.is_new = not already
            if it.is_new:
                new_items.append(it)

        selected_pool = processed if args.all else new_items
        grouped: Dict[str, List[Item]] = {k: [] for k in categories.keys()}
        for it in selected_pool:
            if it.category not in grouped:
                grouped[it.category] = []
            if len(grouped[it.category]) < top_n:
                grouped[it.category].append(it)

        displayed_flat: List[Item] = []
        for cat_items in grouped.values():
            displayed_flat.extend(cat_items)

        store.mark_seen(processed)

    llm_cfg: Dict[str, object] = cfg.get("llm", {})  # type: ignore[assignment]
    overview_md, llm_used, llm_provider, llm_warn = summarize_items(
        displayed_flat,
        category_labels=category_labels,
        llm_cfg=llm_cfg,
        use_llm=args.summarize,
        proxy_url=proxy_url,
    )
    if llm_warn:
        print(f"ℹ️  {llm_warn}")

    stats = RunStats(
        generated_at=now_local,
        timezone_label=tz_label,
        total_sources=len(health_list),
        succeeded_sources=ok_count,
        failed_sources=fail_count,
        total_fetched=len(raw_items),
        after_time_filter=after_time,
        after_dedup=len(processed),
        new_items=len(new_items),
        displayed_items=len(displayed_flat),
        category_counts={k: len(v) for k, v in grouped.items()},
        llm_used=llm_used,
        llm_provider=llm_provider,
        overview_markdown=overview_md,
    )

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    date_slug = now_local.strftime("%Y-%m-%d")
    md_path = out_dir / f"digest-{date_slug}.md"
    html_path = out_dir / f"digest-{date_slug}.html"

    md_content = render_markdown(grouped, categories, stats, health_list, tz_offset_hours=tz_offset)
    html_content = render_html(grouped, categories, stats, health_list, tz_offset_hours=tz_offset)

    md_path.write_text(md_content, encoding="utf-8")
    html_path.write_text(html_content, encoding="utf-8")

    print("\n📊 各分類收錄統計：")
    for k, meta in categories.items():
        print(f"   - {meta.get('label', k)}：{len(grouped.get(k, []))} 筆")
    print(f"\n📝 Markdown 日報：{md_path.resolve()}")
    print(f"🌐 HTML 互動儀表板：{html_path.resolve()}")

    if args.open:
        try:
            webbrowser.open(html_path.resolve().as_uri())
        except Exception as exc:
            print(f"⚠️  無法自動開啟瀏覽器：{exc}")

    return 0


def main(argv: Optional[List[str]] = None) -> None:
    """Console script entry point for `ai-deals-radar`."""
    raise SystemExit(run(argv))


if __name__ == "__main__":
    main()
