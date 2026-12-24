# sākṣin-motion-diff

> **Privacy-first motion delta library** — measure your own stability, symmetry, and ROM drift over time (no scoring)

[![Demo](https://img.shields.io/badge/demo-GitHub%20Pages-0d9488)](https://leeyoungjin-git.github.io/saksin-motion-diff/)
[![Python](https://img.shields.io/badge/python-3.10%2B-3776ab)](https://www.python.org/)
![Dependencies](https://img.shields.io/badge/dependencies-none-12b76a)
![Tests](https://img.shields.io/badge/tests-unittest%2034%20passing-12b76a)
![Video stored](https://img.shields.io/badge/video%20stored-zero-2f5df5)

**라이브 데모** → <https://leeyoungjin-git.github.io/saksin-motion-diff/>
*(GitHub Pages — `main` 브랜치 `/docs` 폴더에서 자동 배포.)*

### v0.3 — 브라우저에서 포즈·비교 구간을 골라 보는 관찰 리포트

| 기능 | 설명 |
|---|---|
| **포즈 선택 탭** | 타다사나 / 브릭샤사나 / 비라바드라사나 II – 포즈를 골라 해당 관찰 패널 표시 |
| **비교 구간 토글** | `Day 1 → Day 7` · `Day 1 → Day 30` · `Day 7 → Day 30` 등 세션 쌍을 선택하면 각도 변화·흔들림·좌우 대칭·ROM 표가 즉시 다시 그려짐 |
| **JSON 리포트 내려받기** | 선택한 포즈·비교 구간의 델타만 담은 JSON 파일 다운로드 (점수·등급·목표 없음) |
| **테스트** | `python3 -m unittest discover -s tests` — 27개 테스트 (기존 20 + HTML·무점수 언어 검사 6 + v0.4 관련 데모 1) |

### v0.4 — Related Open-Source Demos 바닥글

| 기능 | 설명 |
|---|---|
| **Related Open-Source Demos 바닥글** | 같은 시리즈의 공개 데모 6종 상호 링크 (현재 페이지는 `aria-current` 로 표시) |
| **모바일 보정** | ≤480px 폭에서 포즈 탭·버튼·카드 크기를 조정해 가로 스크롤이 없습니다 |

### v0.5 — 기준(baseline) 안내 토글 + 변화량(Δ) 범례 칩

| 기능 | 설명 |
|---|---|
| **기준 안내 콜라우트 + 토글** | 페이지 상단 `절대 점수는 없습니다 — 왜 어제의 나와 오늘의 나만 비교할까요?` 콜라우트를 누르면 접기/펼치기(`aria-expanded` 동기화)됩니다. 왜 0–100 점수·등급 없이 내 첫 세션(baseline)과의 변화량만 보는지 한눈에 설명합니다 |
| **변화량 범례 칩** | 포즈 패널마다 `▲ + 각도 증가`, `▼ − 각도 감소`, `기준 세션`, `비교 세션` 색상 칩을 붙여 차트를 바로 읽을 수 있습니다 |
| **테스트** | `python3 -m unittest discover -s tests` — 28개 테스트 (v0.5 안내 토글·범례 1개 포함) |

### v0.6 — 변화량 정렬 토글 · 임계값 필터 · 비교 구간 자동 재생

| 기능 | 설명 |
|---|---|
| **관절별 변화량 정렬 토글** | 각 포즈 패널의 `기본순` / `큰 변화순 ↓` 버튼으로 관절 각도 변화(Δ) 막대를 |Δ| 큰 순서로 재정렬합니다 |
| **변화 임계값 필터** | `변화 임계값` 선택(전체 · \|Δ\| ≥ 1° · 3° · 5°)으로 작은 변화는 차트에서 숨기고 표에서는 흐리게(`dim-row`) 표시합니다 |
| **비교 구간 자동 재생/일시정지** | `▶ 비교 구간 자동 재생` 버튼이 현재 포즈의 비교 쌍(Day→Day)을 1.5초마다 자동으로 바꿉니다. 다시 누르면 일시정지 |
| **테스트** | `python3 -m unittest discover -s tests` — 31개 테스트 (v0.6 정렬·임계값·재생 3개 포함) |

### v0.7 — 변화 큰 관절 Top 3 하이라이트 · CSV 내려받기 · 재생 속도/이동/키보드

| 기능 | 설명 |
|---|---|
| **변화 큰 상위 관절 하이라이트** | 각 포즈 패널 제목 아래 `변화 큰 관절 Top 3` 배지 줄(`data-role="topJoints"`)이 현재 비교 구간에서 \|Δ 각도\| 가 큰 관절 3개를 `TOP1~3` 배지로 보여 주고, 세션별 각도·ROM 표에서도 해당 관절에 `TOP1~3` 표시가 붙습니다 (좋고 나쁨이 아니라 크기 기준) |
| **현재 비교 결과 CSV 내려받기** | `CSV 내려받기` 버튼이 현재 포즈·비교 구간의 각도(평균·ROM 변화) · 좌우 대칭 · 흔들림 델타를 `saksin_report_<pose>_day1-day30.csv`(UTF-8 BOM)로 내려받습니다. JSON 리포트에는 `top_changed_joints`가 함께 들어갑니다 |
| **자동 재생 속도 + 처음·끝 이동 + ←/→ 키보드** | `재생 속도` 선택(1초 · 1.5초 · 2.5초 · 4초)으로 자동 재생 간격을 바꾸고, `⏮ 처음` · `← 이전` · `다음 →` · `끝 ⏭` 버튼과 키보드 `←`/`→` 키(입력·선택 요소에 포커스가 있을 때는 제외)로 비교 구간을 옮길 수 있습니다 |
| **테스트** | `python3 -m unittest discover -s tests` — 34개 테스트 (v0.7 Top3·CSV·재생 컨트롤 3개 포함) |

---

## 철학 — **sākṣin(साक्षिन्), "목격자"**

> **오늘의 나를 어제의 나와 비교합니다. 누구의 "정답 자세"와도 비교하지 않습니다.**

AI 요가·운동 앱은 대개 "정답 각도와 얼마나 가까운가"를 100점 만점으로 채점합니다.
하지만 몸은 사람마다 다르고, 어제와 오늘도 다릅니다. 채점은 **낙인**을 남기고 **비교**를
만들 뿐입니다.

`sākṣin-motion-diff` 는 **판단하지 않고 지켜보는 것(witnessing)** 에 집중합니다.

- **기준선은 "Day 1의 나"** — 기성 이상형이 아니라 내 가장 이른 세션과의 차이만 봅니다.
- **점수·등급 없음** — 이 코드베이스는 0–100 점수, 등급, 합격/불합격 판정을 만들지 않습니다.
- **영상 저장 없음** — 정규화된 키포인트 좌표 프레임(JSON)만 다룹니다. 영상·이미지는 다루지 않습니다.
- **델타(Δ)만 말합니다** — 관절 각도 변화, 좌우 대칭 비율 변화, 흔들림(sway) 변화, ROM 변화.

---

## 제공하는 것

### 1) `saksin` 패키지 (표준 라이브러리만 사용)

| 함수 | 설명 |
|---|---|
| `angle_between(a, b, c)` | 세 점 a–b–c의 **b에서의 내각**(도, 0–180). 2D/3D 모두 지원 |
| `frame_angles(frames, triplet)` | 프레임별 관절 각도 리스트 |
| `mean_angle(frames, triplet, trim_ratio=0.1)` | 앞뒤 10%를 잘라낸 평균 관절 각도 |
| `rom_deg(frames, triplet, trim_ratio=0.1)` | 세션 내 관절 각도 **가동범위**(max − min) |
| `symmetry_ratio(frames, left_triplet, right_triplet)` | 좌우 대칭 비율 = `min(L, R) / max(L, R)` ∈ (0, 1], 1.000 = 완전 대칭 |
| `sway_variance(frames, landmark)` | 연속 프레임 간 위치 변화의 제곱평균 `mean(\|p[t] − p[t−1]\|²)` (정규화 좌표²) |
| `sway_rms(frames, landmark)` | 위 값의 제곱근 (정규화 좌표 단위) |
| `rom_drift(sessions, triplet)` | 세션 여러 날에 걸친 **평균 각도·ROM 추이** + 기준 세션 대비 델타 |
| `compare_to_baseline(baseline, current, spec)` | 한 포즈의 **기준(baseline) 대비** 각도·대칭·흔들림 종합 비교 |
| `POSE_SPECS` (`saksin.specs`) | 타다사나 · 브릭샤사나 · 비라바드라사나 II 의 랜드마크 트리플릿 정의 |

```python
from saksin.metrics import angle_between, symmetry_ratio, sway_variance, rom_drift, compare_to_baseline
from saksin.specs import POSE_SPECS

angle_between([0, 0], [1, 0], [1, 1])   # 90.0
```

### 2) 합성 멀티데이 샘플 — Day 1 / Day 7 / Day 30

`data/sample_sessions.json` — 3개 포즈 × 3개 시점 = **9 세션 × 20 프레임**,
각 프레임은 12개 랜드마크의 정규화 좌표 `[x, y]` (0–1, y 아래로).

| 포즈 | Day 1 | Day 7 | Day 30 |
|---|---|---|---|
| `tadasana` (타다사나) | 2026-11-24 | 2026-11-30 | 2026-12-23 |
| `vrksasana` (브릭샤사나) | 2026-11-24 | 2026-11-30 | 2026-12-23 |
| `virabhadrasana_2` (비라바드라사나 II) | 2026-11-24 | 2026-11-30 | 2026-12-23 |

- **전부 합성(synthetic) 데이터**입니다. 실존 인물의 영상·세션에서 나온 값이 아닙니다.
- 프레임 구조:

```json
{
  "session_id": "tadasana-d01",
  "pose": "tadasana",
  "day": 1,
  "date": "2026-11-24",
  "fps": 30,
  "frames": [
    {"t": 0.0, "landmarks": {"LEFT_SHOULDER": [0.445, 0.300], "RIGHT_SHOULDER": [0.555, 0.300], "...": [0.0, 0.0]}}
  ]
}
```

### 3) CLI 데모 + 단독 HTML 리포트 (`docs/index.html`)

```bash
python3 scripts/demo_diff.py
# 또는
python3 scripts/demo_diff.py --input data/sample_sessions.json --output docs/index.html
```

- 터미널: 포즈별 관절 각도(Δ), ROM(Δ), 좌우 대칭(Δ), 흔들림(Δ%) 표를 출력합니다.
- `docs/index.html`: 요약 카드 + 포즈별 **인라인 SVG** 차트
  - 관절 각도 변화 diverging bars (Δ°)
  - 흔들림(sway RMS) Day 1 / Day 7 / Day 30 막대
  - 좌우 대칭 비율 Day 1 vs 최근 막대
  - 세션별 각도·ROM 표
  - 외부 CSS·JS·폰트 요청 0건, **점수/등급 표현 없음**.

실행 결과 예시(샘플 데이터, Day 1 → Day 30):

```text
=== 타다사나 (산 자세) — Day 1 (2026-11-24) → Day 30 (2026-12-23) ===
  관절                      Day 1   Day 30       변화   ROM D1  ROM D30    ROM 변화
  left_knee               167.7    177.2     +9.5      8.8      5.1      -3.7
  right_knee              169.8    176.9     +7.2     16.3      4.6     -11.7
  ...
  좌우 대칭[knees]  0.988 → 0.998 (+0.011)
  흔들림(sway RMS, LEFT_HIP)  0.00681 → 0.00311 (-54.3%)
```

- 종료코드: `0` 정상, `2` 입력 오류

### 4) 단위 테스트

```bash
python3 -m unittest discover -s tests -v
```

```text
Ran 34 tests in 0.096s

OK
```

검증: 각도 90°/180°/45°·3D·dict 포인트·퇴화 입력, 트림 평균·ROM, 좌우 대칭 비율,
정지/진동/3D 흔들림(sway variance), `rom_drift` 정렬·델타, `compare_to_baseline`,
샘플 세션 구조 및 Day 1 → Day 30 흔들림 감소.

---

## 프로젝트 구조

```text
saksin-motion-diff/
├── saksin/
│   ├── __init__.py       # 공개 API 재노출
│   ├── metrics.py        # angle_between · symmetry_ratio · sway_variance · rom_drift · compare_to_baseline
│   └── specs.py          # POSE_SPECS (3개 포즈 랜드마크 트리플릿)
├── data/
│   └── sample_sessions.json   # 합성 Day 1/7/30 세션 9개
├── scripts/
│   └── demo_diff.py      # CLI 데모 + docs/index.html 생성
├── tests/
│   └── test_metrics.py   # 단위 테스트 27개
├── docs/
│   └── index.html        # 생성된 HTML 요약 (GitHub Pages 루트)
├── .gitignore
└── README.md
```

---

## 왜 "점수"가 없나요? — 설계 의도

1. **개인차 무시** — 고관절 각도, 팔 길이, 유연성은 사람마다 다릅니다. 하나의 "이상 각도"는
   대부분의 사람에게 틀린 기준입니다.
2. **비교의 기준은 내 이력** — 관심사는 "어제보다 나아졌는가/달라졌는가"이지, 남과의 순위가 아닙니다.
3. **심리적 안전** — 점수는 좌절과 포기를 부릅니다. 델타는 조정과 탐색을 부릅니다.
4. **온디바이스·프라이버시** — 영상이 서버에 쌓이지 않으므로, 남는 것은 당신의 좌표 기록뿐입니다.

---

## 로드맵

- [ ] MediaPipe Pose 프레임 추출 스크립트(온디바이스 브라우저)와 JSON 스키마 계약 정리
- [ ] 세션 리뷰 노트(느낌·통증·컨디션) 결합 기록
- [ ] 다중 포즈·다중 각도 시계열 추이(주/월) 비교 뷰
- [ ] 3D keypoints 입력 시 깊이 축(occlusion) 신뢰도 표시
- [ ] 영어 UI 병기

---

## 관련 오픈소스 데모 (Related Open-Source Demos)

같은 시리즈의 무의존(zero-dependency) 공개 데모 6종입니다 — 모두 GitHub Pages에서 바로 열립니다.

| 데모 | 한 줄 소개 |
|---|---|
| [G2B·B2B KPI Dashboard](https://leeyoungjin-git.github.io/g2b-b2b-kpi-template/) | 주간 KPI·실적 대시보드 템플릿 |
| [ICFR Control Tester](https://leeyoungjin-git.github.io/icfr-control-tester/) | 전표 이상치·SoD 내부통제 테스트 |
| [Cognitive Ledger](https://leeyoungjin-git.github.io/cognitive-ledger/) | 의사결정 감사로그·인지편향 분석 |
| [Personal Stress Engine](https://leeyoungjin-git.github.io/personal-stress-engine/) | 금리·환율·물가 → 현금흐름 스트레스 테스트 |
| **Sākṣin Motion Diff** (이 저장소) | 프라이버시 우선 모션 델타 라이브러리 |
| [Yoga Pose Check PoC](https://leeyoungjin-git.github.io/yoga-pose-check-poc/) | 온디바이스 요가 자세 각도 PoC |

---

## 주의 / 라이선스

- MIT License — [LICENSE](LICENSE)
- 이 도구는 관찰·기록 보조 도구이며 의학적 진단·치료가 아닙니다. 통증·부상 시 전문가와 상담하세요.
- 샘플 데이터는 전부 합성이며 실존 인물의 영상·세션 정보를 포함하지 않습니다.
- 표준 라이브러리만 사용하며 상업적 활용·수정·재배포에 제약이 없습니다.
