# GenRank ShiftGuard — 공모전 제출 초안

> GenRank.com 개발 공모전 2027 · 참가 번호 **0925** · 작품 제출 마감 **2027-01-11(월) 23:59**
> **출처: GenRank.com** · GenRank 순위는 AI 추천 언급 기준이며 제품 품질·매출 순위가 아닙니다.

---

## 1. 작품 이름

**GenRank ShiftGuard**

## 2. 한 줄 소개 (첫 화면에서 누가 언제 왜 여는지)

> 자사·경쟁 브랜드의 GenRank.com AI 추천 순위가 매주 크게 흔들릴 때, 그 변동이 **진짜 신호(SIGNAL)**인지 **우연한 잡음(NOISE)**인지 **표본 부족**인지 통계적으로 판별해 주는 주간 순위 변동 감시 리포트.

- **누가**: 자사·경쟁 브랜드의 AI 추천 노출을 매주 확인해야 하는 중소 브랜드 마케터·1인 창업자·상품 기획자
- **언제**: GenRank 측정 주차(`week_start`, 일요일 KST 기준)가 새로 갱신되는 매주 일·월요일 오전, 또는 카테고리 순위가 크게 흔들린 직후
- **왜**: 순위표만 보면 표본이 작은 카테고리에서 1~2회 언급 변화에도 "순위가 폭락/폭등했다"고 오판하게 되어, 통계 근거 없이 마케팅 대응에 시간과 비용을 쓰게 되기 때문

## 3. 제출물 링크 (제출 폼에 그대로 입력)

| 항목 | 값 | 상태 |
| --- | --- | --- |
| 배포 주소 (정적 웹 데모, GitHub Pages) | https://tsnano99-source.github.io/genrank-shiftguard/ | 저장소 반영 완료 · **Pages 활성화만 태승님 2클릭 필요** (아래 10번 체크리스트 1) |
| GitHub 공개 저장소 | https://github.com/tsnano99-source/genrank-shiftguard | 공개 (main) |
| 커밋 주소 (정적 웹 데모·문서 반영) | https://github.com/tsnano99-source/genrank-shiftguard/commit/62d85fe30cf22219cc97fc9b607f2c6e6643fc9a | 푸시 완료 |
| 공개 시연 영상 (YouTube 등) | (제출 전 태승님이 30~60초 촬영·업로드 후 링크 입력) | **미완 — 참가자 직접** |
| 참가 번호 | 0925 | 등록 완료 |

> 참고: Pages 활성화 전에도 저장소의 `docs/index.html`·`data.json`·`app.js`·`styles.css`와 이미지 링크는 모두 공개되어 있습니다. Pages를 켜면 위 배포 주소가 바로 열립니다.

## 4. 핵심 기능

1. **GenRank.com 공개 API v2(한국어 지수) 스냅샷 시계열**: `/categories` 검색 → `/history`(카테고리당 26주 요청, 유지 11주) · `/rankings`(상위 20) · `/matrix`(최근 4주 창, 6개 AI 표면 언급률)을 로컬 JSON 캐시로 저장해 오프라인으로 재현 가능하게 합니다. API는 2026-12-28 하루 누적 **8회**(카테고리당 4회, 모두 HTTP 200)만 호출했습니다.
2. **통계 기반 변동 판별**: 단순 규칙 `|Δrank| ≥ 2` 기저선을 다음 두 게이트로 거릅니다.
   - **Wilson 95% 신뢰구간**: 브랜드와 경쟁 브랜드의 언급률 구간이 겹치면 `NOISE`, 구간이 없으면 기본 정책에서 게이트를 보류(abstain)하고 SIGNAL로 발화합니다.
   - **MAD 기반 Robust Z-score**: 이력 4주 이상일 때만 `Z = 0.6745 · (x_t − median) / MAD`, 임계값 `|Z| ≥ 3.5`. MAD=0이고 현재 순위가 중앙값을 벗어나면 `zero_mad_shift`로 표시합니다.
3. **판정 결과 + 근거 동시 제시**: `SIGNAL / NOISE / 표본 부족` 배지와 함께 Robust Z, Wilson 95% CI, 판정 사유, 측정 주차(`week_start`), `methodology_version`, GenRank.com 원본 링크, **`출처: GenRank.com`**을 표시합니다.
4. **정적 웹 데모(`docs/`)**: 검색엔진이 읽을 수 있도록 모든 표를 HTML에 정적으로 렌더링하고, 같은 수치의 `data.json`으로 카테고리 전환(치과/쇼핑 앱)·탐지 방법 5종 비교·브랜드 검색·판정 필터·11주 순위 추이를 브라우저에서 조작할 수 있습니다.
5. **Windows 데스크톱 앱(`wpf-app/`, .NET 8 WPF MVVM)**: `Channel<T>` Producer-Consumer로 수집·계산을 UI 스레드 밖에서 처리하고, API 키는 환경변수 `GENRANK_API_KEY`로만 읽습니다.
6. **백테스트·테스트**: Python 표준 라이브러리만으로 5개 변형(기저선, MAD만, Wilson만(엄격), Wilson+MAD 기본/엄격)의 절제 실험과 단위 테스트 **51건**을 제공합니다.

## 5. 실측 백테스트 결과 (2026-12-28 수집 스냅샷, 수치는 `data/multi_category_backtest_report.json`과 100% 동일)

- 데이터: GenRank.com 한국어 지수 2개 카테고리 — **치과** `services-health-dental`(정렬 브랜드 254) · **쇼핑 앱 및 오픈마켓** `software-ecommerce-shopping`(222). 측정 주차 **2026-12-27**(직전 2026-12-20), `methodology_version` **7.3**, 카테고리당 유지 주차 11주(2026-10-18~12-27), 비교 가능 전환 8/10(버전 미선언 1건·주 버전 변경 4.3→7.0 1건은 break로 제외).
- 라벨 정의: 다음 주차에 `(r1 − r0)·(r2 − r0) > 0`이면 지속(persisted), `≤ 0`이면 되돌림(reversed = 오경보). 오경보율 = 되돌림 SIGNAL ÷ 라벨 보유 SIGNAL.

### 5.1 카테고리별·통합 핵심 지표

| 지표 | 치과 | 쇼핑 앱 및 오픈마켓 | 통합(Pooled) |
| --- | ---: | ---: | ---: |
| 이벤트(브랜드×전환) | 305 | 244 | 549 |
| 기저선(`\|Δrank\| ≥ 2`) 경보 / 비율 | 220 (72.1%) | 114 (46.7%) | 334 (60.8%) |
| 다음 주차 결과 라벨 보유 경보 | 160 | 87 | 247 |
| 기저선 오경보율 (95% CI) | 25.0% (40/160, 18.9~32.2%) | 19.5% (17/87, 12.6~29.1%) | 23.1% (57/247, 18.3~28.7%) |
| 제안(기본) SIGNAL (라벨 보유 / 되돌림) | 20 (9 / 1) | 7 (3 / 1) | 27 (12 / 2) |
| 제안(기본) 오경보율 (95% CI) | 11.1% (1/9, 2.0~43.5%) | 33.3% (1/3, 6.2~79.2%) | 16.7% (2/12, 4.7~44.8%) |
| 제안(기본) 정밀도 (95% CI) | 88.9% (8/9, 56.5~98.0%) | 66.7% (2/3, 20.8~93.8%) | 83.3% (10/12, 55.2~95.3%) |
| 제안(기본) 재현율 (95% CI) | 6.7% (8/120, 3.4~12.6%) | 2.9% (2/70, 0.8~9.8%) | 5.3% (10/190, 2.9~9.4%) |
| 오경보 감소율 — 비율 기준 | +55.6% | **-70.6%** | **+27.8%** |
| 오경보 감소율 — 건수 기준 | 97.5% | 94.1% | 96.5% |
| 경보(SIGNAL) 감소율 | 90.9% | 93.9% | 91.9% |
| 엄격 정책(Wilson+MAD) SIGNAL 수 | 0 | 0 | 0 |
| 주차별 Spearman ρ 중앙값 (범위) | 0.899 (0.538~0.976) | 0.973 (0.903~0.993) | 0.964 (0.538~0.993) |

### 5.2 목표 도달 여부 — 솔직한 기록

- **통합 오경보율은 23.1% → 16.7%로 상대 27.8% 감소**에 그쳐 **목표(≥40% 감소)에 미달**했습니다.
- **치과**는 25.0% → 11.1%(+55.6%)로 목표를 넘었지만, **쇼핑 앱 및 오픈마켓**은 19.5% → 33.3%(-70.6%)로 개선이 재현되지 않았습니다(라벨 보유 SIGNAL 3건, 95% CI 6.2~79.2%로 불확실성이 큼).
- **절제 실험**: MAD Robust Z만은 통합 오경보율 12.5%(2/16, 95% CI 3.5~36.0%, +45.8%)로 목표를 넘었지만 재현율이 7.4%(14/190)에 그쳤습니다. Wilson CI만(엄격)은 SIGNAL 2건·오경보율 0.0%(0/2)·재현율 1.1%(2/190)였고, 엄격 정책(Wilson+MAD)은 SIGNAL 0건이었습니다.
- **Wilson 게이트 기여**: MAD를 통과한 33건 중 구간 중첩으로 차단 6건(되돌림 0건, 지속 4건, 라벨 없음 2건), 구간 분리 확인 SIGNAL 0건, 구간 없음으로 abstain 발화 27건. **Wilson 게이트가 오경보율을 낮춘다는 근거는 이번 2개 카테고리 데이터에서 나오지 않았습니다.**
- **재현율 한계**: 제안(기본)은 경보를 91.9% 줄인 대신 지속 변동 190건 중 10건(5.3%)만 포착했습니다. 오경보 감소만 강조하지 않고 이 한계를 함께 기록했습니다.
- **최신 주차(2026-12-27) 판정**: 치과 SIGNAL 0 / NOISE 15 / 표본 부족 5. 쇼핑 앱 SIGNAL 1 / NOISE 17 / 표본 부족 2 — SIGNAL 1건은 **머스트잇 (MustIt)**(15위→18위, Δ-3, `zero_mad_shift`, 자기 Wilson 구간 6.6~15.8%(18/174), 비교 구간 없음 → abstain 발화).

## 6. 사용한 GenRank.com API 경로

- Base URL: `https://www.genrank.com/api/v2` (공개 API v2, 한국어 지수 `language=ko`, API 문서 https://www.genrank.com/api/v2/docs.md)
- 인증: `Authorization: Bearer <GENRANK_API_KEY>` 헤더로만 사용. 키는 환경변수에서만 읽고 코드·캐시·로그·저장소·웹 데모에 저장하지 않습니다.

| # | 경로 | 쿼리 | 2026-12-28 수집 시각(KST) | HTTP |
| ---: | --- | --- | --- | ---: |
| 1 | `/categories` | `language=ko&q=dental` | 15:54:42 | 200 |
| 2 | `/categories/services-health-dental/history` | `language=ko&weeks=26&top=20` | 15:54:41 | 200 |
| 3 | `/categories/services-health-dental/rankings` | `language=ko&limit=20` | 15:54:42 | 200 |
| 4 | `/categories/services-health-dental/matrix` | `language=ko&limit=20` | 15:54:42 | 200 |
| 5 | `/categories` | `language=ko&q=software-ecommerce-shopping` | 16:42:26 | 200 |
| 6 | `/categories/software-ecommerce-shopping/history` | `language=ko&weeks=26&top=20` | 16:42:25 | 200 |
| 7 | `/categories/software-ecommerce-shopping/rankings` | `language=ko&limit=20` | 16:42:26 | 200 |
| 8 | `/categories/software-ecommerce-shopping/matrix` | `language=ko&limit=20` | 16:42:26 | 200 |

- 위 8회 이후의 모든 실행(백테스트·테스트·웹 데모 빌드)은 `cache/` 또는 `data/snapshots/`의 번들 스냅샷만 사용해 **네트워크 0회**로 재현됩니다.
- 원본 페이지: 치과 https://www.genrank.com/ko-kr/c/services-health-dental · 쇼핑 앱 및 오픈마켓 https://www.genrank.com/ko-kr/c/software-ecommerce-shopping

## 7. 배포 구조

```
genrank-shiftguard/
├── docs/                     ← GitHub Pages 정적 웹 데모 (배포 대상)
│   ├── index.html            모든 수치·표를 정적으로 렌더링 (검색 노출용 title/meta/og 포함)
│   ├── styles.css            라이트 톤 기술 리포트 (그라데이션·이모지 아이콘 없음)
│   ├── app.js                카테고리 전환 · 방법 5종 비교 · 브랜드 검색 · 판정 필터
│   ├── data.json             위 상호작용용 수치 (index.html과 같은 원본 리포트에서 생성)
│   └── .nojekyll             GitHub Pages Jekyll 처리 비활성화
├── tools/build_docs.py       docs/index.html·docs/data.json 재생성 스크립트 (표준 라이브러리만)
├── wpf-app/                  Windows .NET 8 WPF MVVM 앱 (Channel<T> Producer-Consumer)
├── shiftguard_core/          Python 3 통계 엔진·백테스트·GenRank API v2 클라이언트·unittest 51건
└── data/                     실측 스냅샷 8개 + 백테스트 리포트(JSON/MD) — 재현용
```

- **웹 데모**: 정적 HTML/CSS/JS로 GitHub Pages(`main` 브랜치 `/docs`)에 배포합니다. 서버·DB·외부 스크립트가 없고, 모든 표가 HTML에 미리 렌더링되어 JavaScript 없이도 읽힙니다(`noindex` 없음, `<title>`·`meta description`·`og:*`·canonical 포함, 측정 주차와 GenRank.com 원본 링크 표시).
- **데스크톱 앱**: `wpf-app/`은 Windows 10/11 + .NET 8 SDK에서 `dotnet build -c Release`로 빌드하는 WPF 앱입니다. 화면에 `출처: GenRank.com`, 측정 주차·직전 주차·`methodology_version`, 상태 배지(Signal/Noise/표본 부족), Robust Z, Wilson 95% CI, 판별 사유, 캐시 적중률을 표시합니다.
- **재현**: `python3 -m unittest discover -s shiftguard_core -p "test_*.py" -v` → 51건 통과. `python3 -m shiftguard_core.backtest --runs 5` → 네트워크·API 키 없이 동일 리포트 재생성. `python3 tools/build_docs.py` → `docs/` 재생성.

## 8. AI 도구 활용 범위

> 공모전 규정: "쓴 도구와 AI가 한 범위를 제출할 때 적으면 직접 만든 작품으로 인정"

- **사용한 AI 도구**: AI 어시스턴트 **Pickle**(코드·문서 작성 보조)
- **AI가 한 일 (범위)**:
  - `shiftguard_core/` 통계 엔진(Wilson 95% CI, MAD Robust Z-score, Spearman ρ, `classify_shift`)과 백테스트·API 클라이언트 코드 뼈대 작성, `unittest` 51건 작성
  - `wpf-app/`(.NET 8 WPF MVVM, `Channel<T>` Producer-Consumer) 코드 뼈대 작성
  - 정적 웹 데모(`docs/`) HTML/CSS/JS와 `tools/build_docs.py` 작성 — 수치는 모두 `data/multi_category_backtest_report.json`과 `data/snapshots/`의 실측값에서 자동 생성
  - 이 제출 문서 초안 작성
  - 아이디어 적용, 코드·테스트 실행, 결과 수치 정리와 한계 기록
- **참가자가 한 일 / 직접 하는 일**:
  - 공모전 선택과 기획 방향("GenRank 추천 순위 변동의 Signal/Noise 판별" 개발 뼈대 선택), 진행 승인
  - 도메인 해석(주간 순위 변동의 의미와 한계 해석)과 결과 검증
  - 최종 코드 검토, Windows PC에서 `dotnet build -c Release` 확인, 30~60초 시연 영상 촬영·업로드, 최종 제출
- **데이터·보안 경계**: 외부 데이터는 GenRank.com 공개 API v2 스냅샷뿐이며, 회사 내부 데이터·개인정보·API 키는 코드·스냅샷·웹 데모 어디에도 포함되지 않았습니다.

## 9. 제출 직전 태승님이 직접 할 2가지

1. **Windows PC에서 WPF 빌드 확인** (아직 미검증):
   ```powershell
   cd wpf-app
   dotnet build -c Release
   ```
   - 통과하면 그대로 두고, 오류가 나면 오류 메시지를 알려 주세요. (`.NET 8 SDK` 필요, `CommunityToolkit.Mvvm`은 NuGet 복원으로 받음)
2. **30~60초 시연 영상 촬영 → YouTube 업로드(예: "일부 공개" 또는 "공개") → 링크 제출 폼 입력**
   - 추천 구성(30~60초):
     - 0~10초: 문제 — "GenRank 주간 순위가 2칸만 내려도 폭락이라고 오판한다"
     - 10~35초: 배포된 웹 데모 — 치과↔쇼핑 앱 전환, 방법 5종 비교에서 오경보율 23.1%→16.7%·목표 미달·재현율 5.3% 확인, 브랜드 검색 "머스트잇" → SIGNAL 1건, 하단 `출처: GenRank.com` 표시
     - 35~55초: Windows WPF 앱 실행 화면 — 상태 배지, Wilson CI, `출처: GenRank.com`, API 키는 환경변수
     - 55~60초: 한계 한 줄 — "통합 오경보율 27.8% 감소로 목표 40%에는 미달, 결과를 그대로 공개"
   - 화면에 API 키가 보이지 않게 확인 후 녹화하세요.

## 10. 제출 전 체크리스트 (GenRank 2027 예선 기준)

| # | 기준 | 상태 |
| ---: | --- | --- |
| 1 | 누구나 쓸 수 있게 배포한 주소 | 저장소 반영 완료 · **Pages 활성화 2클릭 필요** → https://github.com/tsnano99-source/genrank-shiftguard/settings/pages (Branch: `main`, Folder: `/docs`, Save) |
| 2 | GitHub 공개 저장소의 커밋 주소 | ✅ https://github.com/tsnano99-source/genrank-shiftguard/commit/62d85fe30cf22219cc97fc9b607f2c6e6643fc9a |
| 3 | 공개 시연 영상 주소(YouTube 등) | ⬜ 태승님 촬영·업로드 후 입력 |
| 4 | GenRank.com API 사용 | ✅ 공개 API v2 8회 호출(카테고리 2개 × 4 엔드포인트) |
| 5 | 화면에 `출처: GenRank.com` 표기 및 API 키 비노출 | ✅ 웹 데모 상단·본문·표 하단·푸터 / WPF 화면 / 저장소 스캔 0건 |
| - | 디자인 감점 회피(보라·파란 그라데이션, 이모지 남발, 색 띠 카드, 유리 상자, 빈말 금지) | ✅ 라이트 톤, 그라데이션 0, 이모지 0, 금지 문구 0 |
| - | 검색 노출 가산점(`noindex` 금지, title·meta description·og, 측정 주·GenRank 링크) | ✅ `docs/index.html`에 모두 포함, 표 전부 정적 렌더링 |
| - | 참가 번호 / 마감 | **0925** / 2027-01-11(월) 23:59 |

## 11. 제출 폼 붙여넣기용 요약 (복사용)

**작품명**
> GenRank ShiftGuard

**한 줄 소개**
> GenRank.com AI 추천 순위의 주간 변동을 Wilson 95% 신뢰구간과 MAD Robust Z-score로 걸러 진짜 신호(SIGNAL)·정상 변동(NOISE)·표본 부족으로 판별하는 주간 순위 감시 리포트.

**작품 설명**
> GenRank.com 공개 API v2(한국어 지수) 스냅샷으로 치과(services-health-dental)·쇼핑 앱 및 오픈마켓(software-ecommerce-shopping) 2개 카테고리, 11주(2026-10-18~12-27, 측정 주차 2026-12-27, methodology_version 7.3)를 실측 백테스트했습니다. 단순 |Δrank|≥2 기저선(오경보율 23.1%)을 MAD Robust Z-score(|Z|≥3.5, 이력 4주 이상)와 Wilson 95% 신뢰구간으로 거른 결과, 제안(기본)은 SIGNAL 27건·오경보율 16.7%(2/12, 95% CI 4.7~44.8%)·정밀도 83.3%·재현율 5.3%로 통합 오경보율이 상대 27.8% 감소해 목표(≥40%)에는 미달했습니다. 치과는 55.6% 감소했지만 쇼핑 앱은 -70.6%로 개선이 재현되지 않았고, Wilson 게이트가 막은 되돌림 오경보는 0건이었습니다. 이처럼 불리한 결과를 그대로 공개하고 한계를 명시했습니다. 정적 웹 데모(docs/, GitHub Pages)는 모든 수치를 HTML에 정적으로 담아 카테고리 전환·방법 5종 비교·브랜드 검색·판정 필터·11주 순위 추이를 제공하며, Windows .NET 8 WPF 앱과 Python 테스트 51건을 포함합니다. 모든 화면에 "출처: GenRank.com"을 표기하고 API 키는 환경변수로만 읽습니다.

**배포 주소**
> https://tsnano99-source.github.io/genrank-shiftguard/

**GitHub 저장소 / 커밋**
> https://github.com/tsnano99-source/genrank-shiftguard
> https://github.com/tsnano99-source/genrank-shiftguard/commit/62d85fe30cf22219cc97fc9b607f2c6e6643fc9a

**시연 영상**
> (YouTube 업로드 후 링크 입력)

---

**출처: GenRank.com** · GenRank 순위는 AI 추천 언급 기준이며 제품 품질·매출 순위가 아닙니다.
