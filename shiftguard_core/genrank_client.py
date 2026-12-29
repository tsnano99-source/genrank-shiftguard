"""GenRank.com API v2 client for GenRank ShiftGuard.

Design rules (security):
  * The API key is read ONLY from the ``GENRANK_API_KEY`` environment variable and
    is placed ONLY in the ``Authorization: Bearer ...`` header. It is never
    printed, logged, cached, or written to disk. Error text is redacted.
  * Every GET response is cached on disk (``cache/``) as a plain JSON envelope so
    repeated reads never spend API quota (limit: 10 req/min, 100 req/day).
  * A local rate guard refuses calls that would exceed 10 per rolling minute or
    100 per KST calendar day.
  * ``offline=True`` (or a populated ``snapshot_dir``) lets the backtest run
    from bundled public snapshots without a network call or a key.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import time
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Mapping
from urllib import error, parse, request

BASE_URL = "https://www.genrank.com/api/v2"
PUBLIC_BASE = "https://www.genrank.com"

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CACHE_DIR = PROJECT_ROOT / "cache"
DEFAULT_SNAPSHOT_DIR = PROJECT_ROOT / "data" / "snapshots"
USAGE_FILE = "usage.json"

KST = timezone(timedelta(hours=9))
# Key-shaped tokens are matched through a prefix assembled from character codes so
# that no key-shaped literal appears in the source or the packaged ZIP.
_KEY_PREFIX = "".join(chr(c) for c in (0x67, 0x72, 0x6B, 0x5F))
KEY_PATTERN = re.compile(_KEY_PREFIX + r"[A-Za-z0-9_\-]+")

RATE_PER_MINUTE = 10
RATE_PER_DAY = 100


class GenRankError(RuntimeError):
    """Base error for GenRank API calls (never contains the API key)."""


class MissingApiKeyError(GenRankError):
    """Raised when a network call is needed but GENRANK_API_KEY is unset."""


class RateLimitGuardError(GenRankError):
    """Raised before a call that would break the local 10/min or 100/day guard."""


class ApiError(GenRankError):
    """Raised when the server answers with a non-200 status."""

    def __init__(self, status: int, code: str, message: str):
        super().__init__(f"GenRank API error {status} {code}: {message}")
        self.status = status
        self.code = code
        self.message = message


def redact(text: str) -> str:
    """Remove anything that looks like an API key from arbitrary text."""
    if not text:
        return text
    cleaned = KEY_PATTERN.sub("[redacted]", text)
    env_key = os.environ.get("GENRANK_API_KEY")
    if env_key:
        cleaned = cleaned.replace(env_key, "[redacted]")
    return cleaned


def _now_kst() -> datetime:
    return datetime.now(KST)


def _iso(dt: datetime) -> str:
    return dt.isoformat(timespec="seconds")


@dataclass
class ApiResponse:
    """One logical API response plus provenance of where it came from."""

    path: str
    params: dict[str, Any]
    status: int
    data: Any
    source: str  # "cache" | "snapshot" | "network"
    fetched_at: str
    url: str

    def provenance(self) -> dict[str, Any]:
        return {
            "path": self.path,
            "params": dict(self.params),
            "source": self.source,
            "fetched_at": self.fetched_at,
            "url": self.url,
            "status": self.status,
        }


@dataclass
class ClientStats:
    cache_hits: int = 0
    snapshot_hits: int = 0
    cache_misses: int = 0
    network_requests: int = 0
    rate_guard_rejections: int = 0
    network_seconds: float = 0.0

    @property
    def total_requests(self) -> int:
        return self.cache_hits + self.snapshot_hits + self.cache_misses

    @property
    def local_hits(self) -> int:
        return self.cache_hits + self.snapshot_hits

    @property
    def hit_rate(self) -> float:
        total = self.total_requests
        return (self.local_hits / total) if total else 0.0

    def as_dict(self) -> dict[str, Any]:
        return {
            "cache_hits": self.cache_hits,
            "snapshot_hits": self.snapshot_hits,
            "cache_misses": self.cache_misses,
            "network_requests": self.network_requests,
            "rate_guard_rejections": self.rate_guard_rejections,
            "network_seconds": round(self.network_seconds, 3),
            "total_requests": self.total_requests,
            "hit_rate": round(self.hit_rate, 4),
        }


def request_key(path: str, params: Mapping[str, Any]) -> str:
    """Stable file-safe cache key for a GET path + query."""
    normalized = "&".join(f"{k}={params[k]}" for k in sorted(params))
    raw = f"{path}?{normalized}"
    digest = hashlib.sha256(raw.encode("utf-8")).hexdigest()[:20]
    slug = re.sub(r"[^a-zA-Z0-9]+", "-", path).strip("-").lower()[:48]
    return f"{slug}-{digest}.json"


def build_url(base_url: str, path: str, params: Mapping[str, Any]) -> str:
    query = parse.urlencode(params, quote_via=parse.quote)
    return f"{base_url.rstrip('/')}/{path.lstrip('/')}" + (f"?{query}" if query else "")


class GenRankClient:
    """Caching, rate-limited GenRank API v2 reader."""

    def __init__(
        self,
        cache_dir: Path | str | None = None,
        snapshot_dir: Path | str | None = DEFAULT_SNAPSHOT_DIR,
        offline: bool = False,
        base_url: str = BASE_URL,
        timeout: float = 30.0,
        min_interval: float = 0.0,
    ) -> None:
        self.cache_dir = Path(cache_dir) if cache_dir else DEFAULT_CACHE_DIR
        self.snapshot_dir = Path(snapshot_dir) if snapshot_dir else None
        self.offline = offline
        self.base_url = base_url
        self.timeout = timeout
        self.min_interval = min_interval  # optional politeness spacing (seconds)
        self.stats = ClientStats()
        self._last_network_call = 0.0
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.requests_log: list[dict[str, Any]] = []

    # ------------------------------------------------------------------ public reads
    def get(self, path: str, params: Mapping[str, Any] | None = None, force: bool = False) -> ApiResponse:
        """GET one endpoint. With force=True the local cache/snapshot is skipped and a fresh
        network response is fetched (then written back to the cache for the next run)."""
        params = {k: v for k, v in (params or {}).items() if v is not None}
        key = request_key(path, params)
        url = build_url(self.base_url, path, params)

        cache_file = self.cache_dir / key
        if not force and cache_file.exists():
            envelope = json.loads(cache_file.read_text(encoding="utf-8"))
            self.stats.cache_hits += 1
            resp = ApiResponse(
                path=path,
                params=params,
                status=int(envelope.get("status", 200)),
                data=envelope["data"],
                source="cache",
                fetched_at=envelope.get("fetched_at", ""),
                url=envelope.get("url", url),
            )
            self._log(resp)
            return resp

        if not force and self.snapshot_dir:
            snap_file = self.snapshot_dir / key
            if snap_file.exists():
                envelope = json.loads(snap_file.read_text(encoding="utf-8"))
                self.stats.snapshot_hits += 1
                resp = ApiResponse(
                    path=path,
                    params=params,
                    status=int(envelope.get("status", 200)),
                    data=envelope["data"],
                    source="snapshot",
                    fetched_at=envelope.get("fetched_at", ""),
                    url=envelope.get("url", url),
                )
                # warm the writable cache so later runs are cache hits
                self._write_cache(cache_file, envelope)
                self._log(resp)
                return resp

        self.stats.cache_misses += 1
        if self.offline:
            raise GenRankError(
                f"offline 모드: 캐시/스냅샷에 없는 요청입니다 ({path}). "
                "네트워크 호출 없이 백테스트를 재현하려면 data/snapshots 를 사용하세요."
            )

        envelope = self._fetch_network(path, params, url)
        self._write_cache(cache_file, envelope)
        resp = ApiResponse(
            path=path,
            params=params,
            status=int(envelope.get("status", 200)),
            data=envelope["data"],
            source="network",
            fetched_at=envelope.get("fetched_at", ""),
            url=envelope.get("url", url),
        )
        self._log(resp)
        return resp

    # ------------------------------------------------------------------ endpoints
    def categories(self, q: str | None = None, language: str = "ko", limit: int | None = None, force: bool = False) -> ApiResponse:
        return self.get("/categories", {"language": language, "q": q, "limit": limit}, force=force)

    def rankings(self, category_key: str, language: str = "ko", week: str | None = None, limit: int | None = None, force: bool = False) -> ApiResponse:
        return self.get(f"/categories/{category_key}/rankings", {"language": language, "week": week, "limit": limit}, force=force)

    def history(self, category_key: str, language: str = "ko", weeks: int | None = None, top: int | None = None, entity: str | None = None, force: bool = False) -> ApiResponse:
        return self.get(f"/categories/{category_key}/history", {"language": language, "weeks": weeks, "top": top, "entity": entity}, force=force)

    def matrix(self, category_key: str, language: str = "ko", limit: int | None = None, force: bool = False) -> ApiResponse:
        return self.get(f"/categories/{category_key}/matrix", {"language": language, "limit": limit}, force=force)

    # ------------------------------------------------------------------ internals
    def _log(self, resp: ApiResponse) -> None:
        self.requests_log.append(resp.provenance())

    @staticmethod
    def _write_cache(cache_file: Path, envelope: dict[str, Any]) -> None:
        tmp = cache_file.with_suffix(".tmp")
        tmp.write_text(json.dumps(envelope, ensure_ascii=False, indent=1), encoding="utf-8")
        tmp.replace(cache_file)

    def _usage_file(self) -> Path:
        return self.cache_dir / USAGE_FILE

    def _load_usage(self) -> dict[str, Any]:
        path = self._usage_file()
        if path.exists():
            try:
                return json.loads(path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                pass
        return {"day": "", "day_count": 0, "recent": []}

    def _save_usage(self, usage: dict[str, Any]) -> None:
        self._usage_file().write_text(json.dumps(usage, ensure_ascii=False), encoding="utf-8")

    def _check_rate_guard(self) -> None:
        now = time.time()
        usage = self._load_usage()
        today = _now_kst().date().isoformat()
        if usage.get("day") != today:
            usage = {"day": today, "day_count": 0, "recent": []}
        recent = [t for t in usage.get("recent", []) if now - float(t) < 60.0]
        if len(recent) >= RATE_PER_MINUTE:
            self.stats.rate_guard_rejections += 1
            raise RateLimitGuardError(
                f"로컬 레이트 가드: 최근 60초 내 {len(recent)}회 호출(한도 {RATE_PER_MINUTE}/분). 잠시 후 다시 시도하세요."
            )
        if int(usage.get("day_count", 0)) >= RATE_PER_DAY:
            self.stats.rate_guard_rejections += 1
            raise RateLimitGuardError(
                f"로컬 레이트 가드: 오늘 호출 {usage.get('day_count')}회(한도 {RATE_PER_DAY}/일) 소진."
            )
        usage["recent"] = recent
        self._pending_usage = usage

    def _commit_usage(self) -> None:
        usage = getattr(self, "_pending_usage", None)
        if not usage:
            return
        now = time.time()
        usage["recent"] = [t for t in usage.get("recent", []) if now - float(t) < 60.0] + [now]
        usage["day_count"] = int(usage.get("day_count", 0)) + 1
        self._save_usage(usage)
        self._last_network_call = now

    def _fetch_network(self, path: str, params: Mapping[str, Any], url: str) -> dict[str, Any]:
        api_key = os.environ.get("GENRANK_API_KEY")
        if not api_key:
            raise MissingApiKeyError(
                "환경변수 GENRANK_API_KEY 가 설정되어 있지 않습니다. "
                "키를 환경변수로만 전달하세요(코드·파일·로그에 저장 금지)."
            )
        self._check_rate_guard()
        if self.min_interval > 0:
            elapsed = time.time() - self._last_network_call
            if elapsed < self.min_interval:
                time.sleep(self.min_interval - elapsed)

        req = request.Request(
            url,
            method="GET",
            headers={
                "Authorization": f"Bearer {api_key}",
                "Accept": "application/json",
                "User-Agent": "GenRankShiftGuard/0.1 (MVP; contact via github)",
            },
        )
        started = time.perf_counter()
        try:
            with request.urlopen(req, timeout=self.timeout) as resp:
                raw = resp.read().decode("utf-8")
                status = resp.status
        except error.HTTPError as exc:  # 4xx/5xx
            body = ""
            try:
                body = exc.read().decode("utf-8", errors="replace")
            except Exception:  # pragma: no cover - defensive
                pass
            code, message = "HTTP_ERROR", redact(body[:300])
            try:
                parsed = json.loads(body)
                code = str(parsed.get("code", code))
                message = redact(str(parsed.get("error", message)))
            except ValueError:
                pass
            raise ApiError(exc.code, code, message) from None
        except error.URLError as exc:
            raise GenRankError(f"GenRank API 연결 실패: {redact(str(exc.reason))}") from None
        finally:
            self.stats.network_seconds += time.perf_counter() - started
            self._commit_usage()

        self.stats.network_requests += 1
        try:
            data = json.loads(raw)
        except ValueError:
            raise GenRankError("GenRank API 응답이 JSON 이 아닙니다") from None

        return {
            "path": path,
            "params": dict(params),
            "url": url,
            "status": status,
            "fetched_at": _iso(_now_kst()),
            "data": data,
        }


def public_category_url(category_key: str, language: str = "ko") -> str:
    """Public GenRank.com page of a category (for source attribution links)."""
    prefix = {"ko": "ko-kr", "en": "en-us", "ja": "ja-jp"}.get(language, "ko-kr")
    return f"{PUBLIC_BASE}/{prefix}/c/{category_key}"


def public_entity_url(entity_slug: str, language: str = "ko") -> str:
    prefix = {"ko": "ko-kr", "en": "en-us", "ja": "ja-jp"}.get(language, "ko-kr")
    return f"{PUBLIC_BASE}/{prefix}/e/{parse.quote(entity_slug, safe='')}"


def extract_category_key(categories_data: Any) -> str | None:
    """Pick the best matching category from a /categories response."""
    rows = categories_data.get("categories", []) if isinstance(categories_data, dict) else []
    if not rows:
        return None
    # exact key/name match first, then the category with the most ranked brands
    exact = [r for r in rows if r.get("match", {}).get("kind") == "exact"]
    pool = exact or rows
    pool = sorted(pool, key=lambda r: (int(r.get("brands") or 0), int(r.get("questions") or 0)), reverse=True)
    return pool[0].get("key")
