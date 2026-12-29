#!/usr/bin/env python3
"""Build the static GitHub Pages report for GenRank ShiftGuard.

Reads only bundled, real measurement artifacts:
  - data/multi_category_backtest_report.json
  - data/snapshots/*history*.json  (public GenRank.com API v2 snapshots)

Writes:
  - docs/index.html   (fully pre-rendered so search engines read every table)
  - docs/data.json    (same numbers for the small progressive-enhancement script)

No network access, no API key, no personal data. Standard library only.

Usage:
    python3 tools/build_docs.py
"""
from __future__ import annotations

import glob
import html
import json
import shutil
from datetime import date, timedelta
from pathlib import Path
from urllib.parse import quote

ROOT = Path(__file__).resolve().parent.parent
REPORT_PATH = ROOT / "data" / "multi_category_backtest_report.json"
SNAPSHOT_DIR = ROOT / "data" / "snapshots"
DOCS_DIR = ROOT / "docs"

SITE_URL = "https://tsnano99-source.github.io/genrank-shiftguard/"
REPO_URL = "https://github.com/tsnano99-source/genrank-shiftguard"
API_DOCS_URL = "https://www.genrank.com/api/v2/docs.md"
GENRANK_URL = "https://www.genrank.com/"
GENRANK_KO_URL = "https://www.genrank.com/ko-kr"
GENRANK_METHODOLOGY_URL = "https://www.genrank.com/ko-kr/methodology"
GENRANK_CONTEST_URL = "https://www.genrank.com/ko-kr/contest"
YOUTUBE_URL = "https://youtu.be/oQ_Dy5mR1Jw"
OG_IMAGE_URL = SITE_URL + "og-image.png"
OG_IMAGE_ALT = (
    "GenRank ShiftGuard — GenRank.com AI 추천 순위 주간 변동 판별 리포트. "
    "통합 오경보율 23.1%에서 16.7%로, SIGNAL 334건에서 27건으로."
)
DISCLAIMER = "GenRank 순위는 AI 추천 언급 기준이며 제품 품질·매출 순위가 아닙니다."
ATTRIBUTION = "출처: GenRank.com"

FAVICON_SVG = (
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">'
    '<rect width="64" height="64" rx="6" fill="#18212b"/>'
    '<polyline points="10,44 22,30 32,36 42,18 54,24" fill="none" stroke="#e7f3ec" '
    'stroke-width="5" stroke-linecap="round" stroke-linejoin="round"/>'
    '</svg>\n'
)

CATEGORY_ORDER = ["services-health-dental", "software-ecommerce-shopping"]
SCOPE_ORDER = CATEGORY_ORDER + ["pooled"]
BRAND_DIR = "b"
CATEGORY_DIR = "c"


def brand_href(slug: str) -> str:
    """Relative URL (from the main report) of a brand's own static page."""
    return "./" + BRAND_DIR + "/" + quote(str(slug), safe="") + "/"


def brand_href_from_category(slug: str) -> str:
    return "../../" + BRAND_DIR + "/" + quote(str(slug), safe="") + "/"


def category_href(category_key: str) -> str:
    return "./" + CATEGORY_DIR + "/" + quote(str(category_key), safe="") + "/"


def category_href_from_brand(category_key: str) -> str:
    return "../../" + CATEGORY_DIR + "/" + quote(str(category_key), safe="") + "/"


def next_week_start(week_start: str) -> str:
    try:
        return (date.fromisoformat(week_start) + timedelta(days=7)).isoformat()
    except ValueError:
        return ""


VARIANTS = [
    ("baseline_delta2", "기저선: |Δrank| ≥ 2", "기준선"),
    ("mad_only", "절제: MAD Robust Z만", "MAD만"),
    ("wilson_only_strict", "절제: Wilson CI만(엄격)", "Wilson만(엄격)"),
    ("combined_default", "제안: Wilson + MAD (기본, abstain)", "Wilson+MAD 기본"),
    ("combined_strict", "제안: Wilson + MAD (엄격)", "Wilson+MAD 엄격"),
]
DEFAULT_VARIANT = "combined_default"

RULES = {
    "baseline_delta2": "|Δrank| ≥ 2이면 무조건 경보합니다. 통계 검정 없음.",
    "mad_only": "이력이 4주 미만이면 표본 부족. MAD=0이고 현재값이 중앙값과 다르면 zero_mad_shift로 이상 표시. |Z| < 3.5면 NOISE, |Z| ≥ 3.5면 SIGNAL.",
    "wilson_only_strict": "브랜드와 경쟁 브랜드의 Wilson 95% 구간이 모두 있고 겹치지 않으면 SIGNAL, 겹치면 NOISE, 어느 한쪽 구간이 없으면 표본 부족.",
    "combined_default": "① |Δrank| < 2 → NOISE ② 이력 4주 미만 → 표본 부족 ③ |Z| < 3.5 → NOISE ④ Wilson 구간이 겹치면 NOISE ⑤ Wilson 구간이 없으면 게이트를 보류(abstain)하고 SIGNAL로 발화.",
    "combined_strict": "기본 정책과 같지만 Wilson 구간이 없으면 SIGNAL 대신 표본 부족으로 둡니다.",
}

REASON_TEXT = {
    "delta_below_baseline_threshold": "변동 < 2 (기저선 미달)",
    "robust_z_below_threshold:3.5": "|Z| < 3.5",
    "wilson_ci_overlap": "Wilson 구간 중첩",
    "previous_rank_missing": "직전 주차 순위 없음",
    "robust_z_outlier": "|Z| ≥ 3.5 (MAD 이상)",
    "wilson_interval_unavailable_abstained": "Wilson 구간 없음 → 게이트 보류(abstain) 발화",
}

LABEL_TEXT = {
    "SIGNAL": "SIGNAL",
    "NOISE": "NOISE",
    "INSUFFICIENT_SAMPLE": "표본 부족",
}

LABEL_CLASS = {
    "SIGNAL": "badge badge-signal",
    "NOISE": "badge badge-noise",
    "INSUFFICIENT_SAMPLE": "badge badge-insufficient",
}

OUTCOME_TEXT = {"persisted": "지속", "reversed": "되돌림", None: "라벨 없음"}
BREAK_TEXT = {
    "methodology_version_missing": "버전 미선언",
    "major_methodology_change:4->7": "주 버전 변경 4.3→7.0",
}
DECISION_TEXT = {
    "blocked_by_wilson_overlap": "구간 중첩으로 차단",
    "confirmed_disjoint": "구간 분리로 확인",
    "abstained_missing_interval": "구간 없음 → 보류 발화",
}


def e(value) -> str:
    return html.escape(str(value), quote=True)


def pct(x, digits=1) -> str:
    return "—" if x is None else f"{x * 100:.{digits}f}%"


def signed_pct(x, digits=1) -> str:
    return "—" if x is None else f"{x * 100:+.{digits}f}%"


def num(x, digits=4) -> str:
    if x is None:
        return "—"
    s = f"{x:.{digits}f}".rstrip("0").rstrip(".")
    return s if s not in ("", "-0") else "0"


def rate_stat(obj) -> str:
    if not obj:
        return "—"
    rate, count, total, ci = obj.get("rate"), obj.get("count"), obj.get("total"), obj.get("ci95")
    if rate is None:
        return "—"
    return f"{rate * 100:.1f}% ({count}/{total}, 95% CI {ci[0] * 100:.1f}–{ci[1] * 100:.1f}%)"


def rate_short(obj) -> str:
    if not obj or obj.get("rate") is None:
        return "—"
    ci = obj["ci95"]
    return f"{obj['rate'] * 100:.1f}% ({ci[0] * 100:.1f}–{ci[1] * 100:.1f}%)"


def delta_text(delta) -> str:
    if delta is None:
        return "—"
    if delta == 0:
        return "0"
    return f"{delta:+d}"


def wilson_text(w) -> str:
    if not w:
        return "—"
    return f"{w['lower'] * 100:.1f}–{w['upper'] * 100:.1f}% ({w['k']}/{w['n']}, {w['point'] * 100:.1f}%)"


def sep_text(v) -> str:
    if v is True:
        return "분리"
    if v is False:
        return "중첩"
    return "—"


def z_text(item) -> str:
    z, st = item.get("robust_z"), item.get("robust_status")
    if z is not None:
        return f"{z:.3f}".rstrip("0").rstrip(".") if "." in f"{z:.3f}" else f"{z:.3f}"
    if st == "zero_mad_shift":
        return "zero MAD 이탈"
    if st == "zero_mad_stable":
        return "zero MAD 안정"
    if st == "insufficient_sample":
        return "표본 부족(<4주)"
    return "—"


def item_search_text(item) -> str:
    return f"{item['name']} {item.get('slug', '')}".lower()


def item_display(item) -> dict:
    prev = item.get("previous_rank")
    return {
        "score": num(item.get("score"), 4),
        "prev_cur": f"{prev if prev is not None else '—'} → {item['rank']}",
        "delta": delta_text(item.get("delta_rank")),
        "z": z_text(item),
        "wilson": wilson_text(item.get("wilson_self")),
        "sep": sep_text(item.get("wilson_separated")),
        "label": LABEL_TEXT.get(item["label"], item["label"]),
        "reasons": "; ".join(REASON_TEXT.get(r, r) for r in item.get("reasons", [])),
    }


def variant_display(m: dict) -> dict:
    fa = m.get("false_alarm_rate")
    return {
        "signals": str(m["signals_fired"]),
        "labeled_signals": str(m["labeled_signals_fired"]),
        "reversed": str(m["fired_reversed"]),
        "false_alarm_rate": rate_stat(fa),
        "precision": rate_stat(m.get("precision")),
        "recall": rate_stat(m.get("recall")),
        "fa_reduction_relative": signed_pct(m.get("false_alarm_reduction_relative")),
        "fa_reduction_count": pct(m.get("false_alarm_reduction_count")),
        "alarm_reduction": pct(m.get("alarm_reduction_rate")),
        "insufficient_sample": str(m.get("insufficient_sample", 0)),
        "alarms_total": str(m.get("alarms_total", 0)),
        "fa_rate": fa.get("rate") if fa else None,
        "fa_lo": fa["ci95"][0] if fa and fa.get("rate") is not None else None,
        "fa_hi": fa["ci95"][1] if fa and fa.get("rate") is not None else None,
        "fa_count_total": f"{fa['count']}/{fa['total']}" if fa and fa.get("rate") is not None else "—",
        "confusion": m.get("confusion", {}),
    }


def load_history_snapshots() -> dict:
    out = {}
    for path in sorted(glob.glob(str(SNAPSHOT_DIR / "*history*.json"))):
        with open(path, encoding="utf-8") as f:
            snap = json.load(f)
        data = snap.get("data", {})
        key = data.get("category", {}).get("key")
        if not key:
            continue
        weeks = [w["week_start"] for w in data.get("weeks", [])]
        id_to_slug = {ent["id"]: ent["slug"] for ent in data.get("entities", [])}
        series: dict[str, dict[str, int]] = {}
        for pt in data.get("points", []):
            slug = id_to_slug.get(pt.get("entity_id"))
            if slug is None or pt.get("rank") is None:
                continue
            series.setdefault(slug, {})[pt["week_start"]] = pt["rank"]
        out[key] = {"weeks": weeks, "series": series}
    return out


def sparkline_html(weeks, ranks: dict) -> str:
    w, h, pad = 104, 28, 4
    vals = [ranks.get(wk) for wk in weeks]
    present = [(i, v) for i, v in enumerate(vals) if v is not None]
    if not present:
        return '<span class="muted">이력 없음</span>'
    vmin = min(v for _, v in present)
    vmax = max(v for _, v in present)
    span = max(vmax - vmin, 1)
    denom = max(len(weeks) - 1, 1)

    def x(i):
        return pad + i * (w - 2 * pad) / denom

    def y(v):
        return pad + (v - vmin) / span * (h - 2 * pad)

    pts = " ".join(f"{x(i):.1f},{y(v):.1f}" for i, v in present)
    li, lv = present[-1]
    title = "11주 순위(괄호는 순위, 위가 상위): " + " · ".join(
        f"{wk[5:]} {v if v is not None else '—'}" for wk, v in zip(weeks, vals)
    )
    return (
        f'<svg class="spark" width="{w}" height="{h}" viewBox="0 0 {w} {h}" role="img" '
        f'aria-label="11주 순위 추이"><title>{e(title)}</title>'
        f'<line x1="{pad}" y1="{h - pad}" x2="{w - pad}" y2="{h - pad}" stroke="#e2e6ea" stroke-width="1"/>'
        f'<polyline points="{pts}" fill="none" stroke="#475569" stroke-width="1.5" '
        f'stroke-linejoin="round" stroke-linecap="round"/>'
        f'<circle cx="{x(li):.1f}" cy="{y(lv):.1f}" r="2.4" fill="#14532d"/></svg>'
    )


def variants_table_rows(metrics: dict) -> str:
    rows = []
    for key, label, _short in VARIANTS:
        m = metrics[key]
        d = variant_display(m)
        selected = " is-selected" if key == DEFAULT_VARIANT else ""
        rows.append(
            f'<tr data-variant="{key}" class="variant-row{selected}" tabindex="0">'
            f'<th scope="row">{e(label)}</th>'
            f'<td class="num">{e(d["signals"])}</td>'
            f'<td class="num">{e(d["labeled_signals"])}</td>'
            f'<td class="num">{e(d["reversed"])}</td>'
            f'<td class="num">{e(d["false_alarm_rate"])}</td>'
            f'<td class="num">{e(d["precision"])}</td>'
            f'<td class="num">{e(d["recall"])}</td>'
            f'<td class="num">{e(d["fa_reduction_relative"])}</td>'
            f'<td class="num">{e(d["fa_reduction_count"])}</td>'
            f'<td class="num">{e(d["alarm_reduction"])}</td>'
            f"</tr>"
        )
    return "\n".join(rows)


def variant_detail_html(scope_name: str, variant_key: str, metrics: dict) -> str:
    m = metrics[variant_key]
    d = variant_display(m)
    label = dict((k, lab) for k, lab, _ in VARIANTS)[variant_key]
    conf = m.get("confusion", {})
    if d["fa_rate"] is None:
        bar = '<p class="muted">라벨 보유 SIGNAL이 없어 오경보율을 계산하지 않습니다 (—).</p>'
    else:
        left = max(0.0, min(100.0, d["fa_lo"] * 100))
        right = max(0.0, min(100.0, d["fa_hi"] * 100))
        dot = max(0.0, min(100.0, d["fa_rate"] * 100))
        bar = (
            '<div class="ci-chart" role="img" '
            f'aria-label="오경보율 {pct(d["fa_rate"])}, 95% CI {pct(d["fa_lo"])}–{pct(d["fa_hi"])}">'
            '<div class="ci-track">'
            f'<div class="ci-range" style="left:{left:.1f}%;width:{max(right - left, 0.6):.1f}%"></div>'
            f'<div class="ci-dot" style="left:{dot:.1f}%"></div>'
            "</div>"
            '<div class="ci-axis"><span>0%</span><span>25%</span><span>50%</span><span>75%</span><span>100%</span></div>'
            "</div>"
        )
    return (
        f'<h3>선택한 방법 상세 — {e(scope_name)} · {e(label)}</h3>'
        '<dl class="detail-grid">'
        f'<div><dt>경보(SIGNAL)</dt><dd class="num">{e(d["signals"])} / {e(d["alarms_total"])}</dd></div>'
        f'<div><dt>표본 부족</dt><dd class="num">{e(d["insufficient_sample"])}</dd></div>'
        f'<div><dt>라벨 보유 SIGNAL</dt><dd class="num">{e(d["labeled_signals"])}</dd></div>'
        f'<div><dt>오경보율 (되돌림)</dt><dd class="num">{e(d["false_alarm_rate"])}</dd></div>'
        f'<div><dt>정밀도</dt><dd class="num">{e(d["precision"])}</dd></div>'
        f'<div><dt>재현율</dt><dd class="num">{e(d["recall"])}</dd></div>'
        f'<div><dt>혼동행렬 TP / FP / FN / TN</dt><dd class="num">'
        f'{conf.get("tp", "—")} / {conf.get("fp", "—")} / {conf.get("fn", "—")} / {conf.get("tn", "—")}</dd></div>'
        f'<div><dt>오경보 감소율 (비율 기준)</dt><dd class="num">{e(d["fa_reduction_relative"])}</dd></div>'
        "</dl>"
        f'<p class="rule"><strong>규칙:</strong> {e(RULES[variant_key])}</p>'
        f'<h4>오경보율과 95% Wilson 신뢰구간 ({e(d["fa_count_total"])})</h4>'
        f"{bar}"
    )


def brand_rows_html(items: list, weeks: list, series: dict) -> str:
    rows = []
    for it in items:
        d = item_display(it)
        label = it["label"]
        ranks = series.get(it.get("slug", ""), {})
        rows.append(
            f'<tr data-label="{e(label)}" data-search="{e(item_search_text(it))}">'
            f'<td class="num">{it["rank"]}</td>'
            f'<td class="spark-cell">{sparkline_html(weeks, ranks)}</td>'
            f'<td><a href="{e(it["public_url"])}" target="_blank" rel="noopener">{e(it["name"])}</a> '
            f'<a class="row-link" href="{e(brand_href(it.get("slug", "")))}">11주 리포트</a></td>'
            f'<td class="num">{e(d["prev_cur"])}</td>'
            f'<td class="num">{e(d["delta"])}</td>'
            f'<td class="num">{e(d["score"])}</td>'
            f'<td class="num">{e(d["z"])}</td>'
            f'<td class="num">{e(d["wilson"])}</td>'
            f'<td class="num">{e(d["sep"])}</td>'
            f'<td><span class="{LABEL_CLASS.get(label, "badge")}">{e(d["label"])}</span></td>'
            f'<td class="reason">{e(d["reasons"])}</td>'
            f"</tr>"
        )
    rows.append('<tr class="empty-row" hidden><td colspan="11">조건에 맞는 브랜드가 없습니다.</td></tr>')
    return "\n".join(rows)


def build_data_out(d: dict, history: dict) -> dict:
    cats_out = {}
    for ck in CATEGORY_ORDER:
        c = d["categories"][ck]
        weeks = history.get(ck, {}).get("weeks", [])
        series = history.get(ck, {}).get("series", {})
        items_out = []
        for it in c["latest_edition_view"]["items"]:
            item = {
                "rank": it["rank"],
                "previous_rank": it["previous_rank"],
                "name": it["name"],
                "slug": it["slug"],
                "score": it["score"],
                "delta_rank": it["delta_rank"],
                "label": it["label"],
                "robust_z": it["robust_z"],
                "robust_status": it["robust_status"],
                "wilson_self": it["wilson_self"],
                "wilson_separated": it["wilson_separated"],
                "reasons": it["reasons"],
                "public_url": it["public_url"],
                "d": item_display(it),
                "series": [
                    {"week_start": wk, "rank": series.get(it["slug"], {}).get(wk)}
                    for wk in weeks
                ],
            }
            items_out.append(item)
        cats_out[ck] = {
            "key": ck,
            "name": c["category"]["name"],
            "name_en": c["category"]["name_en"],
            "language": c["category"]["language"],
            "public_url": c["category"]["public_url"],
            "week_start": c["week_start"],
            "previous_week": c["previous_week"],
            "methodology_version": c["methodology_version"],
            "weeks_kept": len(c["coverage"].get("weeks", [])),
            "total_ranked_brands": c["category"]["total_ranked_brands"],
            "weeks": weeks,
            "coverage": c["coverage"],
            "matrix": c["matrix"],
            "metrics": c["metrics"],
            "variant_display": {k: variant_display(c["metrics"][k]) for k, _, _ in VARIANTS},
            "wilson_summary": {
                k: v for k, v in c["wilson_gate_analysis"].items() if k != "details"
            },
            "wilson_details": c["wilson_gate_analysis"]["details"],
            "transitions": c["transitions"],
            "spearman_by_transition": c["spearman_by_transition"],
            "latest_edition_view": {
                "week_start": c["latest_edition_view"]["week_start"],
                "previous_week": c["latest_edition_view"]["previous_week"],
                "methodology_version": c["latest_edition_view"]["methodology_version"],
                "rows": c["latest_edition_view"]["rows"],
                "label_counts": c["latest_edition_view"]["label_counts"],
                "items": items_out,
            },
            "timing": c["timing"],
            "provenance": c["provenance"],
            "limitations": c["limitations"],
        }

    pooled = d["pooled"]
    pooled_out = {
        "key": "pooled",
        "name": "통합(Pooled)",
        "name_en": "Pooled (2 categories)",
        "coverage": pooled["coverage"],
        "metrics": pooled["metrics"],
        "variant_display": {k: variant_display(pooled["metrics"][k]) for k, _, _ in VARIANTS},
        "wilson_summary": {
            k: v for k, v in pooled["wilson_gate_analysis"].items() if k != "details"
        },
        "wilson_details": pooled["wilson_gate_analysis"]["details"],
        "spearman": pooled["spearman"],
        "timing": pooled["timing"],
        "limitations": d["limitations"],
        "provenance": pooled["provenance"],
    }

    return {
        "meta": {
            "site_url": SITE_URL,
            "repo_url": REPO_URL,
            "generated_at": d["generated_at"],
            "source": d["source"],
            "source_attribution": d["source_attribution"],
            "disclaimer": DISCLAIMER,
            "week_start": d["categories_meta"][0]["week_start"],
            "previous_week": d["categories_meta"][0]["previous_week"],
            "methodology_version": d["categories_meta"][0]["methodology_version"],
            "config": d["config"],
            "scope_order": SCOPE_ORDER,
            "variants": [{"key": k, "label": lab, "short": s} for k, lab, s in VARIANTS],
            "rules": RULES,
            "label_text": LABEL_TEXT,
            "reason_text": REASON_TEXT,
            "outcome_text": {"persisted": "지속", "reversed": "되돌림", "none": "라벨 없음"},
            "decision_text": DECISION_TEXT,
        },
        "categories": cats_out,
        "pooled": pooled_out,
        "categories_meta": d["categories_meta"],
        "api_calls_observed": d["api_calls_observed"],
    }


def subpage_head(title: str, description: str, canonical: str, jsonld: dict) -> str:
    jsonld_text = json.dumps(jsonld, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    return f"""<!DOCTYPE html>
<html lang="ko">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{e(title)}</title>
<meta name="description" content="{e(description)}">
<meta name="robots" content="index,follow">
<meta name="theme-color" content="#fbfbf9">
<link rel="canonical" href="{e(canonical)}">
<link rel="icon" href="../../favicon.svg" type="image/svg+xml">
<meta property="og:type" content="website">
<meta property="og:site_name" content="GenRank ShiftGuard">
<meta property="og:locale" content="ko_KR">
<meta property="og:title" content="{e(title)}">
<meta property="og:description" content="{e(description)}">
<meta property="og:url" content="{e(canonical)}">
<meta property="og:image" content="{e(OG_IMAGE_URL)}">
<meta property="og:image:width" content="1200">
<meta property="og:image:height" content="630">
<meta property="og:image:alt" content="{e(OG_IMAGE_ALT)}">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="{e(title)}">
<meta name="twitter:description" content="{e(description)}">
<meta name="twitter:image" content="{e(OG_IMAGE_URL)}">
<link rel="stylesheet" href="../../styles.css">
<script type="application/ld+json">{jsonld_text}</script>
</head>"""


def subpage_footer(generated_at: str, week_start: str, method_version: str) -> str:
    return f"""<footer class="site-footer">
  <div class="wrap">
    <p><strong>출처: GenRank.com</strong> · {e(DISCLAIMER)}</p>
    <p>측정 주차 {e(week_start)} · methodology_version {e(method_version)} · 정적 생성 {e(generated_at)} · <a href="../../">전체 리포트</a> · <a href="{e(GENRANK_KO_URL)}" target="_blank" rel="noopener">GenRank.com</a></p>
    <p>이 페이지는 공개 스냅샷만으로 오프라인 생성되었으며 API 키·비밀값·개인정보를 포함하지 않습니다.</p>
  </div>
</footer>
</body>
</html>
"""


def build_this_week_html(d: dict, week_start: str, previous_week: str, method_version: str) -> str:
    """First-screen 'what to check this week' block built only from the real latest edition."""
    rows = []
    memo_lines = [
        f"[GenRank ShiftGuard 주간 점검 메모 — 측정 주 {week_start} (methodology {method_version})]",
        "출처: GenRank.com 공개 API v2 (한국어 지수)",
    ]
    for ck in CATEGORY_ORDER:
        c = d["categories"][ck]
        lv = c["latest_edition_view"]
        counts = lv["label_counts"]
        cat_name = c["category"]["name"]
        cat_url = c["category"]["public_url"]
        signals = [it for it in lv["items"] if it["label"] == "SIGNAL"]
        if signals:
            parts = []
            acts = []
            for it in signals:
                z = it.get("robust_z")
                if z is not None:
                    zbit = f"Robust Z {z:.3f}"
                elif it.get("robust_status") == "zero_mad_shift":
                    zbit = "MAD=0 이탈(zero_mad_shift)"
                else:
                    zbit = f"robust_status {it.get('robust_status')}"
                w = it.get("wilson_self")
                wbit = f"자기 Wilson 95% CI {wilson_text(w)}" if w else "자기 Wilson 구간 없음"
                sep = it.get("wilson_separated")
                sepbit = "분리 확인" if sep is True else ("구간 중첩" if sep is False else "비교 구간 없음 → abstain 발화")
                move = f'직전 {it["previous_rank"]}위→{it["rank"]}위, Δ{it["delta_rank"]:+d}' if it.get("previous_rank") is not None else f'신규 {it["rank"]}위'
                parts.append(
                    f'<a href="{e(it["public_url"])}" target="_blank" rel="noopener">{e(it["name"])}</a> '
                    f'{it["rank"]}위 ({move})'
                )
                acts.append(
                    f'<a class="link-btn is-primary" href="{e(it["public_url"])}" target="_blank" rel="noopener">GenRank.com에서 {e(it["name"])} 보기</a> '
                    f'<a class="link-btn" href="{e(brand_href(it["slug"]))}">11주 리포트</a> '
                    f'<a class="link-btn" href="{e(category_href(ck))}">{e(cat_name)} 카테고리</a>'
                )
                memo_lines.append(
                    f"- {cat_name}: SIGNAL {len(signals)} — {it['name']} {it['rank']}위 (직전 {it.get('previous_rank')} → {it['rank']}, Δ{it['delta_rank']:+d}; {zbit}; {wbit}; {sepbit})"
                )
                memo_lines.append(f"  GenRank.com 원본: {it['public_url']}")
            verdict = f'SIGNAL {counts.get("SIGNAL", 0)}건 — ' + " · ".join(parts)
            action_cell = " ".join(acts)
        else:
            verdict = (
                f'SIGNAL 0건 · NOISE {counts.get("NOISE", 0)} · 표본 부족 {counts.get("INSUFFICIENT_SAMPLE", 0)} '
                '— 모두 <code>|Δrank| &lt; 2</code> 또는 <code>|Z| &lt; 3.5</code>로 이번 주 대응 불필요'
            )
            action_cell = (
                f'<a class="link-btn" href="{e(category_href(ck))}">{e(cat_name)} 카테고리 리포트</a> '
                f'<a class="link-btn" href="{e(cat_url)}" target="_blank" rel="noopener">GenRank.com 원본 페이지</a>'
            )
            memo_lines.append(
                f"- {cat_name}: SIGNAL 0 · NOISE {counts.get('NOISE', 0)} · 표본 부족 {counts.get('INSUFFICIENT_SAMPLE', 0)} — 이번 주 대응 불필요"
            )
        rows.append(
            f'<tr><th scope="row">{e(cat_name)}<br><code>{e(ck)}</code></th>'
            f'<td>{verdict}</td><td>{action_cell}</td></tr>'
        )
    base = d["pooled"]["metrics"]["baseline_delta2"]
    prop = d["pooled"]["metrics"]["combined_default"]
    memo_lines.append(
        f"- 통합 백테스트(2개 카테고리·11주): 오경보율 {pct(base['false_alarm_rate']['rate'])} → {pct(prop['false_alarm_rate']['rate'])} "
        f"({prop['false_alarm_rate']['count']}/{prop['false_alarm_rate']['total']}), 정밀도 {pct(prop['precision']['rate'])}, "
        f"재현율 {pct(prop['recall']['rate'])} ({prop['recall']['count']}/{prop['recall']['total']}) — 목표(≥40% 감소) 미달 포함"
    )
    memo_lines.append(f"- 리포트: {SITE_URL}")
    memo = "\n".join(memo_lines)
    nxt = next_week_start(week_start)
    return f"""  <section id="this-week" aria-labelledby="h-this-week">
    <h2 id="h-this-week">이번 주(측정 주 {e(week_start)}) 바로 확인</h2>
    <p><strong>쓰는 순간:</strong> 매주 월요일 오전, GenRank.com 주간 측정이 새로 갱신된 직후 쇼핑 앱·오픈마켓 또는 치과 카테고리 담당 마케터가 이 페이지를 열어 이번 주에 크게 움직인 브랜드와 통계 근거(Robust Z, Wilson 95% CI)를 확인하고, GenRank.com의 브랜드 페이지에서 AI 답변 언급률을 점검합니다. 단순 규칙 <code>|Δrank| ≥ 2</code>가 내던 경보를 통계로 걸러 대응할 신호만 남깁니다.</p>
    <div class="table-wrap">
      <table class="action-table">
        <thead>
          <tr><th scope="col">카테고리</th><th scope="col">이번 주 판정 (기본 정책: Wilson + MAD, abstain)</th><th scope="col">바로 할 일</th></tr>
        </thead>
        <tbody>
          {''.join(rows)}
        </tbody>
      </table>
    </div>
    <details class="memo">
      <summary>이번 주 점검 메모 — 복사해서 팀에 공유하기</summary>
      <pre id="weekly-memo" class="memo-text">{e(memo)}</pre>
      <button type="button" class="link-btn" data-copy-target="weekly-memo">메모 복사</button>
      <span class="copy-status" id="copy-status" role="status" aria-live="polite"></span>
    </details>
    <p class="table-note">다음 측정 주: {e(nxt)}(일) 예정. 새 측정 주가 나오면 이 리포트와 브랜드·카테고리 페이지가 주간 자동 갱신(<code>tools/weekly-refresh.workflow.yml</code>)으로 다시 생성됩니다. 측정 주차 {e(week_start)}, methodology_version {e(method_version)}, <strong>출처: GenRank.com</strong>.</p>
  </section>
"""


def build_brand_page_html(d: dict, ck: str, item: dict, weeks: list, series: dict, generated_at: str) -> str:
    c = d["categories"][ck]
    lv = c["latest_edition_view"]
    week_start = lv["week_start"]
    prev_week = lv["previous_week"]
    method_version = lv["methodology_version"]
    cat_name = c["category"]["name"]
    slug = item["slug"]
    name = item["name"]
    disp = item_display(item)
    rank = item["rank"]
    prev = item.get("previous_rank")
    delta = item.get("delta_rank")
    if prev is not None:
        move = f"직전 {prev}위 → {rank}위 (Δ{delta_text(delta)})"
        lead_move = f"직전 주차({prev_week}) {prev}위에서 {rank}위로 변동(Δ{delta_text(delta)})했습니다"
    else:
        move = f"신규 {rank}위 (직전 주차 순위 없음)"
        lead_move = f"직전 주차 순위 없이 {rank}위로 새로 진입했습니다"
    canonical = SITE_URL + BRAND_DIR + "/" + quote(slug, safe="") + "/"
    title = f"{name} — GenRank.com AI 추천 순위 {rank}위 · 판정 {disp['label']} ({cat_name}, {week_start}) | GenRank ShiftGuard"
    description = (
        f"{name}({cat_name}) GenRank.com AI 추천 순위 {week_start} 측정 주차 {rank}위, {move}. "
        f"판정 {disp['label']} — {disp['reasons']}. Robust Z {disp['z']}, Wilson 95% CI {disp['wilson']}. "
        f"측정 주차 {week_start}, methodology {method_version}. 출처: GenRank.com"
    )
    ranks = series.get(slug, {})
    week_rows = "".join(
        f'<tr><th scope="row">{e(wk)}</th><td class="num">{ranks.get(wk) if ranks.get(wk) is not None else "—"}</td></tr>'
        for wk in weeks
    )
    sibling_rows = []
    for other in lv["items"]:
        other_disp = item_display(other)
        badge = f'<span class="{LABEL_CLASS.get(other["label"], "badge")}">{e(other_disp["label"])}</span>'
        if other["slug"] == slug:
            label_cell = f'{other["rank"]}위 {e(other["name"])} <span class="muted">(이 브랜드)</span>'
            row_style = ' class="is-current"'
        else:
            label_cell = f'{other["rank"]}위 <a href="{e(brand_href_from_category(other["slug"]))}">{e(other["name"])}</a>'
            row_style = ""
        sibling_rows.append(
            f'<tr{row_style}><th scope="row">{label_cell}</th><td>{badge}</td>'
            f'<td class="num">{e(other_disp["prev_cur"])}</td><td class="num">{e(other_disp["delta"])}</td>'
            f'<td class="num">{e(other_disp["z"])}</td><td class="num">{e(other_disp["wilson"])}</td></tr>'
        )
    jsonld = {
        "@context": "https://schema.org",
        "@type": "WebPage",
        "url": canonical,
        "name": title,
        "description": description,
        "inLanguage": "ko-KR",
        "dateModified": generated_at,
        "about": {"@type": "Thing", "name": f"{name} — GenRank.com {cat_name}", "sameAs": item["public_url"]},
        "license": "https://opensource.org/licenses/MIT",
        "citation": [item["public_url"], c["category"]["public_url"], GENRANK_METHODOLOGY_URL],
    }
    head = subpage_head(title, description, canonical, jsonld)
    return f"""{head}
<body>
<header class="site-header">
  <div class="wrap header-inner">
    <div class="brand">
      <a class="brand-name" href="../../" style="border-bottom:none">GenRank ShiftGuard</a>
      <span class="brand-sub">브랜드별 주간 순위 변동 리포트</span>
    </div>
    <nav class="site-nav" aria-label="이동">
      <a href="../../">전체 리포트</a>
      <a href="{e(category_href_from_brand(ck))}">{e(cat_name)} 카테고리</a>
      <a href="{e(item["public_url"])}" target="_blank" rel="noopener">GenRank.com 원본</a>
    </nav>
  </div>
</header>
<main id="main" class="wrap">
  <section class="hero" aria-labelledby="page-title">
    <p class="eyebrow">GenRank.com 공개 API v2 · {e(cat_name)} · 측정 주차 {e(week_start)} · methodology {e(method_version)}</p>
    <h1 id="page-title">{e(name)} — GenRank.com AI 추천 순위 {rank}위 · {e(disp["label"])}</h1>
    <p class="lead">{e(cat_name)} 카테고리에서 <strong>{e(name)}</strong>은(는) {e(week_start)} 측정 주차에 <strong>{rank}위</strong>이며 {lead_move}. 통계 판정은 <strong>{e(disp["label"])}</strong> — {e(disp["reasons"])}. 판정 규칙은 Wilson 95% 신뢰구간 + MAD Robust Z-score(기본 정책, 구간 없으면 abstain)입니다. 출처: GenRank.com.</p>
    <dl class="meta-grid">
      <div><dt>측정 주차 (week_start)</dt><dd><strong>{e(week_start)}</strong> (직전 {e(prev_week)})</dd></div>
      <div><dt>순위 (직전 → 현재)</dt><dd><strong>{e(disp["prev_cur"])}</strong></dd></div>
      <div><dt>Δrank</dt><dd>{e(disp["delta"])}</dd></div>
      <div><dt>점수</dt><dd>{e(disp["score"])}</dd></div>
      <div><dt>판정</dt><dd><span class="{LABEL_CLASS.get(item["label"], "badge")}">{e(disp["label"])}</span></dd></div>
      <div><dt>데이터 출처</dt><dd><strong>출처: GenRank.com</strong></dd></div>
    </dl>
    <p class="disclaimer">{e(DISCLAIMER)} · <strong>{e(ATTRIBUTION)}</strong></p>
    <p class="hero-links">
      <a class="link-btn is-primary" href="{e(item["public_url"])}" target="_blank" rel="noopener">GenRank.com에서 {e(name)} 보기</a>
      <a class="link-btn" href="{e(category_href_from_brand(ck))}">{e(cat_name)} 카테고리 리포트</a>
      <a class="link-btn" href="../../">전체 리포트</a>
    </p>
  </section>

  <section id="verdict" aria-labelledby="h-verdict">
    <h2 id="h-verdict">1. 판정 근거 ({e(week_start)})</h2>
    <div class="table-wrap">
      <table>
        <tbody>
          <tr><th scope="row">판정</th><td><span class="{LABEL_CLASS.get(item["label"], "badge")}">{e(disp["label"])}</span></td></tr>
          <tr><th scope="row">판정 사유</th><td>{e(disp["reasons"])}</td></tr>
          <tr><th scope="row">판정 규칙 (제안 기본)</th><td>{e(RULES["combined_default"])}</td></tr>
          <tr><th scope="row">MAD Robust Z-score</th><td>{e(disp["z"])} (임계값 |Z| ≥ 3.5, 이력 4주 이상)</td></tr>
          <tr><th scope="row">Wilson 95% CI (자기 언급률)</th><td>{e(disp["wilson"])}</td></tr>
          <tr><th scope="row">Wilson 분리 (경쟁 브랜드 대비)</th><td>{e(disp["sep"])}</td></tr>
          <tr><th scope="row">이번 주 카테고리 SIGNAL 수</th><td>{lv["label_counts"].get("SIGNAL", 0)}건 (NOISE {lv["label_counts"].get("NOISE", 0)} · 표본 부족 {lv["label_counts"].get("INSUFFICIENT_SAMPLE", 0)})</td></tr>
        </tbody>
      </table>
    </div>
    <p class="table-note">Wilson 구간은 <code>/matrix</code> 최근 4주 창 기준이며, 데이터 옆 표기와 함께 원본 주소를 병기했습니다. 측정 주차 {e(week_start)}, methodology_version {e(method_version)}, 출처: GenRank.com.</p>
  </section>

  <section id="history" aria-labelledby="h-history">
    <h2 id="h-history">2. {e(len(weeks))}주 순위 이력</h2>
    <p>2026-10-18부터 {e(week_start)}까지 유지 주차 {e(len(weeks))}개의 실제 순위입니다(세로 범위는 이 브랜드의 최고·최저 순위 기준, 위가 상위).</p>
    <p>{sparkline_html(weeks, ranks)}</p>
    <div class="table-wrap">
      <table>
        <thead><tr><th scope="col">측정 주차 (week_start)</th><th scope="col" class="num">순위</th></tr></thead>
        <tbody>{week_rows}</tbody>
      </table>
    </div>
    <p class="table-note">출처: GenRank.com · GenRank 순위는 AI 추천 언급 기준이며 제품 품질·매출 순위가 아닙니다.</p>
  </section>

  <section id="category-brands" aria-labelledby="h-siblings">
    <h2 id="h-siblings">3. 같은 카테고리({e(cat_name)}) 상위 20위 판정</h2>
    <div class="table-wrap">
      <table class="brand-table">
        <thead><tr><th scope="col">순위 · 브랜드</th><th scope="col">판정</th><th scope="col" class="num">직전→현재</th><th scope="col" class="num">Δ</th><th scope="col" class="num">Robust Z</th><th scope="col" class="num">Wilson 95% CI (자기)</th></tr></thead>
        <tbody>{''.join(sibling_rows)}</tbody>
      </table>
    </div>
    <p class="table-note">각 브랜드 이름을 누르면 해당 브랜드의 개별 리포트로 이동합니다. 카테고리 전체 요약은 <a href="{e(category_href_from_brand(ck))}">{e(cat_name)} 카테고리 리포트</a>에 있습니다.</p>
  </section>

  <section id="sources" aria-labelledby="h-sources">
    <h2 id="h-sources">4. 데이터 출처와 링크</h2>
    <ul class="link-list">
      <li>{e(name)} GenRank.com 원본 페이지: <a href="{e(item["public_url"])}" target="_blank" rel="noopener">{e(item["public_url"])}</a></li>
      <li>{e(cat_name)} GenRank.com 카테고리 페이지: <a href="{e(c["category"]["public_url"])}" target="_blank" rel="noopener">{e(c["category"]["public_url"])}</a></li>
      <li>GenRank.com 방법론: <a href="{e(GENRANK_METHODOLOGY_URL)}" target="_blank" rel="noopener">{e(GENRANK_METHODOLOGY_URL)}</a></li>
      <li>GenRank API v2 문서: <a href="{e(API_DOCS_URL)}" target="_blank" rel="noopener">{e(API_DOCS_URL)}</a></li>
      <li>전체 리포트: <a href="../../">{e(SITE_URL)}</a></li>
    </ul>
    <p class="table-note">이 페이지의 수치는 2026-12-28에 수집한 GenRank.com 공개 API v2 스냅샷(<code>data/snapshots/</code>)만으로 계산했으며 지어낸 값은 없습니다.</p>
  </section>
</main>
{subpage_footer(generated_at, week_start, method_version)}"""


def build_category_page_html(d: dict, ck: str, history: dict, generated_at: str) -> str:
    c = d["categories"][ck]
    lv = c["latest_edition_view"]
    week_start = lv["week_start"]
    prev_week = lv["previous_week"]
    method_version = lv["methodology_version"]
    cat_name = c["category"]["name"]
    cat_url = c["category"]["public_url"]
    canonical = SITE_URL + CATEGORY_DIR + "/" + quote(ck, safe="") + "/"
    base = c["metrics"]["baseline_delta2"]
    prop = c["metrics"]["combined_default"]
    mad = c["metrics"]["mad_only"]
    strict = c["metrics"]["combined_strict"]
    cov = c["coverage"]
    rho_vals = [s["spearman_rho"] for s in c.get("spearman_by_transition", []) if s.get("spearman_rho") is not None]
    if rho_vals:
        rho_sorted = sorted(rho_vals)
        mid = len(rho_sorted) // 2
        rho_med = rho_sorted[mid] if len(rho_sorted) % 2 else (rho_sorted[mid - 1] + rho_sorted[mid]) / 2
        rho_text = f"{rho_med:.3f} ({min(rho_vals):.3f}–{max(rho_vals):.3f}, {len(rho_vals)}개 전환)"
    else:
        rho_text = "—"
    title = f"{cat_name} — GenRank.com AI 추천 순위 주간 변동 판정 리포트 ({week_start}) | GenRank ShiftGuard"
    description = (
        f"GenRank.com {cat_name} 카테고리({ck}) {week_start} 측정 주차 백테스트. 기저선 |Δrank|≥2 오경보율 {pct(base['false_alarm_rate']['rate'])} → "
        f"제안 Wilson+MAD {pct(prop['false_alarm_rate']['rate'])}, 정밀도 {pct(prop['precision']['rate'])}, 재현율 {pct(prop['recall']['rate'])}. "
        f"SIGNAL {lv['label_counts'].get('SIGNAL', 0)}건 · methodology {method_version} · 출처: GenRank.com"
    )
    weeks = history.get(ck, {}).get("weeks", [])
    series = history.get(ck, {}).get("series", {})
    brand_rows = []
    for it in lv["items"]:
        dsp = item_display(it)
        brand_rows.append(
            f'<tr data-label="{e(it["label"])}">'
            f'<td class="num">{it["rank"]}</td>'
            f'<td><a href="{e(brand_href_from_category(it["slug"]))}">{e(it["name"])}</a> '
            f'<a class="row-link" href="{e(it["public_url"])}" target="_blank" rel="noopener">GenRank.com</a></td>'
            f'<td class="num">{e(dsp["prev_cur"])}</td><td class="num">{e(dsp["delta"])}</td>'
            f'<td class="num">{e(dsp["score"])}</td><td class="num">{e(dsp["z"])}</td>'
            f'<td class="num">{e(dsp["wilson"])}</td>'
            f'<td><span class="{LABEL_CLASS.get(it["label"], "badge")}">{e(dsp["label"])}</span></td>'
            f'<td class="reason">{e(dsp["reasons"])}</td></tr>'
        )
    jsonld = {
        "@context": "https://schema.org",
        "@type": "WebPage",
        "url": canonical,
        "name": title,
        "description": description,
        "inLanguage": "ko-KR",
        "dateModified": generated_at,
        "about": {"@type": "Thing", "name": f"GenRank.com {cat_name} 카테고리", "sameAs": cat_url},
        "license": "https://opensource.org/licenses/MIT",
        "citation": [cat_url, GENRANK_METHODOLOGY_URL],
    }
    head = subpage_head(title, description, canonical, jsonld)
    return f"""{head}
<body>
<header class="site-header">
  <div class="wrap header-inner">
    <div class="brand">
      <a class="brand-name" href="../../" style="border-bottom:none">GenRank ShiftGuard</a>
      <span class="brand-sub">카테고리별 주간 순위 변동 리포트</span>
    </div>
    <nav class="site-nav" aria-label="이동">
      <a href="../../">전체 리포트</a>
      <a href="{e(category_href_from_brand(ck))}">이 카테고리</a>
      <a href="{e(cat_url)}" target="_blank" rel="noopener">GenRank.com 원본</a>
    </nav>
  </div>
</header>
<main id="main" class="wrap">
  <section class="hero" aria-labelledby="page-title">
    <p class="eyebrow">GenRank.com 공개 API v2 · <code>{e(ck)}</code> · 측정 주차 {e(week_start)} · methodology {e(method_version)}</p>
    <h1 id="page-title">{e(cat_name)} — GenRank.com AI 추천 순위 주간 변동 판정</h1>
    <p class="lead"><strong>{e(cat_name)}</strong>(<code>{e(ck)}</code>) 카테고리의 {e(week_start)} 측정 주차(직전 {e(prev_week)}) 상위 20위를 Wilson 95% 신뢰구간 + MAD Robust Z-score로 판정했습니다. 통합된 2개 카테고리 비교와 절제 실험은 <a href="../../">전체 리포트</a>에 있습니다.</p>
    <dl class="meta-grid">
      <div><dt>측정 주차 (week_start)</dt><dd><strong>{e(week_start)}</strong> (직전 {e(prev_week)})</dd></div>
      <div><dt>methodology_version</dt><dd>{e(method_version)}</dd></div>
      <div><dt>카테고리 key</dt><dd><code>{e(ck)}</code></dd></div>
      <div><dt>정렬 브랜드 수</dt><dd>{c["category"].get("total_ranked_brands", "—")}개</dd></div>
      <div><dt>유지 주차</dt><dd>{e(len(weeks))}주</dd></div>
      <div><dt>데이터 출처</dt><dd><strong>출처: GenRank.com</strong></dd></div>
    </dl>
    <p class="disclaimer">{e(DISCLAIMER)} · <strong>{e(ATTRIBUTION)}</strong></p>
    <p class="hero-links">
      <a class="link-btn is-primary" href="{e(cat_url)}" target="_blank" rel="noopener">GenRank.com {e(cat_name)} 원본 페이지</a>
      <a class="link-btn" href="../../">전체 리포트</a>
    </p>
  </section>

  <section id="metrics" aria-labelledby="h-metrics">
    <h2 id="h-metrics">1. 이 카테고리의 백테스트 지표</h2>
    <div class="table-wrap">
      <table>
        <tbody>
          <tr><th scope="row">이벤트(브랜드×전환)</th><td class="num">{cov["events_total"]:,}</td></tr>
          <tr><th scope="row">기저선 경보 (|Δrank| ≥ 2)</th><td class="num">{cov["baseline_alarms"]:,} ({pct(cov["baseline_alarm_rate"])})</td></tr>
          <tr><th scope="row">기저선 오경보율 (95% CI)</th><td class="num">{rate_stat(base["false_alarm_rate"])}</td></tr>
          <tr><th scope="row">제안(기본) SIGNAL (라벨 보유 / 되돌림)</th><td class="num">{prop["signals_fired"]} ({prop["labeled_signals_fired"]} / {prop["fired_reversed"]})</td></tr>
          <tr><th scope="row">제안(기본) 오경보율 (95% CI)</th><td class="num">{rate_stat(prop["false_alarm_rate"])}</td></tr>
          <tr><th scope="row">제안(기본) 정밀도 (95% CI)</th><td class="num">{rate_stat(prop["precision"])}</td></tr>
          <tr><th scope="row">제안(기본) 재현율 (95% CI)</th><td class="num">{rate_stat(prop["recall"])}</td></tr>
          <tr><th scope="row">오경보 감소율 — 비율 기준</th><td class="num">{signed_pct(prop["false_alarm_reduction_relative"])}</td></tr>
          <tr><th scope="row">경보(SIGNAL) 감소율</th><td class="num">{pct(prop["alarm_reduction_rate"])}</td></tr>
          <tr><th scope="row">절제: MAD만 오경보율 (감소율)</th><td class="num">{rate_short(mad["false_alarm_rate"])} ({signed_pct(mad["false_alarm_reduction_relative"])})</td></tr>
          <tr><th scope="row">제안(엄격) SIGNAL 수</th><td class="num">{strict["signals_fired"]}</td></tr>
          <tr><th scope="row">주차별 Spearman ρ — 중앙값 (범위)</th><td class="num">{e(rho_text)}</td></tr>
        </tbody>
      </table>
    </div>
    <p class="table-note">모든 비율에 95% Wilson 구간을 병기했습니다. 음수 감소율은 기저선보다 오경보율이 높아졌다는 뜻입니다. 데이터 출처: GenRank.com.</p>
  </section>

  <section id="brands" aria-labelledby="h-brands">
    <h2 id="h-brands">2. {e(week_start)} 상위 20위 브랜드별 판정</h2>
    <div class="table-wrap">
      <table class="brand-table">
        <thead><tr><th class="num">순위</th><th>브랜드 (개별 리포트 · GenRank.com)</th><th class="num">직전→현재</th><th class="num">Δ</th><th class="num">점수</th><th class="num">Robust Z</th><th class="num">Wilson 95% CI (자기)</th><th>판정</th><th>판정 사유</th></tr></thead>
        <tbody>{''.join(brand_rows)}</tbody>
      </table>
    </div>
    <p class="table-note">브랜드 이름은 이 사이트의 개별 11주 리포트로, 옆의 <code>GenRank.com</code> 링크는 GenRank.com 원본 브랜드 페이지로 연결됩니다. 측정 주차 {e(week_start)}, methodology_version {e(method_version)}.</p>
  </section>

  <section id="links" aria-labelledby="h-links">
    <h2 id="h-links">3. GenRank.com 원본과 링크</h2>
    <ul class="link-list">
      <li>{e(cat_name)} GenRank.com 카테고리 페이지: <a href="{e(cat_url)}" target="_blank" rel="noopener">{e(cat_url)}</a></li>
      <li>GenRank.com 방법론: <a href="{e(GENRANK_METHODOLOGY_URL)}" target="_blank" rel="noopener">{e(GENRANK_METHODOLOGY_URL)}</a></li>
      <li>GenRank API v2 문서: <a href="{e(API_DOCS_URL)}" target="_blank" rel="noopener">{e(API_DOCS_URL)}</a></li>
      <li>전체 리포트: <a href="../../">{e(SITE_URL)}</a></li>
    </ul>
  </section>
</main>
{subpage_footer(generated_at, week_start, method_version)}"""


def count_unittests() -> int:
    """Number of unittest test functions in shiftguard_core/test_*.py."""
    total = 0
    for path in sorted(glob.glob(str(ROOT / "shiftguard_core" / "test_*.py"))):
        text = Path(path).read_text(encoding="utf-8")
        total += text.count("def test_")
    return total


def build_html(d: dict, history: dict, data_out: dict) -> str:
    generated_at = d["generated_at"]
    week_start = data_out["meta"]["week_start"]
    previous_week = data_out["meta"]["previous_week"]
    method_version = data_out["meta"]["methodology_version"]
    cat_meta = {m["key"]: m for m in d["categories_meta"]}
    dental = d["categories"]["services-health-dental"]
    shopping = d["categories"]["software-ecommerce-shopping"]
    pooled = d["pooled"]
    cov = pooled["coverage"]
    n_category_pages = len(CATEGORY_ORDER)
    n_brand_pages = sum(len(d["categories"][ck]["latest_edition_view"]["items"]) for ck in CATEGORY_ORDER)
    n_tests = count_unittests()

    # ---- Summary KPI numbers (all from JSON) ----
    pb = pooled["metrics"]["baseline_delta2"]
    pc = pooled["metrics"]["combined_default"]
    pm = pooled["metrics"]["mad_only"]
    ps = pooled["metrics"]["combined_strict"]
    pd = pooled["metrics"]["wilson_only_strict"]

    title = (
        f"GenRank ShiftGuard — GenRank.com AI 추천 순위 주간 변동 판별 리포트 "
        f"(치과·쇼핑 앱, {week_start})"
    )
    description = (
        f"GenRank.com 공개 API v2 실측 2개 카테고리·11주 백테스트. 단순 |Δrank|≥2 기저선 대비 "
        f"Wilson 95% CI + MAD Robust Z-score가 주간 순위 변동을 SIGNAL·NOISE·표본 부족으로 판별한 결과. "
        f"통합 오경보율 23.1%→16.7%, 정밀도 76.9%→83.3%, 재현율 5.3%. 측정 주차 {week_start}, "
        f"methodology {method_version}. 출처: GenRank.com"
    )

    # ---- Table 1: category comparison ----
    scope_nodes = {"services-health-dental": dental, "software-ecommerce-shopping": shopping, "pooled": pooled}

    def m(scope, variant):
        return scope_nodes[scope]["metrics"][variant]

    def compare_row(label, fn):
        cells = "".join(f"<td>{fn(scope_nodes[s])}</td>" for s in SCOPE_ORDER)
        return f"<tr><th scope=\"row\">{label}</th>{cells}</tr>"

    compare_rows = [
        compare_row("이벤트(브랜드×전환)", lambda n: f'{n["coverage"]["events_total"]:,}'),
        compare_row(
            "기저선 경보 (|Δrank| ≥ 2) / 비율",
            lambda n: f'{n["coverage"]["baseline_alarms"]:,} ({pct(n["coverage"]["baseline_alarm_rate"])})',
        ),
        compare_row(
            "다음 주차 결과 라벨 보유 경보",
            lambda n: f'{n["coverage"]["labeled_alarms"]:,}',
        ),
        compare_row(
            "기저선 오경보율 (95% CI)",
            lambda n: rate_stat(n["metrics"]["baseline_delta2"]["false_alarm_rate"]),
        ),
        compare_row(
            "제안(기본) SIGNAL (라벨 보유 / 되돌림)",
            lambda n: f'{n["metrics"]["combined_default"]["signals_fired"]} '
                      f'({n["metrics"]["combined_default"]["labeled_signals_fired"]} / '
                      f'{n["metrics"]["combined_default"]["fired_reversed"]})',
        ),
        compare_row(
            "제안(기본) 오경보율 (95% CI)",
            lambda n: rate_stat(n["metrics"]["combined_default"]["false_alarm_rate"]),
        ),
        compare_row(
            "제안(기본) 정밀도 (95% CI)",
            lambda n: rate_stat(n["metrics"]["combined_default"]["precision"]),
        ),
        compare_row(
            "제안(기본) 재현율 (95% CI)",
            lambda n: rate_stat(n["metrics"]["combined_default"]["recall"]),
        ),
        compare_row(
            "오경보 감소율 — 비율 기준",
            lambda n: signed_pct(n["metrics"]["combined_default"]["false_alarm_reduction_relative"]),
        ),
        compare_row(
            "오경보 감소율 — 건수 기준",
            lambda n: pct(n["metrics"]["combined_default"]["false_alarm_reduction_count"]),
        ),
        compare_row(
            "경보(SIGNAL) 감소율",
            lambda n: pct(n["metrics"]["combined_default"]["alarm_reduction_rate"]),
        ),
        compare_row(
            "MAD만 오경보율 (비율 기준 감소율)",
            lambda n: f'{rate_short(n["metrics"]["mad_only"]["false_alarm_rate"])} '
                      f'({signed_pct(n["metrics"]["mad_only"]["false_alarm_reduction_relative"])})',
        ),
        compare_row(
            "엄격 정책(Wilson+MAD) SIGNAL 수",
            lambda n: f'{n["metrics"]["combined_strict"]["signals_fired"]}',
        ),
    ]
    dental_sp = pooled["coverage"]["categories"]["services-health-dental"]["spearman_summary"]
    shopping_sp = pooled["coverage"]["categories"]["software-ecommerce-shopping"]["spearman_summary"]
    pooled_sp = pooled["spearman"]["summary"]
    compare_rows.append(
        '<tr><th scope="row">주차별 Spearman ρ — 중앙값 (범위)</th>'
        f'<td>{dental_sp["median"]:.3f} ({dental_sp["min"]:.3f}–{dental_sp["max"]:.3f})</td>'
        f'<td>{shopping_sp["median"]:.3f} ({shopping_sp["min"]:.3f}–{shopping_sp["max"]:.3f})</td>'
        f'<td>{pooled_sp["median"]:.3f} ({pooled_sp["min"]:.3f}–{pooled_sp["max"]:.3f})</td>'
        "</tr>"
    )
    compare_rows.append(
        '<tr><th scope="row">실행 시간 중앙값 (7회 반복)</th>'
        f'<td class="num">{dental["timing"]["median_seconds"] * 1000:.2f} ms</td>'
        f'<td class="num">{shopping["timing"]["median_seconds"] * 1000:.2f} ms</td>'
        f'<td class="num">{pooled["timing"]["median_seconds"] * 1000:.2f} ms '
        f'({pooled["timing"]["min_seconds"] * 1000:.2f}–{pooled["timing"]["max_seconds"] * 1000:.2f} ms)</td>'
        "</tr>"
    )
    compare_rows.append(
        '<tr><th scope="row">웜 캐시 적중률</th>'
        f'<td>100% (3/3)</td><td>100% (3/3)</td><td>100% (6/6)</td></tr>'
    )

    # ---- Table 2: latest edition verdict ----
    latest_rows = []
    for ck in CATEGORY_ORDER:
        c = d["categories"][ck]
        lv = c["latest_edition_view"]
        counts = lv["label_counts"]
        signals = [it for it in lv["items"] if it["label"] == "SIGNAL"]
        if signals:
            parts = []
            for it in signals:
                z = it.get("robust_z")
                if z is not None:
                    zbit = f"Robust Z {z:.3f}"
                elif it.get("robust_status") == "zero_mad_shift":
                    zbit = "MAD=0 이탈(zero_mad_shift)"
                else:
                    zbit = f"robust_status {it.get('robust_status')}"
                w = it.get("wilson_self")
                wbit = f"자기 Wilson 구간 {wilson_text(w)}" if w else "Wilson 구간 없음"
                sep = it.get("wilson_separated")
                sepbit = "분리 확인" if sep is True else ("구간 중첩" if sep is False else "비교 구간 없음 → abstain 발화")
                parts.append(
                    f'<a href="{e(it["public_url"])}" target="_blank" rel="noopener">{e(it["name"])}</a> '
                    f'<a class="row-link" href="{e(brand_href(it.get("slug", "")))}">11주 리포트</a> '
                    f'{it["rank"]}위 ({it["previous_rank"]}→{it["rank"]}, Δ{it["delta_rank"]:+d}, '
                    f'{e(zbit)}; {e(wbit)}; {e(sepbit)})'
                )
            sig_cell = "<br>".join(parts)
        else:
            sig_cell = "—"
        latest_rows.append(
            f"<tr><th scope=\"row\">{e(c['category']['name'])}<br><code>{e(ck)}</code></th>"
            f'<td class="num">{counts.get("SIGNAL", 0)}</td>'
            f'<td class="num">{counts.get("NOISE", 0)}</td>'
            f'<td class="num">{counts.get("INSUFFICIENT_SAMPLE", 0)}</td>'
            f"<td>{sig_cell}</td>"
            f'<td><a href="{e(c["category"]["public_url"])}" target="_blank" rel="noopener">'
            f'{e(c["category"]["public_url"].replace("https://www.genrank.com", ""))}</a></td></tr>'
        )

    # ---- Dynamic: variant table + detail (static default = pooled / combined_default) ----
    pooled_name = "통합(Pooled, 2개 카테고리)"
    variant_rows_static = variants_table_rows(pooled["metrics"])
    variant_detail_static = variant_detail_html(pooled_name, DEFAULT_VARIANT, pooled["metrics"])

    # ---- Dynamic: brand tables (both categories pre-rendered) ----
    brand_sections = []
    for idx, ck in enumerate(CATEGORY_ORDER):
        c = d["categories"][ck]
        hist = history.get(ck, {"weeks": [], "series": {}})
        lv = c["latest_edition_view"]
        ai_letter = "A" if idx == 0 else "B"
        # No hidden attribute in the static HTML: both tables stay visible without
        # JavaScript (progressive enhancement); app.js shows the active tab only.
        brand_sections.append(
            f'<div class="table-wrap brand-panel" data-cat-panel="{e(ck)}" data-cat-name="{e(c["category"]["name"])}">'
            f'<p class="table-caption">표 3-{ai_letter}. {e(c["category"]["name"])} '
            f'(<code>{e(ck)}</code>) — {e(lv["week_start"])} 기준 상위 {lv["rows"]}위 · '
            f'<a href="{e(c["category"]["public_url"])}" target="_blank" rel="noopener">GenRank.com 원본 페이지</a> · '
            f'<a href="{e(category_href(ck))}">{e(c["category"]["name"])} 카테고리 리포트</a></p>'
            '<table class="brand-table">'
            "<thead><tr>"
            '<th class="num">순위</th><th>11주 순위 추이</th><th>브랜드</th>'
            '<th class="num">직전→현재</th><th class="num">Δ</th><th class="num">점수</th>'
            '<th class="num">Robust Z</th><th class="num">Wilson 95% CI (자기)</th>'
            '<th class="num">Wilson 분리</th><th>판정</th><th>판정 사유</th>'
            "</tr></thead><tbody>"
            f'{brand_rows_html(lv["items"], hist["weeks"], hist["series"])}'
            "</tbody></table></div>"
        )

    # ---- Wilson gate summary + details ----
    wg_rows = []
    for scope_label, node in [
        ("치과", dental["wilson_gate_analysis"]),
        ("쇼핑 앱 및 오픈마켓", shopping["wilson_gate_analysis"]),
        ("통합(Pooled)", pooled["wilson_gate_analysis"]),
    ]:
        blk = node["wilson_blocked"]
        mad = node["mad_only_signals"]
        conf = node["wilson_confirmed_disjoint"]
        abst = node["wilson_abstained_missing_interval"]
        extra = ""
        if scope_label.startswith("쇼핑"):
            extra = f'<span class="muted"> (라벨 없는 차단 {blk["count"] - blk["labeled"]}건 별도)</span>'
        wg_rows.append(
            f'<tr><th scope="row">{e(scope_label)}</th>'
            f'<td class="num">{mad["count"]}</td>'
            f'<td class="num">{blk["count"]}</td>'
            f'<td class="num">{blk["reversed"]}</td>'
            f'<td class="num">{blk["persistent"]}{extra}</td>'
            f'<td class="num">{conf["count"]}</td>'
            f'<td class="num">{abst["count"]}</td></tr>'
        )

    wg_detail_rows = []
    for det in pooled["wilson_gate_analysis"]["details"]:
        cat_name = cat_meta.get(det["category_key"], {}).get("name", det["category_key"])
        brand_url = "https://www.genrank.com/ko-kr/e/" + det["slug"]
        wg_detail_rows.append(
            "<tr>"
            f'<td>{e(DECISION_TEXT.get(det["decision"], det["decision"]))}</td>'
            f'<td>{e(cat_name)}</td>'
            f'<td class="num">{e(det["week_start"])}</td>'
            f'<td><a href="{e(brand_url)}" target="_blank" rel="noopener">{e(det["brand"])}</a></td>'
            f'<td class="num">{det["delta_rank"]:+d}</td>'
            f'<td>{e(OUTCOME_TEXT.get(det["outcome"], det["outcome"]))}</td>'
            f'<td class="num">{e(wilson_text(det["wilson_self"]))}</td>'
            f'<td class="num">{e(wilson_text(det["wilson_rival"]))}</td>'
            "</tr>"
        )

    # ---- Transitions table ----
    trans_rows = []
    for ck in CATEGORY_ORDER:
        c = d["categories"][ck]
        sp_by_week = {s["week_start"]: s for s in c["spearman_by_transition"]}
        for t in c["transitions"]:
            sp = sp_by_week.get(t["week_start"])
            if t["comparable"]:
                rho = f'{sp["spearman_rho"]:.4f}' if sp and sp.get("spearman_rho") is not None else "—"
                ent = sp["entities"] if sp else "—"
                comp = "비교 가능"
            else:
                rho, ent = "—", "—"
                comp = f'제외 ({BREAK_TEXT.get(t["break_reason"], t["break_reason"])})'
            trans_rows.append(
                "<tr>"
                f'<td>{e(c["category"]["name"])}</td>'
                f'<td class="num">{e(t["previous_week"])} → {e(t["week_start"])}</td>'
                f'<td class="num">{e(t["methodology_previous"] or "—")} → {e(t["methodology_current"] or "—")}</td>'
                f"<td>{e(comp)}</td>"
                f'<td class="num">{ent}</td>'
                f'<td class="num">{rho}</td>'
                f'<td class="num">{t["events"]}</td>'
                f'<td class="num">{t["baseline_alarms"]}</td>'
                f'<td class="num">{t["labeled_alarms"]}</td>'
                f'<td class="num">{t["reversed_alarms"]}</td>'
                "</tr>"
            )

    # ---- Provenance / API table ----
    prov_rows = []
    for log in d["api_calls_observed"]["fetch_logs"]:
        ck = log["category_key"]
        for ep in log["endpoints"]:
            path, _, query = ep.partition("?")
            prov_rows.append(
                "<tr>"
                f'<td class="num">{e(log["executed_at"].replace("T", " ")[:19])}</td>'
                f'<td><code>{e(ck)}</code></td>'
                f'<td><code>{e(path)}</code>'
                + (f'<br><span class="muted">{e(query)}</span>' if query else "")
                + "</td>"
                f'<td class="num">200</td>'
                "</tr>"
            )
    provenance_urls = []
    for p in pooled["provenance"]:
        provenance_urls.append(f'<li><code>{e(p["url"])}</code> (수집 {e(p["fetched_at"])}, HTTP {p["status"]})</li>')

    # ---- Limitations ----
    lim_items = "".join(f"<li>{e(x)}</li>" for x in d["limitations"])

    # ---- Matrix surfaces ----
    surfaces = dental["matrix"]["surfaces"]
    surface_rows = "".join(
        f'<tr><td>{e(s["name"])}</td><td><code>{e(s["model_id"])}</code></td>'
        f'<td class="num">{s["weight"]}</td><td>{e(s["role"])}</td></tr>'
        for s in surfaces
    )

    # ---- Weeks list ----
    weeks_list = ", ".join(w["week_start"] for w in dental["coverage"]["weeks"])

    # ---- HERO KPIs (pooled) ----
    fa_b = pb["false_alarm_rate"]
    fa_c = pc["false_alarm_rate"]
    kpi_html = f"""
    <div class="kpi-grid">
      <div class="kpi">
        <p class="kpi-label">통합 오경보율 (Wilson+MAD 기본)</p>
        <p class="kpi-value">{pct(fa_b["rate"])} → <strong>{pct(fa_c["rate"])}</strong></p>
        <p class="kpi-sub">상대 {pct(pc["false_alarm_reduction_relative"])} 감소 · 목표(≥40% 감소) <strong>미달</strong> · 95% CI {pct(fa_c["ci95"][0])}–{pct(fa_c["ci95"][1])}</p>
      </div>
      <div class="kpi">
        <p class="kpi-label">경보(SIGNAL) 수</p>
        <p class="kpi-value">{pb["signals_fired"]} → <strong>{pc["signals_fired"]}</strong></p>
        <p class="kpi-sub">{pct(pc["alarm_reduction_rate"])} 감소 · 라벨 보유 경보 {pc["labeled_alarms"]} → {pc["labeled_signals_fired"]}</p>
      </div>
      <div class="kpi">
        <p class="kpi-label">정밀도 (지속 변동 비율)</p>
        <p class="kpi-value">{pct(pb["precision"]["rate"])} → <strong>{pct(pc["precision"]["rate"])}</strong></p>
        <p class="kpi-sub">{pc["precision"]["count"]}/{pc["precision"]["total"]} · 95% CI {pct(pc["precision"]["ci95"][0])}–{pct(pc["precision"]["ci95"][1])}</p>
      </div>
      <div class="kpi">
        <p class="kpi-label">재현율 (지속 변동 포착)</p>
        <p class="kpi-value">{pct(pb["recall"]["rate"])} → <strong>{pct(pc["recall"]["rate"])}</strong></p>
        <p class="kpi-sub">{pc["recall"]["count"]}/{pc["recall"]["total"]} · 95% CI {pct(pc["recall"]["ci95"][0])}–{pct(pc["recall"]["ci95"][1])}</p>
      </div>
    </div>"""

    # ---- honest interpretation paragraph facts ----
    dental_fa_b = dental["metrics"]["baseline_delta2"]["false_alarm_rate"]["rate"]
    dental_fa_c = dental["metrics"]["combined_default"]["false_alarm_rate"]["rate"]
    dental_red = dental["metrics"]["combined_default"]["false_alarm_reduction_relative"]
    shop_fa_b = shopping["metrics"]["baseline_delta2"]["false_alarm_rate"]["rate"]
    shop_fa_c = shopping["metrics"]["combined_default"]["false_alarm_rate"]["rate"]
    shop_red = shopping["metrics"]["combined_default"]["false_alarm_reduction_relative"]
    mad_red = pm["false_alarm_reduction_relative"]
    mad_fa = pm["false_alarm_rate"]["rate"]
    mad_rec = pm["recall"]["rate"]
    strict_sig = ps["signals_fired"]
    wg_blocked = pooled["wilson_gate_analysis"]["wilson_blocked"]
    wg_abst = pooled["wilson_gate_analysis"]["wilson_abstained_missing_interval"]
    wg_conf = pooled["wilson_gate_analysis"]["wilson_confirmed_disjoint"]

    callout = (
        "<p><strong>정직한 결론.</strong> "
        f"통합(Pooled) 오경보율은 {pct(fa_b['rate'])} → {pct(fa_c['rate'])}로 상대 "
        f"{pct(pc['false_alarm_reduction_relative'])} 감소에 그쳐 목표(≥40% 감소)에 미달했습니다. "
        f"치과는 {pct(dental_fa_b)} → {pct(dental_fa_c)} ({signed_pct(dental_red)})로 목표를 넘었지만, "
        f"쇼핑 앱 및 오픈마켓은 {pct(shop_fa_b)} → {pct(shop_fa_c)} ({signed_pct(shop_red)})로 개선이 재현되지 않았습니다. "
        f"절제 실험에서 MAD만 사용은 통합 오경보율 {pct(mad_fa)} ({signed_pct(mad_red)})로 목표를 넘었으나 "
        f"재현율 {pct(mad_rec)}에 그쳤고, 엄격 정책(Wilson+MAD)은 SIGNAL {strict_sig}건이었습니다. "
        f"Wilson 게이트가 구간 중첩으로 차단한 {wg_blocked['count']}건 중 되돌림 오경보는 {wg_blocked['reversed']}건, "
        f"분리 확인 SIGNAL은 {wg_conf['count']}건이었으며, 기본 SIGNAL {wg_abst['count']}건은 전부 구간 부재로 "
        "abstain 발화한 것입니다. Wilson 게이트의 추가 가치는 이 2개 카테고리 데이터로 입증되지 않았습니다.</p>"
    )

    # ---- Structured data (JSON-LD): only facts already shown on the page ----
    jsonld = {
        "@context": "https://schema.org",
        "@graph": [
            {
                "@type": "WebSite",
                "@id": SITE_URL + "#website",
                "url": SITE_URL,
                "name": "GenRank ShiftGuard",
                "description": description,
                "inLanguage": "ko-KR",
            },
            {
                "@type": "WebPage",
                "@id": SITE_URL + "#webpage",
                "url": SITE_URL,
                "name": title,
                "description": description,
                "inLanguage": "ko-KR",
                "isPartOf": {"@id": SITE_URL + "#website"},
                "dateModified": generated_at,
                "about": {
                    "@type": "Thing",
                    "name": "GenRank.com AI 추천 브랜드 순위",
                    "sameAs": GENRANK_KO_URL,
                },
                "license": "https://opensource.org/licenses/MIT",
                "citation": [
                    "https://www.genrank.com/ko-kr/c/services-health-dental",
                    "https://www.genrank.com/ko-kr/c/software-ecommerce-shopping",
                    GENRANK_METHODOLOGY_URL,
                ],
            },
            {
                "@type": "Dataset",
                "name": "GenRank ShiftGuard 백테스트 데이터 — GenRank.com 주간 순위 변동 판별 (2개 카테고리, 11주)",
                "description": description,
                "url": SITE_URL,
                "inLanguage": "ko-KR",
                "isBasedOn": API_DOCS_URL,
                "isAccessibleForFree": True,
                "license": "https://opensource.org/licenses/MIT",
                "temporalCoverage": "2026-10-18/2026-12-27",
                "spatialCoverage": "KR",
                "measurementTechnique": "Wilson 95% score interval; MAD robust Z-score; Spearman rank correlation",
                "variableMeasured": [
                    "주간 순위 (rank)",
                    "순위 변동 (Δrank)",
                    "MAD Robust Z-score",
                    "Wilson 95% 신뢰구간",
                    "오경보율",
                    "정밀도",
                    "재현율",
                ],
                "publisher": {"@type": "Organization", "name": "GenRank ShiftGuard", "url": REPO_URL},
                "citation": [GENRANK_KO_URL, GENRANK_METHODOLOGY_URL, API_DOCS_URL],
            },
            {
                "@type": "SoftwareSourceCode",
                "name": "GenRank ShiftGuard",
                "description": description,
                "codeRepository": REPO_URL,
                "programmingLanguage": ["Python", "C#"],
                "license": "https://opensource.org/licenses/MIT",
                "applicationCategory": "DeveloperApplication",
                "url": SITE_URL,
            },
        ],
    }
    jsonld_text = json.dumps(jsonld, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")

    # ---- First-screen "this week" block (built from the real latest edition) ----
    this_week_html = build_this_week_html(d, week_start, previous_week, method_version)

    html_doc = f"""<!DOCTYPE html>
<html lang="ko">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{e(title)}</title>
<meta name="description" content="{e(description)}">
<meta name="robots" content="index,follow">
<meta name="theme-color" content="#fbfbf9">
<meta name="author" content="GenRank ShiftGuard">
<link rel="canonical" href="{e(SITE_URL)}">
<link rel="icon" href="./favicon.svg" type="image/svg+xml">
<meta property="og:type" content="website">
<meta property="og:site_name" content="GenRank ShiftGuard">
<meta property="og:locale" content="ko_KR">
<meta property="og:title" content="{e(title)}">
<meta property="og:description" content="{e(description)}">
<meta property="og:url" content="{e(SITE_URL)}">
<meta property="og:image" content="{e(OG_IMAGE_URL)}">
<meta property="og:image:type" content="image/png">
<meta property="og:image:width" content="1200">
<meta property="og:image:height" content="630">
<meta property="og:image:alt" content="{e(OG_IMAGE_ALT)}">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="{e(title)}">
<meta name="twitter:description" content="{e(description)}">
<meta name="twitter:image" content="{e(OG_IMAGE_URL)}">
<meta name="twitter:image:alt" content="{e(OG_IMAGE_ALT)}">
<link rel="stylesheet" href="./styles.css">
<script type="application/ld+json">{jsonld_text}</script>
</head>
<body>
<a class="skip-link" href="#main">본문으로 건너뛰기</a>
<header class="site-header">
  <div class="wrap header-inner">
    <div class="brand">
      <span class="brand-name">GenRank ShiftGuard</span>
      <span class="brand-sub">주간 순위 변동 Signal / Noise 판별 리포트</span>
    </div>
    <nav class="site-nav" aria-label="섹션">
      <a href="#this-week">이번 주</a>
      <a href="#genrank">GenRank.com</a>
      <a href="#summary">요약</a>
      <a href="#methods">방법 비교</a>
      <a href="#latest">브랜드 판정</a>
      <a href="#wilson-gate">Wilson 게이트</a>
      <a href="#transitions">주차별 전환</a>
      <a href="#limits">한계</a>
      <a href="#data">데이터 출처</a>
    </nav>
  </div>
</header>

<main id="main" class="wrap">
  <section class="hero" aria-labelledby="page-title">
    <p class="eyebrow">GenRank.com 공개 API v2 · 한국어 지수(ko) · 실측 백테스트 · 생성 {e(generated_at)}</p>
    <h1 id="page-title">GenRank ShiftGuard — GenRank.com AI 추천 순위 주간 변동 판별 리포트</h1>
    <p class="lead">GenRank.com의 주간 순위·이력·매트릭스 데이터를 스냅샷 시계열로 만들고, 단순 규칙(|Δrank| ≥ 2)이 내던 경보를 <strong>Wilson 95% 신뢰구간</strong>과 <strong>MAD 기반 Robust Z-score</strong>로 걸러 <strong>SIGNAL</strong>(지속 변동 후보)·<strong>NOISE</strong>(정상 변동)·<strong>표본 부족</strong>으로 판별합니다. 아래 수치는 모두 2026-12-28에 수집한 GenRank.com 공개 스냅샷으로 실행한 백테스트 결과입니다.</p>
    <dl class="meta-grid">
      <div><dt>측정 주차 (week_start)</dt><dd><strong>{e(week_start)}</strong> (직전 {e(previous_week)})</dd></div>
      <div><dt>methodology_version</dt><dd>{e(method_version)}</dd></div>
      <div><dt>실측 카테고리</dt><dd>치과 · 쇼핑 앱 및 오픈마켓 (2개)</dd></div>
      <div><dt>측정 주차 수</dt><dd>카테고리당 11주 · 비교 가능 전환 8/10</dd></div>
      <div><dt>데이터 출처</dt><dd><strong>출처: GenRank.com</strong></dd></div>
      <div><dt>API 수집</dt><dd>2026-12-28 누적 8회 (HTTP 200)</dd></div>
    </dl>
    <p class="disclaimer">{e(DISCLAIMER)} · <strong>{e(ATTRIBUTION)}</strong></p>
    <p class="hero-links">
      <a class="link-btn is-primary" href="{e(GENRANK_KO_URL)}" target="_blank" rel="noopener">GenRank.com 원본 순위 보기</a>
      <a class="link-btn" href="https://www.genrank.com/ko-kr/c/services-health-dental" target="_blank" rel="noopener">치과 카테고리</a>
      <a class="link-btn" href="https://www.genrank.com/ko-kr/c/software-ecommerce-shopping" target="_blank" rel="noopener">쇼핑 앱 및 오픈마켓 카테고리</a>
      <a class="link-btn" href="{e(YOUTUBE_URL)}" target="_blank" rel="noopener">시연 영상 (YouTube)</a>
    </p>
    <p id="app-status" class="app-status" role="status" aria-live="polite" hidden></p>
  </section>

{this_week_html}

  <section id="genrank" aria-labelledby="h-genrank">
    <h2 id="h-genrank">0. GenRank.com이 측정하는 것 — 이 리포트의 데이터 연결</h2>
    <p><a href="{e(GENRANK_KO_URL)}" target="_blank" rel="noopener">GenRank.com</a>은 ChatGPT, 네이버 AI 브리핑, Claude, Gemini, 구글 AI 개요, 네이버 AI탭 등 <strong>AI 서비스 6곳에 같은 질문을 매주 묻고</strong>, 답변에 등장한 브랜드를 카테고리·지역별 순위로 공개하는 서비스입니다. 브랜드가 AI 답변에서 얼마나 자주, 어떤 순서로 언급되는지를 주간 단위로 측정합니다.</p>
    <div class="table-wrap">
      <table class="genrank-table">
        <thead>
          <tr>
            <th scope="col">GenRank.com 공개 API v2</th>
            <th scope="col">GenRank.com이 주는 데이터</th>
            <th scope="col">이 리포트에서 쓰는 방법</th>
            <th scope="col">연결된 결과</th>
          </tr>
        </thead>
        <tbody>
          <tr><th scope="row"><code>/categories</code></th><td>한국어(ko) 카테고리 검색 결과, category key, measured week, methodology_version</td><td>분석할 두 카테고리의 key와 측정 주차·방법론 버전 확인</td><td><code>services-health-dental</code>(치과) · <code>software-ecommerce-shopping</code>(쇼핑 앱 및 오픈마켓) · 측정 주차 <strong>{e(week_start)}</strong> · methodology <strong>{e(method_version)}</strong></td></tr>
          <tr><th scope="row"><code>/history</code></th><td>카테고리별 주차 순위 이력(상위 20위 브랜드 합집합, 11개 유지 주차)</td><td>브랜드별 주간 순위 시계열 → MAD Robust Z-score, Spearman ρ, 다음 주차 지속/되돌림 라벨</td><td>기저선 경보 334건 · 제안 SIGNAL 27건 · 오경보율 23.1% → 16.7%</td></tr>
          <tr><th scope="row"><code>/rankings</code></th><td>측정 주차({e(week_start)}) 상위 20위 순위·점수</td><td>직전 주차({e(previous_week)}) 대비 Δrank 계산 → SIGNAL / NOISE / 표본 부족 판정</td><td>표 2·표 3 브랜드별 판정(치과 0건·쇼핑 앱 1건 SIGNAL)</td></tr>
          <tr><th scope="row"><code>/matrix</code></th><td>6개 AI 표면의 브랜드별 언급률 (최근 4주 창)</td><td>브랜드와 경쟁 브랜드의 언급률에 Wilson 95% 신뢰구간 적용</td><td>Wilson 게이트 기여 분석(표 5·표 6)</td></tr>
        </tbody>
      </table>
    </div>
    <p class="table-note">이 리포트는 GenRank.com 공개 API v2(한국어 지수)로 수집한 공개 스냅샷만으로 독립 계산한 결과이며, GenRank.com의 공식 발표가 아닙니다. {e(DISCLAIMER)} · <strong>{e(ATTRIBUTION)}</strong></p>
    <ul class="link-list">
      <li>GenRank.com 한국어 홈: <a href="{e(GENRANK_KO_URL)}" target="_blank" rel="noopener">{e(GENRANK_KO_URL)}</a></li>
      <li>GenRank.com 방법론: <a href="{e(GENRANK_METHODOLOGY_URL)}" target="_blank" rel="noopener">{e(GENRANK_METHODOLOGY_URL)}</a></li>
      <li>GenRank API v2 문서: <a href="{e(API_DOCS_URL)}" target="_blank" rel="noopener">{e(API_DOCS_URL)}</a></li>
      <li>치과 카테고리 원본: <a href="https://www.genrank.com/ko-kr/c/services-health-dental" target="_blank" rel="noopener">https://www.genrank.com/ko-kr/c/services-health-dental</a></li>
      <li>쇼핑 앱 및 오픈마켓 카테고리 원본: <a href="https://www.genrank.com/ko-kr/c/software-ecommerce-shopping" target="_blank" rel="noopener">https://www.genrank.com/ko-kr/c/software-ecommerce-shopping</a></li>
    </ul>
  </section>

  <section id="summary" aria-labelledby="h-summary">
    <h2 id="h-summary">1. 요약 — 통합(Pooled) 벤치마크</h2>
{kpi_html}
    <div class="callout">
      {callout}
    </div>

    <h3>표 1. 카테고리별·통합 핵심 지표 비교 (제안 기본 정책 기준)</h3>
    <div class="table-wrap">
      <table class="compare-table">
        <thead>
          <tr>
            <th scope="col">지표</th>
            <th scope="col">치과<br><code>services-health-dental</code></th>
            <th scope="col">쇼핑 앱 및 오픈마켓<br><code>software-ecommerce-shopping</code></th>
            <th scope="col">통합(Pooled)</th>
          </tr>
        </thead>
        <tbody>
          {''.join(compare_rows)}
        </tbody>
      </table>
    </div>
    <p class="table-note">모든 비율에 95% Wilson 신뢰구간을 병기했습니다. 오경보 감소율(비율 기준)은 (기저선 오경보율 − 제안 오경보율) ÷ 기저선 오경보율이며, 음수는 기저선보다 오경보율이 높아졌다는 뜻입니다. 측정 주차 {e(week_start)}, methodology_version {e(method_version)}, 출처: GenRank.com.</p>

    <h3>표 2. 측정 주차 {e(week_start)} 화면 판정 요약 — 상위 20위 (기본 정책: Wilson + MAD, abstain)</h3>
    <div class="table-wrap">
      <table class="latest-summary-table">
        <thead>
          <tr>
            <th scope="col">카테고리</th>
            <th scope="col" class="num">SIGNAL</th>
            <th scope="col" class="num">NOISE</th>
            <th scope="col" class="num">표본 부족</th>
            <th scope="col">SIGNAL 브랜드</th>
            <th scope="col">GenRank.com 원본 페이지</th>
          </tr>
        </thead>
        <tbody>
          {''.join(latest_rows)}
        </tbody>
      </table>
    </div>
    <p class="table-note">판정은 {e(week_start)} 측정 주차 상위 20위를 기본 정책(Wilson + MAD, Wilson 구간이 없으면 게이트 보류 후 발화)으로 분류한 결과입니다. 데이터 출처: GenRank.com.</p>
  </section>

  <section id="methods" aria-labelledby="h-methods">
    <h2 id="h-methods">2. 탐지 방법 5종 비교 — 기저선과 절제 실험</h2>
    <p>같은 이벤트 집합에 다섯 가지 판정 규칙을 적용했습니다: 기저선 <code>|Δrank| ≥ 2</code>, 절제 <em>MAD Robust Z만</em>, 절제 <em>Wilson CI만(엄격)</em>, 제안 <em>Wilson + MAD(기본, abstain)</em>, 제안 <em>Wilson + MAD(엄격)</em>. 범위를 바꾸면 표와 선택한 방법의 상세(혼동행렬·신뢰구간)가 갱신됩니다.</p>
    <noscript><p class="table-note">JavaScript가 꺼져 있어도 아래 표와 브랜드 판정은 모두 HTML에 미리 렌더링되어 그대로 읽을 수 있습니다. 범위 전환·검색·필터만 JavaScript로 동작합니다.</p></noscript>

    <div class="controls" role="group" aria-label="비교 범위 선택">
      <span class="control-label">범위</span>
      <button type="button" class="seg-btn" data-scope="services-health-dental">치과</button>
      <button type="button" class="seg-btn" data-scope="software-ecommerce-shopping">쇼핑 앱 및 오픈마켓</button>
      <button type="button" class="seg-btn is-active" data-scope="pooled" aria-pressed="true">통합(Pooled)</button>
    </div>

    <h3 id="variant-table-title">표 4. 탐지 방법 5종 — 통합(Pooled)</h3>
    <div class="table-wrap">
      <table id="variant-table" class="variant-table">
        <thead>
          <tr>
            <th scope="col">탐지 방법</th>
            <th scope="col" class="num">SIGNAL</th>
            <th scope="col" class="num">라벨 보유 SIGNAL</th>
            <th scope="col" class="num">되돌림(오경보)</th>
            <th scope="col" class="num">오경보율 (95% CI)</th>
            <th scope="col" class="num">정밀도</th>
            <th scope="col" class="num">재현율</th>
            <th scope="col" class="num">오경보 감소율 (비율)</th>
            <th scope="col" class="num">오경보 감소율 (건수)</th>
            <th scope="col" class="num">경보 감소율</th>
          </tr>
        </thead>
        <tbody id="variant-tbody">
{variant_rows_static}
        </tbody>
      </table>
    </div>
    <p class="table-note">행을 누르면 아래 상세가 그 방법으로 바뀝니다. 오경보율 = 되돌림 SIGNAL ÷ 라벨 보유 SIGNAL, 정밀도 = 지속 SIGNAL ÷ 라벨 보유 SIGNAL, 재현율 = 지속 SIGNAL ÷ 지속 라벨 전체(기저선 기준). 데이터 출처: GenRank.com.</p>

    <div id="variant-detail" class="detail-panel" aria-live="polite">
{variant_detail_static}
    </div>

    <h3>판정 규칙 요약</h3>
    <ol class="rule-list">
      <li><strong>기저선: |Δrank| ≥ 2</strong> — {e(RULES["baseline_delta2"])}</li>
      <li><strong>절제: MAD Robust Z만</strong> — {e(RULES["mad_only"])} 임계값 |Z| ≥ 3.5, 이력 4주 이상.</li>
      <li><strong>절제: Wilson CI만(엄격)</strong> — {e(RULES["wilson_only_strict"])}</li>
      <li><strong>제안: Wilson + MAD (기본, abstain)</strong> — {e(RULES["combined_default"])}</li>
      <li><strong>제안: Wilson + MAD (엄격)</strong> — {e(RULES["combined_strict"])}</li>
    </ol>
  </section>

  <section id="latest" aria-labelledby="h-latest">
    <h2 id="h-latest">3. 측정 주차 {e(week_start)} 브랜드별 판정 — 상위 20위</h2>
    <p>GenRank.com {e(week_start)} 측정 주차(직전 {e(previous_week)}, methodology_version {e(method_version)})의 상위 20위 브랜드입니다. 판정은 기본 정책(Wilson + MAD, abstain) 기준이며, 브랜드명은 GenRank.com의 해당 브랜드 페이지로 연결됩니다. 11주 순위 추이는 2026-10-18부터 {e(week_start)}까지 11개 유지 주차의 실제 순위이며 세로 범위는 브랜드별 최고·최저 순위 기준입니다(위가 상위).</p>

    <div class="controls controls-wrap">
      <div class="seg" role="tablist" aria-label="카테고리 선택">
        <button type="button" class="seg-btn is-active" role="tab" aria-selected="true" data-cat-btn="services-health-dental">치과 · 상위 20</button>
        <button type="button" class="seg-btn" role="tab" aria-selected="false" data-cat-btn="software-ecommerce-shopping">쇼핑 앱 및 오픈마켓 · 상위 20</button>
      </div>
      <label class="search-label" for="brand-search">브랜드 검색
        <input type="search" id="brand-search" name="brand-search" placeholder="예: 머스트잇, 쿠팡" autocomplete="off">
      </label>
      <div class="seg" role="group" aria-label="판정 필터">
        <button type="button" class="seg-btn is-active" data-label-filter="ALL" aria-pressed="true">전체</button>
        <button type="button" class="seg-btn" data-label-filter="SIGNAL" aria-pressed="false">SIGNAL</button>
        <button type="button" class="seg-btn" data-label-filter="NOISE" aria-pressed="false">NOISE</button>
        <button type="button" class="seg-btn" data-label-filter="INSUFFICIENT_SAMPLE" aria-pressed="false">표본 부족</button>
      </div>
    </div>
    <p class="table-note" id="brand-count" aria-live="polite">치과 — 상위 20개 중 20개 표시</p>

    {''.join(brand_sections)}
    <p class="table-note"><strong>출처: GenRank.com</strong> · {e(DISCLAIMER)} · Robust Z는 이력 4주 이상일 때만 계산하며, MAD=0이고 현재 순위가 중앙값을 벗어나면 <code>zero_mad_shift</code>로 표시합니다. Wilson 구간은 <code>/matrix</code> 최근 4주 창(2026-12-06~{e(week_start)})의 6개 AI 표면 합산 언급률입니다.</p>
  </section>

  <section id="wilson-gate" aria-labelledby="h-wg">
    <h2 id="h-wg">4. Wilson 게이트 기여 분석 — MAD 통과 이벤트의 운명</h2>
    <p>절제 실험(MAD만 → Wilson + MAD 기본)에서 Wilson 게이트가 추가로 한 일을 정리했습니다. 구간이 없으면 기본 정책(abstain)은 게이트를 보류하고 SIGNAL로 발화합니다.</p>

    <h3>표 5. Wilson 게이트 기여 요약</h3>
    <div class="table-wrap">
      <table>
        <thead>
          <tr>
            <th scope="col">범위</th>
            <th scope="col" class="num">MAD만 SIGNAL</th>
            <th scope="col" class="num">Wilson 중첩 차단</th>
            <th scope="col" class="num">차단 중 되돌림 (막은 오경보)</th>
            <th scope="col" class="num">차단 중 지속 (놓친 신호)</th>
            <th scope="col" class="num">Wilson 분리 확인 SIGNAL</th>
            <th scope="col" class="num">구간 없음(abstain) SIGNAL</th>
          </tr>
        </thead>
        <tbody>
          {''.join(wg_rows)}
        </tbody>
      </table>
    </div>

    <h3>표 6. Wilson 구간 중첩으로 차단된 6건 (통합)</h3>
    <div class="table-wrap">
      <table>
        <thead>
          <tr>
            <th scope="col">결정</th>
            <th scope="col">카테고리</th>
            <th scope="col" class="num">week_start</th>
            <th scope="col">브랜드</th>
            <th scope="col" class="num">Δrank</th>
            <th scope="col">다음 주차 결과</th>
            <th scope="col" class="num">자기 Wilson 95% CI (k/n, 언급률)</th>
            <th scope="col" class="num">경쟁 브랜드 Wilson 95% CI</th>
          </tr>
        </thead>
        <tbody>
          {''.join(wg_detail_rows)}
        </tbody>
      </table>
    </div>
    <p class="table-note">차단 6건 중 되돌림(막은 오경보)은 0건, 지속 변동 4건, 라벨 없음 2건이었습니다. Wilson 구간이 분리(비중첩)되어 SIGNAL로 남은 이벤트는 두 카테고리 모두 0건입니다. 출처: GenRank.com.</p>
  </section>

  <section id="transitions" aria-labelledby="h-trans">
    <h2 id="h-trans">5. 주차별 전환 — 비교 가능 여부와 순위 구조 상관(Spearman ρ)</h2>
    <p>버전이 선언되지 않았거나 주 버전이 바뀐 전환(4.3→7.0)은 비교 불가(break)로 제외했습니다. Spearman ρ는 인접 두 비교 가능 주차에 모두 존재하는 브랜드의 순위 상관입니다.</p>
    <div class="table-wrap">
      <table>
        <thead>
          <tr>
            <th scope="col">카테고리</th>
            <th scope="col" class="num">이전 → 측정 주차</th>
            <th scope="col" class="num">methodology</th>
            <th scope="col">비교 가능</th>
            <th scope="col" class="num">브랜드 수</th>
            <th scope="col" class="num">Spearman ρ</th>
            <th scope="col" class="num">이벤트</th>
            <th scope="col" class="num">기저선 경보</th>
            <th scope="col" class="num">라벨 보유</th>
            <th scope="col" class="num">되돌림</th>
          </tr>
        </thead>
        <tbody>
          {''.join(trans_rows)}
        </tbody>
      </table>
    </div>
    <p class="table-note">유지 주차: {e(weeks_list)} (11주, methodology_version 선언 10주). 데이터 출처: GenRank.com.</p>
  </section>

  <section id="limits" aria-labelledby="h-limits">
    <h2 id="h-limits">6. 한계와 재현성</h2>
    <h3>명시된 한계</h3>
    <ul class="limits-list">
      {lim_items}
    </ul>

    <h3>재현성 · 성능 · 보안</h3>
    <div class="table-wrap">
      <table>
        <tbody>
          <tr><th scope="row">데이터 수집</th><td>GenRank.com 공개 API v2, 2026-12-28 누적 8회(카테고리당 4회: <code>/categories</code> 검색, <code>/history</code>, <code>/rankings</code>, <code>/matrix</code>), 모두 HTTP 200</td></tr>
          <tr><th scope="row">재현</th><td>번들 스냅샷 8개(<code>data/snapshots/</code>)만으로 오프라인 백테스트 재실행 가능(네트워크 0회). Python 3 표준 라이브러리만 사용, 난수 없음</td></tr>
          <tr><th scope="row">캐시</th><td>웜 캐시 적중률 100% (통합 6/6, 카테고리별 3/3) · 빈 캐시 스냅샷 재현 100% (6/6)</td></tr>
          <tr><th scope="row">실행 시간</th><td>통합 계산 중앙값 {pooled["timing"]["median_seconds"] * 1000:.2f} ms ({pooled["timing"]["min_seconds"] * 1000:.2f}–{pooled["timing"]["max_seconds"] * 1000:.2f} ms, {pooled["timing"]["runs"]}회 반복) · 치과 {dental["timing"]["median_seconds"] * 1000:.2f} ms · 쇼핑 앱 {shopping["timing"]["median_seconds"] * 1000:.2f} ms</td></tr>
          <tr><th scope="row">빈 결과 · 느린 응답 · 오류 안내</th><td>웹: <code>data.json</code> 로드 8초 타임아웃(<code>AbortController</code>) 또는 실패 시 안내 배너와 <code>다시 불러오기</code> 버튼을 띄우고 미리 렌더링된 정적 표를 유지. 브랜드 검색 0건이면 "조건에 맞는 브랜드가 없습니다." 행 표시. WPF: 시작 시 <code>불러오는 중…</code> → 실패 시 <code>오류: …</code> 상태 표시, 오프라인 모드에서는 캐시에 없으면 오류 문구 안내</td></tr>
          <tr><th scope="row">새 측정 주 갱신</th><td><code>python3 -m shiftguard_core.refresh --if-new</code>가 <code>/rankings?limit=1</code>로 최신 측정 주차를 확인해 새 주면 4개 스냅샷을 강제로 다시 받아 <code>data/snapshots/</code>·<code>selection*.json</code>을 갱신. GitHub Actions 워크플로 템플릿(<code>tools/weekly-refresh.workflow.yml</code>, 매주 일요일 15:10 UTC = 월요일 00:10 KST)을 <code>.github/workflows/</code>에 두면 1주마다 자동 실행해 스냅샷·백테스트·문서를 다시 생성. WPF 앱은 시작 시 캐시 주차가 이번 주보다 이전이면 <code>/rankings</code>를 강제로 다시 읽습니다</td></tr>
          <tr><th scope="row">브랜드 · 카테고리 개별 주소</th><td>브랜드마다 <code>/b/&lt;slug&gt;/</code>, 카테고리마다 <code>/c/&lt;key&gt;/</code> 정적 페이지({n_brand_pages}개 브랜드 + {n_category_pages}개 카테고리) — 각 페이지에 고유 <code>&lt;title&gt;</code>·<code>meta description</code>·<code>canonical</code>·<code>og:image</code>·JSON-LD·GenRank.com 원본 링크·측정 주차 표시</td></tr>
          <tr><th scope="row">단위 테스트</th><td><code>unittest</code> {n_tests}건 통과 (기존 38 + 다중 카테고리 13 + 주간 갱신 로직)</td></tr>
          <tr><th scope="row">보안</th><td>API 키는 환경변수 <code>GENRANK_API_KEY</code>로만 읽고 저장·출력하지 않음. 이 페이지와 <code>data.json</code>에는 키·개인정보가 없음</td></tr>
          <tr><th scope="row">역할 분담</th><td>Python 백테스트·통계 엔진(<code>shiftguard_core/</code>) + Windows .NET 8 WPF 앱(<code>wpf-app/</code>, <code>Channel&lt;T&gt;</code> Producer-Consumer) + 이 정적 웹 데모(<code>docs/</code>)</td></tr>
        </tbody>
      </table>
    </div>

    <h3>GenRank /matrix 표면 구성 (치과 기준)</h3>
    <div class="table-wrap">
      <table>
        <thead><tr><th scope="col">표면</th><th scope="col">model_id</th><th scope="col" class="num">가중치</th><th scope="col">역할</th></tr></thead>
        <tbody>
          {surface_rows}
        </tbody>
      </table>
    </div>
    <p class="table-note">/matrix 최근 4주 창: {e(dental["matrix"]["window"]["from_week"])}–{e(dental["matrix"]["window"]["to_week"])} · 행 {dental["matrix"]["rows"]}개 · 치과 행당 시도 {dental["matrix"]["trials_per_row"]}회, 쇼핑 앱 행당 시도 {shopping["matrix"]["trials_per_row"]}회.</p>
  </section>

  <section id="data" aria-labelledby="h-data">
    <h2 id="h-data">7. 데이터 출처와 API</h2>
    <p><strong>출처: GenRank.com</strong> — 2026-12-28에 GenRank.com 공개 API v2(한국어 지수)에서 수집한 공개 스냅샷입니다. 모든 수치는 <code>data/multi_category_backtest_report.json</code>과 <code>data/snapshots/</code>의 실제 응답만으로 계산했으며 지어낸 값은 없습니다.</p>

    <h3>표 7. 이번 백테스트에 사용한 API 호출 8회</h3>
    <div class="table-wrap">
      <table>
        <thead><tr><th scope="col" class="num">실행 시각 (KST)</th><th scope="col">카테고리</th><th scope="col">경로 · 쿼리</th><th scope="col" class="num">HTTP</th></tr></thead>
        <tbody>
          {''.join(prov_rows)}
        </tbody>
      </table>
    </div>

    <h3>원본 응답 URL (스냅샷 메타데이터)</h3>
    <ul class="url-list">
      {''.join(provenance_urls)}
    </ul>

    <h3>GenRank.com 원본 페이지와 링크</h3>
    <ul class="link-list">
      <li>치과 카테고리: <a href="https://www.genrank.com/ko-kr/c/services-health-dental" target="_blank" rel="noopener">https://www.genrank.com/ko-kr/c/services-health-dental</a></li>
      <li>쇼핑 앱 및 오픈마켓 카테고리: <a href="https://www.genrank.com/ko-kr/c/software-ecommerce-shopping" target="_blank" rel="noopener">https://www.genrank.com/ko-kr/c/software-ecommerce-shopping</a></li>
      <li>GenRank API v2 문서: <a href="{e(API_DOCS_URL)}" target="_blank" rel="noopener">{e(API_DOCS_URL)}</a></li>
      <li>GenRank.com 방법론: <a href="{e(GENRANK_METHODOLOGY_URL)}" target="_blank" rel="noopener">{e(GENRANK_METHODOLOGY_URL)}</a></li>
      <li>GenRank.com 한국어 홈: <a href="{e(GENRANK_KO_URL)}" target="_blank" rel="noopener">{e(GENRANK_KO_URL)}</a></li>
      <li>공모전 안내: <a href="{e(GENRANK_CONTEST_URL)}" target="_blank" rel="noopener">{e(GENRANK_CONTEST_URL)}</a></li>
      <li>시연 영상 (YouTube): <a href="{e(YOUTUBE_URL)}" target="_blank" rel="noopener">{e(YOUTUBE_URL)}</a></li>
      <li>소스 저장소: <a href="{e(REPO_URL)}" target="_blank" rel="noopener">{e(REPO_URL)}</a></li>
      <li>브랜드별 11주 리포트 (예): <a href="{e(brand_href("머스트잇-mustit"))}">/b/머스트잇-mustit/</a> · <a href="{e(brand_href("쿠팡"))}">/b/쿠팡/</a> — 상위 20위 40개 브랜드 각각</li>
      <li>카테고리별 리포트: <a href="{e(category_href("services-health-dental"))}">/c/services-health-dental/</a> · <a href="{e(category_href("software-ecommerce-shopping"))}">/c/software-ecommerce-shopping/</a></li>
    </ul>
    <p class="table-note">브랜드명 링크는 스냅샷의 브랜드 slug로 만든 GenRank.com 브랜드 페이지(<code>https://www.genrank.com/ko-kr/e/&lt;slug&gt;</code>)입니다. 측정 주차 {e(week_start)}, methodology_version {e(method_version)}.</p>
  </section>
</main>

<footer class="site-footer">
  <div class="wrap">
    <p><strong>출처: GenRank.com</strong> · {e(DISCLAIMER)}</p>
    <p>측정 주차 {e(week_start)} (직전 {e(previous_week)}) · methodology_version {e(method_version)} · 데이터 수집 2026-12-28 · 정적 생성 {e(generated_at)}</p>
    <p>이 페이지는 공개 스냅샷만으로 오프라인 생성되었으며 API 키·비밀값·개인정보를 포함하지 않습니다. · <a href="{e(REPO_URL)}" target="_blank" rel="noopener">GitHub 저장소</a> · <a href="{e(YOUTUBE_URL)}" target="_blank" rel="noopener">시연 영상</a> · <a href="{e(GENRANK_KO_URL)}" target="_blank" rel="noopener">GenRank.com</a></p>
  </div>
</footer>
<script src="./app.js" defer></script>
</body>
</html>
"""
    return html_doc


def main() -> None:
    with open(REPORT_PATH, encoding="utf-8") as f:
        report = json.load(f)
    history = load_history_snapshots()
    data_out = build_data_out(report, history)
    html_doc = build_html(report, history, data_out)

    DOCS_DIR.mkdir(parents=True, exist_ok=True)
    (DOCS_DIR / "index.html").write_text(html_doc, encoding="utf-8")
    (DOCS_DIR / "data.json").write_text(
        json.dumps(data_out, ensure_ascii=False, separators=(",", ":")), encoding="utf-8"
    )
    (DOCS_DIR / ".nojekyll").write_text("", encoding="utf-8")
    (DOCS_DIR / "favicon.svg").write_text(FAVICON_SVG, encoding="utf-8")
    (DOCS_DIR / "robots.txt").write_text(
        "User-agent: *\nAllow: /\n\nSitemap: " + SITE_URL + "sitemap.xml\n", encoding="utf-8"
    )

    # ---- Per-category and per-brand static pages (own title/description/canonical/og:image) ----
    for sub in (BRAND_DIR, CATEGORY_DIR):
        target = DOCS_DIR / sub
        if target.exists():
            shutil.rmtree(target)
    generated_at = report["generated_at"]
    brand_count = 0
    sitemap_urls = [SITE_URL]
    for ck in CATEGORY_ORDER:
        c = report["categories"][ck]
        cat_dir = DOCS_DIR / CATEGORY_DIR / ck
        cat_dir.mkdir(parents=True, exist_ok=True)
        (cat_dir / "index.html").write_text(
            build_category_page_html(report, ck, history, generated_at), encoding="utf-8"
        )
        sitemap_urls.append(SITE_URL + CATEGORY_DIR + "/" + quote(ck, safe="") + "/")
        weeks = history.get(ck, {}).get("weeks", [])
        series = history.get(ck, {}).get("series", {})
        for item in c["latest_edition_view"]["items"]:
            slug = item["slug"]
            brand_dir = DOCS_DIR / BRAND_DIR / slug
            brand_dir.mkdir(parents=True, exist_ok=True)
            (brand_dir / "index.html").write_text(
                build_brand_page_html(report, ck, item, weeks, series, generated_at), encoding="utf-8"
            )
            sitemap_urls.append(SITE_URL + BRAND_DIR + "/" + quote(slug, safe="") + "/")
            brand_count += 1

    lastmod = str(report.get("generated_at", ""))[:10] or "2026-12-28"
    sitemap_entries = "".join(
        "  <url>\n"
        f"    <loc>{html.escape(u, quote=True)}</loc>\n"
        f"    <lastmod>{lastmod}</lastmod>\n"
        "    <changefreq>weekly</changefreq>\n"
        f"    <priority>{'0.9' if u == SITE_URL else ('0.7' if '/c/' in u else '0.6')}</priority>\n"
        "  </url>\n"
        for u in sitemap_urls
    )
    (DOCS_DIR / "sitemap.xml").write_text(
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        f"{sitemap_entries}"
        "</urlset>\n",
        encoding="utf-8",
    )
    print(f"wrote {DOCS_DIR / 'index.html'} ({len(html_doc.encode('utf-8')):,} bytes)")
    print(f"wrote {DOCS_DIR / 'data.json'} ({(DOCS_DIR / 'data.json').stat().st_size:,} bytes)")
    print(f"wrote {DOCS_DIR / '.nojekyll'}")
    print(f"wrote {DOCS_DIR / 'favicon.svg'}")
    print(f"wrote {DOCS_DIR / 'robots.txt'}")
    print(f"wrote {DOCS_DIR / 'sitemap.xml'} ({len(sitemap_urls)} URLs)")
    print(f"wrote {len(CATEGORY_ORDER)} category pages + {brand_count} brand pages")


if __name__ == "__main__":
    main()
