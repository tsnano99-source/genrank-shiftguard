"""Offline tests for the weekly refresh helpers (week comparison, selection I/O, refetch).

Run from the project root:
    python3 -m unittest discover -s shiftguard_core -p "test_*.py" -v

These tests never touch the network: a small fake client stands in for GenRankClient.
"""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from shiftguard_core.genrank_client import request_key
from shiftguard_core.refresh import (
    _parse_day,
    is_newer_week,
    load_selections,
    refresh_category,
    save_selection,
)


class _Resp:
    def __init__(self, path: str, params: dict, data: dict, fetched_at: str = "2027-01-03T15:10:00+09:00"):
        self.path = path
        self.params = params
        self.data = data
        self.fetched_at = fetched_at
        self.status = 200
        self.url = "https://www.genrank.com/api/v2" + path


class _FakeClient:
    """Stands in for GenRankClient: records calls and returns canned envelopes."""

    def __init__(self, remote_week: str):
        self.remote_week = remote_week
        self.calls: list[tuple[str, int | None, bool]] = []

    def rankings(self, key, language="ko", week=None, limit=None, force=False):
        self.calls.append(("rankings", limit, force))
        if limit == 1:
            return _Resp(
                f"/categories/{key}/rankings",
                {"language": language, "limit": 1},
                {"week_start": self.remote_week, "rankings": []},
            )
        return _Resp(
            f"/categories/{key}/rankings",
            {"language": language, "limit": limit},
            {
                "week_start": self.remote_week,
                "previous_week": "2026-12-27",
                "methodology_version": "7.3",
                "rankings": [],
            },
            fetched_at="2027-01-04T00:10:00+09:00",
        )

    def history(self, key, language="ko", weeks=None, top=None, entity=None, force=False):
        self.calls.append(("history", None, force))
        return _Resp(
            f"/categories/{key}/history",
            {"language": language, "weeks": weeks, "top": top},
            {"weeks": [{"week_start": "2026-12-20"}, {"week_start": "2026-12-27"}, {"week_start": self.remote_week}], "points": []},
        )

    def matrix(self, key, language="ko", limit=None, force=False):
        self.calls.append(("matrix", None, force))
        return _Resp(
            f"/categories/{key}/matrix",
            {"language": language, "limit": limit},
            {"rows": []},
        )


class IsNewerWeekTests(unittest.TestCase):
    def test_newer_date_is_detected(self):
        self.assertTrue(is_newer_week("2027-01-03", "2026-12-27"))

    def test_same_week_is_not_newer(self):
        self.assertFalse(is_newer_week("2026-12-27", "2026-12-27"))

    def test_older_date_is_not_newer(self):
        self.assertFalse(is_newer_week("2026-12-20", "2026-12-27"))

    def test_missing_or_invalid_candidate_is_not_newer(self):
        self.assertFalse(is_newer_week(None, "2026-12-27"))
        self.assertFalse(is_newer_week("", "2026-12-27"))
        self.assertFalse(is_newer_week("not-a-date", "2026-12-27"))

    def test_valid_candidate_with_missing_stored_week_is_newer(self):
        self.assertTrue(is_newer_week("2027-01-03", None))
        self.assertTrue(is_newer_week("2027-01-03", "invalid"))

    def test_parse_day_accepts_timestamp_prefix(self):
        self.assertEqual(str(_parse_day("2026-12-27T15:00:00+09:00")), "2026-12-27")
        self.assertIsNone(_parse_day(None))


class SelectionIOTests(unittest.TestCase):
    def test_load_selections_reads_all_selection_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            (d / "selection.json").write_text(json.dumps({"category_key": "a", "week_start": "2026-12-27"}), encoding="utf-8")
            (d / "selection-b.json").write_text(json.dumps({"category_key": "b", "week_start": "2026-12-27"}), encoding="utf-8")
            (d / "selection-broken.json").write_text("{not json", encoding="utf-8")
            (d / "other.json").write_text(json.dumps({"category_key": "c"}), encoding="utf-8")
            loaded = load_selections(d)
            keys = [sel["category_key"] for _, sel in loaded]
            self.assertEqual(sorted(keys), ["a", "b"])

    def test_save_selection_roundtrip(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "selection.json"
            save_selection(path, {"category_key": "a", "week_start": "2026-12-27"})
            self.assertEqual(json.loads(path.read_text(encoding="utf-8"))["week_start"], "2026-12-27")


class RefreshCategoryTests(unittest.TestCase):
    def _selection(self, week="2026-12-27"):
        return {
            "language": "ko",
            "query": "dental",
            "category_key": "services-health-dental",
            "weeks": 26,
            "top": 20,
            "limit": 20,
            "fetched_at": "2026-12-28T15:54:42+09:00",
            "week_start": week,
            "previous_week": "2026-12-20",
            "methodology_version": "7.3",
        }

    def test_no_new_week_makes_only_one_forced_check_call(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            sel_path = d / "selection.json"
            save_selection(sel_path, self._selection("2026-12-27"))
            snapshot_dir = d / "snapshots"
            snapshot_dir.mkdir()
            client = _FakeClient("2026-12-27")
            result = refresh_category(client, sel_path, json.loads(sel_path.read_text(encoding="utf-8")), snapshot_dir)
            self.assertFalse(result["refreshed"])
            self.assertEqual(client.calls, [("rankings", 1, True)])
            self.assertEqual(list(snapshot_dir.iterdir()), [])
            self.assertEqual(json.loads(sel_path.read_text(encoding="utf-8"))["week_start"], "2026-12-27")

    def test_new_week_refetches_three_endpoints_and_updates_selection(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            sel_path = d / "selection.json"
            save_selection(sel_path, self._selection("2026-12-27"))
            snapshot_dir = d / "snapshots"
            snapshot_dir.mkdir()
            client = _FakeClient("2027-01-03")
            result = refresh_category(client, sel_path, json.loads(sel_path.read_text(encoding="utf-8")), snapshot_dir)
            self.assertTrue(result["refreshed"])
            self.assertEqual(result["week_start"], "2027-01-03")
            # 1 check call + history + rankings(limit=20) + matrix, all forced network reads
            self.assertEqual(client.calls, [("rankings", 1, True), ("history", None, True), ("rankings", 20, True), ("matrix", None, True)])
            # three snapshots written (history, rankings, matrix)
            self.assertEqual(len(list(snapshot_dir.iterdir())), 3)
            updated = json.loads(sel_path.read_text(encoding="utf-8"))
            self.assertEqual(updated["week_start"], "2027-01-03")
            self.assertEqual(updated["previous_week"], "2026-12-27")
            self.assertEqual(updated["weeks_kept"], 3)
            # snapshot keys follow request_key for the real request params
            expected = request_key(
                "/categories/services-health-dental/rankings",
                {"language": "ko", "limit": 20},
            )
            self.assertTrue((snapshot_dir / expected).exists())

    def test_dry_run_reports_would_refresh_without_writing(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            sel_path = d / "selection.json"
            save_selection(sel_path, self._selection("2026-12-27"))
            snapshot_dir = d / "snapshots"
            snapshot_dir.mkdir()
            client = _FakeClient("2027-01-03")
            result = refresh_category(
                client, sel_path, json.loads(sel_path.read_text(encoding="utf-8")), snapshot_dir, dry_run=True
            )
            self.assertFalse(result["refreshed"])
            self.assertTrue(result["would_refresh"])
            self.assertEqual(client.calls, [("rankings", 1, True)])
            self.assertEqual(list(snapshot_dir.iterdir()), [])
            self.assertEqual(json.loads(sel_path.read_text(encoding="utf-8"))["week_start"], "2026-12-27")


if __name__ == "__main__":
    unittest.main()
