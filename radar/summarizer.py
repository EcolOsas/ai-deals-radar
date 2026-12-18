"""Dual-mode summarizer: zero-API offline mode + optional Gemini / OpenAI-compatible LLM."""

from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.request
from typing import Dict, List, Optional, Tuple

from .fetcher import build_opener
from .models import Item


def build_offline_overview(items: List[Item], category_labels: Dict[str, str]) -> str:
    """Generate a clean Traditional Chinese Top-5 highlight summary without any API key."""
    if not items:
        return "本次抓取沒有符合條件的新情報，建議放寬 --since-hours 或加上 --all 查看歷史項目。"
    top_items = sorted(items, key=lambda x: (-x.score, -x.published_at.timestamp()))[:5]
    lines = ["以下為系統依關鍵字權重、時效性與社群熱度自動篩出的 Top 5 重點："]
    for idx, it in enumerate(top_items, 1):
        cat_label = category_labels.get(it.category, it.category)
        tag_str = f"（標籤：{', '.join(it.tags[:3])}）" if it.tags else ""
        lines.append(f"{idx}. **{cat_label}**｜[{it.title}]({it.url}) — 分數 {it.score}{tag_str}")
    return "\n".join(lines)


def _extract_json_block(text: str) -> Optional[Dict[str, object]]:
    cleaned = text.strip()
    fence = chr(96) * 3
    pattern = fence + r"(?:json)?\s*(\{.*?\})\s*" + fence
    m = re.search(pattern, cleaned, re.DOTALL)
    if m:
        cleaned = m.group(1)
    try:
        obj = json.loads(cleaned)
        return obj if isinstance(obj, dict) else None
    except Exception:
        start = cleaned.find("{")
        end = cleaned.rfind("}")
        if start != -1 and end > start:
            try:
                obj = json.loads(cleaned[start : end + 1])
                return obj if isinstance(obj, dict) else None
            except Exception:
                return None
    return None


def _build_prompt(items: List[Item], category_labels: Dict[str, str]) -> str:
    payload = []
    for idx, it in enumerate(items):
        payload.append(
            {
                "id": idx,
                "category": category_labels.get(it.category, it.category),
                "source": it.source_name,
                "title": it.title,
                "summary": it.summary[:180],
                "score": it.score,
            }
        )
    return (
        "你是一位專門幫工程師與機器人開發者整理情報的資深編輯。請一律使用「繁體中文」回覆。\n"
        "請根據下方最新抓取的情報清單，輸出純 JSON（不要多餘前言），格式如下：\n"
        "{\n"
        '  "overview": "用 3 到 5 條精簡重點條列寫出『今日 3 分鐘重點速覽』，點出最值得關注的羊毛、AI 新工具或機器人突破",\n'
        '  "verdicts": {"0": "一句話『值不值得衝』短評（25字內）", "1": "..."}\n'
        "}\n\n"
        f"情報清單：\n{json.dumps(payload, ensure_ascii=False)}"
    )


def _call_gemini(
    prompt: str,
    api_key: str,
    model: str,
    proxy_url: Optional[str],
    timeout: int = 45,
) -> Dict[str, object]:
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"
    body = json.dumps(
        {
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {"temperature": 0.3, "responseMimeType": "application/json"},
        }
    ).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=body,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    opener = build_opener(proxy_url)
    with opener.open(req, timeout=timeout) as resp:
        data = json.loads(resp.read().decode("utf-8", errors="replace"))
    candidates = data.get("candidates") or []
    text = candidates[0]["content"]["parts"][0]["text"]
    parsed = _extract_json_block(text)
    if not parsed:
        raise ValueError("Gemini 回傳格式非有效 JSON")
    return parsed


def _call_openai_compat(
    prompt: str,
    api_key: str,
    model: str,
    base_url: str,
    proxy_url: Optional[str],
    timeout: int = 45,
) -> Dict[str, object]:
    endpoint = base_url.rstrip("/") + "/chat/completions"
    body = json.dumps(
        {
            "model": model,
            "temperature": 0.3,
            "messages": [
                {"role": "system", "content": "請只輸出合法 JSON，並全程使用繁體中文。"},
                {"role": "user", "content": prompt},
            ],
        }
    ).encode("utf-8")
    req = urllib.request.Request(
        endpoint,
        data=body,
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}",
        },
        method="POST",
    )
    opener = build_opener(proxy_url)
    with opener.open(req, timeout=timeout) as resp:
        data = json.loads(resp.read().decode("utf-8", errors="replace"))
    text = data["choices"][0]["message"]["content"]
    parsed = _extract_json_block(text)
    if not parsed:
        raise ValueError("OpenAI 相容 API 回傳格式非有效 JSON")
    return parsed


def summarize_items(
    items: List[Item],
    category_labels: Dict[str, str],
    llm_cfg: Dict[str, object],
    use_llm: bool = False,
    proxy_url: Optional[str] = None,
) -> Tuple[str, bool, str, Optional[str]]:
    """Generate overview & optional per-item verdicts.
    Returns: (overview_markdown, llm_used, provider_name, warning_message)
    """
    offline = build_offline_overview(items, category_labels)
    if not use_llm or not items:
        return offline, False, "", None

    gemini_key = os.environ.get("GEMINI_API_KEY", "").strip()
    openai_key = os.environ.get("OPENAI_API_KEY", "").strip()
    pref = str(llm_cfg.get("provider", "auto")).lower()

    provider = ""
    if pref == "gemini" and gemini_key:
        provider = "gemini"
    elif pref == "openai" and openai_key:
        provider = "openai"
    elif pref == "auto":
        if gemini_key:
            provider = "gemini"
        elif openai_key:
            provider = "openai"

    if not provider:
        return (
            offline,
            False,
            "",
            "未偵測到 GEMINI_API_KEY 或 OPENAI_API_KEY，已自動切換為離線零成本摘要模式。",
        )

    max_n = int(llm_cfg.get("max_items_to_summarize", 15))
    subset = sorted(items, key=lambda x: (-x.score, -x.published_at.timestamp()))[:max_n]
    prompt = _build_prompt(subset, category_labels)

    try:
        if provider == "gemini":
            model = os.environ.get("GEMINI_MODEL", str(llm_cfg.get("gemini_model", "gemini-2.5-flash")))
            result = _call_gemini(prompt, gemini_key, model, proxy_url)
            provider_label = f"Gemini ({model})"
        else:
            model = os.environ.get("OPENAI_MODEL", str(llm_cfg.get("openai_model", "gpt-4o-mini")))
            base_url = os.environ.get(
                "OPENAI_BASE_URL", str(llm_cfg.get("openai_base_url", "https://api.openai.com/v1"))
            )
            result = _call_openai_compat(prompt, openai_key, model, base_url, proxy_url)
            provider_label = f"OpenAI-Compat ({model})"

        overview = str(result.get("overview") or "").strip() or offline
        verdicts = result.get("verdicts") or {}
        if isinstance(verdicts, dict):
            for k, v in verdicts.items():
                try:
                    idx = int(k)
                    if 0 <= idx < len(subset) and v:
                        subset[idx].llm_verdict = str(v).strip()
                except Exception:
                    continue
        return overview, True, provider_label, None
    except Exception as exc:
        return (
            offline,
            False,
            "",
            f"LLM 摘要呼叫失敗（{type(exc).__name__}: {str(exc)[:100]}），已自動退回離線模式。",
        )
