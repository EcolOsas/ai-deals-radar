"""Concurrent multi-source fetcher & parser (pure Python stdlib)."""

from __future__ import annotations

import concurrent.futures
import email.utils
import gzip
import html
import json
import os
import re
import time
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from html.parser import HTMLParser
from typing import Dict, List, Optional, Tuple

from .models import Item, SourceConfig, SourceHealth

USER_AGENT = "AI-Deals-Radar/1.0 (+https://github.com/EcolOsas; Python-urllib)"
MAX_RESPONSE_BYTES = 5_000_000
CONTROL_CHAR_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")
WHITESPACE_RE = re.compile(r"\s+")


class _TextExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self._parts: List[str] = []
        self._skip = False

    def handle_starttag(self, tag: str, attrs) -> None:
        if tag in ("script", "style"):
            self._skip = True
        elif tag in ("p", "br", "li", "div", "tr", "h1", "h2", "h3"):
            self._parts.append(" ")

    def handle_endtag(self, tag: str) -> None:
        if tag in ("script", "style"):
            self._skip = False

    def handle_data(self, data: str) -> None:
        if not self._skip:
            self._parts.append(data)

    def get_text(self) -> str:
        return "".join(self._parts)


def clean_html(raw: Optional[str], max_len: int = 240) -> str:
    """Strip HTML tags, unescape entities, collapse whitespace, and truncate."""
    if not raw:
        return ""
    parser = _TextExtractor()
    try:
        parser.feed(raw)
        text = parser.get_text()
    except Exception:
        text = re.sub(r"<[^>]+>", " ", raw)
    text = html.unescape(text)
    text = WHITESPACE_RE.sub(" ", text).strip()
    if len(text) > max_len:
        text = text[: max_len - 1].rstrip() + "…"
    return text


def parse_datetime(value: object) -> datetime:
    """Parse RFC 2822, ISO 8601, or Unix timestamp into timezone-aware UTC datetime."""
    now = datetime.now(timezone.utc)
    if value is None:
        return now
    if isinstance(value, (int, float)):
        try:
            return datetime.fromtimestamp(float(value), tz=timezone.utc)
        except Exception:
            return now
    text = str(value).strip()
    if not text:
        return now
    try:
        iso = text.replace("Z", "+00:00")
        dt = datetime.fromisoformat(iso)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except Exception:
        pass
    try:
        dt = email.utils.parsedate_to_datetime(text)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except Exception:
        pass
    m = re.search(r"(\d{4}-\d{2}-\d{2})", text)
    if m:
        try:
            return datetime.strptime(m.group(1), "%Y-%m-%d").replace(tzinfo=timezone.utc)
        except Exception:
            pass
    return now


def resolve_proxy(cli_proxy: Optional[str] = None, config_proxy: Optional[str] = None) -> Optional[str]:
    """Resolve proxy URL with precedence: CLI > config.json > env vars."""
    if cli_proxy and cli_proxy.strip():
        return cli_proxy.strip()
    if config_proxy and config_proxy.strip():
        return config_proxy.strip()
    for env_key in ("HTTPS_PROXY", "https_proxy", "HTTP_PROXY", "http_proxy", "ALL_PROXY", "all_proxy"):
        val = os.environ.get(env_key, "").strip()
        if val:
            return val
    return None


def build_opener(proxy_url: Optional[str] = None) -> urllib.request.OpenerDirector:
    """Create a urllib opener honoring explicit or environment proxy settings."""
    if proxy_url:
        handler = urllib.request.ProxyHandler({"http": proxy_url, "https": proxy_url})
        return urllib.request.build_opener(handler)
    return urllib.request.build_opener()


def _local_tag(tag: str) -> str:
    if "}" in tag:
        return tag.split("}", 1)[1].lower()
    return tag.lower()


def _child_text(elem: ET.Element, names: Tuple[str, ...]) -> str:
    for child in elem:
        if _local_tag(child.tag) in names:
            if child.text and child.text.strip():
                return child.text.strip()
            joined = "".join(child.itertext()).strip()
            if joined:
                return joined
    return ""


def _atom_link(entry: ET.Element) -> str:
    fallback = ""
    for child in entry:
        if _local_tag(child.tag) == "link":
            href = (child.attrib.get("href") or "").strip()
            rel = (child.attrib.get("rel") or "alternate").strip().lower()
            if href:
                if rel == "alternate":
                    return href
                if not fallback:
                    fallback = href
            elif child.text and child.text.strip():
                if not fallback:
                    fallback = child.text.strip()
    return fallback


def parse_rss_atom(raw: bytes, source: SourceConfig) -> List[Item]:
    """Parse RSS 2.0, RDF, or Atom XML feeds into Item objects."""
    text = raw.decode("utf-8-sig", errors="replace")
    text = CONTROL_CHAR_RE.sub("", text).strip()
    root = ET.fromstring(text.encode("utf-8"))
    root_name = _local_tag(root.tag)

    items: List[Item] = []

    if root_name == "feed":
        for child in root:
            if _local_tag(child.tag) != "entry":
                continue
            title = clean_html(_child_text(child, ("title",)), max_len=200)
            url = _atom_link(child)
            if not title or not url:
                continue
            published_raw = _child_text(child, ("published", "updated", "date"))
            summary_raw = _child_text(child, ("summary", "content", "description"))
            author = ""
            for sub in child:
                if _local_tag(sub.tag) == "author":
                    author = _child_text(sub, ("name",)) or (sub.text or "").strip()
                    break
            items.append(
                Item(
                    title=title,
                    url=url,
                    source_id=source.id,
                    source_name=source.name,
                    category=source.category,
                    published_at=parse_datetime(published_raw),
                    summary=clean_html(summary_raw, max_len=240),
                    author=author,
                    cross_sources=[source.name],
                )
            )
    else:
        for elem in root.iter():
            if _local_tag(elem.tag) != "item":
                continue
            title = clean_html(_child_text(elem, ("title",)), max_len=200)
            url = _child_text(elem, ("link", "guid"))
            if not title or not url:
                continue
            published_raw = _child_text(elem, ("pubdate", "date", "published", "updated"))
            summary_raw = _child_text(elem, ("description", "encoded", "summary", "content"))
            author = _child_text(elem, ("creator", "author"))
            items.append(
                Item(
                    title=title,
                    url=url,
                    source_id=source.id,
                    source_name=source.name,
                    category=source.category,
                    published_at=parse_datetime(published_raw),
                    summary=clean_html(summary_raw, max_len=240),
                    author=author,
                    cross_sources=[source.name],
                )
            )

    return items


def parse_hn_algolia(raw: bytes, source: SourceConfig) -> List[Item]:
    """Parse Algolia Hacker News search_by_date JSON."""
    data = json.loads(raw.decode("utf-8", errors="replace"))
    hits = data.get("hits", []) if isinstance(data, dict) else []
    items: List[Item] = []
    for hit in hits:
        if not isinstance(hit, dict):
            continue
        title = clean_html(hit.get("title") or hit.get("story_title") or "", max_len=200)
        obj_id = hit.get("objectID") or ""
        hn_url = f"https://news.ycombinator.com/item?id={obj_id}" if obj_id else ""
        url = (hit.get("url") or "").strip() or hn_url
        if not title or not url:
            continue
        points = int(hit.get("points") or 0)
        comments = int(hit.get("num_comments") or 0)
        story_text = clean_html(hit.get("story_text") or "", max_len=180)
        meta_line = f"HN 熱度：{points} 分 · {comments} 則留言"
        summary = f"{meta_line}｜{story_text}" if story_text else meta_line
        pub = parse_datetime(hit.get("created_at_i") or hit.get("created_at"))
        items.append(
            Item(
                title=title,
                url=url,
                source_id=source.id,
                source_name=source.name,
                category=source.category,
                published_at=pub,
                summary=summary,
                author=str(hit.get("author") or ""),
                cross_sources=[source.name],
                extra={"points": points, "comments": comments, "hn_url": hn_url},
            )
        )
    return items


def parse_v2ex_json(raw: bytes, source: SourceConfig) -> List[Item]:
    """Parse V2EX /api/topics/show.json response."""
    data = json.loads(raw.decode("utf-8", errors="replace"))
    if not isinstance(data, list):
        return []
    items: List[Item] = []
    for topic in data:
        if not isinstance(topic, dict):
            continue
        title = clean_html(topic.get("title") or "", max_len=200)
        url = (topic.get("url") or "").strip()
        if not title or not url:
            continue
        replies = int(topic.get("replies") or 0)
        content = clean_html(topic.get("content") or "", max_len=200)
        prefix = f"V2EX 回覆：{replies} 則"
        summary = f"{prefix}｜{content}" if content else prefix
        member = topic.get("member") or {}
        author = str(member.get("username") or "") if isinstance(member, dict) else ""
        pub = parse_datetime(topic.get("created"))
        items.append(
            Item(
                title=title,
                url=url,
                source_id=source.id,
                source_name=source.name,
                category=source.category,
                published_at=pub,
                summary=summary,
                author=author,
                cross_sources=[source.name],
                extra={"points": replies * 2, "replies": replies},
            )
        )
    return items


def parse_hf_daily_papers(raw: bytes, source: SourceConfig) -> List[Item]:
    """Parse Hugging Face Daily Papers JSON API."""
    data = json.loads(raw.decode("utf-8", errors="replace"))
    if not isinstance(data, list):
        return []
    items: List[Item] = []
    for entry in data:
        if not isinstance(entry, dict):
            continue
        paper = entry.get("paper") or {}
        if not isinstance(paper, dict):
            continue
        title = clean_html(entry.get("title") or paper.get("title") or "", max_len=200)
        paper_id = str(paper.get("id") or "").strip()
        url = f"https://huggingface.co/papers/{paper_id}" if paper_id else ""
        if not title or not url:
            continue
        upvotes = int(paper.get("upvotes") or 0)
        abstract = clean_html(entry.get("summary") or paper.get("summary") or "", max_len=200)
        prefix = f"HF 論文讚數：{upvotes}"
        summary = f"{prefix}｜{abstract}" if abstract else prefix
        pub = parse_datetime(entry.get("publishedAt") or paper.get("publishedAt"))
        authors = paper.get("authors") or []
        author = ""
        if isinstance(authors, list) and authors:
            first = authors[0]
            if isinstance(first, dict):
                author = str(first.get("name") or "")
        items.append(
            Item(
                title=title,
                url=url,
                source_id=source.id,
                source_name=source.name,
                category=source.category,
                published_at=pub,
                summary=summary,
                author=author,
                cross_sources=[source.name],
                extra={"points": upvotes, "paper_id": paper_id},
            )
        )
    return items


PARSERS = {
    "rss_atom": parse_rss_atom,
    "hn_algolia": parse_hn_algolia,
    "v2ex_json": parse_v2ex_json,
    "hf_daily_papers": parse_hf_daily_papers,
}


def fetch_source(
    source: SourceConfig,
    timeout: int = 15,
    proxy_url: Optional[str] = None,
) -> Tuple[List[Item], SourceHealth]:
    """Fetch and parse a single source with full error isolation."""
    t0 = time.monotonic()
    opener = build_opener(proxy_url)
    req = urllib.request.Request(
        source.url,
        headers={
            "User-Agent": USER_AGENT,
            "Accept": "application/json, application/xml, application/atom+xml, application/rss+xml, text/xml, */*",
        },
    )
    last_exc: Optional[Exception] = None
    for attempt in range(2):
        try:
            with opener.open(req, timeout=timeout) as resp:
                raw = resp.read(MAX_RESPONSE_BYTES)
                if (resp.headers.get("Content-Encoding") or "").lower() == "gzip" or raw[:2] == b"\x1f\x8b":
                    raw = gzip.decompress(raw)
            parser_fn = PARSERS.get(source.type, parse_rss_atom)
            items = parser_fn(raw, source)
            elapsed_ms = int((time.monotonic() - t0) * 1000)
            health = SourceHealth(
                source_id=source.id,
                source_name=source.name,
                category=source.category,
                url=source.url,
                ok=True,
                item_count=len(items),
                elapsed_ms=elapsed_ms,
            )
            return items, health
        except Exception as exc:
            last_exc = exc
            if attempt == 0:
                time.sleep(0.5)
    elapsed_ms = int((time.monotonic() - t0) * 1000)
    health = SourceHealth(
        source_id=source.id,
        source_name=source.name,
        category=source.category,
        url=source.url,
        ok=False,
        item_count=0,
        elapsed_ms=elapsed_ms,
        error=f"{type(last_exc).__name__}: {str(last_exc)[:140]}",
    )
    return [], health


def fetch_all_sources(
    sources: List[SourceConfig],
    timeout: int = 15,
    max_workers: int = 10,
    proxy_url: Optional[str] = None,
) -> Tuple[List[Item], List[SourceHealth]]:
    """Fetch all enabled sources concurrently."""
    enabled = [s for s in sources if s.enabled]
    all_items: List[Item] = []
    health_list: List[SourceHealth] = []

    if not enabled:
        return all_items, health_list

    workers = max(1, min(max_workers, len(enabled)))
    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as executor:
        future_map = {
            executor.submit(fetch_source, src, timeout, proxy_url): src
            for src in enabled
        }
        for future in concurrent.futures.as_completed(future_map):
            items, health = future.result()
            all_items.extend(items)
            health_list.append(health)

    order = {s.id: idx for idx, s in enumerate(enabled)}
    health_list.sort(key=lambda h: order.get(h.source_id, 9999))
    return all_items, health_list
