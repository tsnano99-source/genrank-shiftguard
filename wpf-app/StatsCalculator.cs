using System.Globalization;

namespace GenRankShiftGuard;

/// <summary>
/// C# port of shiftguard_core/stats_engine.py (Wilson 1927, Leys et al. 2013 MAD robust Z,
/// Spearman rank correlation with average ranks). Keep the two implementations in step.
/// </summary>
public static class StatsCalculator
{
    public const double Z95 = 1.959963984540054;
    public const double MadScale = 0.6745;
    public const double RobustZThreshold = 3.5;
    public const int MinHistorySamples = 4;
    public const int BaselineDeltaThreshold = 2;

    public readonly record struct WilsonInterval(int K, int N, double Lower, double Upper, double Center, double Z)
    {
        public bool Overlaps(WilsonInterval other) => !(Upper < other.Lower || other.Upper < Lower);
        public double Width => Upper - Lower;
    }

    public sealed record RobustZ(double? Z, double? Median, double? Mad, int N, string Status)
    {
        public bool IsOutlier(double threshold = RobustZThreshold)
        {
            if (Status == "zero_mad_shift") return true;
            return Z.HasValue && Math.Abs(Z.Value) >= threshold;
        }
    }

    public sealed record ShiftResult(
        ShiftClassification Label,
        bool BaselineAlarm,
        int DeltaRank,
        RobustZ? Robust,
        WilsonInterval? WilsonSelf,
        WilsonInterval? WilsonRival,
        bool? WilsonSeparated,
        IReadOnlyList<string> Reasons);

    /// <summary>Wilson score interval. n == 0 returns the uninformative [0, 1].</summary>
    public static WilsonInterval WilsonScoreInterval(int k, int n, double z = Z95)
    {
        if (n <= 0)
        {
            return new WilsonInterval(Math.Max(k, 0), 0, 0.0, 1.0, 0.5, z);
        }
        if (k < 0 || k > n)
        {
            throw new ArgumentOutOfRangeException(nameof(k), $"k must satisfy 0 <= k <= n (k={k}, n={n})");
        }
        double p = (double)k / n;
        double z2 = z * z;
        double denom = 1.0 + z2 / n;
        double center = (p + z2 / (2.0 * n)) / denom;
        double half = (z * Math.Sqrt(p * (1.0 - p) / n + z2 / (4.0 * n * n))) / denom;
        double lower = Math.Max(0.0, center - half);
        double upper = Math.Min(1.0, center + half);
        return new WilsonInterval(k, n, lower, upper, center, z);
    }

    public static bool? AreWilsonSeparated(WilsonInterval? a, WilsonInterval? b)
    {
        if (a is null || b is null) return null;
        return !a.Value.Overlaps(b.Value);
    }

    public static double Median(IReadOnlyList<double> values)
    {
        if (values.Count == 0) throw new ArgumentException("median() of empty sequence", nameof(values));
        var ordered = values.OrderBy(v => v).ToArray();
        int n = ordered.Length;
        int mid = n / 2;
        return n % 2 == 1 ? ordered[mid] : (ordered[mid - 1] + ordered[mid]) / 2.0;
    }

    public static double MedianAbsoluteDeviation(IReadOnlyList<double> values, double? center = null)
    {
        if (values.Count == 0) throw new ArgumentException("MAD of empty sequence", nameof(values));
        double med = center ?? Median(values);
        var deviations = values.Select(v => Math.Abs(v - med)).ToArray();
        return Median(deviations);
    }

    /// <summary>
    /// Robust Z-score of <paramref name="current"/> against historical <paramref name="values"/>.
    /// Fewer than minSamples values -> insufficient_sample.
    /// MAD == 0: current == median -> zero_mad_stable (z = 0);
    ///           current != median -> zero_mad_shift (z undefined, flagged as outlier).
    /// </summary>
    public static RobustZ MadRobustZScore(IReadOnlyList<double> values, double current, int minSamples = MinHistorySamples)
    {
        int n = values.Count;
        if (n == 0)
        {
            return new RobustZ(null, null, null, 0, "insufficient_sample");
        }
        double med = Median(values);
        double mad = MedianAbsoluteDeviation(values, med);
        if (n < minSamples)
        {
            return new RobustZ(null, med, mad, n, "insufficient_sample");
        }
        if (mad == 0.0)
        {
            return Math.Abs(current - med) < 1e-12
                ? new RobustZ(0.0, med, 0.0, n, "zero_mad_stable")
                : new RobustZ(null, med, 0.0, n, "zero_mad_shift");
        }
        double z = MadScale * (current - med) / mad;
        return new RobustZ(z, med, mad, n, "ok");
    }

    private static double[] AverageRanks(IReadOnlyList<double> values)
    {
        int n = values.Count;
        var order = Enumerable.Range(0, n).OrderBy(i => values[i]).ToArray();
        var ranks = new double[n];
        int i = 0;
        while (i < n)
        {
            int j = i;
            while (j + 1 < n && values[order[j + 1]] == values[order[i]])
            {
                j++;
            }
            double avgRank = (i + j) / 2.0 + 1.0;
            for (int k = i; k <= j; k++)
            {
                ranks[order[k]] = avgRank;
            }
            i = j + 1;
        }
        return ranks;
    }

    /// <summary>Spearman rank correlation (average ranks for ties). Returns null when undefined.</summary>
    public static double? SpearmanRho(IReadOnlyList<double> x, IReadOnlyList<double> y)
    {
        if (x.Count != y.Count) throw new ArgumentException("spearman_rho: x and y must have the same length");
        int n = x.Count;
        if (n < 2) return null;
        if (x.Distinct().Count() == 1 || y.Distinct().Count() == 1) return null;
        var rx = AverageRanks(x);
        var ry = AverageRanks(y);
        double mx = rx.Average();
        double my = ry.Average();
        double num = 0, denX = 0, denY = 0;
        for (int i = 0; i < n; i++)
        {
            double dx = rx[i] - mx;
            double dy = ry[i] - my;
            num += dx * dy;
            denX += dx * dx;
            denY += dy * dy;
        }
        if (denX == 0 || denY == 0) return null;
        double rho = num / Math.Sqrt(denX * denY);
        return Math.Max(-1.0, Math.Min(1.0, rho));
    }

    /// <summary>
    /// Classify one weekly rank shift.
    /// deltaRank = previous_rank - current_rank (positive = moved up).
    /// Decision order: baseline threshold -> history length -> MAD gate -> Wilson gate -> SIGNAL.
    /// </summary>
    public static ShiftResult ClassifyShift(
        int deltaRank,
        IReadOnlyList<double> historyValues,
        double currentValue,
        WilsonInterval? wilsonSelf = null,
        WilsonInterval? wilsonRival = null,
        bool useMad = true,
        bool useWilson = true,
        string wilsonMissingPolicy = "abstain",
        int baselineThreshold = BaselineDeltaThreshold,
        int minSamples = MinHistorySamples,
        double zThreshold = RobustZThreshold)
    {
        bool baselineAlarm = Math.Abs(deltaRank) >= baselineThreshold;
        if (!baselineAlarm)
        {
            return new ShiftResult(ShiftClassification.Noise, false, deltaRank, null, wilsonSelf, wilsonRival, null,
                new[] { "delta_below_baseline_threshold" });
        }

        var robust = MadRobustZScore(historyValues, currentValue, minSamples);
        if (useMad && historyValues.Count < minSamples)
        {
            return new ShiftResult(ShiftClassification.InsufficientSample, true, deltaRank, robust, wilsonSelf, wilsonRival, null,
                new[] { $"insufficient_history:t={robust.N}<{minSamples}" });
        }

        if (useMad && !robust.IsOutlier(zThreshold))
        {
            return new ShiftResult(ShiftClassification.Noise, true, deltaRank, robust, wilsonSelf, wilsonRival, null,
                new[] { $"robust_z_below_threshold:{zThreshold.ToString(CultureInfo.InvariantCulture)}" });
        }

        bool? separated = AreWilsonSeparated(wilsonSelf, wilsonRival);
        if (useWilson)
        {
            if (separated is null)
            {
                if (wilsonMissingPolicy == "insufficient")
                {
                    return new ShiftResult(ShiftClassification.InsufficientSample, true, deltaRank, robust, wilsonSelf, wilsonRival, null,
                        new[] { "wilson_interval_unavailable" });
                }
            }
            else if (separated == false)
            {
                return new ShiftResult(ShiftClassification.Noise, true, deltaRank, robust, wilsonSelf, wilsonRival, false,
                    new[] { "wilson_ci_overlap" });
            }
        }

        var reasons = new List<string> { useMad ? "robust_z_outlier" : "mad_gate_disabled" };
        if (useWilson)
        {
            reasons.Add(separated == true ? "wilson_ci_disjoint" : "wilson_interval_unavailable_abstained");
        }
        return new ShiftResult(ShiftClassification.Signal, true, deltaRank, robust, wilsonSelf, wilsonRival, separated, reasons);
    }
}
