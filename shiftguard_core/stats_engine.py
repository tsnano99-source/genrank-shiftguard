"""Statistical core of GenRank ShiftGuard (Python 3 standard library only).

Three non-parametric tools, chosen because weekly AI-recommendation ranks are
ordinal, heavy-tailed and measured on small samples:

1. Wilson score interval (Wilson, 1927; Brown, Cai & DasGupta, 2001)
   95% confidence interval for a binomial proportion. Unlike the Wald interval
   it stays valid when n is small or p is near 0/1.
       (p + z^2/2n ± z * sqrt(p(1-p)/n + z^2/4n^2)) / (1 + z^2/n)

2. MAD-based robust Z-score (Shewhart SPC idea; Leys et al., 2013)
       Z_robust = 0.6745 * (x_t - median(x)) / MAD(x)
   Median and MAD resist masking by extreme rank spikes. Needs at least
   ``MIN_HISTORY_SAMPLES`` (4) historical points; otherwise
   ``insufficient_sample``.

3. Spearman rank correlation rho (average ranks for ties, non-parametric)
   Measures how much the whole ranking structure shifted between two weeks.

``classify_shift`` combines the baseline rule (|Δrank| >= 2) with the robust
Z-score gate and the Wilson interval gate into SIGNAL / NOISE /
INSUFFICIENT_SAMPLE.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Sequence

Z_95 = 1.959963984540054
MAD_SCALE = 0.6745
ROBUST_Z_THRESHOLD = 3.5
MIN_HISTORY_SAMPLES = 4
BASELINE_DELTA_THRESHOLD = 2

SIGNAL = "SIGNAL"
NOISE = "NOISE"
INSUFFICIENT_SAMPLE = "INSUFFICIENT_SAMPLE"


# --------------------------------------------------------------------------- Wilson
@dataclass(frozen=True)
class WilsonInterval:
    """95% Wilson score interval for k successes out of n trials."""

    k: int
    n: int
    lower: float
    upper: float
    center: float
    z: float = Z_95

    def overlaps(self, other: "WilsonInterval") -> bool:
        return not (self.upper < other.lower or other.upper < self.lower)

    @property
    def width(self) -> float:
        return self.upper - self.lower

    def as_dict(self) -> dict:
        return {
            "k": self.k,
            "n": self.n,
            "point": round(self.k / self.n, 6) if self.n else None,
            "lower": round(self.lower, 6),
            "upper": round(self.upper, 6),
            "z": self.z,
        }


def wilson_score_interval(k: int, n: int, z: float = Z_95) -> WilsonInterval:
    """Wilson score interval. n == 0 returns the uninformative [0, 1]."""
    k = int(k)
    n = int(n)
    if n <= 0:
        return WilsonInterval(k=max(k, 0), n=0, lower=0.0, upper=1.0, center=0.5, z=z)
    if k < 0 or k > n:
        raise ValueError(f"k must satisfy 0 <= k <= n (got k={k}, n={n})")
    p = k / n
    z2 = z * z
    denom = 1.0 + z2 / n
    center = (p + z2 / (2.0 * n)) / denom
    half = (z * math.sqrt(p * (1.0 - p) / n + z2 / (4.0 * n * n))) / denom
    lower = max(0.0, center - half)
    upper = min(1.0, center + half)
    return WilsonInterval(k=k, n=n, lower=lower, upper=upper, center=center, z=z)


def wilson_separated(a: WilsonInterval | None, b: WilsonInterval | None) -> bool | None:
    """True if two 95% Wilson intervals do not overlap; None when not computable."""
    if a is None or b is None:
        return None
    return not a.overlaps(b)


# --------------------------------------------------------------------------- MAD
@dataclass(frozen=True)
class RobustZ:
    z: float | None
    median: float | None
    mad: float | None
    n: int
    status: str  # "ok" | "insufficient_sample" | "zero_mad_stable" | "zero_mad_shift"

    def is_outlier(self, threshold: float = ROBUST_Z_THRESHOLD) -> bool:
        if self.status == "zero_mad_shift":
            return True
        if self.z is None:
            return False
        return abs(self.z) >= threshold

    def as_dict(self) -> dict:
        return {
            "z": None if self.z is None else round(self.z, 4),
            "median": None if self.median is None else round(self.median, 4),
            "mad": None if self.mad is None else round(self.mad, 4),
            "n": self.n,
            "status": self.status,
        }


def median(values: Sequence[float]) -> float:
    ordered = sorted(float(v) for v in values)
    n = len(ordered)
    if n == 0:
        raise ValueError("median() of empty sequence")
    mid = n // 2
    if n % 2:
        return ordered[mid]
    return (ordered[mid - 1] + ordered[mid]) / 2.0


def median_absolute_deviation(values: Sequence[float], center: float | None = None) -> float:
    if len(values) == 0:
        raise ValueError("MAD of empty sequence")
    med = median(values) if center is None else float(center)
    return median([abs(float(v) - med) for v in values])


def mad_robust_z_score(
    values: Sequence[float],
    current: float,
    min_samples: int = MIN_HISTORY_SAMPLES,
    scale: float = MAD_SCALE,
) -> RobustZ:
    """Robust Z-score of ``current`` against the historical ``values``.

    * fewer than ``min_samples`` (default 4) values -> status ``insufficient_sample``
    * MAD == 0: current == median -> ``zero_mad_stable`` (z = 0.0);
      current != median -> ``zero_mad_shift`` (z is undefined but the point is
      maximally surprising against a perfectly flat history, so is_outlier=True)
    """
    vals = [float(v) for v in values]
    n = len(vals)
    if n == 0:
        return RobustZ(z=None, median=None, mad=None, n=0, status="insufficient_sample")
    med = median(vals)
    mad = median_absolute_deviation(vals, med)
    if n < min_samples:
        return RobustZ(z=None, median=med, mad=mad, n=n, status="insufficient_sample")
    cur = float(current)
    if mad == 0.0:
        if cur == med:
            return RobustZ(z=0.0, median=med, mad=0.0, n=n, status="zero_mad_stable")
        return RobustZ(z=None, median=med, mad=0.0, n=n, status="zero_mad_shift")
    z = scale * (cur - med) / mad
    return RobustZ(z=z, median=med, mad=mad, n=n, status="ok")


# --------------------------------------------------------------------------- Spearman
def _average_ranks(values: Sequence[float]) -> list[float]:
    n = len(values)
    order = sorted(range(n), key=lambda i: values[i])
    ranks = [0.0] * n
    i = 0
    while i < n:
        j = i
        while j + 1 < n and values[order[j + 1]] == values[order[i]]:
            j += 1
        avg_rank = (i + j) / 2.0 + 1.0
        for k in range(i, j + 1):
            ranks[order[k]] = avg_rank
        i = j + 1
    return ranks


def spearman_rho(x: Sequence[float], y: Sequence[float]) -> float | None:
    """Spearman rank correlation with average ranks for ties.

    Returns None when undefined (n < 2, unequal lengths raise ValueError, or
    either series is constant).
    """
    if len(x) != len(y):
        raise ValueError("spearman_rho: x and y must have the same length")
    n = len(x)
    if n < 2:
        return None
    if len(set(x)) == 1 or len(set(y)) == 1:
        return None
    rx = _average_ranks(x)
    ry = _average_ranks(y)
    mx = sum(rx) / n
    my = sum(ry) / n
    num = sum((a - mx) * (b - my) for a, b in zip(rx, ry))
    den_x = sum((a - mx) ** 2 for a in rx)
    den_y = sum((b - my) ** 2 for b in ry)
    if den_x == 0 or den_y == 0:
        return None
    rho = num / math.sqrt(den_x * den_y)
    return max(-1.0, min(1.0, rho))


# --------------------------------------------------------------------------- classification
@dataclass(frozen=True)
class ShiftResult:
    label: str
    baseline_alarm: bool
    delta_rank: int
    robust: RobustZ | None = None
    wilson_self: WilsonInterval | None = None
    wilson_rival: WilsonInterval | None = None
    wilson_separated: bool | None = None
    reasons: tuple[str, ...] = field(default_factory=tuple)

    @property
    def is_signal(self) -> bool:
        return self.label == SIGNAL

    def as_dict(self) -> dict:
        return {
            "label": self.label,
            "baseline_alarm": self.baseline_alarm,
            "delta_rank": self.delta_rank,
            "robust": None if self.robust is None else self.robust.as_dict(),
            "wilson_self": None if self.wilson_self is None else self.wilson_self.as_dict(),
            "wilson_rival": None if self.wilson_rival is None else self.wilson_rival.as_dict(),
            "wilson_separated": self.wilson_separated,
            "reasons": list(self.reasons),
        }


def classify_shift(
    delta_rank: int,
    history_values: Sequence[float],
    current_value: float,
    *,
    wilson_self: WilsonInterval | None = None,
    wilson_rival: WilsonInterval | None = None,
    baseline_threshold: int = BASELINE_DELTA_THRESHOLD,
    min_samples: int = MIN_HISTORY_SAMPLES,
    z_threshold: float = ROBUST_Z_THRESHOLD,
    use_mad: bool = True,
    use_wilson: bool = True,
    wilson_missing_policy: str = "abstain",
) -> ShiftResult:
    """Classify one weekly rank shift.

    delta_rank     : previous_rank - current_rank (positive = moved up)
    history_values : the brand's earlier monitored values (weekly ranks), oldest->newest
    current_value  : today's monitored value (current rank)
    wilson_self / wilson_rival : 95% Wilson intervals of the brand's inclusion rate
                     and of the brand that held its new rank before the shift.
    wilson_missing_policy : "abstain" (an unavailable interval does not block a
                     signal) or "insufficient" (no interval -> INSUFFICIENT_SAMPLE)

    Decision order:
      1. |delta_rank| < baseline_threshold          -> NOISE (not a candidate alarm)
      2. fewer than min_samples history points      -> INSUFFICIENT_SAMPLE
      3. MAD gate (use_mad): robust z < z_threshold -> NOISE
      4. Wilson gate (use_wilson): intervals overlap -> NOISE
      5. otherwise                                  -> SIGNAL
    """
    baseline_alarm = abs(int(delta_rank)) >= int(baseline_threshold)
    delta = int(delta_rank)
    if not baseline_alarm:
        return ShiftResult(
            label=NOISE,
            baseline_alarm=False,
            delta_rank=delta,
            reasons=("delta_below_baseline_threshold",),
        )

    robust = mad_robust_z_score(history_values, current_value, min_samples=min_samples)
    if use_mad and len(history_values) < min_samples:
        return ShiftResult(
            label=INSUFFICIENT_SAMPLE,
            baseline_alarm=True,
            delta_rank=delta,
            robust=robust,
            wilson_self=wilson_self,
            wilson_rival=wilson_rival,
            reasons=(f"insufficient_history:t={robust.n}<{min_samples}",),
        )

    if use_mad and not robust.is_outlier(z_threshold):
        return ShiftResult(
            label=NOISE,
            baseline_alarm=True,
            delta_rank=delta,
            robust=robust,
            wilson_self=wilson_self,
            wilson_rival=wilson_rival,
            reasons=(f"robust_z_below_threshold:{z_threshold}",),
        )

    separated = wilson_separated(wilson_self, wilson_rival)
    if use_wilson:
        if separated is None:
            if wilson_missing_policy == "insufficient":
                return ShiftResult(
                    label=INSUFFICIENT_SAMPLE,
                    baseline_alarm=True,
                    delta_rank=delta,
                    robust=robust,
                    wilson_self=wilson_self,
                    wilson_rival=wilson_rival,
                    wilson_separated=None,
                    reasons=("wilson_interval_unavailable",),
                )
        elif separated is False:
            return ShiftResult(
                label=NOISE,
                baseline_alarm=True,
                delta_rank=delta,
                robust=robust,
                wilson_self=wilson_self,
                wilson_rival=wilson_rival,
                wilson_separated=False,
                reasons=("wilson_ci_overlap",),
            )

    reasons = ["robust_z_outlier" if use_mad else "mad_gate_disabled"]
    if use_wilson:
        reasons.append("wilson_ci_disjoint" if separated else "wilson_interval_unavailable_abstained")
    return ShiftResult(
        label=SIGNAL,
        baseline_alarm=True,
        delta_rank=delta,
        robust=robust,
        wilson_self=wilson_self,
        wilson_rival=wilson_rival,
        wilson_separated=separated,
        reasons=tuple(reasons),
    )
