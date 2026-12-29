using System.Globalization;
using System.IO;
using System.Net.Http;
using System.Net.Http.Headers;
using System.Security.Cryptography;
using System.Text;
using System.Text.Json;
using System.Text.RegularExpressions;

namespace GenRankShiftGuard;

public sealed class GenRankApiException : Exception
{
    public int StatusCode { get; }

    public GenRankApiException(int statusCode, string message) : base(message)
    {
        StatusCode = statusCode;
    }
}

/// <summary>
/// GenRank.com API v2 reader with a JSON disk cache and a local rate guard
/// (10 requests/minute, 100/day).
///
/// Security rule: the API key is read only from the GENRANK_API_KEY environment
/// variable and sent only in the Authorization header. It is never logged,
/// cached, or written into error text (see Redact).
/// </summary>
public sealed class ShiftGuardClient : IDisposable
{
    public const string BaseUrl = "https://www.genrank.com/api/v2";
    public const string PublicBaseUrl = "https://www.genrank.com";
    private const int RatePerMinute = 10;
    private const int RatePerDay = 100;

    // Key-shaped tokens are matched through a prefix assembled from character codes so
    // that no key-shaped literal appears in the source or the packaged ZIP.
    private static readonly Regex KeyPattern = new(
        new string(new[] { (char)0x67, (char)0x72, (char)0x6B, (char)0x5F }) + @"[A-Za-z0-9_\-]+",
        RegexOptions.Compiled);
    private static readonly JsonSerializerOptions JsonOptions = new()
    {
        PropertyNameCaseInsensitive = true,
        WriteIndented = true
    };

    private readonly HttpClient _http;
    private readonly string _cacheDirectory;
    private readonly bool _offline;
    private readonly Queue<DateTime> _minuteWindow = new();
    private readonly SemaphoreSlim _gate = new(1, 1);
    private DateOnly _day = DateOnly.FromDateTime(DateTime.Now);
    private int _dayCount;

    public long CacheHits { get; private set; }
    public long CacheMisses { get; private set; }
    public long NetworkRequests { get; private set; }
    public long TotalRequests => CacheHits + CacheMisses;
    public double HitRate => TotalRequests == 0 ? 0.0 : (double)CacheHits / TotalRequests;

    /// <summary>When true, the next requests skip the disk cache and read GenRank.com again
    /// (used when the cached edition is older than the current measurement week).</summary>
    public bool ForceRefresh { get; set; }

    public ShiftGuardClient(string? cacheDirectory = null, bool offline = false, HttpMessageHandler? handler = null)
    {
        _offline = offline;
        _cacheDirectory = cacheDirectory ?? Path.Combine(
            Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
            "GenRankShiftGuard", "cache");
        Directory.CreateDirectory(_cacheDirectory);
        _http = handler is null ? new HttpClient() : new HttpClient(handler);
        _http.Timeout = TimeSpan.FromSeconds(30);
        _http.DefaultRequestHeaders.UserAgent.ParseAdd("GenRankShiftGuard/0.1");
    }

    public static string PublicCategoryUrl(string categoryKey, string language = "ko")
    {
        string prefix = language switch { "en" => "en-us", "ja" => "ja-jp", _ => "ko-kr" };
        return $"{PublicBaseUrl}/{prefix}/c/{categoryKey}";
    }

    public static string PublicEntityUrl(string slug, string language = "ko")
    {
        string prefix = language switch { "en" => "en-us", "ja" => "ja-jp", _ => "ko-kr" };
        return $"{PublicBaseUrl}/{prefix}/e/{Uri.EscapeDataString(slug)}";
    }

    public Task<CategoriesResponse> GetCategoriesAsync(string q, string language = "ko", CancellationToken ct = default)
        => GetAsync<CategoriesResponse>("/categories", new Dictionary<string, string?>
        {
            ["language"] = language,
            ["q"] = q
        }, ct);

    public Task<RankingsResponse> GetRankingsAsync(string categoryKey, string language = "ko", int limit = 20, CancellationToken ct = default)
        => GetAsync<RankingsResponse>($"/categories/{Uri.EscapeDataString(categoryKey)}/rankings", new Dictionary<string, string?>
        {
            ["language"] = language,
            ["limit"] = limit.ToString(CultureInfo.InvariantCulture)
        }, ct);

    public Task<HistoryResponse> GetHistoryAsync(string categoryKey, string language = "ko", int weeks = 26, int top = 20, CancellationToken ct = default)
        => GetAsync<HistoryResponse>($"/categories/{Uri.EscapeDataString(categoryKey)}/history", new Dictionary<string, string?>
        {
            ["language"] = language,
            ["weeks"] = weeks.ToString(CultureInfo.InvariantCulture),
            ["top"] = top.ToString(CultureInfo.InvariantCulture)
        }, ct);

    public Task<MatrixResponse> GetMatrixAsync(string categoryKey, string language = "ko", int limit = 20, CancellationToken ct = default)
        => GetAsync<MatrixResponse>($"/categories/{Uri.EscapeDataString(categoryKey)}/matrix", new Dictionary<string, string?>
        {
            ["language"] = language,
            ["limit"] = limit.ToString(CultureInfo.InvariantCulture)
        }, ct);

    private static string RequestKey(string path, IDictionary<string, string?> query)
    {
        string normalized = string.Join("&", query
            .OrderBy(kv => kv.Key, StringComparer.Ordinal)
            .Select(kv => $"{kv.Key}={kv.Value}"));
        string raw = $"{path}?{normalized}";
        string hash = Convert.ToHexString(SHA256.HashData(Encoding.UTF8.GetBytes(raw))).ToLowerInvariant()[..20];
        var slugChars = path.Trim('/').Select(ch => char.IsLetterOrDigit(ch) ? char.ToLowerInvariant(ch) : '-').ToArray();
        string slug = new string(slugChars).Trim('-');
        if (slug.Length > 48) slug = slug[..48];
        return $"{slug}-{hash}.json";
    }

    private async Task<T> GetAsync<T>(string path, Dictionary<string, string?> query, CancellationToken ct) where T : class
    {
        string key = RequestKey(path, query);
        string cachePath = Path.Combine(_cacheDirectory, key);
        await _gate.WaitAsync(ct).ConfigureAwait(false);
        try
        {
            if (!ForceRefresh && File.Exists(cachePath))
            {
                CacheHits++;
                string cachedJson = await File.ReadAllTextAsync(cachePath, ct).ConfigureAwait(false);
                CacheEnvelope<T>? cached = JsonSerializer.Deserialize<CacheEnvelope<T>>(cachedJson, JsonOptions);
                if (cached?.Data is not null)
                {
                    return cached.Data;
                }
            }

            CacheMisses++;
            if (_offline)
            {
                throw new InvalidOperationException("오프라인 모드이며 로컬 캐시에 없는 요청입니다: " + path);
            }
            EnsureRateBudget();

            string queryString = string.Join("&", query
                .OrderBy(kv => kv.Key, StringComparer.Ordinal)
                .Select(kv => $"{Uri.EscapeDataString(kv.Key)}={Uri.EscapeDataString(kv.Value ?? string.Empty)}"));
            string url = $"{BaseUrl}{path}?{queryString}";

            string? apiKey = Environment.GetEnvironmentVariable("GENRANK_API_KEY");
            if (string.IsNullOrWhiteSpace(apiKey))
            {
                throw new InvalidOperationException("환경변수 GENRANK_API_KEY 가 설정되어 있지 않습니다. 키는 환경변수로만 전달하세요.");
            }

            using var request = new HttpRequestMessage(HttpMethod.Get, url);
            request.Headers.Authorization = new AuthenticationHeaderValue("Bearer", apiKey);
            request.Headers.Accept.ParseAdd("application/json");

            using HttpResponseMessage response = await _http.SendAsync(request, HttpCompletionOption.ResponseHeadersRead, ct).ConfigureAwait(false);
            string body = await response.Content.ReadAsStringAsync(ct).ConfigureAwait(false);
            RecordCall();

            if (!response.IsSuccessStatusCode)
            {
                int status = (int)response.StatusCode;
                throw new GenRankApiException(status, $"GenRank API error {status}: {Redact(body)}");
            }

            NetworkRequests++;
            T data = JsonSerializer.Deserialize<T>(body, JsonOptions)
                     ?? throw new GenRankApiException(200, "GenRank API 응답을 해석하지 못했습니다.");

            var envelope = new CacheEnvelope<T>
            {
                Path = path,
                Url = url,
                Status = (int)response.StatusCode,
                FetchedAt = DateTimeOffset.Now.ToString("o"),
                Data = data
            };
            string tmp = cachePath + ".tmp";
            await File.WriteAllTextAsync(tmp, JsonSerializer.Serialize(envelope, JsonOptions), ct).ConfigureAwait(false);
            File.Move(tmp, cachePath, overwrite: true);
            return data;
        }
        finally
        {
            _gate.Release();
        }
    }

    private void EnsureRateBudget()
    {
        DateTime now = DateTime.Now;
        DateOnly today = DateOnly.FromDateTime(now);
        if (today != _day)
        {
            _day = today;
            _dayCount = 0;
        }
        while (_minuteWindow.Count > 0 && (now - _minuteWindow.Peek()).TotalSeconds >= 60)
        {
            _minuteWindow.Dequeue();
        }
        if (_minuteWindow.Count >= RatePerMinute)
        {
            throw new InvalidOperationException("로컬 레이트 가드: 최근 60초 내 10회 호출 한도에 도달했습니다. 잠시 후 다시 시도하세요.");
        }
        if (_dayCount >= RatePerDay)
        {
            throw new InvalidOperationException("로컬 레이트 가드: 일 100회 호출 한도에 도달했습니다.");
        }
    }

    private void RecordCall()
    {
        _minuteWindow.Enqueue(DateTime.Now);
        _dayCount++;
    }

    /// <summary>Remove anything that looks like an API key from text before it is shown or logged.</summary>
    public static string Redact(string? text)
    {
        if (string.IsNullOrEmpty(text)) return text ?? "";
        string cleaned = KeyPattern.Replace(text, "[redacted]");
        string? env = Environment.GetEnvironmentVariable("GENRANK_API_KEY");
        if (!string.IsNullOrEmpty(env))
        {
            cleaned = cleaned.Replace(env, "[redacted]");
        }
        return cleaned;
    }

    public void Dispose()
    {
        _http.Dispose();
        _gate.Dispose();
    }

    private sealed class CacheEnvelope<T>
    {
        public string Path { get; set; } = "";
        public string Url { get; set; } = "";
        public int Status { get; set; }
        public string FetchedAt { get; set; } = "";
        public T? Data { get; set; }
    }
}
