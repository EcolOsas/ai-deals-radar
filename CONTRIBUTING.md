# Contributing to ai-deals-radar

Thanks for helping make **ai-deals-radar** better! This project is intentionally built with **100% Python 3.9+ standard library** (zero external runtime dependencies) so anyone can clone and run it forever without `pip install` friction or paid APIs.

## Guiding Principles

1. **Zero external runtime dependencies** — keep `radar/` strictly on the Python standard library (`urllib`, `sqlite3`, `xml.etree.ElementTree`, `concurrent.futures`, `json`, `html`, etc.).
2. **Offline-first & resilient** — a single flaky feed or missing API key must never break a run.
3. **High signal-to-noise** — prefer direct RSS/Atom/JSON feeds over fragile HTML scraping.

## Adding a New Feed or Source

All sources live in `config.json` under `"sources"`. Each entry follows:

```json
{
  "id": "my-new-source",
  "name": "My New Source",
  "category": "ai",
  "type": "rss",
  "url": "https://example.com/feed.xml",
  "weight": 1.1,
  "enabled": true
}
```

Supported `"type"` values:
- `"rss"` — RSS 2.0 / Atom XML feeds
- `"hn_algolia"` — Hacker News Algolia Search API (`https://hn.algolia.com/api/v1/search_by_date?...`)
- `"github_releases"` — GitHub Releases Atom feed (`https://github.com/<owner>/<repo>/releases.atom`)
- `"v2ex_json"` — V2EX public JSON API

Before opening a PR with a new source:
1. Run `python3 -m radar --all --since-hours 72` and confirm your new source shows `正常` (OK) in the source health table.
2. Make sure the feed requires no authentication or scraping bypasses.

## Tuning Scoring & Noise Filters

Scoring weights live in `config.json` under `"scoring"`:
- `positive_keywords`: keyword → bonus points (case-insensitive substring match on title + summary).
- `mute_keywords`: items matching any muted term are dropped before deduplication.
- `cross_source_bonus`: bonus awarded when the same normalized URL appears across multiple feeds.

## Running Tests

```bash
python3 -m unittest discover -s tests -v
```

Please add or update unit tests in `tests/test_aggregator.py` whenever you modify parsing, deduplication, scoring, storage, or rendering logic.

## Pull Request Checklist

- [ ] No third-party runtime dependencies added.
- [ ] All unit tests pass (`python3 -m unittest discover -s tests -v`).
- [ ] No personal paths, API keys, or local database/output files committed.
