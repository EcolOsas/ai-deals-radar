"""URL normalization, deduplication, mute filtering, and keyword scoring."""

from __future__ import annotations

import hashlib
import math
import re
from datetime import datetime, timezone
from typing import Dict, List, Optional, Tuple
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from .models import Item, SourceConfig

TRACKING_PARAMS = {
    "utm_source",
    "utm_medium",
    "utm_campaign",
    "utm_term",
    "utm_content",
    "ref",
    "fbclid",
    "gclid",
    "mc_cid",
    "mc_eid",
}
TITLE_NORM_RE = re.compile(r"[^a-z0-9\u4e00-\u9fff]+")


def normalize_url(url: str) -> str:
    """Normalize URL by stripping tracking parameters, fragments, and trailing slashes."""
    raw = (url or "").strip()
    if not raw:
        return ""
    try:
        parts = urlsplit(raw)
        scheme = (parts.scheme or "https").lower()
        netloc = parts.netloc.lower()
        if netloc.startswith("www."):
            netloc = netloc[4:]
        path = parts.path.rstrip("/") or "/"
        query_pairs = [
            (k, v)
            for k, v in parse_qsl(parts.query, keep_blank_values=False)
            if k.lower() not in TRACKING_PARAMS
        ]
        query = urlencode(sorted(query_pairs))
        return urlunsplit((scheme, netloc, path, query, ""))
    except Exception:
        return raw.rstrip("/")


def compute_item_hash(normalized_url: str, title: str) -> str:
    """Generate a deterministic 16-char hex hash for deduplication & storage."""
    basis = normalized_url if normalized_url else f"title:{title.strip().lower()}"
    return hashlib.sha256(basis.encode("utf-8")).hexdigest()[:16]


def _title_fingerprint(title: str) -> str:
    return TITLE_NORM_RE.sub("", title.lower())


def is_muted(item: Item, mute_keywords: List[str]) -> bool:
    """Return True if item matches any mute/spam keyword."""
    if not mute_keywords:
        return False
    haystack = f"{item.title} {item.summary}".lower()
    for kw in mute_keywords:
        token = kw.strip().lower()
        if token and token in haystack:
            return True
    return False


def _match_keyword(haystack: str, keyword: str) -> bool:
    kw = keyword.strip().lower()
    if not kw:
        return False
    if kw.isascii() and len(kw) <= 5 and kw.isalpha():
        return re.search(rf"\b{re.escape(kw)}\b", haystack) is not None
    return kw in haystack


def deduplicate_items(items: List[Item]) -> List[Item]:
    """Merge duplicate items by normalized URL or title fingerprint, tracking cross-source hits."""
    by_url: Dict[str, Item] = {}
    by_title: Dict[str, Item] = {}
    unique: List[Item] = []

    for item in items:
        norm_url = normalize_url(item.url)
        item.normalized_url = norm_url
        item.item_hash = compute_item_hash(norm_url, item.title)
        tfp = _title_fingerprint(item.title)

        existing = by_url.get(norm_url) or (by_title.get(tfp) if len(tfp) >= 12 else None)
        if existing is not None:
            if item.source_name not in existing.cross_sources:
                existing.cross_sources.append(item.source_name)
            if len(item.summary) > len(existing.summary):
                existing.summary = item.summary
            if item.published_at > existing.published_at:
                existing.published_at = item.published_at
            pts_new = int(item.extra.get("points", 0) or 0)
            pts_old = int(existing.extra.get("points", 0) or 0)
            if pts_new > pts_old:
                existing.extra["points"] = pts_new
            continue

        by_url[norm_url] = item
        if len(tfp) >= 12:
            by_title[tfp] = item
        unique.append(item)

    return unique


def score_item(
    item: Item,
    scoring_cfg: Dict[str, object],
    source_weights: Dict[str, float],
    now: Optional[datetime] = None,
) -> Tuple[float, List[str]]:
    """Compute relevance score and matched keyword tags for an item."""
    ref_now = now or datetime.now(timezone.utc)
    base_score = float(scoring_cfg.get("base_score", 10))
    cross_bonus = float(scoring_cfg.get("cross_source_bonus", 15))
    recency_24h = float(scoring_cfg.get("recency_bonus_24h", 12))
    recency_48h = float(scoring_cfg.get("recency_bonus_48h", 6))
    pos_kw: Dict[str, float] = scoring_cfg.get("positive_keywords", {})  # type: ignore[assignment]

    haystack = f"{item.title} {item.summary}".lower()
    score = base_score
    matched_tags: List[Tuple[float, str]] = []

    for kw, weight in pos_kw.items():
        if _match_keyword(haystack, kw):
            w = float(weight)
            score += w
            matched_tags.append((w, kw))

    age_hours = max(0.0, (ref_now - item.published_at).total_seconds() / 3600.0)
    if age_hours <= 24:
        score += recency_24h
    elif age_hours <= 48:
        score += recency_48h

    if len(item.cross_sources) > 1:
        score += cross_bonus * (len(item.cross_sources) - 1)

    points = int(item.extra.get("points", 0) or 0)
    if points > 0:
        score += min(25.0, math.log1p(points) * 4.5)

    src_weight = float(source_weights.get(item.source_id, 1.0))
    score = round(score * src_weight, 1)

    matched_tags.sort(key=lambda pair: (-pair[0], pair[1]))
    tags: List[str] = []
    seen_lower = set()
    for _, kw in matched_tags:
        kl = kw.lower()
        if kl not in seen_lower:
            seen_lower.add(kl)
            tags.append(kw)
        if len(tags) >= 5:
            break

    if len(item.cross_sources) > 1 and "跨來源熱門" not in tags:
        tags.insert(0, "跨來源熱門")

    return score, tags


def process_items(
    raw_items: List[Item],
    sources: List[SourceConfig],
    scoring_cfg: Dict[str, object],
    since_hours: Optional[int] = 48,
    now: Optional[datetime] = None,
) -> Tuple[List[Item], int]:
    """Filter by time window & mute keywords, deduplicate, and score all items."""
    ref_now = now or datetime.now(timezone.utc)
    mute_keywords: List[str] = scoring_cfg.get("mute_keywords", [])  # type: ignore[assignment]
    source_weights = {s.id: s.weight for s in sources}

    filtered: List[Item] = []
    for item in raw_items:
        if is_muted(item, mute_keywords):
            continue
        if since_hours is not None and since_hours > 0:
            age_hours = (ref_now - item.published_at).total_seconds() / 3600.0
            if age_hours > since_hours:
                continue
        filtered.append(item)

    after_time_count = len(filtered)
    unique = deduplicate_items(filtered)

    for item in unique:
        sc, tags = score_item(item, scoring_cfg, source_weights, now=ref_now)
        item.score = sc
        item.tags = tags

    unique.sort(key=lambda x: (-x.score, -x.published_at.timestamp()))
    return unique, after_time_count
