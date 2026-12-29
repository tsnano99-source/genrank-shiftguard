"""Weekly refresh: check GenRank.com for a newer measurement week and re-fetch snapshots.

For every ``data/selection*.json`` this module:
  1. reads the stored measurement week (``week_start``)
  2. asks GenRank.com for the latest ranking week with one lightweight call
     ``/categories/{key}/rankings?language=ko&limit=1`` (never cached; ``force=True``)
  3. when a newer week exists, re-fetches history + rankings + matrix (``force=True``),
     writes the new snapshots to ``data/snapshots/`` and updates the selection file

API calls: 1 per category when nothing changed, 4 per category when a new week is found.
The API key is read only from ``$GENRANK_API_KEY`` (inside GenRankClient).

Usage:
    python3 -m shiftguard_core.refresh --if-new
    python3 -m shiftguard_core.refresh --if-new --dry-run
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from .fetch_snapshots import _save_snapshot
from .genrank_client import DEFAULT_CACHE_DIR, DEFAULT_SNAPSHOT_DIR, GenRankClient, GenRankError

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"


def _parse_day(value: str | None) -> date | None:
    """Parse a YYYY-MM-DD measurement week; return None for empty/invalid values."""
    if not value:
        return None
    try:
        return date.fromisoformat(str(value)[:10])
    except ValueError:
        return None


def is_newer_week(candidate: str | None, current: str | None) -> bool:
    """True when ``candidate`` is a valid ISO week strictly newer than ``current``.

    A valid candidate with a missing/invalid stored week also counts as newer;
    an invalid/empty candidate never does.
    """
    cand = _parse_day(candidate)
    if cand is None:
        return False
    cur = _parse_day(current)
    if cur is None:
        return True
    return cand > cur


def load_selections(data_dir: Path | str = DATA_DIR) -> list[tuple[Path, dict]]:
    """Load every data/selection*.json that has a category_key."""
    out: list[tuple[Path, dict]] = []
    for path in sorted(Path(data_dir).glob("selection*.json")):
        try:
            selection = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if isinstance(selection, dict) and selection.get("category_key"):
            out.append((path, selection))
    return out


def save_selection(path: Path, selection: dict) -> None:
    Path(path).write_text(json.dumps(selection, ensure_ascii=False, indent=2), encoding="utf-8")


@dataclass
class CategoryCheck:
    category_key: str
    stored_week: str | None
    remote_week: str | None
    needs_refresh: bool


def check_category(client: GenRankClient, selection: dict) -> CategoryCheck:
    """Read the latest week via /rankings?limit=1 (forced network read) and compare."""
    key = selection["category_key"]
    language = selection.get("language", "ko")
    resp = client.rankings(key, language=language, limit=1, force=True)
    remote_week = resp.data.get("week_start")
    stored_week = selection.get("week_start")
    return CategoryCheck(key, stored_week, remote_week, is_newer_week(remote_week, stored_week))


def refresh_category(
    client: GenRankClient,
    selection_path: Path,
    selection: dict,
    snapshot_dir: Path,
    dry_run: bool = False,
) -> dict:
    """Check one category; when a newer week exists, refetch and update its snapshot/selection."""
    key = selection["category_key"]
    language = selection.get("language", "ko")
    check = check_category(client, selection)
    result = {
        "category_key": key,
        "stored_week": check.stored_week,
        "remote_week": check.remote_week,
        "refreshed": False,
    }
    if not check.needs_refresh:
        return result
    if dry_run:
        result["would_refresh"] = True
        return result

    weeks = int(selection.get("weeks", 26))
    top = int(selection.get("top", 20))
    limit = int(selection.get("limit", 20))
    history_resp = client.history(key, language=language, weeks=weeks, top=top, force=True)
    rankings_resp = client.rankings(key, language=language, limit=limit, force=True)
    matrix_resp = client.matrix(key, language=language, limit=limit, force=True)
    for resp in (history_resp, rankings_resp, matrix_resp):
        _save_snapshot(snapshot_dir, resp)

    updated = dict(selection)
    updated.update(
        {
            "fetched_at": rankings_resp.fetched_at,
            "week_start": rankings_resp.data.get("week_start"),
            "previous_week": rankings_resp.data.get("previous_week"),
            "methodology_version": rankings_resp.data.get("methodology_version"),
            "weeks_kept": len(history_resp.data.get("weeks", [])),
        }
    )
    save_selection(selection_path, updated)
    result["refreshed"] = True
    result["week_start"] = updated["week_start"]
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Check for a newer GenRank measurement week and refresh snapshots"
    )
    parser.add_argument("--if-new", action="store_true", help="only refetch when a newer week exists (default behaviour)")
    parser.add_argument("--dry-run", action="store_true", help="only check, do not fetch or write")
    parser.add_argument("--data-dir", default=str(DATA_DIR))
    parser.add_argument("--cache-dir", default=str(DEFAULT_CACHE_DIR))
    parser.add_argument("--snapshot-dir", default=str(DEFAULT_SNAPSHOT_DIR))
    args = parser.parse_args(argv)

    selections = load_selections(args.data_dir)
    if not selections:
        print("[refresh] selection 파일이 없습니다:", args.data_dir, file=sys.stderr)
        return 2
    if not os.environ.get("GENRANK_API_KEY"):
        print("[refresh] GENRANK_API_KEY 없음 — 갱신을 건너뜁니다 (네트워크 호출 0회).")
        return 0

    snapshot_dir = Path(args.snapshot_dir)
    client = GenRankClient(cache_dir=Path(args.cache_dir), snapshot_dir=snapshot_dir, offline=False)
    errors = 0
    for path, selection in selections:
        try:
            result = refresh_category(client, path, selection, snapshot_dir, dry_run=args.dry_run)
        except GenRankError as exc:
            errors += 1
            print(f"[refresh] {selection.get('category_key')} 실패: {exc}", file=sys.stderr)
            continue
        if result["refreshed"]:
            state = f"새 측정 주 갱신 완료 (week_start={result.get('week_start')})"
        elif result.get("would_refresh"):
            state = "새 측정 주 발견 — dry-run이라 쓰지 않음"
        else:
            state = "최신 (갱신 불필요)"
        print(
            f"[refresh] {result['category_key']}: 저장={result['stored_week']} "
            f"원격={result['remote_week']} → {state}"
        )
    print("[refresh] stats:", json.dumps(client.stats.as_dict(), ensure_ascii=False))
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
