#!/usr/bin/env python3
"""Render docs/og-image.png (1200x630 Open Graph card) from the real backtest report.

Every number on the image is read from data/multi_category_backtest_report.json;
nothing is invented. Requires Pillow and a Korean-capable font (Noto Sans CJK KR
on Linux, or a system fallback on Windows/macOS).

Usage:
    python3 tools/make_og_image.py
"""
from __future__ import annotations

import json
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
REPORT_PATH = ROOT / "data" / "multi_category_backtest_report.json"
OUT_PATH = ROOT / "docs" / "og-image.png"

SANS_CANDIDATES = [
    "/usr/share/fonts/pickle-hwp/NotoSansCJKkr-Regular.ttf",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    "/System/Library/Fonts/AppleSDGothicNeo.ttc",
    "C:/Windows/Fonts/malgun.ttf",
    "/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf",
]
MONO_CANDIDATES = [
    "/usr/share/fonts/pickle-hwp/NotoSansMonoCJKkr-Regular.ttf",
    "C:/Windows/Fonts/consola.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationMono-Regular.ttf",
]

W, H = 1200, 630
M = 64

BG = (251, 251, 249)
TEXT = (24, 33, 43)
MUTED = (90, 102, 114)
LINE = (215, 221, 227)
LINE_SOFT = (232, 236, 240)
ACCENT = (31, 77, 58)
SIGNAL = (20, 83, 45)


def _first_existing(paths: list[str]) -> str:
    for p in paths:
        if Path(p).exists():
            return p
    raise SystemExit("No usable font found. Tried: " + ", ".join(paths))


SANS = _first_existing(SANS_CANDIDATES)
MONO = _first_existing(MONO_CANDIDATES) if any(Path(p).exists() for p in MONO_CANDIDATES) else SANS

_font_cache: dict[tuple[str, int], ImageFont.FreeTypeFont] = {}


def font(size: int, mono: bool = False) -> ImageFont.FreeTypeFont:
    key = ("mono" if mono else "sans", size)
    if key not in _font_cache:
        _font_cache[key] = ImageFont.truetype(MONO if mono else SANS, size)
    return _font_cache[key]


def pct1(x: float) -> str:
    return f"{x * 100:.1f}%"


def draw_text(
    draw: ImageDraw.ImageDraw,
    xy: tuple[int, int],
    text: str,
    size: int,
    fill=TEXT,
    bold: bool = False,
    mono: bool = False,
    anchor: str = "la",
    max_width: int | None = None,
) -> int:
    while True:
        f = font(size, mono)
        width = draw.textlength(text, font=f)
        if max_width is None or width <= max_width or size <= 12:
            break
        size -= 1
    stroke = 1 if bold and size < 40 else (2 if bold else 0)
    draw.text(xy, text, font=f, fill=fill, anchor=anchor, stroke_width=stroke, stroke_fill=fill)
    return size


def main() -> None:
    report = json.loads(REPORT_PATH.read_text(encoding="utf-8"))
    pooled = report["pooled"]
    base = pooled["metrics"]["baseline_delta2"]
    prop = pooled["metrics"]["combined_default"]
    meta = report["categories_meta"][0]
    week_start = meta["week_start"]
    method_version = meta["methodology_version"]
    weeks_kept = meta["weeks_kept"]
    events_total = pooled["coverage"]["events_total"]
    n_cat = report.get("category_count", len(report["categories_meta"]))

    fa_b = pct1(base["false_alarm_rate"]["rate"])
    fa_c = pct1(prop["false_alarm_rate"]["rate"])
    red = prop["false_alarm_reduction_relative"] or 0.0
    red_txt = f"상대 {abs(red) * 100:.1f}% 감소" + (" · 목표 ≥40% 미달" if red < 0.40 else "")
    sig_b = str(base["signals_fired"])
    sig_c = str(prop["signals_fired"])
    alarm_red = pct1(prop["alarm_reduction_rate"])
    prec_b = pct1(base["precision"]["rate"])
    prec_c = pct1(prop["precision"]["rate"])
    rec = pct1(prop["recall"]["rate"])
    rec_n = prop["recall"]["count"]
    rec_d = prop["recall"]["total"]

    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)

    # Top eyebrow
    draw_text(
        d, (M, 46),
        f"GenRank.com 공개 API v2 실측 · 측정 주차 {week_start} · methodology {method_version}",
        21, fill=MUTED, mono=True, max_width=W - 2 * M,
    )

    # Title + subtitle
    draw_text(d, (M, 82), "GenRank ShiftGuard", 80, fill=TEXT, bold=True)
    draw_text(
        d, (M, 190),
        "AI 추천 순위 주간 변동 판별 — SIGNAL / NOISE / 표본 부족",
        31, fill=TEXT, max_width=W - 2 * M,
    )

    d.line([(M, 262), (W - M, 262)], fill=LINE, width=2)

    # KPI columns
    cols = [
        (M, 330, "통합 오경보율 (Wilson+MAD 기본)", f"{fa_b} → {fa_c}", red_txt),
        (432, 350, "SIGNAL 수 (경보)", f"{sig_b} → {sig_c}", f"{alarm_red} 감소 · 정밀도 {prec_b} → {prec_c}"),
        (800, 336, "재현율 (지속 변동 포착)", rec, f"{rec_n}/{rec_d} · 한계까지 그대로 공개"),
    ]
    d.line([(408, 292), (408, 424)], fill=LINE_SOFT, width=1)
    d.line([(776, 292), (776, 424)], fill=LINE_SOFT, width=1)
    for x, maxw, label, value, sub in cols:
        draw_text(d, (x, 290), label, 21, fill=MUTED, max_width=maxw)
        draw_text(d, (x, 326), value, 46, fill=ACCENT, bold=True, mono=True, max_width=maxw)
        draw_text(d, (x, 394), sub, 19, fill=MUTED, max_width=maxw)

    d.line([(M, 450), (W - M, 450)], fill=LINE, width=2)

    # Bottom lines
    draw_text(
        d, (M, 470),
        "출처: GenRank.com · GenRank 순위는 AI 추천 언급 기준이며 제품 품질·매출 순위가 아닙니다.",
        21, fill=TEXT, max_width=W - 2 * M,
    )
    draw_text(
        d, (M, 510),
        "tsnano99-source.github.io/genrank-shiftguard",
        22, fill=ACCENT, bold=True, mono=False, max_width=560,
    )
    draw_text(
        d, (W - M, 512),
        f"{n_cat}개 카테고리 · {weeks_kept}주 · 이벤트 {events_total}건 · MIT",
        20, fill=MUTED, anchor="ra", max_width=470,
    )
    draw_text(
        d, (M, 560),
        "Wilson 95% CI + MAD Robust Z-score · Python 3 백테스트 · .NET 8 WPF · 정적 웹 리포트",
        19, fill=MUTED, max_width=W - 2 * M,
    )

    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    img.save(OUT_PATH, format="PNG", optimize=True)
    print(f"wrote {OUT_PATH} ({OUT_PATH.stat().st_size:,} bytes, {W}x{H})")


if __name__ == "__main__":
    main()
