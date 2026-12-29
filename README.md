# GenRank ShiftGuard

**GenRank.com AI 추천 순위의 주간 변동이 '진짜 신호(Signal)'인지 '우연 노이즈(Noise)'인지 통계적으로 판별하는 주간 순위 변동 감시 리포트 — Python 백테스트 + .NET 8 WPF 데스크톱 앱 + 정적 웹 데모**

**출처: GenRank.com** · GenRank 순위는 AI 추천 언급 기준이며 제품 품질·매출 순위가 아닙니다.

## 바로 보기

| 항목 | 링크 |
| --- | --- |
| 라이브 웹 리포트 (GitHub Pages, 모든 표가 정적 HTML) | <https://tsnano99-source.github.io/genrank-shiftguard/> |
| 공개 시연 영상 (YouTube, 30~60초) | <https://youtu.be/oQ_Dy5mR1Jw> |
| GitHub 공개 저장소 | <https://github.com/tsnano99-source/genrank-shiftguard> |
| GenRank.com (데이터 원천) | <https://www.genrank.com/ko-kr> · [방법론](https://www.genrank.com/ko-kr/methodology) · [API v2 문서](https://www.genrank.com/api/v2/docs.md) |
| 분석한 GenRank.com 카테고리 원본 | [치과 `services-health-dental`](https://www.genrank.com/ko-kr/c/services-health-dental) · [쇼핑 앱 및 오픈마켓 `software-ecommerce-shopping`](https://www.genrank.com/ko-kr/c/software-ecommerce-shopping) |

## 한 줄 요약

GenRank.com 공개 API v2(한국어 지수)의 주간 순위·이력·매트릭스 데이터를 스냅샷 시계열로 만들고, 단순 규칙(`|Δrank| ≥ 2`)으로 경보하던 것을 **Wilson 95% 신뢰구간 + MAD 기반 Robust Z-score**로 걸러 `SIGNAL / NOISE / 표본 부족`으로 판별합니다. 실측 카테고리 2개(치과 · 쇼핑 앱 및 오픈마켓), 카테고리당 11주(2026-10-18~12-27), 측정 주차 **2026-12-27**, `methodology_version` **7.3** 기준입니다.

### 핵심 결과 — 가감 없이 그대로

| 지표 (통합 Pooled, 제안 기본 정책) | 기저선 `\|Δrank\| ≥ 2` | 제안 Wilson + MAD | 변화 |
| --- | ---: | ---: | --- |
| 오경보율 (다음 주차 되돌림 비율) | 23.1% (57/247) | **16.7%** (2/12) | 상대 **27.8% 감소** — 목표(≥40%) **미달** |
| SIGNAL(경보) 수 | 334 | **27** | 91.9% 감소 |
| 정밀도 | 76.9% (190/247) | **83.3%** (10/12) | +6.4%p |
| 재현율 | 100.0% (190/190) | **5.3%** (10/190) | 한계 — 대부분의 지속 변동을 놓침 |

- **일반화 실패에 가까움**: 치과는 오경보율 25.0% → 11.1%(상대 +55.6%)로 목표를 넘었지만, 쇼핑 앱 및 오픈마켓은 19.5% → 33.3%(상대 −70.6%)로 개선이 재현되지 않았습니다(라벨 보유 SIGNAL 3건, 95% CI 6.2~79.2%).
- **Wilson 게이트 기여 0**: 구간 중첩으로 차단한 6건 중 되돌림(막은 오경보)은 0건, 분리 확인 SIGNAL도 0건이었고, 기본 SIGNAL 27건은 전부 구간 부재로 abstain 발화했습니다. 엄격 정책(Wilson+MAD)은 SIGNAL 0건입니다.
- **최신 측정 주차(2026-12-27) 판정**: 치과 — SIGNAL 0 / NOISE 15 / 표본 부족 5 · 쇼핑 앱 및 오픈마켓 — SIGNAL 1(**머스트잇 (MustIt)**, 15→18위, Δ−3, `zero_mad_shift` → abstain 발화) / NOISE 17 / 표본 부족 2.
- 전체 표·95% CI·절제 실험·한계는 [라이브 리포트](https://tsnano99-source.github.io/genrank-shiftguard/)와 2장·6장에 있습니다. **지어낸 수치·가짜 브랜드 데이터는 없습니다.**

## 주요 기능

1. **GenRank.com 공개 API v2 연동**: `/categories` · `/history` · `/rankings` · `/matrix` 4개 엔드포인트로 수집한 공개 스냅샷을 로컬 JSON 캐시(`cache/`)에 저장합니다. 2026-12-28 하루 누적 **8회 호출**(카테고리당 4회, 모두 HTTP 200)만 사용했고, API 키는 환경변수 `GENRANK_API_KEY`로만 읽습니다.
2. **통계 기반 변동 판별**: MAD Robust Z-score(`|Z| ≥ 3.5`, 이력 4주 이상)와 Wilson 95% 신뢰구간(브랜드 vs 경쟁 브랜드 언급률)으로 `SIGNAL / NOISE / 표본 부족`을 판정하고, 판정 사유·근거 수치를 함께 제시합니다.
3. **정적 웹 리포트(`docs/`) — 한 페이지 + 브랜드·카테고리 개별 주소**: 메인 리포트의 모든 표가 HTML에 미리 렌더링되어 JavaScript 없이도 읽히고, 카테고리 전환·탐지 방법 5종 비교·브랜드 검색·판정 필터·11주 순위 추이 스파크라인을 제공합니다. **브랜드마다 `/b/<slug>/`(40개), 카테고리마다 `/c/<key>/`(2개)** 정적 페이지가 따로 열리며, 모든 페이지에 고유 `<title>`·`meta description`·`canonical`·`og:image`(1200×630)·Twitter 카드·JSON-LD·`출처: GenRank.com`·측정 주차·GenRank.com 원본 링크가 있습니다. `robots.txt`·`sitemap.xml`(43개 URL)·`favicon.svg` 포함.
4. **이번 주 바로 확인 + 실행 흐름**: 첫 화면에 `이번 주(측정 주 2026-12-27) 바로 확인` 표를 두어 카테고리별 SIGNAL 브랜드와 `GenRank.com에서 보기`·`11주 리포트`·`카테고리 리포트` 링크를 바로 제공하고, `이번 주 점검 메모`를 버튼 한 번으로 복사할 수 있습니다. 새 측정 주가 나오면 주간 자동 갱신(GitHub Actions)으로 문서가 다시 생성됩니다.
5. **오류·빈 결과·느린 응답 대비**: `data.json` 로드 실패·8초 타임아웃(`AbortController`) 시 안내 배너와 `다시 불러오기` 버튼을 띄우고 미리 렌더링된 정적 표를 유지합니다. 브랜드 표의 카테고리 전환·검색·판정 필터는 `data.json` 없이도 동작하며, 검색 0건이면 "조건에 맞는 브랜드가 없습니다." 행과 카운트를 표시합니다. WPF 앱도 시작 시 `불러오는 중…` → 실패 시 `오류: …` 상태 문구, 결과 0건이면 `결과 없음` 안내를 표시합니다.
6. **새 측정 주 자동 확인·갱신**: `python3 -m shiftguard_core.refresh --if-new`가 카테고리별로 `GET /categories/{key}/rankings?language=ko&limit=1`을 강제 네트워크로 읽어 최신 `week_start`를 확인하고, 새 주면 `/history`·`/rankings`·`/matrix`를 `force=True`로 다시 받아 `data/snapshots/`와 `selection*.json`을 갱신합니다. `tools/weekly-refresh.workflow.yml`(워크플로 템플릿 — `.github/workflows/weekly-refresh.yml`로 복사하면 활성화)이 매주 월요일 00:10 KST(Sunday 15:10 UTC)에 자동 실행하며, WPF 앱은 시작 시 캐시 주차가 이번 주 일요일보다 이전이면 캐시를 건너뛰고 다시 읽습니다.
7. **Windows WPF 앱(`wpf-app/`, .NET 8 MVVM)**: `Channel<T>` Producer-Consumer로 수집·계산을 UI 스레드 밖에서 실행하고, 상태 배지·Wilson CI·판별 사유·`출처: GenRank.com`을 표시합니다.
8. **재현 가능한 백테스트·테스트**: Python 3 표준 라이브러리만 사용, `unittest` **62건** 통과, 번들 스냅샷 8개(`data/snapshots/`)만으로 네트워크 0회 재현.

## 사용한 GenRank.com API 경로 (v2, `language=ko`)

Base URL: `https://www.genrank.com/api/v2` · 인증: `Authorization: Bearer $GENRANK_API_KEY` (환경변수로만). 2026-12-28 실제 호출 8회:

| # | 메서드 · 경로 | 쿼리 | 수집 시각(KST) | HTTP |
| ---: | --- | --- | --- | ---: |
| 1 | `GET /categories` | `language=ko&q=dental` | 2026-12-28 15:54:42 | 200 |
| 2 | `GET /categories/services-health-dental/history` | `language=ko&weeks=26&top=20` | 15:54:41 | 200 |
| 3 | `GET /categories/services-health-dental/rankings` | `language=ko&limit=20` | 15:54:42 | 200 |
| 4 | `GET /categories/services-health-dental/matrix` | `language=ko&limit=20` | 15:54:42 | 200 |
| 5 | `GET /categories` | `language=ko&q=software-ecommerce-shopping` | 16:42:26 | 200 |
| 6 | `GET /categories/software-ecommerce-shopping/history` | `language=ko&weeks=26&top=20` | 16:42:25 | 200 |
| 7 | `GET /categories/software-ecommerce-shopping/rankings` | `language=ko&limit=20` | 16:42:26 | 200 |
| 8 | `GET /categories/software-ecommerce-shopping/matrix` | `language=ko&limit=20` | 16:42:26 | 200 |

주간 갱신 확인(`refresh --if-new`)은 카테고리마다 `GET /categories/{key}/rankings?language=ko&limit=1`로 최신 `week_start`만 읽고, 새 주가 있을 때만 위 2~4(또는 6~8) 경로를 다시 호출합니다.

## 아키텍처

```text
GenRank.com 공개 API v2 (https://www.genrank.com/api/v2, language=ko)
        │  GET /categories · /history · /rankings · /matrix   (2026-12-28, 총 8회)
        ▼
shiftguard_core/genrank_client.py ──► cache/*.json (키·헤더 없음) ──► data/snapshots/*.json (공개 번들 8개)
        │
        ├─► shiftguard_core/stats_engine.py   Wilson 95% CI · MAD Robust Z · Spearman ρ · classify_shift
        ├─► shiftguard_core/backtest.py       5개 변형 절제 실험 ──► data/multi_category_backtest_report.json
        │                                                            data/backtest_report.json
        │
        ├─► wpf-app/ (.NET 8 WPF MVVM)         ShiftGuardClient(HttpClient + 캐시 + 레이트 가드 → Channel<FetchJob>
        │                                       → Task.Run 계산 → Dispatcher UI, 상태 배지 · Wilson CI · 출처 표시)
        │                                       시작 시 캐시 주차 < 이번 주(일) → ForceRefresh로 다시 읽기
        │
        ├─► shiftguard_core/refresh.py         /rankings?limit=1로 최신 주 확인 → 새 주면 강제 재수집
        │        ▲  tools/weekly-refresh.workflow.yml (→ .github/workflows/에 두면 매주 월 00:10 KST, GENRANK_API_KEY 시크릿)
        │
        └─► tools/build_docs.py                data/*.json + snapshots ──► docs/index.html · docs/data.json
            tools/make_og_image.py             data/*.json ──► docs/og-image.png (1200×630)
                                               └─► docs/b/<slug>/ (40) · docs/c/<key>/ (2) · sitemap.xml
                                                              └─► GitHub Pages 정적 배포
```

| 구성 요소 | 역할 | 기술 |
| --- | --- | --- |
| `shiftguard_core/` | 통계 엔진, GenRank API v2 클라이언트(캐시·레이트 가드·강제 재조회·키 마스킹), 스냅샷 수집, 주간 갱신 확인(`refresh.py`), 백테스트, `unittest` 62건 | Python 3.10+ 표준 라이브러리만 |
| `wpf-app/` | Windows 데스크톱 대시보드. 시작 시 `history → rankings → matrix` 3개 요청을 `Channel<FetchJob>`(Bounded, `Wait`)로 생산·소비, 계산은 `Task.Run`, UI 반영은 `Dispatcher.Invoke`. 캐시 주차가 이번 주보다 이전이면 `ForceRefresh`로 다시 읽음 | .NET 8, WPF, CommunityToolkit.Mvvm, MVVM |
| `docs/` | GitHub Pages 정적 리포트(모든 표를 HTML에 프리렌더, `app.js`는 점진적 향상). 메인 + 브랜드 40 + 카테고리 2 페이지, `og-image.png`, `favicon.svg`, `robots.txt`, `sitemap.xml` | HTML/CSS/JS, 외부 스크립트 없음 |
| `tools/` | `build_docs.py`(메인·브랜드·카테고리 리포트와 sitemap 재생성), `make_og_image.py`(OG 이미지 재생성) | Python 3 + Pillow(OG 이미지만) |
| `tools/weekly-refresh.workflow.yml` | GitHub Actions 워크플로 템플릿: 매주 새 측정 주 확인 → 새 주면 스냅샷·백테스트·문서 재생성 후 커밋 (`.github/workflows/`에 복사해 활성화) | GitHub Actions |
| `data/` | 실측 공개 스냅샷 8개와 백테스트 리포트(JSON/Markdown). 모든 수치의 원본 | JSON |

## 빠른 시작

```bash
# 1) 단위 테스트 (62건: 기존 38 + 다중 카테고리 13 + 주간 갱신 로직 11) — 네트워크·API 키 불필요
python3 -m unittest discover -s shiftguard_core -p "test_*.py" -v

# 2) 오프라인 백테스트 → data/backtest_report.*, data/multi_category_backtest_report.* 재생성
python3 -m shiftguard_core.backtest --runs 5

# 3) 정적 웹 리포트 재생성 → docs/index.html · data.json · 브랜드 40 + 카테고리 2 페이지 · favicon/robots/sitemap
python3 tools/build_docs.py

# 4) (선택) Open Graph 이미지 재생성 → docs/og-image.png (Pillow + 한글 폰트 필요)
python3 tools/make_og_image.py

# 5) 새 측정 주 확인·갱신 (API 키 필요 · 새 주가 없으면 카테고리당 1회, 새 주면 4회 호출)
export GENRANK_API_KEY="..."
python3 -m shiftguard_core.refresh --if-new --dry-run   # 확인만 (network 1회/카테고리)
python3 -m shiftguard_core.refresh --if-new            # 새 주면 스냅샷·selection 갱신

# 6) (선택) API에서 공개 스냅샷을 처음부터 다시 수집 — 카테고리당 4회 호출
export GENRANK_API_KEY="..."
python3 -m shiftguard_core.fetch_snapshots --query dental --weeks 26 --top 20 --limit 20
python3 -m shiftguard_core.fetch_snapshots --query software-ecommerce-shopping --weeks 26 --top 20 --limit 20 \
  --fetch-log data/fetch_log_second_category.json
```

자동 갱신: `tools/weekly-refresh.workflow.yml`(워크플로 템플릿 — `.github/workflows/weekly-refresh.yml`로 복사하면 활성화)이 매주 월요일 00:10 KST에 `refresh --if-new` → (새 주일 때만) `backtest` → `build_docs.py` → `make_og_image.py` → 커밋·푸시를 실행합니다. 저장소 시크릿 `GENRANK_API_KEY`가 없으면 네트워크 호출 없이 조용히 종료합니다.

WPF 앱(.NET 8 SDK, Windows 10/11):

```powershell
cd wpf-app
$env:GENRANK_API_KEY = "<your key>"
$env:GENRANK_CATEGORY_KEY = "services-health-dental"   # 예: software-ecommerce-shopping
dotnet restore
dotnet build -c Release
dotnet run -c Release
```

## 데이터 출처 · 보안

- **출처: GenRank.com** — 2026-12-28에 GenRank.com 공개 API v2(한국어 지수)에서 수집한 공개 스냅샷 8개만 사용했습니다. 측정 주차 `week_start` **2026-12-27**(직전 2026-12-20), `methodology_version` **7.3**, 카테고리당 유지 주차 11주, 비교 가능 전환 8/10.
- **웹 페이지 구성**: 메인 리포트(`/`) + 브랜드별 11주 리포트(`/b/<slug>/` 40개) + 카테고리 리포트(`/c/<key>/` 2개) = 43개 정적 페이지, 모두 같은 공개 스냅샷에서 생성.
- **키 보안**: API 키는 환경변수 `GENRANK_API_KEY`로만 읽고 `Authorization: Bearer` 헤더에만 사용합니다. 코드·캐시·로그·스냅샷·웹 페이지·저장소 어디에도 키·이메일·전화번호·회사명이 없습니다(저장소 스캔 0건).
- **레이트 가드**: 최근 60초 10회, KST 날짜 기준 100회를 넘기 전에 중단합니다. `offline=True`에서는 캐시/스냅샷에 없으면 네트워크 대신 오류를 냅니다.
- **라이선스**: [MIT](LICENSE). 이 리포트는 GenRank.com 공개 API로 독립 계산한 결과이며 GenRank.com의 공식 발표가 아닙니다.

## 한계 (요약)

- 카테고리 2개 · 단일 언어(ko) · 카테고리당 11주 파일럿이라 모든 비율의 95% CI가 넓습니다. 통합(Pooled) 수치는 두 도메인 이벤트를 합산한 것입니다.
- 통합 오경보율 27.8% 감소로 목표(≥40%)에 미달했고, 쇼핑 앱 카테고리에서는 개선이 재현되지 않았습니다(−70.6%).
- 재현율 5.3% — 경보를 91.9% 줄인 대신 지속 변동 190건 중 10건만 포착했습니다.
- Wilson 게이트가 오경보를 막은 사례는 0건이며, `/matrix` 4주 창·상위 20 제한으로 구간 확보율이 낮습니다(기저선 경보 334건 중 양쪽 구간 확보 43건 = 12.9%).
- "다음 주차 지속/되돌림" 라벨은 1주 시점 결과이며 진짜 품질 변화의 완벽한 대리변수가 아닙니다. 자세한 내용은 6.3절.

---

## 2. 이번 실측 다중 카테고리 백테스트 요약 (실제 실행 결과)

데이터: GenRank.com 한국어 지수 2개 카테고리 — **치과**(`services-health-dental`, 254개 브랜드·질문 6개)와 **쇼핑 앱 및 오픈마켓**(`software-ecommerce-shopping`, 222개 브랜드·질문 10개). 두 카테고리 모두 유지 주차 11개(버전 선언 10개) · 비교 가능 전환 8/10(주 버전 변경 1건·버전 미선언 1건은 break로 제외) · `/matrix` 최근 4주 창(2026-12-06~12-27) · 표면 6개.

### 2.1 카테고리 비교 · 통합 핵심 지표

| 지표 | 치과 (`services-health-dental`) | 쇼핑 앱 및 오픈마켓 (`software-ecommerce-shopping`) | 통합(Pooled) |
| --- | --- | --- | --- |
| 이벤트(브랜드×전환) / 기저선(`\|Δrank\| ≥ 2`) 경보 | 305 / 220 (72.1%) | 244 / 114 (46.7%) | 549 / 334 (60.8%) |
| 다음 주차 결과 라벨 보유 경보 | 160 (지속 120 / 되돌림 40) | 87 (지속 70 / 되돌림 17) | 247 (지속 190 / 되돌림 57) |
| 기저선 오경보율 (95% Wilson CI) | 25.0% (40/160, 18.9~32.2%) | 19.5% (17/87, 12.6~29.1%) | 23.1% (57/247, 18.3~28.7%) |
| 제안(기본) SIGNAL / 라벨 보유 / 되돌림 | 20 / 9 / 1 | 7 / 3 / 1 | 27 / 12 / 2 |
| 제안(기본) 오경보율 (95% CI) | 11.1% (1/9, 2.0~43.5%) | 33.3% (1/3, 6.2~79.2%) | 16.7% (2/12, 4.7~44.8%) |
| 제안(기본) 정밀도 (95% CI) | 88.9% (8/9, 56.5~98.0%) | 66.7% (2/3, 20.8~93.8%) | 83.3% (10/12, 55.2~95.3%) |
| 제안(기본) 재현율 (95% CI) | 6.7% (8/120, 3.4~12.6%) | 2.9% (2/70, 0.8~9.8%) | 5.3% (10/190, 2.9~9.4%) |
| 오경보 감소율(비율 기준) / (건수 기준) | 55.6% / 97.5% | **−70.6%** / 94.1% | **27.8%** / 96.5% |
| 경보 감소율 | 90.9% | 93.9% | 91.9% |
| 엄격 정책(Wilson+MAD, 구간 없으면 표본부족) SIGNAL 수 | 0 | 0 | 0 |
| 주차별 Spearman ρ (중앙값, 범위) | 0.899 (0.538~0.976) | 0.973 (0.903~0.993) | 0.964 (0.538~0.993, 16개 전환) |
| 실행 시간 중앙값 (7회 반복) | 6.36 ms | 4.15 ms | 10.79 ms (10.55~14.79 ms) |
| 웜 캐시 적중률 | 100% (3/3) | 100% (3/3) | 100% (6/6) |

### 2.2 동일 5개 변형 — 카테고리별

치과 (`services-health-dental`) — 파일럿 결과와 동일:

| 변형 | SIGNAL | 라벨 보유 | 되돌림(오경보) | 오경보율 (95% CI) | 정밀도 | 재현율 | 오경보 감소율(비율) | 경보 감소율 |
| --- | ---: | ---: | ---: | --- | --- | --- | ---: | ---: |
| 기저선: `\|Δrank\| ≥ 2` | 220 | 160 | 40 | 25.0% (18.9~32.2%) | 75.0% | 100.0% | — | — |
| 절제: MAD Robust Z만 | 22 | 11 | 1 | 9.1% (1.6~37.7%) | 90.9% | 8.3% | 63.6% | 90.0% |
| 절제: Wilson CI만(엄격) | 0 | 0 | 0 | — | — | 0.0% | — | 100.0% |
| **제안: Wilson + MAD (기본, abstain)** | **20** | **9** | **1** | **11.1% (2.0~43.5%)** | **88.9%** | **6.7%** | **55.6%** | **90.9%** |
| 제안: Wilson + MAD (엄격) | 0 | 0 | 0 | — | — | 0.0% | — | 100.0% |

쇼핑 앱 및 오픈마켓 (`software-ecommerce-shopping`) — 새 카테고리:

| 변형 | SIGNAL | 라벨 보유 | 되돌림(오경보) | 오경보율 (95% CI) | 정밀도 | 재현율 | 오경보 감소율(비율) | 경보 감소율 |
| --- | ---: | ---: | ---: | --- | --- | --- | ---: | ---: |
| 기저선: `\|Δrank\| ≥ 2` | 114 | 87 | 17 | 19.5% (12.6~29.1%) | 80.5% | 100.0% | — | — |
| 절제: MAD Robust Z만 | 11 | 5 | 1 | 20.0% (3.6~62.5%) | 80.0% | 5.7% | −2.4% | 90.3% |
| 절제: Wilson CI만(엄격) | 2 | 2 | 0 | 0.0% (0.0~65.8%) | 100.0% | 2.9% | 100.0% | 98.2% |
| **제안: Wilson + MAD (기본, abstain)** | **7** | **3** | **1** | **33.3% (6.2~79.2%)** | **66.7%** | **2.9%** | **−70.6%** | **93.9%** |
| 제안: Wilson + MAD (엄격) | 0 | 0 | 0 | — | — | 0.0% | — | 100.0% |

### 2.3 동일 5개 변형 — 통합(Pooled, 2개 카테고리 이벤트 합산)

| 변형 | SIGNAL | 라벨 보유 | 되돌림(오경보) | 오경보율 (95% CI) | 정밀도 | 재현율 | 오경보 감소율(비율) | 오경보 감소율(건수) | 경보 감소율 |
| --- | ---: | ---: | ---: | --- | --- | --- | ---: | ---: | ---: |
| 기저선: `\|Δrank\| ≥ 2` | 334 | 247 | 57 | 23.1% (57/247, 18.3~28.7%) | 76.9% (190/247) | 100.0% (190/190) | 0.0% | 0.0% | 0.0% |
| 절제: MAD Robust Z만 | 33 | 16 | 2 | 12.5% (2/16, 3.5~36.0%) | 87.5% (14/16) | 7.4% (14/190) | 45.8% | 96.5% | 90.1% |
| 절제: Wilson CI만(엄격) | 2 | 2 | 0 | 0.0% (0/2, 0.0~65.8%) | 100.0% (2/2) | 1.1% (2/190) | 100.0% | 100.0% | 99.4% |
| **제안: Wilson + MAD (기본, abstain)** | **27** | **12** | **2** | **16.7% (2/12, 4.7~44.8%)** | **83.3% (10/12)** | **5.3% (10/190)** | **27.8%** | **96.5%** | **91.9%** |
| 제안: Wilson + MAD (엄격) | 0 | 0 | 0 | — | — | 0.0% (0/190) | — | 100.0% | 100.0% |

### 2.4 Wilson 게이트 기여 분석 (절제: MAD만 → Wilson + MAD 기본)

| 범위 | MAD만 SIGNAL | Wilson 중첩 차단 | 차단 중 되돌림(막은 오경보) | 차단 중 지속(놓친 신호) | Wilson 분리 확인 SIGNAL | 구간 없음(abstain) SIGNAL |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 치과 | 22 | 2 | 0 | 2 | 0 | 20 |
| 쇼핑 앱 및 오픈마켓 | 11 | 4 | 0 | 2 (라벨 없는 2건 별도) | 0 | 7 |
| **통합(Pooled)** | **33** | **6** | **0** | **4** | **0** | **27** |

- Wilson 중첩으로 차단된 6건: 치과 — Neo dental implants(11-22, 지속), 부산대학교 치과병원(12-20, 지속) / 쇼핑 앱 — 29CM(11-29, 라벨 없음), 오늘의집(12-13, 지속), 29CM(12-13, 지속), 11번가(12-27, 라벨 없음). **막은 오경보(되돌림)는 두 카테고리 모두 0건**입니다.
- Wilson 분리(비중첩)로 확인된 SIGNAL은 두 카테고리 모두 **0건**입니다. 기본 설정의 SIGNAL 27건은 전부 **구간이 없어 abstain으로 발화한 것**이며, 그중 되돌림 오경보 2건(치과 퍼스트어린이치과 12-13, 쇼핑 앱 롯데온 11-22)도 Wilson 확인 없이 나온 것입니다.

### 2.5 정직한 해석 (가감 없음)

- **일반화 실패에 가까움**: 치과 파일럿의 "오경보율 상대 55.6% 감소(목표 ≥40%)"는 2번째 카테고리에서 재현되지 않았습니다. 쇼핑 앱은 제안(기본) 오경보율 **33.3%(1/3)**로 기저선 **19.5%(17/87)**보다 오히려 높게 나왔습니다(라벨 보유 SIGNAL이 3건뿐이라 95% CI 6.2~79.2%로 불확실성이 크고, "악화됐다"고 단정할 수도 없지만 "개선됐다"는 근거도 없습니다). 통합(Pooled) 오경보율은 23.1% → 16.7%로 상대 **27.8% 감소**에 그쳐 치과 단독 55.6%보다 크게 낮아졌고, 40% 목표에도 못 미칩니다(건수 기준 97.5%→96.5% 감소).
- **재현율은 더 나빠짐**: 제안(기본) 재현율은 치과 6.7%, 쇼핑 앱 **2.9%(2/70)**, 통합 **5.3%(10/190)**입니다. 경보를 90% 이상 줄이는 대신 지속 변동 대부분을 놓칩니다(MAD만: 통합 7.4%).
- **Wilson 게이트는 이 2개 카테고리에서 추가 기여가 없었음**: 오경보 감소는 사실상 전부 MAD 게이트가 만들었습니다(MAD만: 통합 SIGNAL 33·오경보율 12.5%·재현율 7.4% → Wilson+MAD 기본: 27·16.7%·5.3%). Wilson 게이트는 지속 변동 4건을 추가로 놓았고(차단 6건 중 4건 지속, 2건 라벨 없음), 오경보를 막은 건 0건이며, 분리 확인 SIGNAL도 0건입니다. **Wilson 게이트가 MAD 대비 오경보율을 낮춘다는 근거는 이번 다중 카테고리 백테스트에서 나오지 않았습니다.**
- **여전히 `/matrix` 4주 창·상위 20 제한이 병목**: 두 카테고리 통합 기저선 경보 334건 중 Wilson 구간을 양쪽 다 확보한 경보는 **43건(12.9%)**뿐이고, MAD를 통과한 33건 중 Wilson 판정까지 도달한 건 **6건(전부 중첩)**뿐입니다. 기본 설정은 구간이 없으면 Wilson 게이트를 보류(abstain)하므로 SIGNAL 27건 전부가 "구간 미확인 발화"이고, 엄격 설정에서는 두 카테고리 모두 SIGNAL 0건이 됩니다. 즉 지금 데이터로는 Wilson 게이트의 효과를 검증할 수 없는 상태입니다.
- **도메인 차이**: 쇼핑 앱 및 오픈마켓은 치과보다 순위 구조가 안정적입니다(주차 간 Spearman ρ 중앙값 0.973 vs 0.899, 기저선 경보율 46.7% vs 72.1%, 기저선 오경보율 19.5% vs 25.0%). 치과의 상위 20 밖 급락(Δ−40~−145)처럼 큰 변동이 적어 MAD 통과 SIGNAL도 11건(치과 22건)에 그쳤습니다.
- **최신 주차(12-27) 분류**: 치과 SIGNAL 0 / NOISE 15 / 표본 부족 5. 쇼핑 앱 SIGNAL 1 / NOISE 17 / 표본 부족 2 — SIGNAL 1건은 **머스트잇 (MustIt)**(15위→18위, Δ−3, 이력 평탄 뒤 이탈 `zero_mad_shift`; 자기 Wilson 구간 6.6~15.8%(18/174)는 있으나 rival 구간이 없어 abstain 발화).
- **캐시·성능**: 초기 수집 8회는 네트워크 호출(1차 4 + 2차 4, 로컬 적중률 0%), 이후 웜 캐시 6/6 = **100%**, 빈 캐시에서 번들 스냅샷 재현 6/6 = 100%(네트워크 0회). 통합 백테스트 계산 시간 중앙값 **10.79 ms**(7회 반복, 최소 10.55 / 최대 14.79 ms).
- **단위 테스트**: `unittest` **62개 전부 통과**(기존 38개 + 다중 카테고리 13개 + 주간 갱신 로직 11개).

전체 수치·주차별 표·상세 이벤트는 [`data/multi_category_backtest_summary.md`](data/multi_category_backtest_summary.md)와 [`data/multi_category_backtest_report.json`](data/multi_category_backtest_report.json), 치과 단독 보고서는 [`data/backtest_summary.md`](data/backtest_summary.md)·[`data/backtest_report.json`](data/backtest_report.json)에 있습니다.

---

## 3. 육하원칙(5W1H)

| 구분 | 내용 |
| --- | --- |
| **Who** | 자사·경쟁 브랜드의 AI 추천 순위 변화를 매주 확인해야 하는 중소 브랜드 마케터·1인 창업자·상품 기획자 |
| **When** | GenRank 주간 측정이 새로 갱신되는 매주 일/월요일 오전(`week_start` = 일요일 KST), 그리고 카테고리 순위가 크게 흔들린 직후 |
| **Where** | Windows 데스크톱 WPF 앱(작업 중 백그라운드 감시용) + Python CLI 백테스트(검증·재현용) |
| **What** | 단순 순위표가 아니라, 과거 주차 시계열 대비 이번 주 변동이 통계적으로 유의미한 `SIGNAL`인지 `NOISE`인지 `표본 부족`인지 판별하고, 출처·측정 주·원본 링크·근거(robust z, Wilson CI)를 함께 제시 |
| **How** | ① GenRank API v2 응답을 로컬 JSON 캐시(`cache/`)에 저장(10회/분·100회/일 로컬 레이트 가드) ② 이력으로 브랜드별 주간 순위 시계열 구성 ③ MAD Robust Z-score(과거 순위 대비 현재 순위) + Wilson 95% CI(언급률 불확실성, 직전 순위 보유 경쟁 브랜드와 비교) ④ `Channel<T>` Producer-Consumer로 UI 스레드 블로킹 없이 수집·계산 ⑤ WPF MVVM 대시보드에 상태 배지(`Signal / Noise / 표본 부족`)와 `출처: GenRank.com` 표시 |
| **Why** | 현행 순위표만 보면 표본이 작은 카테고리에서 1~2회 언급 변화에도 "순위가 폭락/폭등"했다고 오판합니다. 실측에서 `|Δrank| ≥ 2` 단순 규칙은 치과 이벤트의 72.1%(220/305), 쇼핑 앱 이벤트의 46.7%(114/244), 통합 60.8%(334/549)에서 경보를 냈고, 그중 치과 25.0%·쇼핑 앱 19.5%·통합 23.1%는 다음 주차에 되돌려졌습니다. 제조·반도체 공정관리(SPC)에서 검증된 이상치 판별 이론을 결합해 오경보와 확인 시간을 줄이고자 합니다(다만 2번째 카테고리에서는 Wilson 게이트의 추가 기여가 확인되지 않았습니다 — 2.5절). |

---

## 4. 학회 6대 채택 기준 대응

| # | 기준 | 이 프로젝트의 대응 |
| --- | --- | --- |
| 1 | **반증 가능성 (Falsifiability)** | 가설: "제안 기법은 기저선(`|Δrank| ≥ 2`)보다 다음 주차에 되돌려지는 오경보를 줄인다." 반증 조건: SIGNAL의 오경보율이 기저선보다 낮지 않거나 재현율이 0에 수렴. 백테스트가 모든 경보를 라벨링해 오경보율·정밀도·재현율을 95% CI와 함께 보고합니다. **실제로 2번째 카테고리(쇼핑 앱)에서는 오경보율이 기저선보다 오히려 높게(33.3% vs 19.5%) 나왔고, 통합 오경보 감소율은 27.8%로 목표(≥40%)에 미달했으며, 재현율은 통합 5.3%입니다 — 불리한 결과도 그대로 기록했습니다.** `unittest` 62건(기존 38 + 다중 카테고리 13 + 주간 갱신 로직 11)이 결정 규칙·집계 경계값·주간 갱신 판단을 고정합니다. |
| 2 | **가정 충족 (Assumption Validity)** | AI 추천 순위는 등간척도가 아닌 **서열척도**, 주간 변동은 극단치·비정규 분포, 표본(질문 수)이 작음 → 모수적 정규근사 대신 **비모수(Spearman ρ, MAD Robust Z, Wilson Score CI)**만 사용. `n=0`, `MAD=0`, `t<4` 경계를 명시적으로 처리합니다. |
| 3 | **기저선 비교 & 절제 연구** | 기저선 `|Δrank| ≥ 2`와 비교하고, MAD만·Wilson만·결합(기본/엄격) 5개 변형의 절제 실험표를 **2개 카테고리 각각 + 통합(Pooled)** 실측으로 제공(2장 표). Wilson 게이트의 차단/확인/보류 건수를 별도 분석(2.4절). 효과 크기와 함께 95% Wilson CI를 병기합니다. |
| 4 | **불확실성 정량화** | 모든 비율(오경보율·정밀도·재현율·억제율)에 95% Wilson 구간을 병기. 브랜드 언급률에도 Wilson 95% 구간을 표시. 점추정만 단독으로 주장하지 않습니다(쇼핑 앱 라벨 보유 SIGNAL 3건 등 작은 표본은 CI가 매우 넓음을 명시). |
| 5 | **재현성 (Reproducibility)** | Python 3 표준 라이브러리만 사용, 결정론적 계산(난수 없음), 공개 스냅샷 번들(`data/snapshots/`, 카테고리당 4개 총 8개, 응답의 `fetched_at` 포함), 오프라인 백테스트, MIT 라이선스, API 키 비공개(환경변수만). |
| 6 | **적용 한계 명시** | 6.3절에 2개 카테고리·11주·버전 break·1주 결과 라벨·Wilson 창 한계·Wilson 게이트 기여 0·재현율 5.3% 등 깨지는 지점을 명시했습니다. |

---

## 5. 통계 이론과 구현

| 이론 | 식 / 정의 | 구현 위치 | 경계 처리 |
| --- | --- | --- | --- |
| **Wilson Score Interval** (Wilson 1927; Brown, Cai & DasGupta 2001) | `(p̂ + z²/2n ± z·√(p̂(1−p̂)/n + z²/4n²)) / (1 + z²/n)`, `z = 1.959963984540054` | `shiftguard_core/stats_engine.py::wilson_score_interval`, `wpf-app/StatsCalculator.cs::WilsonScoreInterval` | `n = 0` → `[0, 1]`(정보 없음, 분리 근거로 쓰지 않음) · `k<0`/`k>n` → `ValueError`/예외 · 결과는 항상 `[0,1]` |
| **MAD Robust Z-score** (Shewhart SPC; Leys et al. 2013) | `MAD = median(|xᵢ − median(x)|)`, `Z = 0.6745 · (x_t − median) / MAD`, 임계값 `|Z| ≥ 3.5` | `mad_robust_z_score`, `MadRobustZScore` | `t < 4` → `insufficient_sample`(z 없음, 발화 금지) · `MAD = 0`이고 현재값=중앙값 → `zero_mad_stable`(z=0) · `MAD = 0`이고 현재값≠중앙값 → `zero_mad_shift`(0 나눗셈 없이 이상으로 표시) |
| **Spearman ρ** (동순위 평균순위) | 순위 벡터의 Pearson 상관 | `spearman_rho`, `SpearmanRho` | `n < 2` 또는 한쪽이 상수 → `None`/`null` · 길이 불일치 → 예외 |
| **분류 규칙** `classify_shift` | ① `|Δrank| < 2` → `NOISE`(기저선 비경보) ② 이력 `t < 4` → `INSUFFICIENT_SAMPLE` ③ MAD 게이트: `|Z| < 3.5` → `NOISE` ④ Wilson 게이트: 두 구간이 겹침 → `NOISE` ⑤ 통과 → `SIGNAL` | `classify_shift`, `ClassifyShift` | Wilson 구간이 없는 경우 기본 정책 `abstain`(게이트 보류, 사유 기록) / 엄격 정책 `insufficient`(표본 부족) 선택 가능 |

- **기저선**: `|Δrank| ≥ 2`이면 무조건 경보.
- **모니터링 대상 값**: `mad_robust_z_score(history_values, current_value)`의 `values`는 해당 브랜드의 **이전 주차 순위 목록**, `current`는 **이번 주차 순위**입니다. `t`는 이력 주차 수입니다.
- **Wilson 입력**: `/matrix`의 최근 4주 창(두 카테고리 모두 2026-12-06~12-27) · 6개 AI 표면 합산 `mentions / trials`(치과 행당 126회, 쇼핑 앱 행당 174회). 경쟁 브랜드(rival)는 "신규 순위 r1을 직전 주차에 보유했던 브랜드(없으면 현재 r0 브랜드)"입니다.

---

## 6. 백테스트 설계와 한계

### 6.1 데이터 범위 (실측)

| 항목 | 치과 (`services-health-dental`) | 쇼핑 앱 및 오픈마켓 (`software-ecommerce-shopping`) | 통합 |
| --- | ---: | ---: | ---: |
| 유지 주차 (`weeks_measured`, 2026-10-18~2026-12-27) | 11 (버전 선언 10) | 11 (버전 선언 10) | 22 (20) |
| 비교 가능 전환 / 전체 | 8 / 10 | 8 / 10 | 16 / 20 |
| 이벤트(브랜드×전환) | 305 | 244 | 549 |
| 기저선 경보 (`\|Δrank\| ≥ 2`) | 220 (72.1%) | 114 (46.7%) | 334 (60.8%) |
| 결과 라벨 보유 경보 | 160 (지속 120 / 되돌림 40) | 87 (지속 70 / 되돌림 17) | 247 (지속 190 / 되돌림 57) |
| MAD 평가 가능(t≥4) 경보 / MAD 통과 | 104 / 22 | 55 / 11 | 159 / 33 |
| Wilson 양쪽 구간 확보 경보 (자기 / rival) | 20 (56 / 52) | 23 (48 / 34) | 43 (104 / 86) |
| MAD 통과 후 Wilson 판정 도달 (분리 / 중첩) | 2 (0 / 2) | 4 (0 / 4) | 6 (0 / 6) |
| history 엔티티(상위 20 합집합) / points | 61 / 415 | 34 / 323 | — |
| `/matrix` 행 / 행당 시도 | 20 / 126 | 20 / 174 | — |
| 정렬 브랜드 수(최신 주차) | 254 | 222 | — |

- 비교 가능 전환 8건(두 카테고리 동일): 11-01, 11-08, 11-15, 11-22, 11-29 (4.x) / 12-13, 12-20, 12-27 (7.x)
- Break로 제외한 전환 2건(두 카테고리 동일): 10-18→10-25(버전 미선언), 11-29→12-06(`4.3 → 7.0` 주 버전 변경)
- `/matrix`: 표면 6개(GPT-6 Luna, Naver AI Briefing, Claude Haiku 5.5, Gemini 3.5 Flash-Lite, Google AI Overviews, Naver AI Tab), 행 20개, 창 2026-12-06~12-27
- 스냅샷 8개(카테고리당 4개): `/categories?language=ko&q=...` + 각 카테고리의 `history?language=ko&weeks=26&top=20`, `rankings?language=ko&limit=20`, `matrix?language=ko&limit=20`. 파일명은 요청 경로+쿼리 해시(`request_key`)로 정해져 카테고리 간 충돌하지 않습니다.

### 6.2 라벨과 지표 정의

- **이벤트**: 인접한 두 비교 가능 주차 모두에 존재하는 브랜드. `Δrank = 직전 순위 − 현재 순위` (양수 = 상승).
- **결과 라벨**: 다음 주차(w2)가 현재 주차(w1)와 비교 가능하고 브랜드가 존재할 때만 정의.
  - `persisted`(지속): `(r1 − r0) · (r2 − r0) > 0`
  - `reversed`(되돌림 = 오경보): `(r1 − r0) · (r2 − r0) ≤ 0`
- **오경보율** = 되돌림 SIGNAL / 라벨 보유 SIGNAL · **정밀도** = 지속 SIGNAL / 라벨 보유 SIGNAL · **재현율** = 지속 SIGNAL / 지속 라벨 전체
- **통합(Pooled)**: 두 카테고리의 이벤트를 한 목록으로 합쳐 같은 공식으로 집계합니다(카테고리별 전환의 Spearman ρ는 섞지 않고 `(카테고리, week_start)`별로 계산한 뒤 중앙값·범위 요약).

### 6.3 한계 (반드시 읽어 주세요)

1. **2개 카테고리·단일 언어(ko)·카테고리당 11주 파일럿**: 카테고리별 표본이 작고 모든 비율의 95% CI가 넓습니다(예: 쇼핑 앱 제안 오경보율 33.3%, CI 6.2~79.2%). 통합 수치는 서로 다른 두 도메인 이벤트를 합산한 것이며 도메인 이질성을 통제하지 않습니다.
2. **치과 결과가 2번째 카테고리로 일반화되지 않음**: 치과 오경보율은 25.0%→11.1%(상대 55.6% 감소)였지만, 쇼핑 앱은 19.5%→33.3%(상대 −70.6%)로 개선이 없었고, 통합은 23.1%→16.7%(상대 27.8% 감소)로 목표 ≥40%에 미달했습니다. 라벨 보유 SIGNAL이 카테고리별 9건·3건, 통합 12건뿐이라 점추정 간 차이는 우연 범위일 수 있습니다.
3. **Wilson 게이트 기여 0**: 두 카테고리에서 Wilson 게이트가 막은 되돌림 오경보는 0건, 분리 확인 SIGNAL도 0건이었고, 차단한 6건 중 4건은 지속 변동이었습니다. 기본 SIGNAL 27건 전부가 구간 부재로 abstain 발화했습니다. Wilson 게이트의 가치는 이 데이터로 입증되지 않았습니다.
4. **Wilson 구간 부재(여전히 `/matrix` 4주 창·상위 20 제한)**: 통합 기저선 경보 334건 중 양쪽 구간 확보는 43건(12.9%), MAD 통과 33건 중 Wilson 판정 도달은 6건뿐입니다. 엄격 정책에서는 두 카테고리 모두 SIGNAL 0건입니다. 4주보다 긴 포함률 이력 또는 더 많은 행의 `matrix`(limit 최대 50)나 `/graph` 등 대체 데이터가 필요합니다.
5. **재현율 5.3%(통합)**: 제안(기본)은 경보를 91.9% 줄였지만 지속 변동 190건 중 10건만 포착했습니다(치과 6.7%, 쇼핑 앱 2.9%). "오경보 감소"만 보고 재현율을 숨기면 안 되며, 임계값(3.5)과 라벨 정의 보정이 필요합니다.
6. **버전 break와 이력**: 주 버전 변경 전환(4.3→7.0)은 평가에서 제외했지만, robust Z의 이력(과거 순위 목록)은 버전 경계를 넘어 이전 주차 순위를 포함합니다(순위 척도의 비교가능성 가정).
7. **1주 결과 라벨의 한계**: "다음 주차 지속/되돌림"은 진짜 품질 변화의 완벽한 대리변수가 아닙니다.
8. **top=20 응답의 구조**: `history`의 `top=20`은 각 주차 상위 20위 브랜드의 합집합(치과 61개, 쇼핑 앱 34개)을 돌려주고, 그 브랜드들의 20위 밖 순위(최대 200위대)도 `points`에 포함됩니다.
9. GenRank 순위는 AI 추천 언급 기준이며 제품 품질·매출 순위가 아닙니다.

---

## 7. API 사용 기록과 키 보안

- **2026-12-28 누적 GenRank API 호출: 정확히 8회** (모두 200, 분당 10회·일 100회 대비 여유; `cache/usage.json`의 `day_count = 8`)
  - 1차(치과, 15:54 KST, 4회): `/categories?language=ko&q=dental`, `/categories/services-health-dental/history?language=ko&weeks=26&top=20`, `.../rankings?language=ko&limit=20`, `.../matrix?language=ko&limit=20` → [`data/fetch_log.json`](data/fetch_log.json)
  - 2차(쇼핑 앱 및 오픈마켓, 16:42 KST, 4회): `/categories?language=ko&q=software-ecommerce-shopping`(`match.kind=exact`), `/categories/software-ecommerce-shopping/history?language=ko&weeks=26&top=20`, `.../rankings?language=ko&limit=20`, `.../matrix?language=ko&limit=20` → [`data/fetch_log_second_category.json`](data/fetch_log_second_category.json)
- 8회 이후 모든 실행(백테스트·테스트)은 `cache/` 또는 `data/snapshots/`만 사용하며 네트워크를 호출하지 않습니다(백테스트 캐시 적중률 100%, 네트워크 0회).
- `shiftguard_core/genrank_client.py`
  - 키는 `os.environ.get("GENRANK_API_KEY")`로만 읽고 `Authorization: Bearer <key>` 헤더에만 사용합니다.
  - 오류 문구·로그에서 키 형태 문자열을 `[redacted]`로 치환합니다. 키를 출력·인코딩·파일 저장하지 않습니다.
  - 요청당 1개 JSON 봉투(`path`, `params`, `url`, `status`, `fetched_at`, `data`)만 `cache/`에 저장합니다(키·헤더 없음).
  - 로컬 레이트 가드: 최근 60초 10회, KST 날짜 기준 100회를 넘기 전에 `RateLimitGuardError`.
  - `offline=True`: 캐시/스냅샷에 없는 요청이면 네트워크 대신 오류.
- `shiftguard_core/fetch_snapshots.py`: 카테고리당 최대 4회 호출, 선택 메타는 치과만 `data/selection.json`(기존 경로 유지), 새 카테고리는 `data/selection-<category_key>.json`. `--fetch-log`로 이번 실행의 엔드포인트·통계만 기록(키 없음).
- `wpf-app/ShiftGuardClient.cs`: 동일 규칙(`Environment.GetEnvironmentVariable("GENRANK_API_KEY")`, `AuthenticationHeaderValue("Bearer", ...)`, `Redact`, 로컬 레이트 가드, `%LOCALAPPDATA%\GenRankShiftGuard\cache` JSON 캐시).
- 패키지 ZIP에는 키·`.env`·`cache/`·`bin/`·`obj/`·`__pycache__/`가 없으며, 프로젝트 트리와 ZIP 모두에서 키 형태 문자열(`grk` + `_`) 및 실제 키 값 **0건**임을 검증했습니다.

---

## 8. 프로젝트 구조

```
genrank-shiftguard/
├── README.md
├── LICENSE                        (MIT)
├── .env.example
├── .gitignore                     (cache/, .env, bin/, obj/ 제외)
├── shiftguard_core/
│   ├── __init__.py
│   ├── genrank_client.py          캐싱·레이트가드 GenRank API v2 클라이언트
│   ├── stats_engine.py            Wilson / MAD Robust Z / Spearman / classify_shift
│   ├── test_stats_engine.py       unittest 경계값 테스트 38건 (기존)
│   ├── test_multi_backtest.py     다중 카테고리·통합 집계 테스트 13건 (신규)
│   ├── fetch_snapshots.py         공개 스냅샷 카테고리당 4회 수집(수동 실행용)
│   ├── refresh.py                 주간 갱신: /rankings?limit=1로 새 측정 주 확인 → 새 주면 강제 재수집
│   ├── test_refresh.py            주간 갱신 로직 테스트 11건 (신규)
│   └── backtest.py                오프라인 백테스트(치과 단독 + 2개 카테고리/통합)
├── data/
│   ├── selection.json             치과 선택 메타(기존 경로 유지)
│   ├── selection-software-ecommerce-shopping.json  2번째 카테고리 선택 메타
│   ├── fetch_log.json             1차(치과) 4회 수집 관측 기록
│   ├── fetch_log_second_category.json  2차(쇼핑 앱) 4회 수집 관측 기록
│   ├── snapshots/*.json           공개 스냅샷 8개(카테고리별 4개, 키 없음, 재현용)
│   ├── backtest_report.json       치과 단독 백테스트 상세
│   ├── backtest_summary.md        치과 단독 백테스트 요약표
│   ├── multi_category_backtest_report.json   2개 카테고리 + 통합 상세
│   └── multi_category_backtest_summary.md    2개 카테고리 + 통합 요약·기여 분석
├── docs/                          GitHub Pages 정적 웹 리포트 (배포 대상)
│   ├── index.html                 메인 리포트 (모든 표를 정적으로 렌더링, OG/Twitter·canonical·JSON-LD 포함)
│   ├── b/<slug>/index.html        브랜드별 11주 리포트 40개 (각자 title·description·canonical·og:image·JSON-LD)
│   ├── c/<key>/index.html         카테고리 리포트 2개 (지표·상위 20위·GenRank.com 링크)
│   ├── styles.css                 라이트 톤 기술 리포트 스타일 (그라데이션·이모지 아이콘 없음)
│   ├── app.js                     점진적 향상: 범위/방법 전환·브랜드 검색·필터·메모 복사, 실패 시 정적 표 유지
│   ├── data.json                  위 상호작용용 수치 (index.html과 같은 원본 리포트에서 생성)
│   ├── og-image.png               Open Graph 카드 이미지 1200×630 (실측 수치만 사용)
│   ├── favicon.svg · robots.txt · sitemap.xml · .nojekyll
├── tools/
│   ├── build_docs.py              메인·브랜드·카테고리 페이지와 data.json·favicon/robots/sitemap 재생성 (표준 라이브러리만)
│   └── make_og_image.py           docs/og-image.png 재생성 (실측 리포트 JSON + Pillow + 한글 폰트)
│   └── weekly-refresh.workflow.yml   매주 월 00:10 KST 자동 갱신 워크플로 템플릿 (.github/workflows/에 복사)
└── wpf-app/
    ├── GenRankShiftGuard.csproj   net8.0-windows, UseWPF, CommunityToolkit.Mvvm
    ├── Models.cs                  RankItem, ShiftClassification, SnapshotMeta, API DTO
    ├── StatsCalculator.cs         C# 포팅(Wilson, MAD Robust Z, Spearman, ClassifyShift)
    ├── ShiftGuardClient.cs        HttpClient + env 키 + JSON 캐시 + 레이트 가드
    ├── MainWindowViewModel.cs     Bounded Channel<T> Producer-Consumer MVVM
    ├── App.xaml / App.xaml.cs
    └── MainWindow.xaml / MainWindow.xaml.cs
```

---

## 9. 로컬 실행법

### 9.1 Python 백테스트 (Python 3.10+, 외부 패키지 없음)

프로젝트 루트(`genrank-shiftguard/`)에서:

```bash
# 1) 단위 테스트 (62건 = 기존 38 + 다중 카테고리 13 + 주간 갱신 로직 11)
python3 -m unittest discover -s shiftguard_core -p "test_*.py" -v

# 2) 오프라인 백테스트 (네트워크·API 키 불필요; cache/ 또는 data/snapshots/ 사용)
#    -> data/backtest_report.json, data/backtest_summary.md (치과 단독)
#    -> data/multi_category_backtest_report.json, data/multi_category_backtest_summary.md (2개 카테고리 + 통합)
python3 -m shiftguard_core.backtest --runs 5

# 3) 정적 웹 리포트 재생성 (네트워크·API 키 불필요)
#    -> docs/index.html, docs/data.json, docs/favicon.svg, docs/robots.txt, docs/sitemap.xml
python3 tools/build_docs.py

# 4) (선택) Open Graph 이미지 재생성 -> docs/og-image.png (Pillow + 한글 폰트 필요)
python3 tools/make_og_image.py

# 5) (선택) API에서 공개 스냅샷을 새로 받을 때만 — API 키 필요, 카테고리당 최대 4회 호출
export GENRANK_API_KEY="..."          # Windows PowerShell: $env:GENRANK_API_KEY = "..."
python3 -m shiftguard_core.fetch_snapshots --query dental --weeks 26 --top 20 --limit 20
python3 -m shiftguard_core.fetch_snapshots --query software-ecommerce-shopping --weeks 26 --top 20 --limit 20 \
  --fetch-log data/fetch_log_second_category.json
#    -> 새 카테고리 선택 메타는 data/selection-<category_key>.json 에 저장되고,
#       두 번째 실행부터 backtest.py 가 data/selection*.json 을 모두 읽어 통합 백테스트를 포함합니다.
```

### 9.2 WPF 앱 (.NET 8, Windows 10/11)

요구 사항: Windows + .NET 8 SDK. `wpf-app/`에서:

```powershell
# API 키는 환경변수로만 (파일·코드에 저장 금지)
$env:GENRANK_API_KEY = "<your key>"
# 선택: 감시할 카테고리 키 (기본 services-health-dental, 예: software-ecommerce-shopping)
$env:GENRANK_CATEGORY_KEY = "services-health-dental"

dotnet restore
dotnet build -c Release
dotnet run -c Release
# 배포용 실행 파일: dotnet publish -c Release -r win-x64 --self-contained false
```

- 시작하면 `history` → `rankings` → `matrix` 3개 요청을 `Channel<FetchJob>`(Bounded, `FullMode = Wait`)로 생산·소비하고, 계산은 `Task.Run`에서 수행한 뒤 `Dispatcher.Invoke`로 UI에 반영합니다.
- 화면에는 `출처: GenRank.com`, 측정 주차(`week_start`)·직전 주차·`methodology_version`, 원본 카테고리 링크, 상태 배지(`Signal` 초록 / `Noise` 회색 / `표본 부족` 주황), Robust Z, 언급률 95% Wilson CI, 판별 사유, 캐시 적중률이 표시됩니다.
- 두 번째 실행부터는 `%LOCALAPPDATA%\GenRankShiftGuard\cache`의 JSON 캐시를 사용해 API를 호출하지 않습니다.

### 9.3 API 키 보안 설정법

1. `.env.example`을 참고해 환경변수만 설정합니다: `GENRANK_API_KEY` (Windows 시스템 환경변수 또는 PowerShell 세션, macOS/Linux `export`).
2. `.env`는 `.gitignore`에 포함되어 있고, `.env.example`에는 빈 자리표시자만 있습니다. ZIP에도 `.env`·`cache/`는 포함하지 않습니다.
3. 코드는 `os.environ.get("GENRANK_API_KEY")` / `Environment.GetEnvironmentVariable("GENRANK_API_KEY")`만 사용하며, 키를 출력하거나 저장하지 않습니다.
4. 키가 노출됐다면 GenRank.com에서 재발급하세요.

---

## 10. 출처 표기 및 라이선스

- 위 데이터는 **GenRank.com** 공개 API v2(한국어 지수)에서 2026-12-28에 수집한 공개 스냅샷입니다 — 치과 15:54 KST(4회), 쇼핑 앱 및 오픈마켓 16:42 KST(4회), 누적 8회. 두 카테고리 모두 측정 주차 `week_start` **2026-12-27**, `methodology_version` **7.3** 기준입니다.
- 원본 페이지: <https://www.genrank.com/ko-kr/c/services-health-dental> · <https://www.genrank.com/ko-kr/c/software-ecommerce-shopping> · 방법론: <https://www.genrank.com/ko-kr/methodology> · API 문서: <https://www.genrank.com/api/v2/docs.md>
- 배포 주소: <https://tsnano99-source.github.io/genrank-shiftguard/> · 시연 영상: <https://youtu.be/oQ_Dy5mR1Jw>
- 라이선스: [MIT](LICENSE) · AI 추천 순위는 제품 품질·매출 순위가 아닙니다.

**출처: GenRank.com**
