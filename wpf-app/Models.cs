using System.Text.Json.Serialization;

namespace GenRankShiftGuard;

/// <summary>Signal / Noise / 표본 부족 — the three states shown as a badge.</summary>
public enum ShiftClassification
{
    Signal,
    Noise,
    InsufficientSample
}

/// <summary>One row of the latest GenRank.com ranking with its ShiftGuard verdict.</summary>
public sealed class RankItem
{
    public int Rank { get; init; }
    public int? PreviousRank { get; init; }
    public string Name { get; init; } = "";
    public string Slug { get; init; } = "";
    public double Score { get; init; }
    public int? DeltaRank { get; init; }
    public ShiftClassification Label { get; init; }
    public double? RobustZ { get; init; }
    public string RobustStatus { get; init; } = "";
    public double? WilsonLower { get; init; }
    public double? WilsonUpper { get; init; }
    public bool? WilsonSeparated { get; init; }
    public IReadOnlyList<string> Reasons { get; init; } = Array.Empty<string>();
    public string PublicUrl { get; init; } = "";

    public string LabelText => Label switch
    {
        ShiftClassification.Signal => "Signal",
        ShiftClassification.Noise => "Noise",
        _ => "표본 부족"
    };

    public string DeltaText => DeltaRank is null
        ? "—"
        : DeltaRank.Value > 0 ? $"+{DeltaRank.Value}" : DeltaRank.Value.ToString();

    public string ScoreText => Score.ToString("0.###");

    public string RobustZText
    {
        get
        {
            if (RobustZ is not null)
            {
                return $"{RobustZ.Value:+0.00;-0.00;0.00}";
            }
            return RobustStatus == "zero_mad_shift" ? "∞ (MAD=0)" : "—";
        }
    }

    public string WilsonText => WilsonLower is null || WilsonUpper is null
        ? "—"
        : $"{WilsonLower.Value * 100:0.0}% ~ {WilsonUpper.Value * 100:0.0}%";

    public string ReasonText => string.Join(", ", Reasons);
}

/// <summary>Source attribution and edition metadata shown in the header/footer.</summary>
public sealed class SnapshotMeta
{
    public string SourceAttribution { get; init; } = "출처: GenRank.com";
    public string CategoryKey { get; init; } = "";
    public string CategoryName { get; init; } = "";
    public string Language { get; init; } = "ko";
    public string WeekStart { get; init; } = "";
    public string PreviousWeek { get; init; } = "";
    public string MethodologyVersion { get; init; } = "";
    public string SourceUrl { get; init; } = "";
    public string MatrixWindow { get; init; } = "";
    public int TotalRankedBrands { get; init; }
    public string FetchedAt { get; init; } = "";
}

// ---------------------------------------------------------------------------
// GenRank API v2 DTOs (snake_case JSON)
// ---------------------------------------------------------------------------

public sealed class CategoryRef
{
    [JsonPropertyName("key")] public string Key { get; set; } = "";
    [JsonPropertyName("name_ko")] public string? NameKo { get; set; }
    [JsonPropertyName("name_en")] public string? NameEn { get; set; }
    [JsonPropertyName("name_ja")] public string? NameJa { get; set; }
}

public sealed class CategoriesResponse
{
    [JsonPropertyName("total")] public int Total { get; set; }
    [JsonPropertyName("categories")] public List<CategorySummary> Categories { get; set; } = new();
}

public sealed class CategorySummary
{
    [JsonPropertyName("key")] public string Key { get; set; } = "";
    [JsonPropertyName("name_ko")] public string? NameKo { get; set; }
    [JsonPropertyName("name_en")] public string? NameEn { get; set; }
    [JsonPropertyName("questions")] public int Questions { get; set; }
    [JsonPropertyName("brands")] public int Brands { get; set; }
}

public sealed class RankingsResponse
{
    [JsonPropertyName("category")] public CategoryRef? Category { get; set; }
    [JsonPropertyName("week_start")] public string? WeekStart { get; set; }
    [JsonPropertyName("previous_week")] public string? PreviousWeek { get; set; }
    [JsonPropertyName("methodology_version")] public string? MethodologyVersion { get; set; }
    [JsonPropertyName("total")] public int Total { get; set; }
    [JsonPropertyName("offset")] public int Offset { get; set; }
    [JsonPropertyName("rankings")] public List<RankingRow> Rankings { get; set; } = new();
}

public sealed class RankingRow
{
    [JsonPropertyName("id")] public string Id { get; set; } = "";
    [JsonPropertyName("slug")] public string Slug { get; set; } = "";
    [JsonPropertyName("name")] public string Name { get; set; } = "";
    [JsonPropertyName("rank")] public int Rank { get; set; }
    [JsonPropertyName("score")] public double Score { get; set; }
    [JsonPropertyName("previous_rank")] public int? PreviousRank { get; set; }
}

public sealed class HistoryResponse
{
    [JsonPropertyName("category")] public CategoryRef? Category { get; set; }
    [JsonPropertyName("weeks")] public List<HistoryWeek> Weeks { get; set; } = new();
    [JsonPropertyName("entities")] public List<HistoryEntity> Entities { get; set; } = new();
    [JsonPropertyName("points")] public List<HistoryPoint> Points { get; set; } = new();
}

public sealed class HistoryWeek
{
    [JsonPropertyName("week_start")] public string WeekStart { get; set; } = "";
    [JsonPropertyName("methodology_version")] public string? MethodologyVersion { get; set; }
}

public sealed class HistoryEntity
{
    [JsonPropertyName("id")] public string Id { get; set; } = "";
    [JsonPropertyName("slug")] public string Slug { get; set; } = "";
    [JsonPropertyName("name")] public string Name { get; set; } = "";
    [JsonPropertyName("current_rank")] public int? CurrentRank { get; set; }
}

public sealed class HistoryPoint
{
    [JsonPropertyName("week_start")] public string WeekStart { get; set; } = "";
    [JsonPropertyName("entity_id")] public string EntityId { get; set; } = "";
    [JsonPropertyName("rank")] public int Rank { get; set; }
    [JsonPropertyName("score")] public double Score { get; set; }
}

public sealed class MatrixResponse
{
    [JsonPropertyName("category")] public CategoryRef? Category { get; set; }
    [JsonPropertyName("window")] public MatrixWindow? Window { get; set; }
    [JsonPropertyName("surfaces")] public List<MatrixSurface> Surfaces { get; set; } = new();
    [JsonPropertyName("rows")] public List<MatrixRow> Rows { get; set; } = new();
}

public sealed class MatrixWindow
{
    [JsonPropertyName("from_week")] public string FromWeek { get; set; } = "";
    [JsonPropertyName("to_week")] public string ToWeek { get; set; } = "";
}

public sealed class MatrixSurface
{
    [JsonPropertyName("model_id")] public string ModelId { get; set; } = "";
    [JsonPropertyName("name")] public string Name { get; set; } = "";
    [JsonPropertyName("weight")] public double Weight { get; set; }
}

public sealed class MatrixRow
{
    [JsonPropertyName("id")] public string Id { get; set; } = "";
    [JsonPropertyName("slug")] public string Slug { get; set; } = "";
    [JsonPropertyName("name")] public string Name { get; set; } = "";
    [JsonPropertyName("rank")] public int? Rank { get; set; }
    [JsonPropertyName("total")] public MatrixTotals? Total { get; set; }
}

public sealed class MatrixTotals
{
    [JsonPropertyName("trials")] public int Trials { get; set; }
    [JsonPropertyName("mentions")] public int Mentions { get; set; }
}
