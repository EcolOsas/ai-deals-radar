"""Comprehensive unit tests for ai-deals-radar."""

from __future__ import annotations

import os
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from radar.fetcher import (
    clean_html,
    parse_datetime,
    parse_hf_daily_papers,
    parse_hn_algolia,
    parse_rss_atom,
    parse_v2ex_json,
    resolve_proxy,
)
from radar.models import Item, RunStats, SourceConfig, SourceHealth
from radar.renderer import render_html, render_markdown
from radar.scorer import (
    deduplicate_items,
    is_muted,
    normalize_url,
    process_items,
    score_item,
)
from radar.storage import SeenStore
from radar.summarizer import summarize_items


SAMPLE_RSS = b"""<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0">
  <channel>
    <title>Test Tech Deals</title>
    <item>
      <title>Free Gemini API Student Credits Promo</title>
      <link>https://example.com/gemini-student?utm_source=rss&amp;ref=home</link>
      <description>&lt;p&gt;Claim &lt;b&gt;free&lt;/b&gt; API credits for students!&lt;/p&gt;</description>
      <pubDate>Fri, 18 Dec 2026 08:00:00 GMT</pubDate>
    </item>
  </channel>
</rss>"""

SAMPLE_ATOM = b"""<?xml version="1.0" encoding="UTF-8"?>
<feed xmlns="http://www.w3.org/2005/Atom">
  <title>LeRobot Releases</title>
  <entry>
    <title>LeRobot v0.7.2 VLA Release</title>
    <link rel="alternate" href="https://github.com/huggingface/lerobot/releases/tag/v0.7.2"/>
    <updated>2026-12-18T09:00:00Z</updated>
    <summary>Open-source VLA and quadruped policy training improvements.</summary>
    <author><name>huggingface</name></author>
  </entry>
</feed>"""

SAMPLE_HN_JSON = b"""{
  "hits": [
    {
      "objectID": "999001",
      "title": "Show HN: Open-source local VLA runner",
      "url": "https://example.com/vla-runner",
      "author": "builder",
      "points": 120,
      "num_comments": 45,
      "created_at_i": 1797580800
    }
  ]
}"""

SAMPLE_V2EX_JSON = rb"""[
  {
    "title": "\u9650\u514d\u7f8a\u6bdb\uff1a\u5b78\u751f\u512a\u60e0\u514d\u8cbb\u9818 AI \u984d\u5ea6",
    "url": "https://www.v2ex.com/t/123456",
    "content": "\u5be6\u6e2c\u53ef\u7528\uff0c\u514d\u8cbb\u9818 50 \u7f8e\u5143\u984d\u5ea6\u3002",
    "replies": 28,
    "created": 1797580800,
    "member": {"username": "osas"}
  }
]"""

SAMPLE_HF_JSON = b"""[
  {
    "title": "Magnetic Climbing Quadruped with Vision-Language-Action Control",
    "publishedAt": "2026-12-18T06:00:00.000Z",
    "paper": {
      "id": "2612.99999",
      "title": "Magnetic Climbing Quadruped with Vision-Language-Action Control",
      "summary": "A novel VLA controller for quadruped robotics.",
      "upvotes": 64,
      "authors": [{"name": "Chieh-Hua Wang"}]
    }
  }
]"""


class AggregatorTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self.now = datetime(2026, 12, 18, 12, 0, tzinfo=timezone.utc)
        self.scoring_cfg = {
            "base_score": 10,
            "cross_source_bonus": 15,
            "recency_bonus_24h": 12,
            "recency_bonus_48h": 6,
            "positive_keywords": {
                "free": 12,
                "student": 16,
                "gemini": 14,
                "vla": 20,
                "quadruped": 18,
                "限免": 20,
                "羊毛": 20,
            },
            "mute_keywords": ["crypto casino", "diapers"],
        }

    def test_clean_html_and_parse_datetime(self) -> None:
        self.assertEqual(clean_html("<p>Hello <b>World</b> &amp; AI</p>"), "Hello World & AI")
        dt = parse_datetime("2026-12-18T09:00:00Z")
        self.assertEqual(dt.year, 2026)
        self.assertEqual(dt.tzinfo, timezone.utc)

    def test_parsers_rss_atom_json(self) -> None:
        s_rss = SourceConfig("s1", "Deals RSS", "deals", "rss_atom", "https://example.com/rss")
        rss_items = parse_rss_atom(SAMPLE_RSS, s_rss)
        self.assertEqual(len(rss_items), 1)
        self.assertIn("Gemini", rss_items[0].title)
        self.assertEqual(rss_items[0].summary, "Claim free API credits for students!")

        s_atom = SourceConfig("s2", "LeRobot", "robotics", "rss_atom", "https://github.com/x.atom")
        atom_items = parse_rss_atom(SAMPLE_ATOM, s_atom)
        self.assertEqual(len(atom_items), 1)
        self.assertEqual(atom_items[0].author, "huggingface")

        s_hn = SourceConfig("s3", "HN", "dev", "hn_algolia", "https://hn.algolia.com/api")
        hn_items = parse_hn_algolia(SAMPLE_HN_JSON, s_hn)
        self.assertEqual(len(hn_items), 1)
        self.assertEqual(hn_items[0].extra["points"], 120)

        s_v2 = SourceConfig("s4", "V2EX", "deals", "v2ex_json", "https://v2ex.com/api")
        v2_items = parse_v2ex_json(SAMPLE_V2EX_JSON, s_v2)
        self.assertEqual(len(v2_items), 1)
        self.assertIn("限免", v2_items[0].title)

        s_hf = SourceConfig("s5", "HF Papers", "ai", "hf_daily_papers", "https://huggingface.co/api")
        hf_items = parse_hf_daily_papers(SAMPLE_HF_JSON, s_hf)
        self.assertEqual(len(hf_items), 1)
        self.assertEqual(hf_items[0].url, "https://huggingface.co/papers/2612.99999")

    def test_url_normalization_and_dedup_cross_source(self) -> None:
        u1 = normalize_url("https://www.Example.com/post/?utm_source=hn&id=42#top")
        u2 = normalize_url("https://example.com/post?id=42")
        self.assertEqual(u1, u2)

        it1 = Item("Same Launch Tool", "https://www.example.com/post/?utm_source=a", "s1", "Source A", "ai", self.now, "short")
        it2 = Item("Same Launch Tool", "https://example.com/post", "s2", "Source B", "ai", self.now, "much longer summary here")
        merged = deduplicate_items([it1, it2])
        self.assertEqual(len(merged), 1)
        self.assertEqual(merged[0].cross_sources, ["Source A", "Source B"])
        self.assertEqual(merged[0].summary, "much longer summary here")

    def test_scoring_and_mute_filter(self) -> None:
        spam = Item("Best Crypto Casino Bonus", "https://spam.example", "s1", "S1", "deals", self.now)
        self.assertTrue(is_muted(spam, self.scoring_cfg["mute_keywords"]))

        good = Item(
            "Free Gemini Student Credits",
            "https://example.com/good",
            "s1",
            "S1",
            "deals",
            self.now - timedelta(hours=2),
            "Get free credits now",
            cross_sources=["S1", "S2"],
            extra={"points": 50},
        )
        sc, tags = score_item(good, self.scoring_cfg, {"s1": 1.2}, now=self.now)
        self.assertGreater(sc, 70)
        self.assertIn("跨來源熱門", tags)
        self.assertIn("student", tags)

        old_item = Item("Old News", "https://example.com/old", "s1", "S1", "deals", self.now - timedelta(hours=96))
        sources = [SourceConfig("s1", "S1", "deals", "rss_atom", "https://example.com")]
        kept, after_time = process_items([spam, good, old_item], sources, self.scoring_cfg, since_hours=48, now=self.now)
        self.assertEqual(after_time, 1)
        self.assertEqual(len(kept), 1)
        self.assertEqual(kept[0].title, good.title)

    def test_sqlite_seen_store(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "seen.db"
            it = Item("Test Item", "https://example.com/a", "s1", "S1", "ai", self.now)
            it.normalized_url = normalize_url(it.url)
            it.item_hash = "abc1234567890def"
            with SeenStore(db_path) as store:
                self.assertFalse(store.is_seen(it.item_hash, it.normalized_url))
                inserted = store.mark_seen([it])
                self.assertEqual(inserted, 1)
                self.assertTrue(store.is_seen(it.item_hash, it.normalized_url))
                self.assertTrue(store.set_bookmark(it.item_hash, True))
                self.assertEqual(len(store.list_bookmarks()), 1)

    def test_proxy_resolution_precedence(self) -> None:
        old_env = os.environ.get("HTTPS_PROXY")
        try:
            os.environ["HTTPS_PROXY"] = "http://127.0.0.1:9999"
            self.assertEqual(resolve_proxy("http://127.0.0.1:1111", "http://127.0.0.1:2222"), "http://127.0.0.1:1111")
            self.assertEqual(resolve_proxy(None, "http://127.0.0.1:2222"), "http://127.0.0.1:2222")
            self.assertEqual(resolve_proxy(None, ""), "http://127.0.0.1:9999")
        finally:
            if old_env is None:
                os.environ.pop("HTTPS_PROXY", None)
            else:
                os.environ["HTTPS_PROXY"] = old_env

    def test_summarizer_offline_and_renderers(self) -> None:
        it = Item("VLA Quadruped Open Source", "https://example.com/vla", "s1", "HF", "robotics", self.now, "Great paper", score=88.5, tags=["vla", "quadruped"])
        it.item_hash = "1122334455667788"
        cats = {"robotics": {"label": "🦾 具身智慧與機器人", "description": "機器人"}}
        overview, used, _, warn = summarize_items([it], {"robotics": "🦾 具身智慧與機器人"}, {}, use_llm=False)
        self.assertFalse(used)
        self.assertIsNone(warn)
        self.assertIn("VLA Quadruped", overview)

        stats = RunStats(
            generated_at=self.now,
            timezone_label="UTC+8",
            total_sources=1,
            succeeded_sources=1,
            failed_sources=0,
            total_fetched=1,
            after_time_filter=1,
            after_dedup=1,
            new_items=1,
            displayed_items=1,
            category_counts={"robotics": 1},
            overview_markdown=overview,
        )
        health = [SourceHealth("s1", "HF", "robotics", "https://example.com", True, 1, 120)]
        md = render_markdown({"robotics": [it]}, cats, stats, health)
        html_doc = render_html({"robotics": [it]}, cats, stats, health)
        self.assertIn("AI 工具與薅羊毛情報日報", md)
        self.assertIn("VLA Quadruped Open Source", md)
        self.assertIn("<!DOCTYPE html>", html_doc)
        self.assertIn("複製全部收藏為 Markdown", html_doc)
        self.assertNotIn("cdn.jsdelivr", html_doc)



    def test_html_renderer_js_safety_and_overview_links(self) -> None:
        now = datetime(2026, 12, 18, 12, 0, tzinfo=timezone.utc)
        item = Item(
            title="Free AI Model Release",
            url="https://example.com/free-ai",
            normalized_url="https://example.com/free-ai",
            source_id="s1",
            source_name="Example",
            category="ai",
            published_at=now,
            summary="Great release",
            score=42.0,
            tags=["free"],
            item_hash="abc123",
            is_new=True,
        )
        stats = RunStats(
            generated_at=now,
            timezone_label="UTC+8",
            total_sources=1,
            succeeded_sources=1,
            failed_sources=0,
            total_fetched=1,
            after_time_filter=1,
            after_dedup=1,
            new_items=1,
            displayed_items=1,
            category_counts={"ai": 1},
            llm_used=False,
            llm_provider="offline",
            overview_markdown="- **AI** | [Free AI Model Release](https://example.com/free-ai)",
        )
        html_out = render_html(
            {"ai": [item]},
            {"ai": {"label": "AI", "description": "AI tools"}},
            stats,
            [SourceHealth("s1", "Example", "ai", True, 1, 50)],
        )
        self.assertIn('lines.join("\\n")', html_out)
        self.assertIn("function safeGet(", html_out)
        self.assertIn("<strong>AI</strong>", html_out)
        self.assertIn('href="https://example.com/free-ai"', html_out)


if __name__ == "__main__":
    unittest.main()
