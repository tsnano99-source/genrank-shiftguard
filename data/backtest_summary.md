# GenRank ShiftGuard 백테스트 요약 (실측)

- 출처: GenRank.com · 카테고리: **치과** (`services-health-dental`, ko) · 원본 페이지: https://www.genrank.com/ko-kr/c/services-health-dental
- 측정 주차(`week_start`): **2026-12-27** (직전 주차 2026-12-20) · `methodology_version`: **7.3**
- 생성 시각: 2026-12-28T16:46:20+09:00 · 백테스트 실행: 오프라인 캐시/번들 스냅샷만 사용(네트워크 0회)

## 1. 데이터 범위

- 유지 주차: 11개 (methodology_version 선언 주차 10개)
- 비교 가능 전환: 8 / 10 (주 버전 변경·버전 미선언 전환 2건은 break로 제외)
- 이벤트(브랜드×전환): 305건 · 기저선(|Δrank|≥2) 경보 220건 (72.1%) · 다음 주차 결과 라벨 보유 160건
- MAD 평가 가능(t≥4) 경보: 104건(그중 MAD 통과 22건) · Wilson 구간 양쪽 확보 경보: 20건 (자기 구간 56, rival 구간 52)
- MAD 통과 후 Wilson 판정까지 도달한 경보: 2건 — 분리(비중첩) 0건 / 중첩 2건

## 2. 기저선 vs 제안 기법

| 변형 | 경보(SIGNAL) | 라벨 보유 경보 | 그중 되돌림(오경보) | 오경보율 (95% CI) | 정밀도 | 재현율 | 오경보 감소율(비율 기준) | 오경보 감소율(건수 기준) | 경보 감소율 |
| --- | ---: | ---: | ---: | --- | --- | --- | ---: | ---: | ---: |
| 기저선: \|Δrank\| ≥ 2 | 220 | 160 | 40 | 25.0% (40/160, 95% CI 18.9~32.2%) | 75.0% (120/160, 95% CI 67.8~81.1%) | 100.0% (120/120, 95% CI 96.9~100.0%) | 0.0% | 0.0% | 0.0% |
| 절제: MAD Robust Z만 | 22 | 11 | 1 | 9.1% (1/11, 95% CI 1.6~37.7%) | 90.9% (10/11, 95% CI 62.3~98.4%) | 8.3% (10/120, 95% CI 4.6~14.7%) | 63.6% | 97.5% | 90.0% |
| 절제: Wilson CI만(엄격) | 0 | 0 | 0 | — | — | 0.0% (0/120, 95% CI 0.0~3.1%) | — | 100.0% | 100.0% |
| **제안: Wilson + MAD (기본, abstain)** | 20 | 9 | 1 | 11.1% (1/9, 95% CI 2.0~43.5%) | 88.9% (8/9, 95% CI 56.5~98.0%) | 6.7% (8/120, 95% CI 3.4~12.6%) | 55.6% | 97.5% | 90.9% |
| 제안: Wilson + MAD (엄격, 구간 없으면 표본부족) | 0 | 0 | 0 | — | — | 0.0% (0/120, 95% CI 0.0~3.1%) | — | 100.0% | 100.0% |

- 기저선은 다음 주차에 되돌려진 경보가 40건 중 40건 → 오경보율 25.0% (40/160, 95% CI 18.9~32.2%). 제안(기본)은 SIGNAL 20건 중 되돌림 1건 → 오경보율 11.1% (1/9, 95% CI 2.0~43.5%).
- 제안(기본)의 지속 변동 재현율은 6.7% (8/120, 95% CI 3.4~12.6%) (지속 경보 120건 중 8건 포착, 112건 미탐).

## 3. 최신 주차 화면(12-27, 상위 20) 분류 결과

- week_start 2026-12-27 · methodology_version 7.3 · 분류: SIGNAL 0 / NOISE 15 / 표본 부족 5

| 순위 | 브랜드 | Δrank | 상태 | robust z | 사유 |
| ---: | --- | ---: | --- | ---: | --- |
| 1 | 서울대학교치과병원 | +0 | NOISE | — | delta_below_baseline_threshold |
| 2 | 유디치과 | +0 | NOISE | — | delta_below_baseline_threshold |
| 3 | 연세대학교 치과대학병원 | +0 | NOISE | — | delta_below_baseline_threshold |
| 4 | 경희대학교치과병원 | +0 | NOISE | — | delta_below_baseline_threshold |
| 5 | 오스템임플란트 | +1 | NOISE | — | delta_below_baseline_threshold |
| 6 | 단국대학교 치과대학병원 | +5 | NOISE | -1.69 | robust_z_below_threshold:3.5 |
| 7 | 루시드 치과의원 | -2 | NOISE | +0.00 | robust_z_below_threshold:3.5 |
| 8 | 연세힐 치과의원 | -1 | NOISE | — | delta_below_baseline_threshold |
| 9 | 부산대학교 치과병원 | -1 | NOISE | — | delta_below_baseline_threshold |
| 10 | 화이트e치과 | — | INSUFFICIENT_SAMPLE | — | previous_rank_missing |
| 11 | Neo dental implants (Neo Biotech) | -2 | NOISE | +1.35 | robust_z_below_threshold:3.5 |
| 12 | 잘해주는치과 | -2 | NOISE | +0.00 | robust_z_below_threshold:3.5 |
| 13 | 룡플란트 치과 | +2 | NOISE | -0.81 | robust_z_below_threshold:3.5 |
| 14 | 경북대학교 치과병원 | -1 | NOISE | — | delta_below_baseline_threshold |
| 15 | 아이디치과 | — | INSUFFICIENT_SAMPLE | — | previous_rank_missing |
| 16 | 서울정석치과의원 (대전) | — | INSUFFICIENT_SAMPLE | — | previous_rank_missing |
| 17 | 아이사랑소아치과 | -3 | NOISE | -0.41 | robust_z_below_threshold:3.5 |
| 18 | 미르치과병원 | — | INSUFFICIENT_SAMPLE | — | previous_rank_missing |
| 19 | 강남더블유치과 | — | INSUFFICIENT_SAMPLE | — | previous_rank_missing |
| 20 | CDC어린이치과 | -3 | NOISE | +1.80 | robust_z_below_threshold:3.5 |

## 4. 주차별 순위 구조 상관 (Spearman ρ, 공통 브랜드 전체)

| week_start | 브랜드 수 | Spearman ρ |
| --- | ---: | ---: |
| 2026-11-01 | 38 | 0.698 |
| 2026-11-08 | 44 | 0.711 |
| 2026-11-15 | 44 | 0.538 |
| 2026-11-22 | 37 | 0.836 |
| 2026-11-29 | 36 | 0.969 |
| 2026-12-13 | 36 | 0.976 |
| 2026-12-20 | 36 | 0.963 |
| 2026-12-27 | 34 | 0.969 |

## 5. 캐시·성능

- 초기 수집(fetch_snapshots, 4회 네트워크 호출): 요청 4 · 캐시 0 · 스냅샷 0 · 네트워크 4 · 로컬 적중률 0.0%
- 백테스트 스냅샷 적재(오프라인): 요청 3 · 캐시 3 · 스냅샷 0 · 네트워크 0 · 로컬 적중률 100.0%
- 웜 캐시 재실행(3회 요청): 요청 3 · 캐시 3 · 스냅샷 0 · 네트워크 0 · 로컬 적중률 100.0%
- 빈 캐시 + 번들 스냅샷(3회 요청): 요청 3 · 캐시 0 · 스냅샷 3 · 네트워크 0 · 로컬 적중률 100.0%
- 그 다음 재실행(3회 요청): 요청 3 · 캐시 3 · 스냅샷 0 · 네트워크 0 · 로컬 적중률 100.0%
- 백테스트 계산 시간(전체 스냅샷, 7회 반복): 중앙값 6.48 ms (최소 6.25 ms, 최대 7.29 ms)

## 6. 한계

- 단일 카테고리(치과)·단일 언어(ko)·11개 유지 주차 파일럿이라 표본이 작고 95% 신뢰구간이 넓다.
- methodology_version 주 버전이 바뀐 전환(4.x→7.x)은 break로 제외했다. 다만 robust Z 기준선(과거 순위 목록)은 주 버전 경계를 넘어 이전 주차 순위를 포함한다(주 버전 변경 전후 순위 척도 comparability 가정).
- 성과 라벨(다음 주차 지속/되돌림)은 단 1주 시점의 결과이며 '진짜 품질 변화'의 완벽한 대리변수가 아니다.
- Wilson 구간은 /matrix 엔드포인트의 최근 4주 창(2026-12-06~2026-12-27) 포함률만으로 계산했다. 과거 주차 이벤트 중 현재 상위 20 밖 브랜드는 구간이 없어 기본 설정(abstain)에서는 Wilson 게이트가 보류된다.
- 경쟁 브랜드(rival)는 신규 순위 r1을 직전 주차에 보유했던 브랜드(없으면 현재 r0 브랜드)로 정의했다.
- rankings/history top=20 요청은 각 주차 상위 20위 브랜드의 합집합(61개)을 돌려주며, 그 브랜드들의 20위 밖 순위(최대 200위대)도 points에 포함된다.
- GenRank 순위는 AI 추천 언급 기준이며 제품 품질·매출 순위가 아니다.

---

출처: GenRank.com
