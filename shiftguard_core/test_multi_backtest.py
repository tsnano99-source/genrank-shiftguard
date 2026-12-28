"""Tests for the multi-category (2 Korean categories + pooled) backtest helpers.

Run from the project root:
    python3 -m unittest discover -s shiftguard_core -p "test_*.py" -v

These tests are offline: they use only the bundled snapshots in data/snapshots
(no network, no API key).
"""

from __future__ import annotations

import unittest

from shiftguard_core.backtest import (
    Event,
    _load_selections,
    _spearman_by_transition,
    _wilson_gate_analysis,
    build_events,
    render_multi_summary,
    run_multi_backtest,
)
from shiftguard_core.fetch_snapshots import default_selection_path
from shiftguard_core.stats_engine import (
    SIGNAL,
    classify_shift,
    wilson_score_interval,
)


def _event(
    category_key: str,
    week: str,
    name: str,
    *,
    delta: int,
    history: list[float],
    current: float,
    outcome: bool | None,
    wilson_self=None,
    wilson_rival=None,
    r0: int = 10,
) -> Event:
    ev = Event(
        w0="2026-01-01",
        w1=week,
        w2=None,
        entity_id=name,
        slug=name,
        name=name,
        r0=r0,
        r1=r0 - delta,
        delta=delta,
        history_values=history,
        rival_slug=None,
        rival_name=None,
        outcome_persisted=outcome,
        category_key=category_key,
    )
    ev.results["baseline_delta2"] = classify_shift(
        delta, history, current, use_mad=False, use_wilson=False, wilson_missing_policy="abstain"
    )
    ev.results["mad_only"] = classify_shift(delta, history, current, use_mad=True, use_wilson=False)
    ev.results["combined_default"] = classify_shift(
        delta, history, current,
        wilson_self=wilson_self, wilson_rival=wilson_rival,
        use_mad=True, use_wilson=True, wilson_missing_policy="abstain",
    )
    return ev


class SelectionLoadingTests(unittest.TestCase):
    def test_legacy_dental_selection_path_is_kept(self):
        self.assertEqual(default_selection_path("services-health-dental").name, "selection.json")

    def test_other_category_gets_its_own_selection_file(self):
        path = default_selection_path("software-ecommerce-shopping")
        self.assertEqual(path.name, "selection-software-ecommerce-shopping.json")

    def test_load_selections_returns_both_categories_with_legacy_first(self):
        selections = _load_selections()
        keys = [s["category_key"] for s in selections]
        self.assertGreaterEqual(len(keys), 2)
        self.assertEqual(keys[0], "services-health-dental")
        self.assertIn("software-ecommerce-shopping", keys)
        self.assertEqual(len(keys), len(set(keys)))
        for sel in selections:
            self.assertEqual(sel["language"], "ko")
            self.assertEqual(sel["weeks"], 26)
            self.assertEqual(sel["top"], 20)
            self.assertEqual(sel["limit"], 20)


class WilsonGateAnalysisTests(unittest.TestCase):
    def _intervals(self):
        disjoint_a = wilson_score_interval(60, 100)
        disjoint_b = wilson_score_interval(10, 100)
        overlap_a = wilson_score_interval(10, 126)
        overlap_b = wilson_score_interval(7, 126)
        return disjoint_a, disjoint_b, overlap_a, overlap_b

    def test_blocked_confirmed_abstained_split(self):
        disjoint_a, disjoint_b, overlap_a, overlap_b = self._intervals()
        # MAD outlier (history flat 10s, current 20) with distinct Wilson outcomes
        blocked = _event(
            "cat-a", "2026-12-13", "blocked", delta=5, history=[10, 10, 10, 10],
            current=20, outcome=True, wilson_self=overlap_a, wilson_rival=overlap_b,
        )
        confirmed = _event(
            "cat-a", "2026-12-13", "confirmed", delta=5, history=[10, 10, 10, 10],
            current=20, outcome=False, wilson_self=disjoint_a, wilson_rival=disjoint_b,
        )
        abstained = _event(
            "cat-b", "2026-12-20", "abstained", delta=-4, history=[10, 10, 10, 10],
            current=20, outcome=True, wilson_self=None, wilson_rival=None,
        )
        analysis = _wilson_gate_analysis([blocked, confirmed, abstained])
        self.assertEqual(analysis["mad_only_signals"]["count"], 3)
        self.assertEqual(analysis["wilson_blocked"]["count"], 1)
        self.assertEqual(analysis["wilson_blocked"]["persistent"], 1)
        self.assertEqual(analysis["wilson_blocked"]["reversed"], 0)
        self.assertEqual(analysis["wilson_confirmed_disjoint"]["count"], 1)
        self.assertEqual(analysis["wilson_confirmed_disjoint"]["reversed"], 1)
        self.assertEqual(analysis["wilson_abstained_missing_interval"]["count"], 1)
        decisions = {d["brand"]: d["decision"] for d in analysis["details"]}
        self.assertEqual(decisions["blocked"], "blocked_by_wilson_overlap")
        self.assertEqual(decisions["confirmed"], "confirmed_by_wilson_disjoint")


class SpearmanMultiTests(unittest.TestCase):
    def test_category_rows_do_not_mix_ranks(self):
        a = _event("cat-a", "2026-12-13", "a1", delta=2, history=[], current=1, outcome=None, r0=10)
        b = _event("cat-a", "2026-12-13", "a2", delta=-2, history=[], current=1, outcome=None, r0=20)
        c = _event("cat-b", "2026-12-13", "b1", delta=2, history=[], current=1, outcome=None, r0=10)
        d = _event("cat-b", "2026-12-13", "b2", delta=-2, history=[], current=1, outcome=None, r0=20)
        rows = _spearman_by_transition([a, b, c, d], include_category=True)
        self.assertEqual(len(rows), 2)
        self.assertEqual({r["category_key"] for r in rows}, {"cat-a", "cat-b"})
        for row in rows:
            self.assertEqual(row["entities"], 2)
            self.assertIsNotNone(row["spearman_rho"])


class MultiBacktestTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = run_multi_backtest(runs=1)
        cls.summary = render_multi_summary(cls.report)

    def test_two_categories_are_present(self):
        keys = [m["key"] for m in self.report["categories_meta"]]
        self.assertEqual(keys, ["services-health-dental", "software-ecommerce-shopping"])
        self.assertEqual(self.report["category_count"], 2)

    def test_pooled_counts_equal_sum_of_categories(self):
        cats = self.report["categories"]
        pooled = self.report["pooled"]["coverage"]
        for field in ("weeks_total", "transitions_total", "transitions_comparable",
                      "events_total", "baseline_alarms", "labeled_alarms",
                      "mad_evaluable_alarms", "wilson_both_available_alarms",
                      "wilson_checked_after_mad_alarms", "wilson_disjoint_alarms"):
            self.assertEqual(
                pooled[field],
                sum(rep["coverage"][field] for rep in cats.values()),
                msg=field,
            )
        for variant in ("baseline_delta2", "mad_only", "wilson_only_strict",
                        "combined_default", "combined_strict"):
            self.assertEqual(
                self.report["pooled"]["metrics"][variant]["alarms_total"],
                sum(rep["metrics"][variant]["alarms_total"] for rep in cats.values()),
            )
            self.assertEqual(
                self.report["pooled"]["metrics"][variant]["signals_fired"],
                sum(rep["metrics"][variant]["signals_fired"] for rep in cats.values()),
            )

    def test_wilson_analysis_partitions_mad_signals(self):
        for w in [rep["wilson_gate_analysis"] for rep in self.report["categories"].values()] + [
            self.report["pooled"]["wilson_gate_analysis"]
        ]:
            mad = w["mad_only_signals"]["count"]
            parts = (
                w["wilson_blocked"]["count"]
                + w["wilson_confirmed_disjoint"]["count"]
                + w["wilson_abstained_missing_interval"]["count"]
            )
            self.assertEqual(mad, parts)
            self.assertLessEqual(w["wilson_confirmed_disjoint"]["count"], mad)

    def test_combined_default_signals_are_subset_of_mad_only(self):
        for rep in list(self.report["categories"].values()) + [self.report["pooled"]]:
            m = rep["metrics"]
            self.assertLessEqual(
                m["combined_default"]["signals_fired"], m["mad_only"]["signals_fired"]
            )

    def test_offline_cache_phases_have_no_network(self):
        cache = self.report["pooled"]["cache"]
        for phase in ("backtest_load", "warm_run", "cold_cache_from_snapshot", "second_run_after_cold"):
            stats = cache[phase]["stats"]
            self.assertEqual(stats["network_requests"], 0, msg=phase)
            self.assertEqual(stats["hit_rate"], 1.0, msg=phase)
        self.assertEqual(cache["cold_cache_from_snapshot"]["stats"]["snapshot_hits"], 6)
        self.assertEqual(cache["warm_run"]["stats"]["cache_hits"], 6)

    def test_api_calls_observed_totals_match_logs(self):
        observed = self.report["api_calls_observed"]
        self.assertGreaterEqual(len(observed["fetch_logs"]), 2)
        self.assertEqual(
            observed["total_network_requests_observed"],
            sum(fl["stats"]["network_requests"] for fl in observed["fetch_logs"]),
        )

    def test_summary_contains_both_categories_and_pooled_table(self):
        for needle in (
            "services-health-dental",
            "software-ecommerce-shopping",
            "쇼핑 앱 및 오픈마켓",
            "통합(Pooled)",
            "제안: Wilson + MAD (기본",
            "Wilson 게이트 기여 분석",
            "출처: GenRank.com",
        ):
            self.assertIn(needle, self.summary)

    def test_build_events_tags_category_key(self):
        from shiftguard_core.backtest import DATA_DIR, _load_selection
        from shiftguard_core.genrank_client import (
            DEFAULT_CACHE_DIR,
            DEFAULT_SNAPSHOT_DIR,
            GenRankClient,
        )

        sel = _load_selection()
        client = GenRankClient(DEFAULT_CACHE_DIR, DEFAULT_SNAPSHOT_DIR, offline=True)
        hist = client.history(sel["category_key"], language="ko", weeks=26, top=20)
        mat = client.matrix(sel["category_key"], language="ko", limit=20)
        entry = build_events(hist.data, mat.data, category_key=sel["category_key"])
        self.assertTrue(entry["events"])
        self.assertTrue(all(e.category_key == sel["category_key"] for e in entry["events"]))
        self.assertTrue((DATA_DIR / "selection.json").exists())


if __name__ == "__main__":
    unittest.main()
