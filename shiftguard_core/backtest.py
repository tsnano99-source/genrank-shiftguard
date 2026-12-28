"""Pilot backtest of GenRank ShiftGuard on cached public GenRank snapshots.

Compares the simple rule (|Δrank| >= 2) with the proposed
Wilson 95% CI + MAD robust Z-score classifier using ONLY the public snapshots
already stored in ``data/snapshots`` (or ``cache/``). No network call and no API
key are needed to reproduce the numbers.

Definitions (also written into data/backtest_summary.md):
  * kept edition / week  : a weekly GenRank.com Korean index edition (week_start, Sunday KST)
  * comparable transition: adjacent kept editions whose methodology_version has the
                           same major number (4.x, 7.x ...). A change of major
                           methodology version is a break and is excluded.
  * event                : one brand present in both editions of a comparable transition
  * Δrank                : previous_rank - current_rank (positive = moved up)
  * baseline alarm       : |Δrank| >= 2
  * outcome label        : needs the next edition (w2) to be comparable with the
                           current one (w1) and to contain the brand.
                           reversed  (false alarm)  if (r1-r0)*(r2-r0) <= 0
                           persisted (true shift)   if (r1-r0)*(r2-r0) >  0
  * robust Z baseline    : the brand's kept ranks in earlier editions (oldest->newest),
                           at least 4 points required
  * Wilson interval      : inclusion rate (mentions / trials pooled over the 6 AI
                           surfaces) from the 4-week /matrix window; the rival is the
                           brand that held the new rank r1 in the previous edition
                           (fallback: the brand at r0 in the current edition).

Usage:
    python3 -m shiftguard_core.backtest            # offline, from cache/snapshots
    python3 -m shiftguard_core.backtest --runs 7
"""

from __future__ import annotations

import argparse
import json
import math
import statistics
import tempfile
import time
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from .genrank_client import (
    DEFAULT_CACHE_DIR,
    DEFAULT_SNAPSHOT_DIR,
    GenRankClient,
    public_category_url,
)
from .stats_engine import (
    BASELINE_DELTA_THRESHOLD,
    INSUFFICIENT_SAMPLE,
    MIN_HISTORY_SAMPLES,
    NOISE,
    ROBUST_Z_THRESHOLD,
    SIGNAL,
    ShiftResult,
    classify_shift,
    mad_robust_z_score,
    spearman_rho,
    wilson_score_interval,
)

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"
KST = timezone(timedelta(hours=9))

VARIANTS = ("baseline_delta2", "mad_only", "wilson_only_strict", "combined_default", "combined_strict")


def _now_iso() -> str:
    return datetime.now(KST).isoformat(timespec="seconds")


def _major(version: str | None) -> str | None:
    if not version:
        return None
    return str(version).split(".")[0]


def _comparable(v0: str | None, v1: str | None) -> bool:
    return bool(v0) and bool(v1) and _major(v0) == _major(v1)


def _rate(num: int, den: int) -> dict[str, Any] | None:
    if den <= 0:
        return None
    ci = wilson_score_interval(num, den)
    return {
        "count": num,
        "total": den,
        "rate": round(num / den, 4),
        "ci95": [round(ci.lower, 4), round(ci.upper, 4)],
    }


@dataclass
class Event:
    w0: str
    w1: str
    w2: str | None
    entity_id: str
    slug: str
    name: str
    r0: int
    r1: int
    delta: int
    history_values: list[float]
    rival_slug: str | None
    rival_name: str | None
    outcome_persisted: bool | None
    results: dict[str, ShiftResult] = field(default_factory=dict)
    category_key: str | None = None

    @property
    def baseline_alarm(self) -> bool:
        return abs(self.delta) >= BASELINE_DELTA_THRESHOLD


def _history_by_week(history_data: dict[str, Any]) -> dict[str, dict[str, dict[str, Any]]]:
    by_week: dict[str, dict[str, dict[str, Any]]] = {}
    for p in history_data.get("points", []):
        by_week.setdefault(p["week_start"], {})[p["entity_id"]] = p
    return by_week


def _matrix_intervals(matrix_data: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    """slug -> WilsonInterval (pooled total), slug -> row."""
    intervals: dict[str, Any] = {}
    rows: dict[str, Any] = {}
    for row in matrix_data.get("rows", []):
        total = row.get("total") or {}
        k = int(total.get("mentions") or 0)
        n = int(total.get("trials") or 0)
        intervals[row["slug"]] = wilson_score_interval(k, n)
        rows[row["slug"]] = row
    return intervals, rows


def build_events(history_data: dict[str, Any], matrix_data: dict[str, Any], category_key: str | None = None) -> dict[str, Any]:
    weeks = history_data.get("weeks", [])
    week_index = [w["week_start"] for w in weeks]
    version = {w["week_start"]: w.get("methodology_version") for w in weeks}
    entities = {e["id"]: e for e in history_data.get("entities", [])}
    by_week = _history_by_week(history_data)
    intervals, matrix_rows = _matrix_intervals(matrix_data)

    # editions with a declared methodology version only (null version = pre-4.0, excluded)
    usable_weeks = [w for w in week_index if version.get(w)]
    transitions: list[dict[str, Any]] = []
    events: list[Event] = []

    # week_start -> entity_id -> slug
    slug_by_week: dict[str, dict[str, str]] = {
        w: {eid: entities[eid]["slug"] for eid in m if eid in entities} for w, m in by_week.items()
    }

    for i in range(1, len(week_index)):
        w0, w1 = week_index[i - 1], week_index[i]
        v0, v1 = version.get(w0), version.get(w1)
        comparable = _comparable(v0, v1)
        w2 = week_index[i + 1] if i + 1 < len(week_index) else None
        transition = {
            "previous_week": w0,
            "week_start": w1,
            "methodology_previous": v0,
            "methodology_current": v1,
            "comparable": comparable,
            "break_reason": None if comparable else (
                "methodology_version_missing" if not v0 or not v1 else f"major_methodology_change:{_major(v0)}->{_major(v1)}"
            ),
            "events": 0,
            "baseline_alarms": 0,
            "labeled_alarms": 0,
            "reversed_alarms": 0,
        }
        transitions.append(transition)
        if not comparable:
            continue

        for eid, p1 in by_week.get(w1, {}).items():
            if eid not in by_week.get(w0, {}):
                continue
            r0 = int(by_week[w0][eid]["rank"])
            r1 = int(p1["rank"])
            delta = r0 - r1
            ent = entities.get(eid, {"slug": eid, "name": eid})
            # historical ranks from earlier usable editions, oldest -> newest
            history_values: list[float] = []
            for w in usable_weeks:
                if w >= w1:
                    break
                pt = by_week.get(w, {}).get(eid)
                if pt is not None:
                    history_values.append(float(pt["rank"]))
            # rival: brand that held r1 in the previous edition, else brand at r0 now
            rival_id = None
            for e2, pt in by_week.get(w0, {}).items():
                if e2 != eid and int(pt["rank"]) == r1:
                    rival_id = e2
                    break
            if rival_id is None:
                for e2, pt in by_week.get(w1, {}).items():
                    if e2 != eid and int(pt["rank"]) == r0:
                        rival_id = e2
                        break
            rival = entities.get(rival_id) if rival_id else None
            rival_slug = rival.get("slug") if rival else None
            outcome: bool | None = None
            if w2 and _comparable(v1, version.get(w2)) and eid in by_week.get(w2, {}):
                r2 = int(by_week[w2][eid]["rank"])
                outcome = (r1 - r0) * (r2 - r0) > 0
            ev = Event(
                w0=w0,
                w1=w1,
                w2=w2 if outcome is not None else None,
                entity_id=eid,
                slug=ent["slug"],
                name=ent["name"],
                r0=r0,
                r1=r1,
                delta=delta,
                history_values=history_values,
                rival_slug=rival_slug,
                rival_name=rival.get("name") if rival else None,
                outcome_persisted=outcome,
                category_key=category_key,
            )
            ws = intervals.get(ev.slug)
            wr = intervals.get(rival_slug) if rival_slug else None
            ev.results["baseline_delta2"] = classify_shift(
                delta, history_values, r1, use_mad=False, use_wilson=False,
                wilson_missing_policy="abstain",
            )
            ev.results["mad_only"] = classify_shift(
                delta, history_values, r1, use_mad=True, use_wilson=False,
            )
            ev.results["wilson_only_strict"] = classify_shift(
                delta, history_values, r1, wilson_self=ws, wilson_rival=wr,
                use_mad=False, use_wilson=True, wilson_missing_policy="insufficient",
            )
            ev.results["combined_default"] = classify_shift(
                delta, history_values, r1, wilson_self=ws, wilson_rival=wr,
                use_mad=True, use_wilson=True, wilson_missing_policy="abstain",
            )
            ev.results["combined_strict"] = classify_shift(
                delta, history_values, r1, wilson_self=ws, wilson_rival=wr,
                use_mad=True, use_wilson=True, wilson_missing_policy="insufficient",
            )
            events.append(ev)
            transition["events"] += 1
            if ev.baseline_alarm:
                transition["baseline_alarms"] += 1
                if outcome is not None:
                    transition["labeled_alarms"] += 1
                    if not outcome:
                        transition["reversed_alarms"] += 1

    return {
        "category_key": category_key,
        "weeks": weeks,
        "week_index": week_index,
        "usable_weeks": usable_weeks,
        "version": version,
        "transitions": transitions,
        "events": events,
        "intervals": intervals,
        "matrix_rows": matrix_rows,
    }


def _variant_metrics(events: list[Event], variant: str) -> dict[str, Any]:
    alarms = [e for e in events if e.baseline_alarm]
    fired = [e for e in alarms if e.results[variant].label == SIGNAL]
    insufficient = [e for e in alarms if e.results[variant].label == INSUFFICIENT_SAMPLE]
    labeled_alarms = [e for e in alarms if e.outcome_persisted is not None]
    persistent_total = [e for e in labeled_alarms if e.outcome_persisted]
    reversed_total = [e for e in labeled_alarms if not e.outcome_persisted]
    fired_labeled = [e for e in fired if e.outcome_persisted is not None]
    fired_persistent = [e for e in fired_labeled if e.outcome_persisted]
    fired_reversed = [e for e in fired_labeled if not e.outcome_persisted]
    suppressed_reversed = len(reversed_total) - len(fired_reversed)
    suppressed_persistent = len(persistent_total) - len(fired_persistent)

    far = _rate(len(fired_reversed), len(fired_labeled))
    base_far = _rate(len(reversed_total), len(labeled_alarms))
    metrics: dict[str, Any] = {
        "alarms_total": len(alarms),
        "signals_fired": len(fired),
        "insufficient_sample": len(insufficient),
        "alarm_reduction_rate": round(1 - len(fired) / len(alarms), 4) if alarms else None,
        "labeled_alarms": len(labeled_alarms),
        "labeled_signals_fired": len(fired_labeled),
        "persistent_total": len(persistent_total),
        "reversed_total": len(reversed_total),
        "fired_persistent": len(fired_persistent),
        "fired_reversed": len(fired_reversed),
        "missed_persistent": suppressed_persistent,
        "suppressed_reversed": suppressed_reversed,
        "false_alarm_rate": far,
        "precision": _rate(len(fired_persistent), len(fired_labeled)),
        "recall": _rate(len(fired_persistent), len(persistent_total)),
        "reversal_suppression_rate": _rate(suppressed_reversed, len(reversed_total)),
        "persistent_loss_rate": _rate(suppressed_persistent, len(persistent_total)),
    }
    if far and base_far and base_far["rate"] > 0:
        metrics["false_alarm_reduction_relative"] = round(1 - far["rate"] / base_far["rate"], 4)
    else:
        metrics["false_alarm_reduction_relative"] = None
    metrics["false_alarm_reduction_count"] = (
        round(1 - len(fired_reversed) / len(reversed_total), 4) if reversed_total else None
    )
    # 2x2 confusion over labeled baseline alarms
    metrics["confusion"] = {
        "tp": len(fired_persistent),
        "fp": len(fired_reversed),
        "fn": suppressed_persistent,
        "tn": suppressed_reversed,
    }
    return metrics


def _spearman_by_transition(events: list[Event], include_category: bool = False) -> list[dict[str, Any]]:
    out = []
    grouped: dict[tuple[str | None, str], list[Event]] = {}
    for e in events:
        grouped.setdefault((e.category_key if include_category else None, e.w1), []).append(e)
    for cat, w1 in sorted(grouped, key=lambda k: (k[0] or "", k[1])):
        rows = grouped[(cat, w1)]
        r0 = [e.r0 for e in rows]
        r1 = [e.r1 for e in rows]
        rho = spearman_rho(r0, r1)
        row = {
            "week_start": w1,
            "entities": len(rows),
            "spearman_rho": None if rho is None else round(rho, 4),
        }
        if include_category:
            row = {"category_key": cat, **row}
        out.append(row)
    return out


def _spearman_summary(rows: list[dict[str, Any]]) -> dict[str, Any]:
    values = [r["spearman_rho"] for r in rows if r["spearman_rho"] is not None]
    if not values:
        return {"transitions": len(rows), "median": None, "min": None, "max": None}
    return {
        "transitions": len(rows),
        "valued_transitions": len(values),
        "median": round(statistics.median(values), 4),
        "min": round(min(values), 4),
        "max": round(max(values), 4),
    }


def _latest_view(
    rankings_data: dict[str, Any],
    entry: dict[str, Any],
) -> dict[str, Any]:
    """Classification of the latest edition's ranking rows (what the WPF app shows)."""
    events: list[Event] = entry["events"]
    by_latest = {e.slug: e for e in events if e.w1 == rankings_data.get("week_start")}
    # fall back: build latest events straight from the rankings response
    items = []
    for row in rankings_data.get("rankings", []):
        slug = row.get("slug")
        ev = by_latest.get(slug)
        if ev is not None:
            res = ev.results["combined_default"]
            items.append({
                "rank": row.get("rank"),
                "previous_rank": row.get("previous_rank"),
                "name": row.get("name"),
                "slug": slug,
                "score": row.get("score"),
                "delta_rank": ev.delta,
                "label": res.label,
                "robust_z": None if res.robust is None or res.robust.z is None else round(res.robust.z, 3),
                "robust_status": res.robust.status if res.robust else None,
                "wilson_self": res.wilson_self.as_dict() if res.wilson_self else None,
                "wilson_separated": res.wilson_separated,
                "reasons": list(res.reasons),
                "public_url": f"https://www.genrank.com/ko-kr/e/{slug}",
            })
        else:
            prev = row.get("previous_rank")
            items.append({
                "rank": row.get("rank"),
                "previous_rank": prev,
                "name": row.get("name"),
                "slug": slug,
                "score": row.get("score"),
                "delta_rank": None if prev is None else (int(prev) - int(row.get("rank"))),
                "label": INSUFFICIENT_SAMPLE,
                "robust_z": None,
                "robust_status": None,
                "wilson_self": None,
                "wilson_separated": None,
                "reasons": ["previous_rank_missing" if prev is None else "previous_edition_point_missing"],
                "public_url": f"https://www.genrank.com/ko-kr/e/{slug}",
            })
    return {
        "week_start": rankings_data.get("week_start"),
        "previous_week": rankings_data.get("previous_week"),
        "methodology_version": rankings_data.get("methodology_version"),
        "rows": len(rankings_data.get("rankings", [])),
        "label_counts": _count_labels([i["label"] for i in items]),
        "items": items,
    }


def _count_labels(labels: list[str]) -> dict[str, int]:
    counts = {SIGNAL: 0, NOISE: 0, INSUFFICIENT_SAMPLE: 0}
    for lb in labels:
        counts[lb] = counts.get(lb, 0) + 1
    return counts


def _read_three(client: GenRankClient, selection: dict[str, Any]) -> None:
    key = selection["category_key"]
    lang = selection.get("language", "ko")
    client.history(key, language=lang, weeks=int(selection.get("weeks", 26)), top=int(selection.get("top", 20)))
    client.rankings(key, language=lang, limit=int(selection.get("limit", 20)))
    client.matrix(key, language=lang, limit=int(selection.get("limit", 20)))


def _measure_cache(
    cache_dir: Path, snapshot_dir: Path, selection: dict[str, Any] | None = None
) -> dict[str, Any]:
    """Warm-cache run and cold-cache-from-bundled-snapshot run (no network)."""
    sel = selection or _load_selection()
    out: dict[str, Any] = {}

    warm = GenRankClient(cache_dir=cache_dir, snapshot_dir=snapshot_dir, offline=True)
    t0 = time.perf_counter()
    _read_three(warm, sel)
    out["warm_run"] = {
        "elapsed_ms": round((time.perf_counter() - t0) * 1000, 3),
        "stats": warm.stats.as_dict(),
        "sources": [r["source"] for r in warm.requests_log],
    }

    with tempfile.TemporaryDirectory(prefix="shiftguard-cold-") as tmp:
        cold = GenRankClient(cache_dir=tmp, snapshot_dir=snapshot_dir, offline=True)
        _read_three(cold, sel)
        out["cold_cache_from_snapshot"] = {
            "stats": cold.stats.as_dict(),
            "sources": [r["source"] for r in cold.requests_log],
        }
        again = GenRankClient(cache_dir=tmp, snapshot_dir=snapshot_dir, offline=True)
        _read_three(again, sel)
        out["second_run_after_cold"] = {
            "stats": again.stats.as_dict(),
            "sources": [r["source"] for r in again.requests_log],
        }
    return out


def _measure_cache_multi(
    cache_dir: Path, snapshot_dir: Path, selections: list[dict[str, Any]]
) -> dict[str, Any]:
    """Same three no-network phases, over all selected categories pooled."""
    out: dict[str, Any] = {}

    warm = GenRankClient(cache_dir=cache_dir, snapshot_dir=snapshot_dir, offline=True)
    t0 = time.perf_counter()
    for sel in selections:
        _read_three(warm, sel)
    out["warm_run"] = {
        "elapsed_ms": round((time.perf_counter() - t0) * 1000, 3),
        "stats": warm.stats.as_dict(),
        "sources": [r["source"] for r in warm.requests_log],
    }

    with tempfile.TemporaryDirectory(prefix="shiftguard-cold-") as tmp:
        cold = GenRankClient(cache_dir=tmp, snapshot_dir=snapshot_dir, offline=True)
        for sel in selections:
            _read_three(cold, sel)
        out["cold_cache_from_snapshot"] = {
            "stats": cold.stats.as_dict(),
            "sources": [r["source"] for r in cold.requests_log],
        }
        again = GenRankClient(cache_dir=tmp, snapshot_dir=snapshot_dir, offline=True)
        for sel in selections:
            _read_three(again, sel)
        out["second_run_after_cold"] = {
            "stats": again.stats.as_dict(),
            "sources": [r["source"] for r in again.requests_log],
        }
    return out


def _load_selection() -> dict[str, Any]:
    return json.loads((DATA_DIR / "selection.json").read_text(encoding="utf-8"))


def _load_selections() -> list[dict[str, Any]]:
    """Legacy dental selection first, then any data/selection-<category_key>.json files."""
    selections: list[dict[str, Any]] = []
    seen: set[str] = set()
    paths = [DATA_DIR / "selection.json"] + sorted(DATA_DIR.glob("selection-*.json"))
    for path in paths:
        if not path.exists():
            continue
        sel = json.loads(path.read_text(encoding="utf-8"))
        key = sel.get("category_key")
        if key and key not in seen:
            seen.add(key)
            selections.append(sel)
    return selections


def _wilson_gate_analysis(events: list[Event]) -> dict[str, Any]:
    """How the Wilson gate changed MAD-passed alarms (ablation contribution)."""
    mad_signals = [
        e for e in events
        if e.baseline_alarm and e.results["mad_only"].label == SIGNAL
    ]
    blocked = [
        e for e in mad_signals
        if e.results["combined_default"].label != SIGNAL
        and "wilson_ci_overlap" in e.results["combined_default"].reasons
    ]
    confirmed = [
        e for e in mad_signals
        if e.results["combined_default"].label == SIGNAL
        and e.results["combined_default"].wilson_separated is True
    ]
    abstained = [
        e for e in mad_signals
        if e.results["combined_default"].label == SIGNAL
        and e.results["combined_default"].wilson_separated is None
    ]

    def _tally(items: list[Event]) -> dict[str, Any]:
        labeled = [e for e in items if e.outcome_persisted is not None]
        return {
            "count": len(items),
            "labeled": len(labeled),
            "reversed": sum(1 for e in labeled if not e.outcome_persisted),
            "persistent": sum(1 for e in labeled if e.outcome_persisted),
        }

    def _detail(e: Event, decision: str) -> dict[str, Any]:
        res = e.results["combined_default"]
        return {
            "decision": decision,
            "category_key": e.category_key,
            "week_start": e.w1,
            "brand": e.name,
            "slug": e.slug,
            "delta_rank": e.delta,
            "outcome": None if e.outcome_persisted is None else (
                "persisted" if e.outcome_persisted else "reversed"
            ),
            "wilson_self": None if res.wilson_self is None else res.wilson_self.as_dict(),
            "wilson_rival": None if res.wilson_rival is None else res.wilson_rival.as_dict(),
        }

    return {
        "mad_only_signals": _tally(mad_signals),
        "wilson_blocked": _tally(blocked),
        "wilson_confirmed_disjoint": _tally(confirmed),
        "wilson_abstained_missing_interval": _tally(abstained),
        "details": [
            *[_detail(e, "blocked_by_wilson_overlap") for e in blocked],
            *[_detail(e, "confirmed_by_wilson_disjoint") for e in confirmed],
        ],
    }


def _build_category_report(
    selection: dict[str, Any],
    cache_dir: Path = DEFAULT_CACHE_DIR,
    snapshot_dir: Path = DEFAULT_SNAPSHOT_DIR,
    runs: int = 5,
) -> dict[str, Any]:
    key = selection["category_key"]
    lang = selection.get("language", "ko")
    weeks_param = int(selection.get("weeks", 26))
    top_param = int(selection.get("top", 20))
    limit_param = int(selection.get("limit", 20))

    client = GenRankClient(cache_dir=cache_dir, snapshot_dir=snapshot_dir, offline=True)
    history_resp = client.history(key, language=lang, weeks=weeks_param, top=top_param)
    rankings_resp = client.rankings(key, language=lang, limit=limit_param)
    matrix_resp = client.matrix(key, language=lang, limit=limit_param)
    provenance = client.requests_log

    history_data = history_resp.data
    rankings_data = rankings_resp.data
    matrix_data = matrix_resp.data

    timings: list[float] = []
    last_entry: dict[str, Any] | None = None
    for _ in range(max(1, runs)):
        t0 = time.perf_counter()
        last_entry = build_events(history_data, matrix_data, category_key=key)
        _ = {v: _variant_metrics(last_entry["events"], v) for v in VARIANTS}
        timings.append(time.perf_counter() - t0)
    assert last_entry is not None

    events: list[Event] = last_entry["events"]
    variants = {v: _variant_metrics(events, v) for v in VARIANTS}
    alarms = [e for e in events if e.baseline_alarm]
    labeled_alarms = [e for e in alarms if e.outcome_persisted is not None]

    # data coverage diagnostics
    with_self = sum(1 for e in alarms if e.results["combined_default"].wilson_self is not None)
    with_rival = sum(1 for e in alarms if e.results["combined_default"].wilson_rival is not None)
    with_both = sum(1 for e in alarms if e.results["combined_default"].wilson_self is not None
                    and e.results["combined_default"].wilson_rival is not None)
    mad_evaluable = sum(1 for e in alarms if len(e.history_values) >= MIN_HISTORY_SAMPLES)
    mad_passed = [e for e in alarms if e.results["combined_default"].label == SIGNAL
                  or e.results["combined_default"].reasons[:1] == ("wilson_ci_overlap",)]
    wilson_evaluated_alarms = [e for e in alarms if e.results["combined_default"].wilson_separated is not None]
    wilson_disjoint_alarms = [e for e in wilson_evaluated_alarms if e.results["combined_default"].wilson_separated]

    coverage = {
        "weeks_total": len(last_entry["week_index"]),
        "weeks_with_declared_version": len(last_entry["usable_weeks"]),
        "weeks": [
            {"week_start": w["week_start"], "methodology_version": w.get("methodology_version")}
            for w in last_entry["weeks"]
        ],
        "transitions_total": len(last_entry["transitions"]),
        "transitions_comparable": sum(1 for t in last_entry["transitions"] if t["comparable"]),
        "events_total": len(events),
        "baseline_alarms": len(alarms),
        "baseline_alarm_rate": round(len(alarms) / len(events), 4) if events else None,
        "labeled_alarms": len(labeled_alarms),
        "mad_evaluable_alarms": mad_evaluable,
        "mad_passed_alarms": len(mad_passed),
        "wilson_self_available_alarms": with_self,
        "wilson_rival_available_alarms": with_rival,
        "wilson_both_available_alarms": with_both,
        "wilson_checked_after_mad_alarms": len(wilson_evaluated_alarms),
        "wilson_disjoint_alarms": len(wilson_disjoint_alarms),
        "wilson_overlap_alarms": len(wilson_evaluated_alarms) - len(wilson_disjoint_alarms),
    }

    cache_metrics = _measure_cache(cache_dir, snapshot_dir, selection)
    cache_metrics["backtest_load"] = {
        "stats": client.stats.as_dict(),
        "sources": [p["source"] for p in provenance],
    }
    fetch_logs: list[dict[str, Any]] = []
    legacy_log = DATA_DIR / "fetch_log.json"
    if legacy_log.exists():
        fetch_logs.append(json.loads(legacy_log.read_text(encoding="utf-8")))
    second_log = DATA_DIR / "fetch_log_second_category.json"
    if second_log.exists():
        fetch_logs.append(json.loads(second_log.read_text(encoding="utf-8")))
    for fl in fetch_logs:
        fl_key = fl.get("category_key") or "services-health-dental"
        if fl_key == key:
            cache_metrics["initial_fetch"] = fl
            break

    cat_name = (
        rankings_data.get("category", {}).get("name_ko")
        or rankings_data.get("category", {}).get("name_en")
        or key
    )
    matrix_window = matrix_data.get("window") or {}
    window_from, window_to = matrix_window.get("from_week"), matrix_window.get("to_week")
    entity_count = len(history_data.get("entities", []))

    report: dict[str, Any] = {
        "generated_at": _now_iso(),
        "source": "GenRank.com",
        "source_attribution": "출처: GenRank.com",
        "methodology_version": rankings_data.get("methodology_version"),
        "week_start": rankings_data.get("week_start"),
        "previous_week": rankings_data.get("previous_week"),
        "category": {
            "key": key,
            "name": rankings_data.get("category", {}).get("name_ko"),
            "name_en": rankings_data.get("category", {}).get("name_en"),
            "language": lang,
            "public_url": public_category_url(key, lang),
            "total_ranked_brands": rankings_data.get("total"),
        },
        "config": {
            "baseline_delta_threshold": BASELINE_DELTA_THRESHOLD,
            "robust_z_threshold": ROBUST_Z_THRESHOLD,
            "min_history_samples": MIN_HISTORY_SAMPLES,
            "wilson_confidence": 0.95,
            "wilson_z": 1.959963984540054,
            "mad_scale": 0.6745,
            "default_wilson_missing_policy": "abstain",
            "outcome_horizon": "next compatible edition (1 week)",
        },
        "coverage": coverage,
        "matrix": {
            "window": matrix_data.get("window"),
            "surfaces": [
                {"model_id": s.get("model_id"), "name": s.get("name"), "weight": s.get("weight"), "role": s.get("role")}
                for s in matrix_data.get("surfaces", [])
            ],
            "rows": len(matrix_data.get("rows", [])),
            "trials_per_row": (matrix_data.get("rows") or [{}])[0].get("total", {}).get("trials"),
        },
        "metrics": variants,
        "wilson_gate_analysis": _wilson_gate_analysis(events),
        "spearman_by_transition": _spearman_by_transition(events),
        "transitions": last_entry["transitions"],
        "latest_edition_view": _latest_view(rankings_data, last_entry),
        "cache": cache_metrics,
        "timing": {
            "runs": len(timings),
            "median_seconds": round(statistics.median(timings), 6),
            "mean_seconds": round(statistics.mean(timings), 6),
            "min_seconds": round(min(timings), 6),
            "max_seconds": round(max(timings), 6),
            "note": "build_events + 5-variant scoring over the whole cached snapshot, in-process, Python 3 standard library",
        },
        "provenance": provenance,
        "limitations": [
            f"단일 카테고리({cat_name})·단일 언어(ko)·{len(last_entry['week_index'])}개 유지 주차 파일럿이라 표본이 작고 95% 신뢰구간이 넓다.",
            "methodology_version 주 버전이 바뀐 전환(4.x→7.x)은 break로 제외했다. 다만 robust Z 기준선(과거 순위 목록)은 주 버전 경계를 넘어 이전 주차 순위를 포함한다(주 버전 변경 전후 순위 척도 comparability 가정).",
            "성과 라벨(다음 주차 지속/되돌림)은 단 1주 시점의 결과이며 '진짜 품질 변화'의 완벽한 대리변수가 아니다.",
            f"Wilson 구간은 /matrix 엔드포인트의 최근 4주 창({window_from}~{window_to}) 포함률만으로 계산했다. 과거 주차 이벤트 중 현재 상위 {limit_param} 밖 브랜드는 구간이 없어 기본 설정(abstain)에서는 Wilson 게이트가 보류된다.",
            "경쟁 브랜드(rival)는 신규 순위 r1을 직전 주차에 보유했던 브랜드(없으면 현재 r0 브랜드)로 정의했다.",
            f"rankings/history top={top_param} 요청은 각 주차 상위 {top_param}위 브랜드의 합집합({entity_count}개)을 돌려주며, 그 브랜드들의 {top_param}위 밖 순위(최대 200위대)도 points에 포함된다.",
            "GenRank 순위는 AI 추천 언급 기준이며 제품 품질·매출 순위가 아니다.",
        ],
    }
    return report


def run_backtest(cache_dir: Path = DEFAULT_CACHE_DIR, snapshot_dir: Path = DEFAULT_SNAPSHOT_DIR, runs: int = 5) -> dict[str, Any]:
    """Legacy single-category backtest for data/selection.json (dental pilot)."""
    return _build_category_report(_load_selection(), cache_dir, snapshot_dir, runs)


def run_multi_backtest(
    cache_dir: Path = DEFAULT_CACHE_DIR,
    snapshot_dir: Path = DEFAULT_SNAPSHOT_DIR,
    runs: int = 5,
) -> dict[str, Any]:
    """Per-category reports for every selection plus pooled metrics over all events."""
    selections = _load_selections()
    if not selections:
        raise ValueError("selection.json / selection-*.json 이 없습니다")

    generated_at = _now_iso()
    category_reports: dict[str, dict[str, Any]] = {}
    loaded: list[tuple[dict[str, Any], dict[str, Any], dict[str, Any], dict[str, Any]]] = []
    provenance: list[dict[str, Any]] = []

    for sel in selections:
        key = sel["category_key"]
        lang = sel.get("language", "ko")
        rep = _build_category_report(sel, cache_dir, snapshot_dir, runs)
        category_reports[key] = rep
        client = GenRankClient(cache_dir=cache_dir, snapshot_dir=snapshot_dir, offline=True)
        hist = client.history(key, language=lang, weeks=int(sel.get("weeks", 26)), top=int(sel.get("top", 20)))
        mat = client.matrix(key, language=lang, limit=int(sel.get("limit", 20)))
        entry = build_events(hist.data, mat.data, category_key=key)
        loaded.append((sel, entry, hist.data, mat.data))
        provenance.extend(rep["provenance"])

    pooled_events: list[Event] = [e for _, entry, _, _ in loaded for e in entry["events"]]

    timings: list[float] = []
    for _ in range(max(1, runs)):
        t0 = time.perf_counter()
        for sel, _entry, hist_data, mat_data in loaded:
            ev_entry = build_events(hist_data, mat_data, category_key=sel["category_key"])
            _ = {v: _variant_metrics(ev_entry["events"], v) for v in VARIANTS}
        timings.append(time.perf_counter() - t0)

    pooled_metrics = {v: _variant_metrics(pooled_events, v) for v in VARIANTS}
    pooled_spearman_rows = _spearman_by_transition(pooled_events, include_category=True)
    pooled_spearman_summary = _spearman_summary(pooled_spearman_rows)

    per_cat_cov: dict[str, dict[str, Any]] = {}
    for key, rep in category_reports.items():
        cov = rep["coverage"]
        per_cat_cov[key] = {
            "name": rep["category"]["name"],
            "public_url": rep["category"]["public_url"],
            "weeks_total": cov["weeks_total"],
            "weeks_with_declared_version": cov["weeks_with_declared_version"],
            "transitions_total": cov["transitions_total"],
            "transitions_comparable": cov["transitions_comparable"],
            "events_total": cov["events_total"],
            "baseline_alarms": cov["baseline_alarms"],
            "baseline_alarm_rate": cov["baseline_alarm_rate"],
            "labeled_alarms": cov["labeled_alarms"],
            "mad_evaluable_alarms": cov["mad_evaluable_alarms"],
            "mad_passed_alarms": cov["mad_passed_alarms"],
            "wilson_both_available_alarms": cov["wilson_both_available_alarms"],
            "wilson_disjoint_alarms": cov["wilson_disjoint_alarms"],
            "wilson_overlap_alarms": cov["wilson_overlap_alarms"],
            "spearman_summary": _spearman_summary(rep["spearman_by_transition"]),
            "timing_median_seconds": rep["timing"]["median_seconds"],
            "warm_cache_hit_rate": rep["cache"]["warm_run"]["stats"]["hit_rate"],
        }

    def _cov_sum(field: str) -> int:
        return sum(rep["coverage"][field] for rep in category_reports.values())

    alarms_total = _cov_sum("baseline_alarms")
    events_total = len(pooled_events)
    pooled_coverage = {
        "categories": per_cat_cov,
        "weeks_total": _cov_sum("weeks_total"),
        "weeks_with_declared_version": _cov_sum("weeks_with_declared_version"),
        "transitions_total": _cov_sum("transitions_total"),
        "transitions_comparable": _cov_sum("transitions_comparable"),
        "events_total": events_total,
        "baseline_alarms": alarms_total,
        "baseline_alarm_rate": round(alarms_total / events_total, 4) if events_total else None,
        "labeled_alarms": _cov_sum("labeled_alarms"),
        "mad_evaluable_alarms": _cov_sum("mad_evaluable_alarms"),
        "mad_passed_alarms": _cov_sum("mad_passed_alarms"),
        "wilson_self_available_alarms": _cov_sum("wilson_self_available_alarms"),
        "wilson_rival_available_alarms": _cov_sum("wilson_rival_available_alarms"),
        "wilson_both_available_alarms": _cov_sum("wilson_both_available_alarms"),
        "wilson_checked_after_mad_alarms": _cov_sum("wilson_checked_after_mad_alarms"),
        "wilson_disjoint_alarms": _cov_sum("wilson_disjoint_alarms"),
        "wilson_overlap_alarms": _cov_sum("wilson_overlap_alarms"),
    }

    pooled_cache = _measure_cache_multi(cache_dir, snapshot_dir, selections)
    load_client = GenRankClient(cache_dir=cache_dir, snapshot_dir=snapshot_dir, offline=True)
    for sel in selections:
        _read_three(load_client, sel)
    pooled_cache["backtest_load"] = {
        "stats": load_client.stats.as_dict(),
        "sources": [p["source"] for p in load_client.requests_log],
    }

    fetch_logs = [
        json.loads(path.read_text(encoding="utf-8"))
        for path in sorted(DATA_DIR.glob("fetch_log*.json"))
    ]
    total_observed_network = sum(
        int((fl.get("stats") or {}).get("network_requests", 0)) for fl in fetch_logs
    )

    names = [rep["category"]["name"] for rep in category_reports.values()]
    limitations = [
        f"다중 카테고리({', '.join(names)})·단일 언어(ko)·카테고리당 10~11개 유지 주차 파일럿이라 카테고리별 표본이 작고 95% 신뢰구간이 넓다. 통합 수치는 두 카테고리의 이벤트를 합산한 것이며, 서로 다른 도메인의 이질성을 완전히 통제하지 않는다.",
        "methodology_version 주 버전이 바뀐 전환(4.x→7.x)은 break로 제외했다. 다만 robust Z 기준선(과거 순위 목록)은 주 버전 경계를 넘어 이전 주차 순위를 포함한다(주 버전 변경 전후 순위 척도 comparability 가정).",
        "성과 라벨(다음 주차 지속/되돌림)은 단 1주 시점의 결과이며 '진짜 품질 변화'의 완벽한 대리변수가 아니다.",
        "Wilson 구간은 /matrix 엔드포인트의 최근 4주 창 포함률만으로 계산했다. 과거 주차 이벤트 중 현재 상위 20 밖 브랜드는 구간이 없어 기본 설정(abstain)에서는 Wilson 게이트가 보류되고, 엄격 설정에서는 표본 부족이 된다.",
        "경쟁 브랜드(rival)는 신규 순위 r1을 직전 주차에 보유했던 브랜드(없으면 현재 r0 브랜드)로 정의했다.",
        "rankings/history top=20 요청은 각 주차 상위 20위 브랜드의 합집합을 돌려주며, 그 브랜드들의 20위 밖 순위(최대 200위대)도 points에 포함된다.",
        "GenRank 순위는 AI 추천 언급 기준이며 제품 품질·매출 순위가 아니다.",
    ]

    report: dict[str, Any] = {
        "generated_at": generated_at,
        "source": "GenRank.com",
        "source_attribution": "출처: GenRank.com",
        "category_count": len(selections),
        "categories_meta": [
            {
                "key": rep["category"]["key"],
                "name": rep["category"]["name"],
                "name_en": rep["category"]["name_en"],
                "language": rep["category"]["language"],
                "public_url": rep["category"]["public_url"],
                "week_start": rep["week_start"],
                "previous_week": rep["previous_week"],
                "methodology_version": rep["methodology_version"],
                "weeks_kept": rep["coverage"]["weeks_total"],
                "total_ranked_brands": rep["category"]["total_ranked_brands"],
            }
            for rep in category_reports.values()
        ],
        "config": category_reports[selections[0]["category_key"]]["config"],
        "pooled": {
            "coverage": pooled_coverage,
            "metrics": pooled_metrics,
            "wilson_gate_analysis": _wilson_gate_analysis(pooled_events),
            "spearman": {
                "summary": pooled_spearman_summary,
                "by_category_transition": pooled_spearman_rows,
            },
            "cache": pooled_cache,
            "timing": {
                "runs": len(timings),
                "median_seconds": round(statistics.median(timings), 6),
                "mean_seconds": round(statistics.mean(timings), 6),
                "min_seconds": round(min(timings), 6),
                "max_seconds": round(max(timings), 6),
                "note": "build_events + 5-variant scoring over every selected category snapshot, in-process, Python 3 standard library",
            },
            "provenance": provenance,
        },
        "categories": category_reports,
        "api_calls_observed": {
            "fetch_logs": fetch_logs,
            "total_network_requests_observed": total_observed_network,
        },
        "limitations": limitations,
    }
    return report


# --------------------------------------------------------------------------- summary markdown
def _fmt_pct(rate_obj: dict[str, Any] | None) -> str:
    if not rate_obj:
        return "—"
    lo, hi = rate_obj["ci95"]
    return f"{rate_obj['rate'] * 100:.1f}% ({rate_obj['count']}/{rate_obj['total']}, 95% CI {lo * 100:.1f}~{hi * 100:.1f}%)"


def _fmt_ratio(value: float | None) -> str:
    return "—" if value is None else f"{value * 100:.1f}%"


def render_summary(report: dict[str, Any]) -> str:
    cov = report["coverage"]
    m = report["metrics"]
    cat = report["category"]
    latest = report["latest_edition_view"]
    lines: list[str] = []
    lines.append("# GenRank ShiftGuard 백테스트 요약 (실측)")
    lines.append("")
    lines.append(f"- 출처: GenRank.com · 카테고리: **{cat['name']}** (`{cat['key']}`, {cat['language']}) · 원본 페이지: {cat['public_url']}")
    lines.append(
        f"- 측정 주차(`week_start`): **{report['week_start']}** (직전 주차 {report['previous_week']}) · "
        f"`methodology_version`: **{report['methodology_version']}**"
    )
    lines.append(f"- 생성 시각: {report['generated_at']} · 백테스트 실행: 오프라인 캐시/번들 스냅샷만 사용(네트워크 0회)")
    lines.append("")
    lines.append("## 1. 데이터 범위")
    lines.append("")
    lines.append(f"- 유지 주차: {cov['weeks_total']}개 (methodology_version 선언 주차 {cov['weeks_with_declared_version']}개)")
    lines.append(
        f"- 비교 가능 전환: {cov['transitions_comparable']} / {cov['transitions_total']} "
        f"(주 버전 변경·버전 미선언 전환 {cov['transitions_total'] - cov['transitions_comparable']}건은 break로 제외)"
    )
    lines.append(
        f"- 이벤트(브랜드×전환): {cov['events_total']}건 · 기저선(|Δrank|≥2) 경보 {cov['baseline_alarms']}건 "
        f"({_fmt_ratio(cov['baseline_alarm_rate'])}) · 다음 주차 결과 라벨 보유 {cov['labeled_alarms']}건"
    )
    lines.append(
        f"- MAD 평가 가능(t≥4) 경보: {cov['mad_evaluable_alarms']}건(그중 MAD 통과 {cov['mad_passed_alarms']}건) · "
        f"Wilson 구간 양쪽 확보 경보: {cov['wilson_both_available_alarms']}건 "
        f"(자기 구간 {cov['wilson_self_available_alarms']}, rival 구간 {cov['wilson_rival_available_alarms']})"
    )
    lines.append(
        f"- MAD 통과 후 Wilson 판정까지 도달한 경보: {cov['wilson_checked_after_mad_alarms']}건 — "
        f"분리(비중첩) {cov['wilson_disjoint_alarms']}건 / 중첩 {cov['wilson_overlap_alarms']}건"
    )
    lines.append("")
    lines.append("## 2. 기저선 vs 제안 기법")
    lines.append("")
    lines.append("| 변형 | 경보(SIGNAL) | 라벨 보유 경보 | 그중 되돌림(오경보) | 오경보율 (95% CI) | 정밀도 | 재현율 | 오경보 감소율(비율 기준) | 오경보 감소율(건수 기준) | 경보 감소율 |")
    lines.append("| --- | ---: | ---: | ---: | --- | --- | --- | ---: | ---: | ---: |")
    labels = {
        "baseline_delta2": "기저선: \\|Δrank\\| ≥ 2",
        "mad_only": "절제: MAD Robust Z만",
        "wilson_only_strict": "절제: Wilson CI만(엄격)",
        "combined_default": "**제안: Wilson + MAD (기본, abstain)**",
        "combined_strict": "제안: Wilson + MAD (엄격, 구간 없으면 표본부족)",
    }
    for key in VARIANTS:
        v = m[key]
        lines.append(
            "| {label} | {fired} | {lab} | {rev} | {far} | {prec} | {rec} | {far_red} | {far_cnt} | {alarm_red} |".format(
                label=labels[key],
                fired=v["signals_fired"],
                lab=v["labeled_signals_fired"],
                rev=v["fired_reversed"],
                far=_fmt_pct(v["false_alarm_rate"]),
                prec=_fmt_pct(v["precision"]),
                rec=_fmt_pct(v["recall"]),
                far_red=_fmt_ratio(v["false_alarm_reduction_relative"]),
                far_cnt=_fmt_ratio(v["false_alarm_reduction_count"]),
                alarm_red=_fmt_ratio(v["alarm_reduction_rate"]),
            )
        )
    lines.append("")
    b = m["baseline_delta2"]
    lines.append(
        f"- 기저선은 다음 주차에 되돌려진 경보가 {b['reversed_total']}건 중 {b['fired_reversed']}건 → 오경보율 "
        f"{_fmt_pct(b['false_alarm_rate'])}. 제안(기본)은 SIGNAL {m['combined_default']['signals_fired']}건 중 "
        f"되돌림 {m['combined_default']['fired_reversed']}건 → 오경보율 {_fmt_pct(m['combined_default']['false_alarm_rate'])}."
    )
    lines.append(
        f"- 제안(기본)의 지속 변동 재현율은 {_fmt_pct(m['combined_default']['recall'])} "
        f"(지속 경보 {b['persistent_total']}건 중 {m['combined_default']['fired_persistent']}건 포착, "
        f"{m['combined_default']['missed_persistent']}건 미탐)."
    )
    lines.append("")
    lines.append("## 3. 최신 주차 화면(12-27, 상위 20) 분류 결과")
    lines.append("")
    lines.append(
        f"- week_start {latest['week_start']} · methodology_version {latest['methodology_version']} · "
        f"분류: SIGNAL {latest['label_counts'].get('SIGNAL', 0)} / NOISE {latest['label_counts'].get('NOISE', 0)} / "
        f"표본 부족 {latest['label_counts'].get('INSUFFICIENT_SAMPLE', 0)}"
    )
    lines.append("")
    lines.append("| 순위 | 브랜드 | Δrank | 상태 | robust z | 사유 |")
    lines.append("| ---: | --- | ---: | --- | ---: | --- |")
    for it in latest["items"]:
        z = "—" if it["robust_z"] is None else f"{it['robust_z']:+.2f}"
        delta = "—" if it["delta_rank"] is None else f"{it['delta_rank']:+d}"
        lines.append(
            f"| {it['rank']} | {it['name']} | {delta} | {it['label']} | {z} | {', '.join(it['reasons'])} |"
        )
    lines.append("")
    lines.append("## 4. 주차별 순위 구조 상관 (Spearman ρ, 공통 브랜드 전체)")
    lines.append("")
    lines.append("| week_start | 브랜드 수 | Spearman ρ |")
    lines.append("| --- | ---: | ---: |")
    for row in report["spearman_by_transition"]:
        rho = "—" if row["spearman_rho"] is None else f"{row['spearman_rho']:.3f}"
        lines.append(f"| {row['week_start']} | {row['entities']} | {rho} |")
    lines.append("")
    lines.append("## 5. 캐시·성능")
    lines.append("")
    cache = report["cache"]
    for name, title in [
        ("initial_fetch", "초기 수집(fetch_snapshots, 4회 네트워크 호출)"),
        ("backtest_load", "백테스트 스냅샷 적재(오프라인)"),
        ("warm_run", "웜 캐시 재실행(3회 요청)"),
        ("cold_cache_from_snapshot", "빈 캐시 + 번들 스냅샷(3회 요청)"),
        ("second_run_after_cold", "그 다음 재실행(3회 요청)"),
    ]:
        if name not in cache:
            continue
        entry = cache[name]
        stats = entry.get("stats") or entry
        hit = stats.get("hit_rate")
        lines.append(
            f"- {title}: 요청 {stats.get('total_requests')} · 캐시 {stats.get('cache_hits')} · 스냅샷 {stats.get('snapshot_hits')} · "
            f"네트워크 {stats.get('network_requests')} · 로컬 적중률 {_fmt_ratio(hit)}"
        )
    t = report["timing"]
    lines.append(
        f"- 백테스트 계산 시간(전체 스냅샷, {t['runs']}회 반복): 중앙값 {t['median_seconds'] * 1000:.2f} ms "
        f"(최소 {t['min_seconds'] * 1000:.2f} ms, 최대 {t['max_seconds'] * 1000:.2f} ms)"
    )
    lines.append("")
    lines.append("## 6. 한계")
    lines.append("")
    for item in report["limitations"]:
        lines.append(f"- {item}")
    lines.append("")
    lines.append("---")
    lines.append("")
    lines.append("출처: GenRank.com")
    lines.append("")
    return "\n".join(lines)


# --------------------------------------------------------------------------- multi-category summary markdown
VARIANT_LABELS = {
    "baseline_delta2": "기저선: \\|Δrank\\| ≥ 2",
    "mad_only": "절제: MAD Robust Z만",
    "wilson_only_strict": "절제: Wilson CI만(엄격)",
    "combined_default": "**제안: Wilson + MAD (기본, abstain)**",
    "combined_strict": "제안: Wilson + MAD (엄격, 구간 없으면 표본부족)",
}


def _metrics_table(metrics: dict[str, Any]) -> list[str]:
    lines = [
        "| 변형 | 경보(SIGNAL) | 라벨 보유 경보 | 그중 되돌림(오경보) | 오경보율 (95% CI) | 정밀도 | 재현율 | 오경보 감소율(비율 기준) | 오경보 감소율(건수 기준) | 경보 감소율 |",
        "| --- | ---: | ---: | ---: | --- | --- | --- | ---: | ---: | ---: |",
    ]
    for key in VARIANTS:
        v = metrics[key]
        lines.append(
            "| {label} | {fired} | {lab} | {rev} | {far} | {prec} | {rec} | {far_red} | {far_cnt} | {alarm_red} |".format(
                label=VARIANT_LABELS[key],
                fired=v["signals_fired"],
                lab=v["labeled_signals_fired"],
                rev=v["fired_reversed"],
                far=_fmt_pct(v["false_alarm_rate"]),
                prec=_fmt_pct(v["precision"]),
                rec=_fmt_pct(v["recall"]),
                far_red=_fmt_ratio(v["false_alarm_reduction_relative"]),
                far_cnt=_fmt_ratio(v["false_alarm_reduction_count"]),
                alarm_red=_fmt_ratio(v["alarm_reduction_rate"]),
            )
        )
    return lines


def _coverage_lines(cov: dict[str, Any]) -> list[str]:
    return [
        f"- 유지 주차: {cov['weeks_total']}개 (methodology_version 선언 주차 {cov['weeks_with_declared_version']}개)",
        f"- 비교 가능 전환: {cov['transitions_comparable']} / {cov['transitions_total']} (주 버전 변경·버전 미선언 전환 {cov['transitions_total'] - cov['transitions_comparable']}건은 break로 제외)",
        f"- 이벤트(브랜드×전환): {cov['events_total']}건 · 기저선(|Δrank|≥2) 경보 {cov['baseline_alarms']}건 ({_fmt_ratio(cov['baseline_alarm_rate'])}) · 다음 주차 결과 라벨 보유 {cov['labeled_alarms']}건",
        f"- MAD 평가 가능(t≥4) 경보: {cov['mad_evaluable_alarms']}건(그중 MAD 통과 {cov['mad_passed_alarms']}건) · Wilson 구간 양쪽 확보 경보: {cov['wilson_both_available_alarms']}건 (자기 구간 {cov['wilson_self_available_alarms']}, rival 구간 {cov['wilson_rival_available_alarms']})",
        f"- MAD 통과 후 Wilson 판정까지 도달한 경보: {cov['wilson_checked_after_mad_alarms']}건 — 분리(비중첩) {cov['wilson_disjoint_alarms']}건 / 중첩 {cov['wilson_overlap_alarms']}건",
    ]


def _brief_rate(rate_obj: dict[str, Any] | None) -> str:
    if not rate_obj:
        return "—"
    lo, hi = rate_obj["ci95"]
    return f"{rate_obj['rate'] * 100:.1f}% ({rate_obj['count']}/{rate_obj['total']}, {lo * 100:.1f}~{hi * 100:.1f}%)"


def _wilson_interval_text(d: dict[str, Any] | None) -> str:
    if not d:
        return "없음"
    return f"{d['lower'] * 100:.1f}~{d['upper'] * 100:.1f}% ({d['k']}/{d['n']})"


def render_multi_summary(report: dict[str, Any]) -> str:
    cats = report["categories"]
    pooled = report["pooled"]
    lines: list[str] = []
    lines.append("# GenRank ShiftGuard 다중 카테고리 백테스트 요약 (실측)")
    lines.append("")
    lines.append(f"- 출처: GenRank.com · 카테고리 수: **{report['category_count']}** · 생성 시각: {report['generated_at']}")
    lines.append("- 백테스트 실행: 오프라인 캐시/번들 스냅샷만 사용(네트워크 0회)")
    observed = report.get("api_calls_observed") or {}
    lines.append(
        f"- 관측된 API 네트워크 호출(수집 로그 합계): **{observed.get('total_network_requests_observed', 0)}회** "
        f"(fetch_log 파일 {len(observed.get('fetch_logs', []))}개 기준)"
    )
    lines.append("")
    lines.append("## 1. 카테고리 개요")
    lines.append("")
    lines.append("| 카테고리 | key | 측정 주차(week_start) | methodology_version | 유지 주차 | 정렬 브랜드 수 | 원본 URL |")
    lines.append("| --- | --- | --- | --- | ---: | ---: | --- |")
    for meta in report["categories_meta"]:
        lines.append(
            f"| {meta['name']} | `{meta['key']}` | {meta['week_start']} | {meta['methodology_version']} | "
            f"{meta['weeks_kept']} | {meta['total_ranked_brands']} | {meta['public_url']} |"
        )
    lines.append("")

    lines.append("## 2. 카테고리별 백테스트 (동일 5개 변형)")
    lines.append("")
    for idx, (key, rep) in enumerate(cats.items(), start=1):
        cat = rep["category"]
        lines.append(f"### 2.{idx} {cat['name']} (`{cat['key']}`, {cat['language']})")
        lines.append("")
        lines.append(
            f"- 측정 주차 `week_start` {rep['week_start']} (직전 {rep['previous_week']}) · "
            f"`methodology_version` {rep['methodology_version']} · 원본 {cat['public_url']}"
        )
        lines.extend(_coverage_lines(rep["coverage"]))
        lines.append("")
        lines.extend(_metrics_table(rep["metrics"]))
        lines.append("")
        lines.append(
            f"- 최신 주차 상위 라벨 분류: SIGNAL {rep['latest_edition_view']['label_counts'].get('SIGNAL', 0)} / "
            f"NOISE {rep['latest_edition_view']['label_counts'].get('NOISE', 0)} / "
            f"표본 부족 {rep['latest_edition_view']['label_counts'].get('INSUFFICIENT_SAMPLE', 0)}"
        )
        lines.append("")

    lines.append("## 3. 2개 카테고리 통합(Pooled) 백테스트")
    lines.append("")
    pcov = pooled["coverage"]
    lines.extend(_coverage_lines(pcov))
    lines.append("")
    lines.extend(_metrics_table(pooled["metrics"]))
    lines.append("")

    # comparison table
    lines.append("## 4. 카테고리 비교 (핵심 지표 요약)")
    lines.append("")
    col_keys = list(cats.keys())
    headers = [cats[k]["category"]["name"] for k in col_keys] + ["통합(Pooled)"]
    lines.append("| 지표 | " + " | ".join(headers) + " |")
    lines.append("| --- | " + " | ".join(["---"] * len(headers)) + " |")

    def _row(label: str, getter) -> str:
        vals = [getter(cats[k]["metrics"], cats[k]["coverage"], cats[k]) for k in col_keys]
        vals.append(getter(pooled["metrics"], pcov, pooled))
        return "| " + label + " | " + " | ".join(vals) + " |"

    lines.append(_row("이벤트 / 기저선 경보", lambda m, c, r: f"{c['events_total']} / {c['baseline_alarms']} ({_fmt_ratio(c['baseline_alarm_rate'])})"))
    lines.append(_row("기저선 오경보율 (95% CI)", lambda m, c, r: _brief_rate(m["baseline_delta2"]["false_alarm_rate"])))
    lines.append(_row("제안(기본) SIGNAL / 라벨 보유 / 되돌림", lambda m, c, r: f"{m['combined_default']['signals_fired']} / {m['combined_default']['labeled_signals_fired']} / {m['combined_default']['fired_reversed']}"))
    lines.append(_row("제안(기본) 오경보율 (95% CI)", lambda m, c, r: _brief_rate(m["combined_default"]["false_alarm_rate"])))
    lines.append(_row("제안(기본) 정밀도 (95% CI)", lambda m, c, r: _brief_rate(m["combined_default"]["precision"])))
    lines.append(_row("제안(기본) 재현율 (95% CI)", lambda m, c, r: _brief_rate(m["combined_default"]["recall"])))
    lines.append(_row("오경보 감소율(비율 기준) / (건수 기준)", lambda m, c, r: f"{_fmt_ratio(m['combined_default']['false_alarm_reduction_relative'])} / {_fmt_ratio(m['combined_default']['false_alarm_reduction_count'])}"))
    lines.append(_row("경보 감소율", lambda m, c, r: _fmt_ratio(m["combined_default"]["alarm_reduction_rate"])))
    lines.append(_row("엄격 정책 SIGNAL 수", lambda m, c, r: str(m["combined_strict"]["signals_fired"])))

    def _spearman_cell(m, c, r):
        summary = r["spearman"]["summary"] if "spearman" in r else _spearman_summary(r["spearman_by_transition"])
        if summary["median"] is None:
            return "—"
        return f"중앙값 {summary['median']:.3f} ({summary['min']:.3f}~{summary['max']:.3f})"

    lines.append(_row("Spearman ρ (중앙값, 범위)", _spearman_cell))
    lines.append(_row("실행 시간 중앙값", lambda m, c, r: f"{r['timing']['median_seconds'] * 1000:.2f} ms"))
    lines.append(_row("웜 캐시 적중률", lambda m, c, r: _fmt_ratio(r["cache"]["warm_run"]["stats"]["hit_rate"])))
    lines.append("")

    # Wilson gate analysis
    lines.append("## 5. Wilson 게이트 기여 분석 (절제: MAD만 → Wilson + MAD 기본)")
    lines.append("")
    lines.append("| 범위 | MAD만 SIGNAL | Wilson 중첩 차단 | 차단 중 되돌림(막은 오경보) | 차단 중 지속(놓친 신호) | Wilson 분리 확인 SIGNAL | 구간 없음(abstain) SIGNAL |")
    lines.append("| --- | ---: | ---: | ---: | ---: | ---: | ---: |")

    def _wrow(name: str, w: dict[str, Any]) -> str:
        b, c, a = w["wilson_blocked"], w["wilson_confirmed_disjoint"], w["wilson_abstained_missing_interval"]
        return (
            f"| {name} | {w['mad_only_signals']['count']} | {b['count']} | {b['reversed']} | {b['persistent']} | "
            f"{c['count']} | {a['count']} |"
        )

    for key, rep in cats.items():
        lines.append(_wrow(rep["category"]["name"], rep["wilson_gate_analysis"]))
    lines.append(_wrow("**통합(Pooled)**", pooled["wilson_gate_analysis"]))
    lines.append("")
    lines.append("- 차단 = MAD 게이트를 통과한 경보가 Wilson 구간 중첩으로 NOISE가 된 것. 구간이 없으면 기본 정책(abstain)에서는 막지 않고 SIGNAL로 발화한다.")
    lines.append("- 확인 = Wilson 구간이 분리(비중첩)되어 SIGNAL로 남은 것. 라벨 보유 기준 되돌림/지속은 details와 아래 상세 참조.")
    lines.append("")
    detail_lines: list[str] = []
    for key, rep in cats.items():
        for d in rep["wilson_gate_analysis"]["details"]:
            tag = "차단" if d["decision"] == "blocked_by_wilson_overlap" else "확인"
            detail_lines.append(
                f"- [{tag}] {rep['category']['name']} · {d['week_start']} · {d['brand']} (Δ{d['delta_rank']:+d}, 결과 {d['outcome'] or '라벨 없음'}) — "
                f"self {_wilson_interval_text(d['wilson_self'])} vs rival {_wilson_interval_text(d['wilson_rival'])}"
            )
    if detail_lines:
        lines.append("### Wilson 게이트 상세 이벤트")
        lines.append("")
        lines.extend(detail_lines)
        lines.append("")

    lines.append("## 6. 주차별 순위 구조 상관 (Spearman ρ)")
    lines.append("")
    lines.append("| 카테고리 | week_start | 브랜드 수 | Spearman ρ |")
    lines.append("| --- | --- | ---: | ---: |")
    for row in pooled["spearman"]["by_category_transition"]:
        cat_name = cats[row["category_key"]]["category"]["name"] if row["category_key"] in cats else row["category_key"]
        rho = "—" if row["spearman_rho"] is None else f"{row['spearman_rho']:.3f}"
        lines.append(f"| {cat_name} | {row['week_start']} | {row['entities']} | {rho} |")
    lines.append("")

    lines.append("## 7. 캐시·성능")
    lines.append("")
    cache = pooled["cache"]
    for name, title in [
        ("backtest_load", "통합 백테스트 스냅샷 적재(오프라인, 2개 카테고리 6회 요청)"),
        ("warm_run", "통합 웜 캐시 재실행(6회 요청)"),
        ("cold_cache_from_snapshot", "빈 캐시 + 번들 스냅샷(6회 요청)"),
        ("second_run_after_cold", "그 다음 재실행(6회 요청)"),
    ]:
        if name not in cache:
            continue
        entry = cache[name]
        stats = entry.get("stats") or entry
        lines.append(
            f"- {title}: 요청 {stats.get('total_requests')} · 캐시 {stats.get('cache_hits')} · 스냅샷 {stats.get('snapshot_hits')} · "
            f"네트워크 {stats.get('network_requests')} · 로컬 적중률 {_fmt_ratio(stats.get('hit_rate'))}"
        )
    for key, rep in cats.items():
        rc = rep["cache"]["warm_run"]["stats"]
        lines.append(
            f"- {rep['category']['name']}: 웜 캐시 {rc['cache_hits']}/{rc['total_requests']} ({_fmt_ratio(rc['hit_rate'])}) · "
            f"계산 시간 중앙값 {rep['timing']['median_seconds'] * 1000:.2f} ms"
        )
    t = pooled["timing"]
    lines.append(
        f"- 통합 백테스트 계산 시간(2개 카테고리, {t['runs']}회 반복): 중앙값 {t['median_seconds'] * 1000:.2f} ms "
        f"(최소 {t['min_seconds'] * 1000:.2f} ms, 최대 {t['max_seconds'] * 1000:.2f} ms)"
    )
    lines.append("")

    lines.append("## 8. 최신 주차 화면 분류 결과 (카테고리별 상위 20)")
    lines.append("")
    for key, rep in cats.items():
        lv = rep["latest_edition_view"]
        lines.append(
            f"- {rep['category']['name']} (week_start {lv['week_start']}, methodology {lv['methodology_version']}): "
            f"SIGNAL {lv['label_counts'].get('SIGNAL', 0)} / NOISE {lv['label_counts'].get('NOISE', 0)} / "
            f"표본 부족 {lv['label_counts'].get('INSUFFICIENT_SAMPLE', 0)}"
        )
    lines.append("")

    lines.append("## 9. 한계·해석")
    lines.append("")
    for item in report["limitations"]:
        lines.append(f"- {item}")
    lines.append("")
    lines.append("## 10. 재현 명령 (오프라인, 네트워크·API 키 불필요)")
    lines.append("")
    lines.append("```bash")
    lines.append('python3 -m unittest discover -s shiftguard_core -p "test_*.py" -v')
    lines.append("python3 -m shiftguard_core.backtest --runs 5")
    lines.append("```")
    lines.append("")
    lines.append("---")
    lines.append("")
    lines.append("출처: GenRank.com")
    lines.append("")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="GenRank ShiftGuard offline backtest")
    parser.add_argument("--runs", type=int, default=5, help="repetitions for timing (default 5)")
    parser.add_argument("--cache-dir", default=str(DEFAULT_CACHE_DIR))
    parser.add_argument("--snapshot-dir", default=str(DEFAULT_SNAPSHOT_DIR))
    parser.add_argument("--out-dir", default=str(DATA_DIR))
    args = parser.parse_args(argv)

    report = run_backtest(Path(args.cache_dir), Path(args.snapshot_dir), runs=args.runs)
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    report_path = out_dir / "backtest_report.json"
    summary_path = out_dir / "backtest_summary.md"
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    summary_path.write_text(render_summary(report), encoding="utf-8")
    print(f"wrote {report_path}")
    print(f"wrote {summary_path}")
    m = report["metrics"]
    print("baseline FAR:", m["baseline_delta2"]["false_alarm_rate"])
    print("combined_default FAR:", m["combined_default"]["false_alarm_rate"],
          "fired:", m["combined_default"]["signals_fired"])
    print("cache warm:", report["cache"]["warm_run"]["stats"]["hit_rate"])
    print("timing median s:", report["timing"]["median_seconds"])

    multi = run_multi_backtest(Path(args.cache_dir), Path(args.snapshot_dir), runs=args.runs)
    multi_report_path = out_dir / "multi_category_backtest_report.json"
    multi_summary_path = out_dir / "multi_category_backtest_summary.md"
    multi_report_path.write_text(json.dumps(multi, ensure_ascii=False, indent=2), encoding="utf-8")
    multi_summary_path.write_text(render_multi_summary(multi), encoding="utf-8")
    print(f"wrote {multi_report_path}")
    print(f"wrote {multi_summary_path}")
    print("multi categories:", [m0["key"] for m0 in multi["categories_meta"]])
    for key, rep in multi["categories"].items():
        print(
            f"  {key}: baseline FAR {rep['metrics']['baseline_delta2']['false_alarm_rate']} "
            f"-> combined_default FAR {rep['metrics']['combined_default']['false_alarm_rate']} "
            f"fired {rep['metrics']['combined_default']['signals_fired']}"
        )
    pm = multi["pooled"]["metrics"]
    print(
        "  pooled: baseline FAR", pm["baseline_delta2"]["false_alarm_rate"],
        "-> combined_default FAR", pm["combined_default"]["false_alarm_rate"],
        "fired", pm["combined_default"]["signals_fired"],
    )
    print("pooled timing median s:", multi["pooled"]["timing"]["median_seconds"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
