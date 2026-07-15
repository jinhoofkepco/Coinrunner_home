# Task 17 Remediation Report

## Result

최종 리뷰의 fail-open 반례를 TDD로 고정하고, 자동 분할을 fail-closed로 변경했다.
기존 `slice_grid`/`cut_sheet` 반환 튜플은 유지하면서 optional diagnostics를 추가했고,
CLI 출력과 frames manifest에 동일한 진단값을 노출했다. 수동 fallback 문서도 현재 v0.1에서
실행 가능한 외부 편집기 절차로 정정했다.

수정 범위:

- `forge/forge.py`
- `forge/test_forge.py`
- `docs/PIPELINE.md`
- 이 보고서

`game/*`, Android WebView 로직, `assets/approved/*`, promote는 수정하거나 실행하지 않았다.

## TDD evidence

Production 수정 전에 다음 명령으로 새 반례를 실행했다.

```powershell
python -m pytest forge/test_forge.py -q -k "intra_frame or equal_blobs or corner_palette or diagnostics"
```

RED 결과: `7 failed, 113 deselected`.

- corner palette union이 연결되지 않은 중앙 전경을 삭제했다.
- 투명 검정 corner가 같은 RGB의 불투명 검정 외곽선을 삭제했다.
- intra-frame 공백과 divisible transparent 가짜 exact seam이 조용히 승인됐다.
- 10개의 동일 크기 blob이 dominant component로 승인됐다.
- `cut_sheet(..., diagnostics=...)`가 `TypeError`를 냈다.
- CLI manifest에 `cut` 진단 필드가 없었다.

구현 후 같은 명령의 GREEN 결과: `7 passed, 113 deselected`.

### Re-review RED/GREEN

재리뷰에서 mutable output alpha 때문에 원래 corner seed의 도달성을 잃는 반례와,
alpha 8/254를 완전 불투명 legacy input으로 오인하는 반례가 추가됐다.

```powershell
python -m pytest forge/test_forge.py -q -k "original_corner_seed or legacy_exact_requires"
```

Production 보완 전 RED 결과: `3 failed, 120 deselected`.

- A seed가 B corner의 output alpha를 먼저 0으로 만들어 B seed 순회를 건너뛰었고,
  B에만 연결된 C 배경이 남았다.
- 전체 alpha가 8 또는 254인 시트가 둘 다 `legacy-exact`로 잘못 승인됐다.

보완 후 새 반례와 기존 palette-widening/transparent-outline 반례를 함께 실행한 결과:
`5 passed, 118 deselected`.

### Performance re-review RED/GREEN

고유 seed마다 별도 queue를 만들던 구현의 실제 1254 처리 시간이 40.308초/46.155초여서
combined reachability 구조를 회귀 테스트로 고정했다.

```powershell
python -m pytest forge/test_forge.py -q -k "combines_seed_reachability"
```

RED에서는 서로 다른 corner seed 4개에 queue가 4개 만들어져 `assert 4 == 1`로 실패했다.
combined bitmask BFS 구현 후에는 queue 하나만 만들어져 테스트가 통과한다.

## Implementation

### Safe background traversal

- immutable source RGBA에서 모든 고유 corner seed 값과 시작점을 먼저 캡처한다.
- 각 픽셀의 고유 seed별 RGBA 허용 여부를 최대 4bit `allowed` mask로 한 번만 계산한다.
- 단일 queue에서 `(pixel index << 4) | delta bits` 정수 state를 전파하고, enqueue 시
  `reached` bit를 기록해 같은 `(pixel, seed-bit)`를 다시 전파하지 않는다.
- BFS에서는 RGBA를 다시 계산하지 않고 `delta & allowed & ~reached`만 사용한다.
- 최종 `reached != 0` 합집합만 output alpha에 반영한다.
- 비슷한 corner 색을 하나의 palette로 합치지 않으므로 seed tolerance가 넓어지지 않는다.
- 앞선 output 변경으로 뒤 seed의 고유 reachability를 잃지 않는다.
- RGBA 네 채널을 tolerance 비교해 투명 seed가 같은 RGB의 불투명 외곽선을 통과하지 못한다.

### Fail-closed gutter detection

- 투명 입력은 크기가 정확히 나뉘어도 산술 exact seam을 선승인하지 않는다.
- 명목 경계 탐색창에 유효 후보가 둘 이상이면 점수로 고르지 않고 즉시 중단한다.
- 오류는 `후보=[start-end,...]`를 포함한다.
- 완전 불투명하고 정확히 나뉘는 기존 입력만 `legacy-exact` 산술 fallback을 사용한다.
- `legacy-exact`의 완전 불투명 판정은 projection의 alpha>=8 점유가 아니라 실제 alpha extrema
  `(255,255)`만 허용한다.
- 검출된 경계가 실제 산술 경계와 같을 때만 `exact`, 그 외는 `adaptive`로 기록한다.

### Dominant component validation

- 셀의 모든 8-connected component 크기를 계산한다.
- largest는 기존 절대 area noise floor 이상이고 occupied 픽셀의 엄격한 과반이어야 한다.
- second-largest가 largest의 절반보다 크면 모호한 피사체로 거부한다.
- 작은 detached accessory 픽셀은 삭제하지 않고 승인 여부 계산에만 사용한다.

### Diagnostics

`slice_grid(..., diagnostics=None)`와 `cut_sheet(..., diagnostics=None)`를 추가했다.
성공 diagnostics는 JSON 직렬화 가능하며 다음을 포함한다.

- `mode`, `sourceSize`, `grid`
- `xBounds`, `yBounds`, `cellWidths`, `cellHeights`
- `frameSize`, `commonScale`

`cmd_cut()`은 이 값을 `frames/manifest.json`의 `cut`에 저장하고 아래 형식으로 출력한다.

```text
[cut] 분할: adaptive x=[...] y=[...] scale=0.408293
```

## Real 1254 PNG acceptance

쓰기 없는 `cut_sheet` helper로 두 원본을 검증했다.

| Input | Seconds | Frames | Warnings | X bounds | Y bounds | Common scale |
|---|---:|---:|---:|---|---|---:|
| `sprite_20260715_063838.png` | 34.896 | 16 | 0 | `[0,320,608,898,1254]` | `[0,325,626,913,1254]` | `0.4082934609250399` |
| `sprite_chrome_20260715_073156.png` | 28.172 | 16 | 0 | `[0,315,624,926,1254]` | `[0,323,621,906,1254]` | `0.4082934609250399` |

두 입력 모두 `mode=adaptive`, `frameSize=128x128`이었다.
시간은 combined bitmask BFS를 포함한 전체 `cut_sheet` fresh 실측값이다. Chrome 입력은
46.155초에서 28.172초로 39% 줄었지만 목표 25초에는 3.172초 미달했다. 프로파일에서는
약 520만 `(pixel, seed-bit)` 전파가 남은 병목이었다. 이를 더 줄이려면 scanline/component
flood로 알고리즘을 다시 바꿔야 해 연결성 correctness 위험이 커지므로, 리뷰 지시에 따라
현재 정확한 bitmask 구현과 실측값을 명시하고 유지했다.

## Fresh verification

```text
python -m pytest forge/test_forge.py -q
124 passed, 28 warnings in 3.92s

python -m py_compile forge/forge.py
exit 0

python app\scaffold_contract_test.py
Ran 21 tests ... OK

app\gradlew.bat -p app :app:assembleDebug --offline
BUILD SUCCESSFUL in 4s
```

pytest 경고 28개는 기존 test helper의 Pillow `Image.getdata()` deprecation 경고이며 실패는 없다.

## Manual fallback documentation

`docs/PIPELINE.md`는 이제 다음 순서를 명시한다.

1. 개선 프롬프트로 먼저 재생성한다.
2. 실패가 반복되면 원본 복제본을 Aseprite/GIMP에서 연다.
3. 같은 전체 크기의 투명 4x4 canvas에 16개 포즈를 재배치하고 root를 같은 셀 좌표로 맞춘다.
4. guide는 이미지에 렌더하지 않고 빈 투명 gutter를 유지한다.
5. `sprite_manual_YYYYMMDD_HHmmss.png`로 저장해 `all --input ...`을 다시 실행한다.
6. v0.1에는 bounds/root override가 없고 marker/manual editor는 v0.2임을 명시한다.
