"""Fetch the 4 public GenRank snapshots used by the ShiftGuard backtest.

Uses at most 4 API calls per category (quota: 10/min, 100/day):
  1. GET /categories?language=ko&q=<query>
  2. GET /categories/{key}/history?language=ko&weeks=26&top=20
  3. GET /categories/{key}/rankings?language=ko&limit=20
  4. GET /categories/{key}/matrix?language=ko&limit=20

The API key is read only from $GENRANK_API_KEY inside the client.
Responses (public index data) are written to data/snapshots/ so the backtest can
be reproduced offline without any key. Snapshot files are keyed by path+query,
so a second category lands in separate files without clobbering the first.
Selection metadata is written to data/selection.json for the legacy category
(services-health-dental) and to data/selection-<category_key>.json otherwise.

Usage:
    python3 -m shiftguard_core.fetch_snapshots --query dental --weeks 26 --top 20
    python3 -m shiftguard_core.fetch_snapshots --query software-ecommerce-shopping --weeks 26 --top 20 --fetch-log data/fetch_log_second_category.json
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .genrank_client import (
    DEFAULT_CACHE_DIR,
    DEFAULT_SNAPSHOT_DIR,
    GenRankClient,
    GenRankError,
    extract_category_key,
    public_category_url,
    request_key,
)

PROJECT_ROOT = Path(__file__).resolve().parent.parent
LEGACY_CATEGORY_KEY = "services-health-dental"


def default_selection_path(category_key: str) -> Path:
    """Keep data/selection.json for the legacy dental pilot; others get their own file."""
    if category_key == LEGACY_CATEGORY_KEY:
        return PROJECT_ROOT / "data" / "selection.json"
    return PROJECT_ROOT / "data" / f"selection-{category_key}.json"


def _save_snapshot(snapshot_dir: Path, resp) -> Path:
    snapshot_dir.mkdir(parents=True, exist_ok=True)
    key = request_key(resp.path, resp.params)
    envelope = {
        "path": resp.path,
        "params": resp.params,
        "url": resp.url,
        "status": resp.status,
        "fetched_at": resp.fetched_at,
        "data": resp.data,
    }
    path = snapshot_dir / key
    path.write_text(json.dumps(envelope, ensure_ascii=False, indent=1), encoding="utf-8")
    return path


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Fetch GenRank ShiftGuard snapshots (max 4 API calls)")
    parser.add_argument("--query", default="dental", help="category search text (default: dental)")
    parser.add_argument("--language", default="ko")
    parser.add_argument("--weeks", type=int, default=26)
    parser.add_argument("--top", type=int, default=20)
    parser.add_argument("--limit", type=int, default=20)
    parser.add_argument("--category", default=None, help="use this category key instead of searching")
    parser.add_argument("--cache-dir", default=str(DEFAULT_CACHE_DIR))
    parser.add_argument("--snapshot-dir", default=str(DEFAULT_SNAPSHOT_DIR))
    parser.add_argument("--selection-out", default=None, help="selection metadata path (default: data/selection.json for services-health-dental, else data/selection-<category_key>.json)")
    parser.add_argument("--fetch-log", default=None, help="optional path to write this run's endpoints/stats log (no secrets)")
    parser.add_argument("--force", action="store_true", help="ignore existing cache and fetch again (spends quota)")
    args = parser.parse_args(argv)

    cache_dir = Path(args.cache_dir)
    snapshot_dir = Path(args.snapshot_dir)
    if args.force:
        for p in cache_dir.glob("*.json"):
            if p.name != "usage.json":
                p.unlink()

    client = GenRankClient(cache_dir=cache_dir, snapshot_dir=snapshot_dir, offline=False)
    try:
        if args.category:
            category_key = args.category
            categories_resp = None
        else:
            categories_resp = client.categories(q=args.query, language=args.language)
            category_key = extract_category_key(categories_resp.data)
            if not category_key:
                print("카테고리를 찾지 못했습니다:", args.query, file=sys.stderr)
                return 2

        history_resp = client.history(category_key, language=args.language, weeks=args.weeks, top=args.top)
        rankings_resp = client.rankings(category_key, language=args.language, limit=args.limit)
        matrix_resp = client.matrix(category_key, language=args.language, limit=args.limit)
    except GenRankError as exc:
        print(f"[fetch_snapshots] 실패: {exc}", file=sys.stderr)
        print(f"[fetch_snapshots] stats: {json.dumps(client.stats.as_dict(), ensure_ascii=False)}", file=sys.stderr)
        if categories_resp is not None:
            _save_snapshot(snapshot_dir, categories_resp)
        return 1

    for resp in [r for r in (categories_resp, history_resp, rankings_resp, matrix_resp) if r is not None]:
        saved = _save_snapshot(snapshot_dir, resp)
        print(f"saved {resp.source:8s} {resp.path} -> {saved.name}")

    selection = {
        "language": args.language,
        "query": args.query,
        "category_key": category_key,
        "weeks": args.weeks,
        "top": args.top,
        "limit": args.limit,
        "fetched_at": rankings_resp.fetched_at,
        "week_start": rankings_resp.data.get("week_start"),
        "previous_week": rankings_resp.data.get("previous_week"),
        "methodology_version": rankings_resp.data.get("methodology_version"),
        "category_name": rankings_resp.data.get("category", {}).get("name_ko")
        or rankings_resp.data.get("category", {}).get("name_en")
        or category_key,
        "weeks_kept": len(history_resp.data.get("weeks", [])),
        "public_url": public_category_url(category_key, args.language),
    }
    selection_path = Path(args.selection_out) if args.selection_out else default_selection_path(category_key)
    selection_path.parent.mkdir(parents=True, exist_ok=True)
    selection_path.write_text(json.dumps(selection, ensure_ascii=False, indent=2), encoding="utf-8")
    print("selection:", json.dumps(selection, ensure_ascii=False))
    print("stats:", json.dumps(client.stats.as_dict(), ensure_ascii=False))

    if args.fetch_log:
        endpoints = [r["url"].split("/api/v2", 1)[-1] for r in client.requests_log]
        fetch_log = {
            "command": "python3 -m shiftguard_core.fetch_snapshots " + " ".join(
                ["--query", args.query, "--language", args.language, "--weeks", str(args.weeks),
                 "--top", str(args.top), "--limit", str(args.limit)]
            ),
            "executed_at": rankings_resp.fetched_at,
            "category_key": category_key,
            "endpoints": endpoints,
            "stats": client.stats.as_dict(),
            "note": "이 실행 1회의 실제 관측값(네트워크 0회면 캐시/스냅샷 적중). 키·헤더는 기록하지 않는다.",
        }
        fetch_log_path = Path(args.fetch_log)
        fetch_log_path.parent.mkdir(parents=True, exist_ok=True)
        fetch_log_path.write_text(json.dumps(fetch_log, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"wrote {fetch_log_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
