using System.Collections.ObjectModel;
using System.Diagnostics;
using System.Runtime.CompilerServices;
using System.Threading.Channels;
using CommunityToolkit.Mvvm.ComponentModel;
using CommunityToolkit.Mvvm.Input;

namespace GenRankShiftGuard;

/// <summary>
/// MVVM view model. Data collection is a producer-consumer pipeline over a bounded
/// System.Threading.Channels.Channel&lt;FetchJob&gt;:
///   Producer : writes the 3 GenRank jobs (history, rankings, matrix) with backpressure
///   Consumer : reads jobs one by one, fetches through the caching client
///   Compute  : Task.Run — Wilson / MAD robust Z / classification off the UI thread
///   Apply    : marshalled back to the UI thread via the injected dispatcher
/// The UI thread never waits on I/O or on the statistics.
/// </summary>
public sealed class MainWindowViewModel : ObservableObject
{
    public const string DefaultCategoryKey = "services-health-dental";
    private const string DefaultLanguage = "ko";

    private readonly ShiftGuardClient _client;
    private readonly Action<Action> _uiInvoke;
    private readonly string _categoryKey;
    private readonly string _language;

    private string _categoryName = "";
    private string _weekStart = "";
    private string _previousWeek = "";
    private string _methodologyVersion = "";
    private string _sourceAttribution = "출처: GenRank.com";
    private string _sourceUrl = "https://www.genrank.com/ko-kr/c/services-health-dental";
    private string _matrixWindow = "";
    private string _statusText = "준비";
    private string _cacheStatusText = "";
    private bool _isBusy;
    private bool _newWeekChecked;
    private bool _pendingNewWeekReload;
    private int _signalCount;
    private int _noiseCount;
    private int _insufficientCount;
    private double _lastElapsedMs;

    public ObservableCollection<RankItem> Items { get; } = new();

    public IAsyncRelayCommand LoadCommand { get; }

    public MainWindowViewModel(Action<Action> uiInvoke, ShiftGuardClient? client = null, string? categoryKey = null, string? language = null)
    {
        _uiInvoke = uiInvoke;
        _client = client ?? new ShiftGuardClient();
        _categoryKey = categoryKey ?? Environment.GetEnvironmentVariable("GENRANK_CATEGORY_KEY") ?? DefaultCategoryKey;
        _language = language ?? DefaultLanguage;
        _sourceUrl = ShiftGuardClient.PublicCategoryUrl(_categoryKey, _language);
        LoadCommand = new AsyncRelayCommand(() => LoadAsync(), () => !IsBusy);
    }

    public string CategoryName { get => _categoryName; private set => SetProperty(ref _categoryName, value); }
    public string WeekStart { get => _weekStart; private set { if (SetProperty(ref _weekStart, value)) OnPropertyChanged(nameof(EditionText)); } }
    public string PreviousWeek { get => _previousWeek; private set => SetProperty(ref _previousWeek, value); }
    public string MethodologyVersion { get => _methodologyVersion; private set => SetProperty(ref _methodologyVersion, value); }
    public string SourceAttribution { get => _sourceAttribution; private set => SetProperty(ref _sourceAttribution, value); }
    public string SourceUrl { get => _sourceUrl; private set => SetProperty(ref _sourceUrl, value); }
    public string MatrixWindow { get => _matrixWindow; private set => SetProperty(ref _matrixWindow, value); }
    public string StatusText { get => _statusText; private set => SetProperty(ref _statusText, value); }
    public string CacheStatusText { get => _cacheStatusText; private set => SetProperty(ref _cacheStatusText, value); }
    public int SignalCount { get => _signalCount; private set => SetProperty(ref _signalCount, value); }
    public int NoiseCount { get => _noiseCount; private set => SetProperty(ref _noiseCount, value); }
    public int InsufficientCount { get => _insufficientCount; private set => SetProperty(ref _insufficientCount, value); }
    public double LastElapsedMs { get => _lastElapsedMs; private set => SetProperty(ref _lastElapsedMs, value); }

    public bool IsBusy
    {
        get => _isBusy;
        private set
        {
            if (SetProperty(ref _isBusy, value))
            {
                LoadCommand.NotifyCanExecuteChanged();
            }
        }
    }

    public string EditionText => string.IsNullOrEmpty(_weekStart)
        ? "측정 주차 불러오는 중"
        : $"측정 주차(week_start): {_weekStart} · 직전 주차: {_previousWeek} · methodology_version: {_methodologyVersion}";

    public string SummaryText => $"Signal {SignalCount} · Noise {NoiseCount} · 표본 부족 {InsufficientCount}";

    /// <summary>Loads the three endpoints through the bounded channel and classifies the latest edition.
    /// With forceRefresh=true the disk cache is skipped and GenRank.com is read again
    /// (used once on startup when the cached week is older than the current Sunday, KST).</summary>
    public async Task LoadAsync(CancellationToken ct = default, bool forceRefresh = false)
    {
        if (IsBusy) return;
        IsBusy = true;
        _client.ForceRefresh = forceRefresh;
        StatusText = forceRefresh
            ? "새 측정 주가 있어 GenRank.com에서 다시 읽어 갱신하는 중…"
            : "GenRank.com 공개 스냅샷을 불러오는 중…";
        var sw = Stopwatch.StartNew();
        try
        {
            var channel = Channel.CreateBounded<FetchJob>(new BoundedChannelOptions(16)
            {
                FullMode = BoundedChannelFullMode.Wait,
                SingleReader = true,
                SingleWriter = true
            });

            Task producer = Task.Run(async () =>
            {
                await channel.Writer.WriteAsync(new FetchJob(FetchKind.History, _categoryKey, _language), ct);
                await channel.Writer.WriteAsync(new FetchJob(FetchKind.Rankings, _categoryKey, _language), ct);
                await channel.Writer.WriteAsync(new FetchJob(FetchKind.Matrix, _categoryKey, _language), ct);
                channel.Writer.TryComplete();
            }, ct);

            var state = new PipelineState();
            await foreach (FetchJob job in channel.Reader.ReadAllAsync(ct).ConfigureAwait(false))
            {
                switch (job.Kind)
                {
                    case FetchKind.History:
                        state.History = await _client.GetHistoryAsync(job.CategoryKey, job.Language, 26, 20, ct).ConfigureAwait(false);
                        break;
                    case FetchKind.Rankings:
                        state.Rankings = await _client.GetRankingsAsync(job.CategoryKey, job.Language, 20, ct).ConfigureAwait(false);
                        break;
                    case FetchKind.Matrix:
                        state.Matrix = await _client.GetMatrixAsync(job.CategoryKey, job.Language, 20, ct).ConfigureAwait(false);
                        break;
                }
            }
            await producer.ConfigureAwait(false);

            SnapshotResult snapshot = await Task.Run(() => BuildSnapshot(state), ct).ConfigureAwait(false);
            sw.Stop();
            double elapsedMs = sw.Elapsed.TotalMilliseconds;
            string cacheText = $"캐시 적중 {_client.CacheHits}/{_client.TotalRequests} ({_client.HitRate:P0}) · 네트워크 호출 {_client.NetworkRequests}회 · 계산 {elapsedMs:0} ms";
            _uiInvoke(() => Apply(snapshot, cacheText, elapsedMs));
            if (forceRefresh)
            {
                _newWeekChecked = true;
            }
            else if (!_newWeekChecked && NeedsNewWeekReload(snapshot.Meta.WeekStart))
            {
                _newWeekChecked = true;
                _pendingNewWeekReload = true;
            }
        }
        catch (Exception ex)
        {
            sw.Stop();
            string message = ShiftGuardClient.Redact(ex.Message);
            _uiInvoke(() => StatusText = "오류: " + message);
        }
        finally
        {
            _uiInvoke(() => IsBusy = false);
            _client.ForceRefresh = false;
            if (_pendingNewWeekReload)
            {
                _pendingNewWeekReload = false;
                _uiInvoke(() => { _ = LoadAsync(ct, forceRefresh: true); });
            }
        }
    }

    /// <summary>Most recent weekly measurement date (Sunday) expected from GenRank.com, in KST.</summary>
    private static string LatestExpectedWeekStart()
    {
        DateTime kstNow = DateTime.UtcNow.AddHours(9);
        int daysSinceSunday = (int)kstNow.DayOfWeek; // Sunday = 0
        return kstNow.Date.AddDays(-daysSinceSunday).ToString("yyyy-MM-dd");
    }

    /// <summary>True when the loaded edition is older than this week and a fresh read can bring a new week.</summary>
    private static bool NeedsNewWeekReload(string cachedWeekStart)
    {
        if (string.IsNullOrWhiteSpace(cachedWeekStart)) return false;
        if (string.IsNullOrWhiteSpace(Environment.GetEnvironmentVariable("GENRANK_API_KEY"))) return false;
        return string.CompareOrdinal(cachedWeekStart, LatestExpectedWeekStart()) < 0;
    }

    private SnapshotResult BuildSnapshot(PipelineState state)
    {
        HistoryResponse history = state.History ?? throw new InvalidOperationException("history 응답이 없습니다.");
        RankingsResponse rankings = state.Rankings ?? throw new InvalidOperationException("rankings 응답이 없습니다.");
        MatrixResponse? matrix = state.Matrix;

        var slugById = new Dictionary<string, string>();
        var idBySlug = new Dictionary<string, string>();
        foreach (HistoryEntity e in history.Entities)
        {
            slugById[e.Id] = e.Slug;
            idBySlug[e.Slug] = e.Id;
        }

        var byWeek = new Dictionary<string, Dictionary<string, HistoryPoint>>();
        foreach (HistoryPoint p in history.Points)
        {
            if (!byWeek.TryGetValue(p.WeekStart, out Dictionary<string, HistoryPoint>? map))
            {
                map = new Dictionary<string, HistoryPoint>();
                byWeek[p.WeekStart] = map;
            }
            map[p.EntityId] = p;
        }

        List<string> usableWeeks = history.Weeks
            .Where(w => !string.IsNullOrEmpty(w.MethodologyVersion))
            .Select(w => w.WeekStart)
            .OrderBy(w => w, StringComparer.Ordinal)
            .ToList();

        var intervals = new Dictionary<string, StatsCalculator.WilsonInterval>();
        if (matrix is not null)
        {
            foreach (MatrixRow row in matrix.Rows)
            {
                int k = row.Total?.Mentions ?? 0;
                int n = row.Total?.Trials ?? 0;
                intervals[row.Slug] = StatsCalculator.WilsonScoreInterval(k, n);
            }
        }

        string weekStart = rankings.WeekStart ?? "";
        string previousWeek = rankings.PreviousWeek ?? "";
        Dictionary<string, HistoryPoint> prevWeekMap;
        if (!byWeek.TryGetValue(previousWeek, out prevWeekMap))
        {
            prevWeekMap = new Dictionary<string, HistoryPoint>();
        }
        Dictionary<string, HistoryPoint> currWeekMap;
        if (!byWeek.TryGetValue(weekStart, out currWeekMap))
        {
            currWeekMap = new Dictionary<string, HistoryPoint>();
        }

        var items = new List<RankItem>();
        foreach (RankingRow row in rankings.Rankings)
        {
            StatsCalculator.WilsonInterval? wilsonSelf = null;
            if (intervals.TryGetValue(row.Slug, out StatsCalculator.WilsonInterval ws))
            {
                wilsonSelf = ws;
            }
            bool hasEntity = idBySlug.TryGetValue(row.Slug, out string entityId);

            if (row.PreviousRank is null)
            {
                items.Add(new RankItem
                {
                    Rank = row.Rank,
                    PreviousRank = null,
                    Name = row.Name,
                    Slug = row.Slug,
                    Score = row.Score,
                    DeltaRank = null,
                    Label = ShiftClassification.InsufficientSample,
                    WilsonLower = wilsonSelf?.Lower,
                    WilsonUpper = wilsonSelf?.Upper,
                    Reasons = new[] { "previous_rank_missing" },
                    PublicUrl = ShiftGuardClient.PublicEntityUrl(row.Slug, _language)
                });
                continue;
            }

            int delta = row.PreviousRank.Value - row.Rank;

            // Historical ranks of this brand before the current edition (oldest -> newest).
            var historyValues = new List<double>();
            if (hasEntity)
            {
                foreach (string w in usableWeeks)
                {
                    if (string.CompareOrdinal(w, weekStart) >= 0) break;
                    if (byWeek.TryGetValue(w, out Dictionary<string, HistoryPoint> map)
                        && map.TryGetValue(entityId, out HistoryPoint pt))
                    {
                        historyValues.Add(pt.Rank);
                    }
                }
            }

            // Rival: the brand that held the new rank in the previous edition,
            // else the brand that holds the old rank in the current edition.
            string? rivalSlug = null;
            foreach (KeyValuePair<string, HistoryPoint> kv in prevWeekMap)
            {
                if (kv.Value.Rank == row.Rank && (!hasEntity || kv.Key != entityId))
                {
                    if (slugById.TryGetValue(kv.Key, out string rs1)) rivalSlug = rs1;
                    break;
                }
            }
            if (rivalSlug is null)
            {
                foreach (KeyValuePair<string, HistoryPoint> kv in currWeekMap)
                {
                    if (kv.Value.Rank == row.PreviousRank.Value && (!hasEntity || kv.Key != entityId))
                    {
                        if (slugById.TryGetValue(kv.Key, out string rs2)) rivalSlug = rs2;
                        break;
                    }
                }
            }
            StatsCalculator.WilsonInterval? wilsonRival = null;
            if (rivalSlug is not null && intervals.TryGetValue(rivalSlug, out StatsCalculator.WilsonInterval wr))
            {
                wilsonRival = wr;
            }

            StatsCalculator.ShiftResult result = StatsCalculator.ClassifyShift(
                delta, historyValues, row.Rank, wilsonSelf, wilsonRival);

            items.Add(new RankItem
            {
                Rank = row.Rank,
                PreviousRank = row.PreviousRank,
                Name = row.Name,
                Slug = row.Slug,
                Score = row.Score,
                DeltaRank = delta,
                Label = result.Label,
                RobustZ = result.Robust?.Z,
                RobustStatus = result.Robust?.Status ?? "",
                WilsonLower = wilsonSelf?.Lower,
                WilsonUpper = wilsonSelf?.Upper,
                WilsonSeparated = result.WilsonSeparated,
                Reasons = result.Reasons,
                PublicUrl = ShiftGuardClient.PublicEntityUrl(row.Slug, _language)
            });
        }

        items = items.OrderBy(i => i.Rank).ToList();

        string categoryName = rankings.Category?.NameKo ?? rankings.Category?.NameEn ?? _categoryKey;
        var meta = new SnapshotMeta
        {
            SourceAttribution = "출처: GenRank.com",
            CategoryKey = _categoryKey,
            CategoryName = categoryName,
            Language = _language,
            WeekStart = weekStart,
            PreviousWeek = previousWeek,
            MethodologyVersion = rankings.MethodologyVersion ?? "",
            SourceUrl = ShiftGuardClient.PublicCategoryUrl(_categoryKey, _language),
            MatrixWindow = matrix?.Window is null ? "" : $"{matrix.Window.FromWeek} ~ {matrix.Window.ToWeek}",
            TotalRankedBrands = rankings.Total,
            FetchedAt = DateTimeOffset.Now.ToString("yyyy-MM-dd HH:mm")
        };
        return new SnapshotResult(meta, items);
    }

    private void Apply(SnapshotResult snapshot, string cacheText, double elapsedMs)
    {
        Items.Clear();
        foreach (RankItem item in snapshot.Items)
        {
            Items.Add(item);
        }
        CategoryName = snapshot.Meta.CategoryName;
        WeekStart = snapshot.Meta.WeekStart;
        PreviousWeek = snapshot.Meta.PreviousWeek;
        MethodologyVersion = snapshot.Meta.MethodologyVersion;
        SourceAttribution = snapshot.Meta.SourceAttribution;
        SourceUrl = snapshot.Meta.SourceUrl;
        MatrixWindow = snapshot.Meta.MatrixWindow;
        SignalCount = snapshot.Items.Count(i => i.Label == ShiftClassification.Signal);
        NoiseCount = snapshot.Items.Count(i => i.Label == ShiftClassification.Noise);
        InsufficientCount = snapshot.Items.Count(i => i.Label == ShiftClassification.InsufficientSample);
        CacheStatusText = cacheText;
        LastElapsedMs = elapsedMs;
        StatusText = snapshot.Items.Count == 0
            ? "결과 없음: 이번 주차 상위 브랜드가 비어 있습니다. 새로고침을 다시 시도하세요."
            : $"완료: {snapshot.Items.Count}개 브랜드 · 총 {snapshot.Meta.TotalRankedBrands}개 중 상위 {snapshot.Items.Count}개 표시";
        OnPropertyChanged(nameof(SummaryText));
        OnPropertyChanged(nameof(EditionText));
        IsBusy = false;
    }

    private enum FetchKind { History, Rankings, Matrix }

    private readonly record struct FetchJob(FetchKind Kind, string CategoryKey, string Language);

    private sealed class PipelineState
    {
        public HistoryResponse? History { get; set; }
        public RankingsResponse? Rankings { get; set; }
        public MatrixResponse? Matrix { get; set; }
    }

    private sealed class SnapshotResult
    {
        public SnapshotResult(SnapshotMeta meta, List<RankItem> items)
        {
            Meta = meta;
            Items = items;
        }

        public SnapshotMeta Meta { get; }
        public List<RankItem> Items { get; }
    }
}
